# Proposal

## Why

O banco vivo está com `DISCUTE_SOBRE = 0` e `REGULAMENTA = 0`, destruídos como efeito colateral não declarado da tarefa 2.4 da change `fix-graph-and-rerun-eval` (01/07/2026: `DETACH DELETE` em todos os Artigos apagou os 1.864 fios Artigo→Tema; nenhuma task previu re-rodar a fase `semantic`). Isso torna inexecutável o requisito "Caracterização semântica das comunidades" da spec `graph-analysis`, que exige top-5 Temas via `REGULAMENTA` **e** `DISCUTE_SOBRE`. Além disso, as consultas de retrieval (`src/retrieval/cypher.py:84`, `src/retrieval/entities.py:1076`) esperam o fio pendurado em `Chunk`, enquanto o schema documentado (`docs/graph-schema.md`) e o criador (`src/semantic/discute.py`) produzem `Artigo → Tema`; mesmo com os fios restaurados, essas consultas nunca casariam.

## What Changes

- **Correção das consultas de tema** em `src/retrieval/cypher.py` e `src/retrieval/entities.py` para traversar o schema documentado (`Tema → Artigo → Norma`/`Chunk`), em vez do lado `Chunk` que nunca existiu. Fix de código puro, sem mudança de schema.
- **Restauração dos relacionamentos no banco vivo** (Neo4j Windows CPU-524): re-execução da fase `semantic` (DISCUTE_SOBRE sobre os 54.946 Artigos atuais) e da criação de `REGULAMENTA`, com contagens finais registradas como evidência.
- **Salvaguarda de verificação pós-operação destrutiva**: qualquer operação destrutiva em nós (ex.: `DETACH DELETE`) deve registrar contagens de relacionamentos dependentes antes e depois e disparar re-execução das fases dependentes, para que um efeito colateral como o de 01/07 não volte a passar despercebido.
- **Precondição na caracterização de comunidades** (`graph-analysis`): antes de reportar top-5 Temas, verificar que `REGULAMENTA` e `DISCUTE_SOBRE` existem; se zerados, falhar/avisar explicitamente em vez de reportar listas vazias silenciosamente.

## Capabilities

### New Capabilities

- `semantic-relationships`: Criação, verificação e restauração dos relacionamentos semânticos (`DISCUTE_SOBRE`, `REGULAMENTA`) como fase do pipeline, com contagens reportadas, re-execução idempotente e evidência de estado.
- `theme-retrieval`: Consistência das consultas de expansão de Tema com o schema documentado; o retrieval só encontra normas/discussões de um Tema se casar com a direção real do fio.
- `graph-ops-safety`: Verificação pós-operação destrutiva no grafo, com contagens antes/depois de relacionamentos dependentes e re-execução de fases afetadas.

### Modified Capabilities

- `graph-analysis`: Requisito "Detecção de comunidades temáticas" ganha precondição: a caracterização semântica verifica a existência de `REGULAMENTA`/`DISCUTE_SOBRE` antes de reportar top-5 Temas e sinaliza dado ausente em vez de vazio.

## Impact

- **Código**: `src/retrieval/cypher.py`, `src/retrieval/entities.py` (consultas); `src/semantic/cli.py` / `src/semantic/verify.py` (contagens/verificação); possível script/verificação de guarda em operações destrutivas; `src/graph_analysis/communities.py` (precondição).
- **Dados**: banco Neo4j local (Windows CPU-524), com nova execução da fase `semantic` + criação de `REGULAMENTA` (idempotente, sem rebuild do grafo).
- **Docs**: `docs/graph-schema.md` permanece fonte de verdade (não muda); `data/eval/` ganha registro de contagens pós-restauração.
- **Specs**: 3 capacidades novas + delta em `graph-analysis`.
