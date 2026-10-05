## Why

O pipeline GraphRAG (284k nós, embeddings bge-m3, consulta híbrida α/β custom e rerank Zerank-2 via REST) atende funcionalmente, mas a camada de consulta duplica o que o pacote oficial `neo4j-graphrag` já fornece (`HybridCypherRetriever`: busca vetorial + full-text + retrieval query Cypher com fusion rank-based), a dependência REST do ZeroEntropy é o maior ponto de latência/custo externo por consulta, e o índice vetorial é criado sem tuning explícito. A revisão de desempenho e aderência a GraphRAG (rascunho em `.openspec-research/graphrag-performance-overhaul.md`) recomenda migrar a perna vetorial/consulta para o pacote oficial preservando a fusão α/β custom, conforme decisões já vinculadas pelo usuário.

## What Changes

- **Migração do retrieval vetorial/consulta** para `neo4j-graphrag` 1.19.x: substituir a busca vetorial ad-hoc (`_vector_search` em `src/retrieval/hybrid.py`) e o caminho do `VectorRetriever` (`src/legia_graphrag.py`) por `HybridCypherRetriever` (vetor + full-text `SEARCH` + `retrieval_query` Cypher), com `result_formatter` mantendo o formato `(content, metadata)` que o pipeline consome.
- **Fusão α/β custom preservada** (não vinculante adotar o `HybridSearchRanker` LINEAR do pacote): `rerank_hybrid` (`src/retrieval/ranking.py`) e `DEFAULT_ALPHA=0.6`/`DEFAULT_BETA=0.4` (`src/retrieval/constants.py`) permanecem como fonte da verdade da fusão; o pacote fornece apenas candidatos.
- **Fixação de dependência**: `requirements.txt` `neo4j-graphrag>=0.2` → pin `neo4j-graphrag==1.19.x` (compat com driver 5.x); o APPLY pode criar venv no worktree com a versão fixada.
- **Tuning explícito do índice vetorial** (`setup_vector_index`, `src/legia_graphrag.py`): declarar `dimensions=1024` (bge-m3) + `similarity_function='cosine'` e checar/alinhar as versões do server; sem quantização int8 (backlog, requer Neo4j ≥ 2026.01).
- **Avaliação comparativa** entre implementação atual e migrada com o harness existente (54 perguntas, F1 de citações, latência p50/p95) para provar que a migração não regride qualidade nem latência.
- **NÃO entra neste change (backlog priorizado em `proposal#Backlog`)**: reranker local `bge-reranker-v2-m3`, tuning HNSW/quantização int8/`neo4j-admin database import`, HippoRAG/PPR como 4ª configuração da Tabela 5.1.

## Capabilities

### New Capabilities
- `hybrid-retrieval`: camada de consulta híbrida migrada para `HybridCypherRetriever` (pacote oficial), com fusão α/β custom preservada e rerank Zerank-2 opcional inalterado no contrato.

### Modified Capabilities
- `retrieval-evaluation`: novo cenário de comparação lado-a-lado (baseline custom vs `HybridCypherRetriever`) reutilizando dataset/51 perguntas/hashes determinísticos existentes; requisitos existentes de métricas F1/latência continuam válidos.

## Impact

- **Código**: `src/retrieval/hybrid.py` (perna vetorial e composição), `src/retrieval/reranker.py` (interface inalterada; backend REST permanece), `src/legia_graphrag.py` (`setup_vector_index`, `query_neo4j_graphrag`), `src/embedder.py` (adapter p/ Neo4jEmbedder do pacote).
- **Dependências**: `requirements.txt` (`neo4j-graphrag==1.19.x`); venv do worktree recriado no APPLY.
- **Specs**: nova `specs/hybrid-retrieval/spec.md`; delta em `specs/retrieval-evaluation/spec.md`.
- **Sistemas**: Neo4j 5.x Community (284k nós, ADR-003 sem GDS); Ollama on-prem (bge-m3); API ZeroEntropy (inicialmente mantida).
- **Risco controlado**: fallback para o caminho atual via env var (`HYBRID_RETRIEVER_BACKEND=custom|graphrag`), rollback imediato sem rebuild de índice.

## Backlog (priorizado, fora do escopo deste change)

Itens avaliados no rascunho de pesquisa que NÃO serão implementados aqui. Prioridade P1 = maior impacto/custo-benefício; P3 = exploração. Cada item lista origem (seção do rascunho) e critério de reentrada em change futuro.

