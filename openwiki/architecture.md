---
type: Architecture
title: "Legia GraphRAG — Architecture"
description: "System layers, Neo4j graph schema, retrieval stack, ADR overview, and known operational limits for the UNESP legislation GraphRAG."
tags: [architecture, graphrag, neo4j, retrieval, adr]
openwiki:
  roles: [architecture, domain]
  change_kinds: [lifecycle, public-api, data-model]
  source_paths: [src/legia_graphrag.py, src/retrieval/pipeline.py, src/retrieval/hybrid.py, src/constants.py]
  symbols: [query_hybrid_graphrag, query_graph_graphrag, query_with_agent, SearchSource, VECTOR_INDEX_NAME]
  invariants: ["Embeddings are 1024d bge-m3; vector index name defaults to chunk_embedding_index.", "NEO4J_PASSWORD is always required; OPENROUTER_API_KEY is required for query/ui.", "Hybrid weights alpha (vector) and beta (graph) satisfy alpha + beta = 1.0."]
  validation_commands: ["python -m pytest tests/test_hybrid_retriever.py -q", "python main.py status"]
---

# Legia GraphRAG — Architecture

Legia GraphRAG is a Q&A system over UNESP (São Paulo State University) legislation. It indexes ~26k normative documents (`normas`) into a Neo4j knowledge graph and answers Portuguese-language questions by combining vector similarity with structural graph traversal.

## Why a graph

Legislation is inherently relational: norms amend, revoke, and regulate other norms; themes group related norms; university organs apply rules. Pure vector RAG loses these connections. The research question (see `docs/paper/`) is the quantitative gain from incorporating graph structure, and for which question types. See the [Retrieval](retrieval.md) page for the query-time mechanics and the [Operations](operations.md) page for the build lifecycle that realizes this schema.

## System layers

```mermaid
flowchart TD
    Q[Pergunta] --> S[Sanitize query]
    S --> K[Keyword generation LLM]
    S --> E[Entity extraction]
    E --> AG{Entity types?}
    AG -->|artigo/norma only| CD[Direct Cypher]
    AG -->|tema/orgao/multi| CA[Cypher agent LLM]
    K --> V[Vector search HNSW]
    CD --> R[Rerank + hybrid score]
    CA --> R
    V --> R
    R --> LLM[LLM answer generation]
    LLM --> A[Resposta + citations]
```

| Layer | Responsibility | Primary source |
|-------|----------------|----------------|
| Unified CLI | Dispatch to subcommands (migrate, enrich, semantic, query, ui, status) | `main.py` (`build_parser`, `cmd_*`) |
| Query entrypoints | `query_hybrid_graphrag`, `query_graph_graphrag`, `query_with_agent` | `src/legia_graphrag.py` |
| Retrieval pipeline | LCEL steps: sanitize → keywords → entities → retrieve → rerank → answer | `src/retrieval/pipeline.py` |
| Hybrid retrieval | Coordinate vector + graph search, route to direct Cypher or Cypher agent | `src/retrieval/hybrid.py` |
| Entity extraction | Regex + semantic extraction of Artigo/Norma/Tema/Orgao from Portuguese queries | `src/retrieval/entities.py` |
| Cypher agent | LLM-selected Cypher tools for flexible Tema/Orgao matching | `src/retrieval/cypher_agent/` |
| Ranking | Min-max normalization, graph scoring, norm-type authority boost | `src/retrieval/ranking.py` |
| Reranker | Optional ZeroEntropy Zerank-2 cross-encoder | `src/retrieval/reranker.py` |
| LangGraph agent | Optional multi-step reasoning (classify → decompose → retrieve → validate) | `src/retrieval/agent.py` |
| Config / LLM factory | Env-driven provider routing (OpenRouter, OpenAI, Inception, Maritaca, Anthropic, Ollama) | `src/config.py`, `src/llm_factory.py` |
| Embedder | Ollama bge-m3 singleton with LRU cache and thread pool | `src/embedder.py` |
| Graph build | Migration, enrichment, semantic relationships (checkpointed) | `src/enrich/`, `src/semantic/`, `src/migrate_opensearch/`, `src/checkpoint.py` |
| Evaluation | Citation F1 harness, retrieval-only ablation, graph analysis | `src/evaluation/`, `src/graph_analysis/` |

