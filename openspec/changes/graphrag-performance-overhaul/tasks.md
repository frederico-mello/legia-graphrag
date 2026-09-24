## 1. Setup de dependências

- [x] 1.1 Atualizar `requirements.txt`: trocar `neo4j-graphrag>=0.2` por `neo4j-graphrag==1.19.*` e criar venv `.venv/` no worktree com dependências instaladas; verificar com `python -c "import neo4j_graphrag; print(neo4j_graphrag.__version__)"` dentro do venv (esperado 1.19.x).

## 2. Índice vetorial explícito

- [x] 2.1 Refatorar `setup_vector_index` (`src/legia_graphrag.py`): fixar `dimensions=1024` (bge-m3) e `similarity_function='cosine'`, removendo o fallback que adivinha dimensões; verificar com `SHOW INDEXES YIELD name, options` que o índice tem 1024d/cosine (se divergir do server, registrar e abortar com mensagem clara — sem recriar automaticamente).

## 3. Backend de candidatos do pacote oficial

- [x] 3.1 Criar adapter fino de embedder envolvendo `get_embedder` para a interface `Embedder` do pacote e testar que o vetor produzido é idêntico (1024d) ao do caminho atual para um texto de teste.
- [x] 3.2 Implementar wrapper `_graphrag_vector_candidates` em `src/retrieval/hybrid.py` usando `HybridCypherRetriever` (vector + full-text + `retrieval_query` de metadata para `BELONGS_TO`/`HAS_ARTIGO`/`MENTIONS`, `result_formatter` → formato `texto`/`id`/`score`), garantindo que o índice full-text exista ou degradando com warning; verificar com smoke read-only (`get_search_results` para uma query real) que candidatos saem no formato consumido por `rerank_hybrid`.
- [x] 3.3 Integrar o switch `HYBRID_RETRIEVER_BACKEND=custom|graphrag` (default `custom` durante o trabalho) em `_do_vector_search_for_hybrid`/`hybrid_retrieve`, sem mudar `rerank_hybrid`, `reranker.py` nem o pipeline LCEL/LangGraph; verificar com `python -c` que ambos os backends retornam listas de dicts com as chaves esperadas para a mesma query.

## 4. Validação comparativa e cutover

- [x] 4.1 Rodar `python scripts/run_retrieval_eval.py --smoke` nos dois backends (`HYBRID_RETRIEVER_BACKEND=custom` e `graphrag`) e comparar F1/latência das 9 execuções no relatório de `data/eval/results/`.
- [x] 4.2 Rodar `--full` (54 perguntas × 3 modos, cache determinístico reaproveitado para o backend `custom`) e aplicar gates do design D5 (F1 não cair >1pp; p50 não subir >10%); se gates passarem, tornar `graphrag` o default de `HYBRID_RETRIEVER_BACKEND` e registrar a decisão; se falharem, manter `custom` e registrar resultado.
- [x] 4.3 Atualizar `graph_metadata` para continuar populado em ambos os backends (`vector_results`, latências, entidades) e confirmar que o relatório consolidado do harness aceita os dois formatos.

## 5. Specs e documentação

- [x] 5.1 Escrever `specs/hybrid-retrieval/spec.md` (novo capability: requisitos do backend de candidatos via pacote oficial + switch de rollback) e delta em `specs/retrieval-evaluation/spec.md` (cenário de comparação custom vs graphrag).
- [x] 5.2 Atualizar `requirements.txt`/README (venv do worktree, pin 1.19.*, env var de backend) e validar o change com `openspec validate graphrag-performance-overhaul`.

## Notas de verificação (APPLY/REVIEW)

- Suíte: 96+62 passed; 3 failures são PRÉ-EXISTENTES do main (test_embedder_config 1 + test_llm_factory 2 — reproduzidas idênticas no main).
- `tests/test_vector_retriever.py`/`test_hybrid_retriever.py` são smoke scripts de import-time; em lote, `test_ui.py` sobrescreve `NEO4J_PASSWORD` no env e quebra a conexão do outro (conflito preexistente).
- Gate D5 (243 runs comuns): F1 0.1379→0.1570 (+1.91pp, PASSA); p50 0.114s→1.680s (14.76x, REPROVA) → default permanece `custom`. Verdict: `data/eval/compare_d5/cutover_verdict.json`.
- REVIEW (coordenador, 2026-09-24): spec corrigida (`chunkText` → `chunk_content_fulltext`); finding restante MÉDIO fora do escopo: `src/semantic/similarity.py:266` ainda usa default `chunk_embedding_index` (não existe no server — rota manual `main.py semantic`).