| # | Pri | Item | Por que não agora | Origem |
|---|-----|------|-------------------|--------|
| 1 | P1 | Reranker local `bge-reranker-v2-m3` atrás de feature flag `RERANKER_BACKEND=local\|zerank` (interface `Reranker` em `src/retrieval/reranker.py`) | Depende de ablação própria antes de remover Zerank-2; alto valor, mas exige dataset de comparativo que este change não produz | §2.3 |
| 2 | P1 | Quantização int8 do índice vetorial (`vector.quantization.enabled`) | Exige Neo4j ≥ 2026.01 (server atual 5.x Community); depende de upgrade de server | §2.2 |
| 3 | P1 | Tuning HNSW (`m`, `efConstruction`, `efSearch`) com ablação recall×latência | Exige ablação dedicada; risco de recriar índice (custo alto em 284k nós) | §2.2 |
| 4 | P1 | Bootstrap via `neo4j-admin database import full` (CSV pré-gerados de `/data/raw/`) | Exige DB vazio; fricção operacional; UNWIND batch adaptativo atual já aceitável | §2.2 |
| 5 | P2 | Cache persistente de enriquecimento LLM (temas/artigos/conceitos/keywords) para evitar custo de re-run | Requer schema de persistência novo (tabela/collection); impacto no custo de reindexação, não na consulta | §1 |
| 6 | P2 | Substituir `execute_cypher_queries_agent` caseiro por `Text2CypherRetriever` do pacote oficial | Depende da migração deste change estar estável (este change é pré-requisito) | §2.1 |
| 7 | P2 | Filtros in-index via cláusula `SEARCH` (Neo4j ≥ 2026.01) para `norma_tipo`/`orgao`/`id_norma` | Mesma dependência de server que item 2 | §2.1 |
| 8 | P2 | HippoRAG/PPR (NetworkX `pagerank` em CPU, <1s para 284k nós) como 4ª config da Tabela 5.1 | Metodologia do paper fechada em 3 modos; P&D futuro | §2.4 |
| 9 | P2 | `ToolsRetriever` (LLM roteia entre vector/cypher/text2cypher) | Depende de itens 6 e de validação de custo LLM | §2.1 |
| 10 | P2 | Probe do Ollama com warmup permanente (elimina cold start de 5s por processo) | Ganho pequeno vs risco de memória residente; medir primeiro | §1 |
| 11 | P2 | Ablação de `top_k` vetorial (k∈{10,20,50}) × F1 para calibrar candidatos ao HybridCypherRetriever | Depende do harness do change; rodar no APPLY como follow-up | §1 |
| 12 | P2 | Paralelizar ingestão incremental com workers por tipo de node (Norma/Artigo/Tema) | Risco de deadlock/conflito de locks no Neo4j; precisa protótipo | §1 |
| 13 | P3 | Métricas de recall@k do índice HNSW vs ground truth (sem LLM) para monitorar drift de recall | Útil após item 3; isolado do pipeline de consulta | §2.2 |
| 14 | P3 | `result_formatter` customizados por tipo de pergunta (norm_ref vs tema vs conceito) | Depende de análise do dataset; ganho incerto | §2.1 |
| 15 | P3 | Particionamento de Cypher patterns por tipo de entidade para paralelismo na perna grafo | Perna grafo já rápida; ganho marginal medido | §1 |
| 16 | P3 | Avaliar `GraphRAG-Cypher` (pacote experimental) para text2cypher com guardrails | Experimental; risco de manutenção | §2.4 |
| 17 | P3 | Migrar `hybrid.py` p/ arquitetura LangGraph pura (remover LCEL legacy) | Refactor estético; sem ganho de desempenho comprovado | §1 |
| 18 | P3 | Batch de embeddings de query em avaliação (amortizar probe Ollama por run) | Ganho limitado ao harness de avaliação | §1 |
| 19 | P3 | Página de observabilidade: latência por etapa (vector_ms, graph_ms, merge_ms, rerank_ms) em dashboard | Instrumentação já existe em `graph_metadata`; falta agregação/visual | §1 |
| 20 | P3 | Publicar benchmark comparativo (atual vs pacote) como artefato do paper | Depende dos resultados do APPLY | sem referência |

Critério de reentrada: cada item vira change OpenSpec próprio com proposal próprio, ancorado nas seções citadas do rascunho `.openspec-research/graphrag-performance-overhaul.md`.