## Neo4j graph schema

Schema version 1.1; full detail in `docs/graph-schema.md`. The canonical evaluation graph is recorded in `data/eval/graph_stats.json`.

### Node types

| Label | Natural key | Notes |
|-------|-------------|-------|
| `Norma` | `id_norma` (e.g. `10.261/1968`) | Core entity; properties include `tipo`, `data`, `orgao`, `numero`, `ano`, `ementa`, `full_text`, `ementa_embedding` |
| `Chunk` | `id` (`{norma_id}-chunk-{idx:04d}`) | Vector index on `embedding` (1024d bge-m3) |
| `Artigo` | (`id_norma`, `numero`) composite | `texto`, `titulo`, `norma_id` |
| `Tema` | `nome` (unique) | `embedding` for semantic search |
| `Orgao` | `nome` (unique) | `sigla`, `tipo`, `nivel` |
| `Conceito` | `nome` | `embedding`, `categoria` |
| `Keyword` | `termo` (unique) | `freq_normalizada` |
| `NewsChunk` | `id` | News ingestion source (see `src/enrich/site_news.py`); `SiteChunk` is declared in `ALLOWED_NEO4J_LABELS` but temporarily disabled |

### Relationship types and weights

Weights come from `RELATION_WEIGHTS` in `src/constants.py` and drive graph scoring in `src/retrieval/ranking.py`.

| Relationship | Created by | Weight | Meaning |
|--------------|-----------|--------|---------|
| `BELONGS_TO` | migration | 1.0 | Chunk → Norma |
| `HAS_ARTIGO` | migration | 1.0 | Norma → Artigo |
| `NEXT_CHUNK` | migration | 0.3 | Chunk → Chunk |
| `ALTERA` | enrich | 0.8 | Norma → Norma |
| `REVOGA` | enrich | 0.9 | Norma → Norma |
| `SUPERSEEDS` | enrich | 0.7 | Norma → Norma |
| `RELATED_TO` | enrich | 0.4 | Norma → Norma |
| `REGULAMENTA` | enrich | 0.8 | Norma → Tema |
| `APLICA_A` | enrich | 0.6 | Norma → Orgao |
| `DISCUTE_SOBRE` | semantic | 0.7 | Artigo → Tema |
| `MENTIONS` | semantic | 0.5 | Norma/Chunk → Conceito |
| `SIMILAR_TO` | semantic | 0.6 | Chunk → Chunk (cosine > 0.8) |

### Indexes

- **B-tree**: on `id_norma`, `tipo`, `data`, `orgao`, `ano` for constraint enforcement and query routing.
- **Vector**: `chunk_embedding_index` (default `VECTOR_INDEX_NAME`) on `Chunk.embedding`, plus `Norma.ementa_embedding`, `Tema.embedding`, `Conceito.embedding`. News uses a separate `news_chunks` index.
- **Full-text**: `Norma.ementa`/`full_text`, `Tema.nome`/`descricao`, `Conceito.nome`/`definicao`.

### Cypher injection guard

`src/constants.py` defines `ALLOWED_NEO4J_LABELS` and `ALLOWED_NEO4J_PROPERTIES` frozensets enforced by `validate_neo4j_label` / `validate_neo4j_property` before any f-string interpolation of labels or properties into Cypher. Any new node label or property interpolated into Cypher must be added to these whitelists.

## Hybrid search model

Three canonical modes, parameterized by α (vector weight) and β (graph weight, β = 1 − α):

