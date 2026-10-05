## Context

Pipeline atual (ver rascunho `.openspec-research/graphrag-performance-overhaul.md` §1):
- Consulta: `src/retrieval/hybrid.py` faz busca vetorial ad-hoc (`_vector_search`, Cypher `CALL db.index.vector.queryNodes`), perna grafo com Cypher patterns + agente LLM caseiro, fusão α/β via `rerank_hybrid` (`src/retrieval/ranking.py`), rerank Zerank-2 REST opcional (`src/retrieval/reranker.py`).
- `src/legia_graphrag.py` usa `VectorRetriever` + `GraphRAG` do pacote `neo4j-graphrag`; `setup_vector_index` chama `create_vector_index` sem tuning de HNSW.
- Dependência declarada: `requirements.txt` tem `neo4j-graphrag>=0.2` (range que não instala 1.x por padrão e não fixa API); env ativo não tem `neo4j_graphrag` instalado.
- Server: Neo4j 5.x Community, ~284k nós/459k rels, sem GDS (ADR-003); Ollama on-prem (bge-m3, 1024d, MIN_VECTOR_SIMILARITY=0.55); CPU-only.
- Avaliação: harness `scripts/run_retrieval_eval.py` (54 perguntas, F1 de citações, p50/p95, cache SHA-256 determinístico), 3 modos canônicos (vetorial/híbrido/grafo) + ablação α∈{0.0…1.0}.

Constraints vinculantes (decisões do usuário):
1. Escopo do change = migrar a perna vetorial/consulta para o pacote oficial (`HybridCypherRetriever`), mantendo a fusão α/β custom (`DEFAULT_ALPHA`/`DEFAULT_BETA`, `rerank_hybrid`); NÃO adotar o `HybridSearchRanker` LINEAR do pacote.
2. O APPLY pode criar venv no worktree com `neo4j-graphrag==1.19.*` fixado.
3. Backlog (não implementar): reranker local `bge-reranker-v2-m3`, tuning HNSW/quantização int8/`neo4j-admin import`, HippoRAG/PPR como 4ª config da Tabela 5.1 (ver `proposal.md#Backlog`).

## Goals / Non-Goals

**Goals:**
- Trocar a implementação ad-hoc da perna vetorial (+ candidatos full-text) por `HybridCypherRetriever` do pacote oficial, mantendo o contrato de saída `List[Dict]` (`content/texto`, metadata, scores) que `hybrid_retrieve` e o pipeline LangGraph/LCEL consomem.
- Preservar `rerank_hybrid` como única fusão (α/β + authority boost + dedup), mantendo reprodutibilidade do harness de avaliação (hashes determinísticos).
- Declarar o índice vetorial com parâmetros explícitos (1024d cosine) e remover ambiguidade de dimensões no `setup_vector_index`.
- Provar não-regressão com o harness existente antes do cutover.

