# Tasks

## 1. Consultas de retrieval por Tema

- [x] 1.1 Corrigir a expansão em `src/retrieval/cypher.py` para alcançar Normas a partir de Tema via `DISCUTE_SOBRE` em Artigo e `HAS_ARTIGO` em Norma; verificar com teste de consulta que os dois caminhos (REGULAMENTA e DISCUTE_SOBRE) retornam as Normas esperadas sem exigir DISCUTE_SOBRE em Chunk.
- [x] 1.2 Corrigir o fallback em `src/retrieval/entities.py` para percorrer de Tema a Artigo via `DISCUTE_SOBRE` e de Artigo a Chunk via `HAS_ARTIGO`, preservando amostra de conteúdo e formato; verificar com teste de tema sem artigos que os demais caminhos do fallback continuam operando.

## 2. Verificação e segurança de operações destrutivas

- [x] 2.1 Incluir contagem de `REGULAMENTA` no relatório/verificador da fase semantic e emitir aviso explícito quando zero; verificar a saída do verificador com contagens zero e não zero.
- [x] 2.2 Adicionar salvaguarda às operações destrutivas executáveis identificadas no pipeline: registrar contagens por tipo antes/depois de `DETACH DELETE`, falhar listando cada tipo reduzido e indicar a fase/comando de restauração; verificar com cenário de perda e cenário sem perda e documentar a execução protegida junto ao fluxo afetado.

## 3. Caracterização de comunidades

- [x] 3.1 Alterar `src/graph_analysis/communities.py` para contar `REGULAMENTA` e `DISCUTE_SOBRE` antes de produzir top-5 Temas e sinalizar `DADO AUSENTE` com `python main.py semantic` quando ambos forem zero; verificar o resultado com contagens zero e com pelo menos uma contagem não zero.

## 4. Restauração e evidência do banco local

- [x] 4.1 Restaurar no banco Neo4j local desta máquina os relacionamentos `DISCUTE_SOBRE` e `REGULAMENTA` usando a fase semantic e a criação/verificação de `REGULAMENTA`; verificar as contagens finais no banco e registrar contagens, data e divergência em relação ao histórico em `data/eval/graph_state_post_restore.md`.

## 5. Validação integrada

- [x] 5.1 Executar `openspec validate 2026-10-02-fix-discute-sobre-schema-and-restore` após concluir as demais tasks e confirmar que a validação termina sem erros.
