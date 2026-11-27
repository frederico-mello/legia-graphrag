# Diagnóstico e Mitigação de Ruído Estrutural em GraphRAG Jurídico: Um Estudo Controlado de Recuperação de Legislação

## Why

A vinculação artigo–tema por substring e a expansão temática que reúne caminhos direto e indireto antes de `DISTINCT`/`LIMIT 50`, sem ordem ou prioridade explícita por origem, motivam a hipótese de que o caminho indireto pode deslocar normas esperadas no ranking, mas também recuperar normas que o caminho direto não alcança. A restauração histórica de 42.720 vínculos e a saturação do limite para “pesquisa” não medem relevância; a ablação global de α tampouco identifica o efeito desse caminho específico.

## What Changes

- Especificar um estudo pareado de recuperação, sem geração de respostas: A mantém as duas vias da consulta temática direta; B desativa somente a contribuição via `DISCUTE_SOBRE` nessa consulta e preserva `REGULAMENTA`. O protocolo fixa os demais insumos, inclusive rotas alternativas, e não modifica o grafo.
- Definir gabarito versionado, elegibilidade a priori, rastreabilidade de candidatos e escores de recuperação de normas canônicas a partir dos cinco chunks finais.
- Condicionar a avaliação real a autorização e viabilidade de leitura do mesmo retrato. Definir um piloto temático curto com regra explícita de avanço, sem interpretar o limiar como melhora ou significância. Na falta de acesso ou viabilidade, restringir a investigação a um mecanismo em fixture sintética offline.
- Predefinir a análise pareada, preservando resultados nulos, trade-offs e a distinção entre norma ausente do gabarito e norma julgada irrelevante. Não alegar novidade bibliográfica ou atribuir efeito causal à evidência histórica.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `retrieval-evaluation`: acrescenta um protocolo opt-in de ablação estrutural localizada, com controles, gates e relatório pareado independentes da ablação de pesos e da avaliação de respostas.

## Impact

- Referências técnicas: `src/semantic/discute.py`, `src/retrieval/cypher.py`, `src/retrieval/entities.py`, `src/retrieval/hybrid.py`, `src/retrieval/ranking.py` e `src/retrieval/constants.py`.
- Entradas e contexto: `data/raw/testes-rag-annotated.csv`; evidência histórica em `data/eval/graph_state_post_restore.md` e `docs/paper/paper_metrics.md`.
- Impacto futuro restrito à avaliação. Não se altera o contrato de produção de `theme-retrieval`, a criação de arestas, nem a correção histórica de `HAS_ARTIGO` para artigos homônimos. Esta etapa entrega somente planejamento local; não autoriza implementação, execução, acesso ao retrato real ou publicação.
