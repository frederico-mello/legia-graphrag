# Design

## Context

Ver `proposal.md`, seção Why. Contexto mínimo para a decisão:

- Schema documentado (`docs/graph-schema.md`): `Norma -[:HAS_ARTIGO]-> Artigo -[:DISCUTE_SOBRE]-> Tema`; `Chunk -[:HAS_ARTIGO]-> Artigo`; `Chunk -[:BELONGS_TO]-> Norma`. O criador `src/semantic/discute.py` produz `Artigo → Tema` e resolve chunks via `(c:Chunk)-[:HAS_ARTIGO]->(a:Artigo)`.
- As duas consultas de tema (`src/retrieval/cypher.py:84`, `src/retrieval/entities.py:1076`) esperam `(t)-[:DISCUTE_SOBRE]-(c:Chunk)`, direção que nunca existiu.
- `REGULAMENTA` só é criado por `scripts/create_semantic_relationships.py` (script avulso, fora do `main.py semantic`). O `src/semantic/cli.py` tem steps `mentions`/`discute_sobre`/`similarity` com checkpoint e `verify` com contagens.
- Banco vivo: `DISCUTE_SOBRE = 0`, `REGULAMENTA = 0`, 54.946 Artigos, 28 Temas. Acesso: Neo4j local na máquina Windows (CPU-524, túnel reverso 24023).

## Goals / Non-Goals

**Goals:**

- Consultas de tema casam com o schema real e retornam normas a partir de um Tema.
- Banco vivo com `DISCUTE_SOBRE` e `REGULAMENTA` restaurados e contagens registradas.
- Efeitos colaterais de operações destrutivas viram falha visível, não silêncio.
- Caracterização de comunidades sinaliza dado ausente em vez de top-5 vazio.

**Non-Goals:**

- Mudar o schema do grafo (direção/labels dos fios); `docs/graph-schema.md` é a fonte de verdade e não muda.
- Rebuild completo do grafo ou re-execução de `enrich`/embeddings.
- Restaurar `SUPERSEEDS` (2→0) ou o delta de `REVOGA`/`ALTERA`; são perdas ligadas à tarefa 3.1 do fix (limpeza de nós-fantasma), escopo legítimo daquela change, fora daqui.
- Tornar `scripts/create_semantic_relationships.py` parte do pipeline (ver Decisão 3, que escolhe outro caminho).

## Decisions

**D1: Corrigir as consultas, não o schema.** As consultas passam a traversar o lado real:
- `cypher.py` (expansão de Tema): `OPTIONAL MATCH (t)-[:REGULAMENTA]-(n1:Norma)` permanece; a perna indireta vira `(t)<-[:DISCUTE_SOBRE]-(a:Artigo)<-[:HAS_ARTIGO]-(n2:Norma)` (Norma é dona do Artigo; caminho direto, sem passar por Chunk).
- `entities.py` (fallback semântico): `MATCH (t)-[:DISCUTE_SOBRE]-(a:Artigo)<-[:HAS_ARTIGO]-(c:Chunk)-[:BELONGS_TO]-(n:Norma)`; mantém o `sample_content` vindo do chunk, preservando o formato de saída.

*Alternativas consideradas:* (a) mudar `discute.py` para criar fio em Chunk; quebraria `docs/graph-schema.md`, mudaria pesos e exigiria rebuild; (b) criar os dois fios; duplicaria dado e custo sem ganho, pois o caminho via Artigo já alcança a Norma. A consulta errada é a barata e isolada.

**D2: Restauração como execução de fase, com evidência.** Re-executar `python main.py semantic` (step `discute_sobre` é idempotente: conta existentes e MERGE por match) e o passo de `REGULAMENTA`. Registrar contagens finais em `data/eval/` (novo `graph_state_post_restore.md` no padrão dos relatórios existentes). Esperado > 1.864 (54.946 Artigos vs. 345 de junho). *Se a fase `semantic` completa (com `similarity`, que exige embeddings) for cara demais*, usar `--skip-*` para rodar só `discute_sobre` + `mentions` conforme flags existentes do CLI; decidir na execução conforme custo observado, sem mudar specs.

**D3: `REGULAMENTA` entra no verificador, não no `semantic`.** O script avulso já cria e conta. A change o conecta como passo verificado: ou (a) expor criação de `REGULAMENTA` em `src/semantic/cli.py` como step opcional com checkpoint no mesmo formato dos existentes, ou (b) manter script avulso e registrar a contagem no mesmo artefato de evidência. Preferência: (a), uma única fase `semantic` verificável, consistente com ADR-005 (fases com checkpoint próprio). Se o script tiver dependências que inviabilizarem, cair para (b) sem mudar o requisito (a spec exige contagem registrada, não local de código).

**D4: Salvaguarda como verificação de contagem, não como framework.** `src/semantic/verify.py` já conta fios por tipo. A guarda pós-operação destrutiva = rotina que (1) captura contagens por tipo de relacionamento antes, (2) executa a operação, (3) captura depois, (4) compara e **falha com lista de tipos destruídos** e lembrete de re-rodar as fases dependentes. Implementação: função utilitária + uso nos locais de `DETACH DELETE` do pipeline (varredura por `DETACH DELETE` em `src/` e `scripts/` na fase de tasks define a lista exata). *Alternativa descartada:* hook automático de re-execução, por acoplamento excessivo; o alerta com o comando exato já fecha o loop com um passo manual explícito.

**D5: Precondição na caracterização.** `src/graph_analysis/communities.py` (top Temas, linha ~140) passa a contar `REGULAMENTA` e `DISCUTE_SOBRE` antes de reportar; com contagem 0, o relatório marca a caracterização como `DADO AUSENTE` (com o comando de restauração sugerido) em vez de devolver lista vazia como se fosse resposta válida.

## Risks / Trade-offs

- [Restauração sobre dados maiores que o esperado: `discute_sobre` com 54.946 Artigos × 28 Temas pode ser lento] → step tem checkpoint no CLI existente; rodar com monitoramento e registrar duração na evidência.
- [Consulta corrigida pode trazer mais normas por Tema do que a consulta "antiga" (que trazia zero) e alterar scores de retrieval] → comportamento desejado (era zero por bug); avaliação de retrieval não faz parte daqui, mas registrar contagem de resultados por Tema na evidência para baseline futura.
- [D4 pode apontar `DETACH DELETE` em scripts legados nunca executados] → a guarda se aplica aos caminhos executáveis do pipeline; scripts one-off entram só se compõem o fluxo corrente.
- [Banco é em outra máquina (Windows): execução remota pode falhar por túnel] → tarefa de restauração depende do túnel 24023; se fora, a tarefa bloqueia e o restante (código/specs) segue.

## Migration Plan

1. Código de consulta + guarda + precondição (idempotente, sem tocar dados).
2. Restauração no banco vivo (idempotente; `discute` usa MERGE).
3. Evidência em `data/eval/` + commit único da change.
4. Rollback: consultas são diff reversível; dados restaurados não precisam de rollback (só existiam por terem sido destruídos acidentalmente).

## Open Questions

- Custo real da fase `semantic` sobre 54.946 Artigos (D2): medir na execução; só afeta o como, não o quê (specs e tasks não mudam).