**Non-Goals:**
- Não substituir o reranker Zerank-2 (REST) por modelo local (backlog #1).
- Não tunar HNSW nem quantizar (backlog #2, #3); não migrar bootstrap para `neo4j-admin import` (backlog #4).
- Não adotar `HybridSearchRanker` do pacote (fusão LINEAR) nem `Text2CypherRetriever`/`ToolsRetriever` (backlog #6, #9).
- Não mudar o schema do grafo, o dataset de avaliação nem a metodologia de 3 modos da Tabela 5.1 (backlog #8).

## Decisions

**D1: `HybridCypherRetriever` como backend de candidatos; fusão permanece custom.**
O pacote fornece `HybridCypherRetriever(driver, vector_index_name, fulltext_index_name, retrieval_query, neo4j_database, embedder, result_formatter)` (Pesquisa §2.1/§3: "já implementa exatamente o que o `hybrid.py` faz manualmente"). Ele retorna candidatos (vetor + full-text); o `result_formatter` converte `Record` → dict do pipeline (`texto`, `id`, `score`, metadata de norma/artigo). A fusão α/β, boost de autoridade (`NORMA_TIPO_BOOST`) e dedup continuam em `rerank_hybrid` (`src/retrieval/ranking.py`), inalterados; isso preserva a comparabilidade com a Tabela 5.1 (Pesquisa §2.4, limitação PPR: metodologia fechada em 3 modos). Alternativa rejeitada: adotar `HybridSearchRanker`/LINEAR do pacote, pois mudaria a semântica da fusão, invalidando hashes/ablação existentes e a decisão vinculante do usuário.
Env switch: `HYBRID_RETRIEVER_BACKEND=custom|graphrag` (default `graphrag` após validação; `custom` = caminho atual para rollback).

**D2: Fixar `neo4j-graphrag==1.19.*` e venv no APPLY.**
Pesquisa §2.1 recomenda 1.19.x; decisão do usuário vincula. PyPI tem 1.21.0 disponível (verificado 2026-09-23), mas permanecemos em 1.19.0 por previsibilidade (API estável da linha 1.19; upgrade é bump separado). `requirements.txt`: `neo4j-graphrag==1.19.*`. O APPLY cria venv no worktree (`.venv/`) com essa versão + driver `neo4j>=5.28`. Nota: `HybridCypherRetriever` existe desde 1.x na linha oficial (ex-`neo4j-genai`); usar `SearchType` enum, `optional=True` p/ full-text não-erro, e `SearchResult`/`ResultFormatter` types. Alternativa rejeitada: pin 1.21.0 (diverge da decisão vinculante) ou `>=1.19,<2` (range não reprodutível).

**D3: Índice vetorial declarado explicitamente; sem quantização.**
`setup_vector_index` passa a declarar `dimensions=1024` (bge-m3) + `similarity_function='cosine'` + `vector.quantization.enabled` omitido (server 5.x Community não suporta; ver Pesquisa §2.2; int8 só Neo4j ≥ 2026.01, backlog #2). Remover fallback que adivinha `EMBEDDING_DIMENSIONS` (1536 default de outro modelo, um bug latente para bge-m3). Verificar server-side que o índice existente já tem 1024d antes de tocar; se divergir, recriar índice com re-embed completo (fora do APPLY deste change, mediante flag explícita). Alternativa rejeitada: manter criação sem tuning (ambiguidade de dimensões atual).

**D4: Compatibilidade LCEL/LangGraph e embedder adapter.**
`hybrid_retrieve` assíncrono: `HybridCypherRetriever.get_search_results(query_text=..., query_vector=..., ...)` (ou search assíncrono conforme assinatura da 1.19) é chamado dentro de `_do_vector_search_for_hybrid` substituída por wrapper `_graphrag_vector_candidates`. O `embedder` custom (`src/embedder.py`, compat `VectorRetriever` já declarado) é envolto em `neo4j_graphrag.embedders.Embedder` do pacote (implementa `async def embed_query`); o adapter é fino (~20 linhas). O pipeline LCEL/LangGraph não muda: `_apply_hybrid_reranking` recebe candidatos e chama `rerank_hybrid` como hoje. `graph_metadata` (Pesquisa/retrieval-evaluation) continua sendo preenchido com `vector_results`, latências e entidades; as métricas do harness não quebram. Alternativa rejeitada: reescrever `hybrid_retrieve` inteiro em async/await nativo (escopo maior, risco de regressão).

**D5: Validação comparativa antes do cutover.**
Rodar `scripts/run_retrieval_eval.py --smoke` (9 execuções) e depois `--full` nos dois backends (`HYBRID_RETRIEVER_BACKEND=custom` vs `graphrag`) e comparar F1/latência. Cutover do default só se F1 não cair >1pp e p50 não subir >10%. Pesquisa §4.2 ("medir recall/latência contra a implementação atual usando o harness de 54 perguntas").

**D6: Perna grafo e agente caseiro permanecem.**
`_do_graph_search_for_hybrid`, `execute_cypher_queries_agent` e o caminho `ToolsRetriever`/`Text2CypherRetriever` ficam fora (backlog #6, #9). O `retrieval_query` do HybridCypherRetriever cobre padrões `BELONGS_TO`/`HAS_ARTIGO`/`MENTIONS` (Pesquisa §4.2) apenas para enriquecer candidatos vetoriais com metadata; não substitui a busca Cypher por entidades.

## Risks / Trade-offs

- [API do pacote mudou entre 0.x e 1.x (Pesquisa §2.1 "Riscos")] → Pin `1.19.*`; smoke test com assinaturas reais (`get_search_results`, `SearchType`) no início do APPLY antes de qualquer refactor; `HYBRID_RETRIEVER_BACKEND=custom` como rollback instantâneo.
- [Full-text index exigido pelo HybridCypherRetriever não existe no server] → Criar/verificar índice full-text `chunkText` (ou equivalente) no bootstrap do backend `graphrag`; se ausente, backend degrada para vetorial puro com warning (não crash).
- [`retrieval_query` pode não caber todos os patterns Cypher custom (Pesquisa §2.1 "Tradeoffs")] → Escopo restrito: `retrieval_query` só enriquece metadata dos candidatos vetoriais; patterns complexos seguem na perna grafo custom (D6).
- [Neo4j < 2026.01 sem cláusula `SEARCH` → filtros full-text caem para brute-force (Pesquisa §2.1)] → Não habilitamos filtros in-index neste change (backlog #7); o HybridCypherRetriever roda full-text sem filtro, comportamento padrão documentado.
- [F1 pode regredir com candidatos do pacote (ordenação/fusion diferente)] → D5: gate quantitativo de cutover; rollback `custom` em 1 env var.
- [Embedder adapter incorreto → embeddings divergentes do índice] → Teste unitário: mesmo texto deve produzir vetor idêntico via adapter e via `get_embedder` direto (1024d, bge-m3).
- [Venv no worktree diverge do env global do usuário] → Pin exato em `requirements.txt`; venv é do APPLY e documentado; env global intacto.

## Migration Plan

1. APPLY cria `.venv/` no worktree com `neo4j-graphrag==1.19.*` + `requirements.txt` (pin atualizado).
2. Smoke do adapter de embedder + assinaturas do retriever contra o Neo4j real (modo read-only).
3. Implementar backend `graphrag` em `src/retrieval/hybrid.py` atrás de `HYBRID_RETRIEVER_BACKEND` (default `custom` durante o work).
4. Declarar índice full-text (se ausente) + `setup_vector_index` explícito (D3).
5. `--smoke` nos dois backends → comparar; depois `--full` (54 perguntas × 3 modos, cache existente reaproveitado para o backend `custom`).
6. **Cutover NÃO executado (2026-09-24)**: gates de D5 falharam na comparação full (243 runs comuns): F1 **melhorou** (0.1379 → 0.1570, Δ -1.91 pp, gate F1 PASSA), mas latência p50 regrediu 14.76x (0.114 s → 1.680 s, gate REPROVA). Verdict: manter `HYBRID_RETRIEVER_BACKEND=custom` como default; o backend `graphrag` fica disponível como alternativa (rollback em 1 env var). Evidência: `data/eval/compare_d5/cutover_verdict.json` + relatório.
7. Rollback: `HYBRID_RETRIEVER_BACKEND=custom` (sem rebuild de índice; código custom preservado intacto durante todo o APPLY).

## Open Questions

- (Para o coordinator/user, não bloqueante) O server Neo4j é 5.x Community (sem `SEARCH`/quantização) ou ≥ 2026.01? Resposta não muda este change (sem filtros in-index), só acelera backlog #2/#7.
- (Para o coordinator/user, não bloqueante) Confirmar aceitação de manter ZeroEntropy como reranker default no change (decisão já vinculante pelo item 3 do backlog; assumido default `zerank`).