| Mode | α | β | Notes |
|------|---|---|-------|
| `vector-only` | 1.0 | 0.0 | Pure HNSW vector search |
| `hybrid` (default) | 0.6 | 0.4 | Vector + graph Cypher |
| `graph-only` | 0.0 | 1.0 | Pure Cypher graph traversal |

Final hybrid score = (α · normalized_vector_score + β · normalized_graph_score) · `NORMA_TIPO_BOOST`, where boosts favor `Lei` (1.3), `Lei Complementar` (1.35), `Decreto`/`Decreto Lei` (1.15), and leave `Portaria`/`Resolução`/`Deliberação` at 1.0 (`src/retrieval/ranking.py`).

## LLM and embedding providers

`src/llm_factory.py` (`LLMFactory`) routes to `neo4j_graphrag.llm` classes via a provider registry; `inception` and `maritaca` use a local `DirectLLM`. Default provider is `openrouter` with model `qwen/qwen3.6-plus` (from `LLM_MODEL`). The Cypher agent uses a separate model (`CYPHER_AGENT_MODEL`, default `deepseek/deepseek-v4-flash`, `src/retrieval/cypher_agent/agent.py`). Embeddings are locked to Ollama `bge-m3:latest` (1024d) via the `OllamaEmbedder` singleton (`src/embedder.py`).

## ADR overview

Seven ADRs live in `docs/adrs/`; the canonical summary is on the [Legia GraphRAG summary](legia-graphrag-summary.md) page.

| ADR | Decision |
|-----|----------|
| ADR-001 | Hybrid GraphRAG over pure vector RAG |
| ADR-002 | BAAI/bge-m3 embeddings via local Ollama |
| ADR-003 | Neo4j 5.x Community Edition with native vector index |
| ADR-004 | Default α=0.6, β=0.4; empirically validated via ablation |
| ADR-005 | Separate `enrich` and `semantic` phases with independent checkpoints |
| ADR-006 | LangGraph agent as optional layer outside quantitative evaluation |
| ADR-007 | Cypher patterns for retrieval; GDS or networkx fallback for analysis |

## Known limits

- **Neo4j Community Edition**: no clustering, no GDS plugin. Graph analysis falls back to networkx via `src/graph_analysis/export.py`.
- **Graph fragmentation**: ~26,321 isolated norms out of ~26,596 (normative subgraph) — most norms have no inter-norm relationships, limiting graph-only retrieval coverage. See [Evaluation](evaluation.md).
- **LLM variance**: OpenRouter responses vary; evaluation uses multiple replicas with different seeds to mitigate.
- **Rate limits**: `SimpleRateLimiter` (`src/rate_limiter.py`) defaults to 10 requests / 60s (`RATE_LIMIT_MAX`, `RATE_LIMIT_WINDOW`).
- **Cypher injection**: mitigated by label/property whitelists; any new interpolated label/property must be whitelisted.

## When to consult this page

- Adding or changing a node label, relationship type, or graph property.
- Changing the hybrid weighting model or vector index name.
- Introducing a new LLM or embedding provider.
- Understanding the boundary between retrieval modes and the optional agent layer.

## Change navigation

| Change area | Start here | Watch out for |
|-------------|-----------|---------------|
| New node label / property | `src/constants.py` whitelists + `docs/graph-schema.md` | Must update `ALLOWED_NEO4J_LABELS` / `ALLOWED_NEO4J_PROPERTIES` or Cypher interpolation raises `ValueError` |
| New vector index | `src/legia_graphrag.py` `VECTOR_INDEX_NAME`, `SearchSource.vector_index_name()` | News uses `news_chunks`; legislation uses `chunk_embedding_index` |
| New relationship weight | `RELATION_WEIGHTS` in `src/constants.py` | Consumed by `calculate_graph_score` / `rerank_hybrid` in `src/retrieval/ranking.py` |
| New LLM provider | `LLMFactory._PROVIDERS` in `src/llm_factory.py` + `_build_init_kwargs` | `inception`/`maritaca` use local `DirectLLM`, not `neo4j_graphrag.llm` |
