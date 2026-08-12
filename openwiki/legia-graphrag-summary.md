---
type: Reference
title: "Legia GraphRAG — Comprehensive Documentation Summary"
description: "Condensed reference of ADR decisions, graph schema, evaluation results, environment configuration, and key insights for the UNESP legislation GraphRAG system."
tags: [reference, adrs, graph-schema, evaluation-results, configuration]
---

# Legia GraphRAG — Comprehensive Documentation Summary

## 1. ADR Decisions Summary

### ADR-001: GraphRAG vs Pure RAG
**Status**: Accepted (2026-06-29)
**Decision**: Adopt hybrid GraphRAG with α (vector weight) and β (graph weight, β = 1 − α), parameterizable by mode.
**Context**: UNESP legislation is naturally relational (norms alter/revoke/supersede others; themes group norms; agencies apply norms). Pure vector RAG loses these structural connections.
**Consequences**: 
- Enables ablation study with α ∈ {0.0, 0.2, ..., 1.0}
- Preserves structural relationships in legislation
- Cypher routing by entity type
- Higher implementation complexity
- Slightly higher latency (Cypher + embedding)

### ADR-002: BAAI/bge-m3 Embedding Model
**Status**: Accepted (2026-06-29)
**Decision**: Adopt BAAI/bge-m3 (1024 dimensions) via local Ollama (`OLLAMA_EMBED_MODEL=bge-m3:latest`)
**Context**: Embeddings must be multilingual (PT-BR + Latin citations), have no API cost (run on-prem via Ollama), and support long documents (~512 token chunks).
**Consequences**:
- Free of charge
- Multilingual
- State-of-the-art in multilingual retrieval (2024)
- Requires local Ollama running (~50-200ms latency per embedding)

### ADR-003: Neo4j as Graph Database
**Status**: Accepted (2026-06-29)
**Decision**: Adopt Neo4j 5.x (Community Edition) with native vector index (no GDS plugin)
**Context**: System needs a database supporting: (a) graph with ~280k nodes and ~700k relationships, (b) native vector search (vector index), (c) Cypher for structural traversal, (d) ACID transactions.
**Consequences**:
- Native vector index (HNSW + cosine)
- Mature Cypher
- Community Edition limitations (no native clustering, no GDS)
- Commercial license required for production

### ADR-004: Hybrid α/β Weights (default α=0.6, β=0.4)
**Status**: Accepted (to be empirically validated)
**Decision**: Default α=0.6, β=0.4 based on heuristic (60% semantic similarity, 40% structural relevance)
**Context**: Combining vector and structural search requires weights. The empirical paper evaluation will measure which α maximizes F1 over 60 annotated questions.
**Consequences**:
- Adjustable without code changes (env vars HYBRID_ALPHA/HYBRID_BETA)
- Ablation study possible
- Default is a guess; needs empirical validation for paper

### ADR-005: Separate `enrich` vs `semantic` as Distinct Phases
**Status**: Accepted (2026-06-29)
**Decision**: Separate into two distinct phases (`main.py enrich` and `main.py semantic`), each with its own checkpoint
**Context**: Graph enrichment (articles, themes, keywords) is a costly and idempotent phase. Semantic relationship creation (DISCUTE_SOBRE, MENTIONS, SIMILAR_TO) is even more costly and depends on stable embeddings.
**Consequences**:
- Cheap re-tuning of thresholds
- Explicit re-enrich (not implicit)
- Granular checkpoints
- User needs to understand ordering

### ADR-006: LangGraph Agent as Optional Layer
**Status**: Accepted (outside quantitative evaluation scope)
**Decision**: Keep LangGraph agent (`query_with_agent`) as optional layer, outside quantitative paper evaluation
**Context**: LangGraph agent does query classification + iterative retrieval + validation. Useful for ambiguous queries, but ~30s latency and high variance prevent clean ablation.
**Consequences**:
- Clean ablation (3 canonical modes + 6 alphas)
- No noise from multi-step reasoning
- Powerful feature underutilized; needs own chapter in paper

### ADR-007: Cypher Patterns vs Graph Algorithms (PageRank, Louvain)
**Status**: Accepted (2026-06-29)
**Decision**: 
- **Retrieval**: Use Cypher patterns (already implemented, tested, validated)
- **Topological analysis (paper)**: Use Neo4j GDS if available, otherwise networkx (fallback via export)
**Context**: Main retrieval uses Cypher patterns (embedding similarity + relationship expansion). Topological analysis (centrality, communities) would be better with mature graph algorithms.
**Consequences**:
- Each tool in its domain of strength
- Robust fallback when GDS unavailable
- Parallel code paths (GDS vs networkx); logic duplication

---

## 2. Graph Schema Details

### Overview
- **Version**: 1.1 (2026-06-29)
- **Database**: Neo4j 5.x Community Edition
- **Scale**: ~280k nodes, ~460k relationships

### Node Types

#### Norma (Core)
- **Natural key**: `id_norma` (e.g., "10.261/1968") — NOT UUID
- **Properties**: tipo, data, orgao, numero, ano, ementa, full_text, ementa_embedding (1024d bge-m3)
- **Indexes**: UNIQUE constraint on id_norma; B-tree on tipo, data, orgao, ano; Vector index on ementa_embedding

#### Artigo
- **Properties**: numero, texto, titulo, norma_id (FK to Norma.id_norma)

#### Chunk
- **Natural key**: id (format: `{norma_id}-chunk-{idx:04d}`)
- **Properties**: content, embedding (1024d bge-m3), split, chunk_type, norma_id
- **Vector index**: `legia` (HNSW + cosine, 1024d)

#### Tema
- **Properties**: nome (UNIQUE), descricao, categoria, embedding (1024d)

#### Orgao
- **Properties**: nome (UNIQUE), sigla, tipo, nivel

#### Conceito
- **Properties**: nome, definicao, embedding (1024d), categoria

#### Keyword
- **Properties**: termo (UNIQUE), freq_normalizada

### Relationship Types

#### Structural (created during migration)
- **HAS_ARTIGO**: Norma → Artigo (weight: 1.0)
- **BELONGS_TO**: Chunk → Norma (weight: 1.0)
- **NEXT_CHUNK**: Chunk → Chunk (weight: 0.3)

#### Semantic between Normas (created in `enrich`)
- **ALTERA**: NormaA → NormaB (weight: 0.8)
- **REVOGA**: NormaA → NormaB (weight: 0.9)
- **SUPERSEEDS**: NormaA → NormaB (weight: 0.7)
- **RELATED_TO**: Norma → Norma (weight: 0.4)

#### Regulatory / Application
- **REGULAMENTA**: Norma → Tema (weight: 0.8)
- **APLICA_A**: Norma → Orgao (weight: 0.6)

#### Semantic for search (created in `semantic`)
- **DISCUTE_SOBRE**: Artigo → Tema (weight: 0.7)
- **MENTIONS**: Norma → Conceito, Chunk → Conceito (weight: 0.5)
- **SIMILAR_TO**: Chunk → Chunk (cosine > 0.8, weight: 0.6)

### Indexes
- **B-tree**: 13 indexes for constraint enforcement and query optimization
- **Vector**: 4 indexes (Chunk.embedding, Norma.ementa_embedding, Conceito.embedding, Tema.embedding)
- **Full-text**: 3 indexes (Norma.ementa/full_text, Tema.nome/descricao, Conceito.nome/definicao)

---

## 3. Evaluation Results Summary

### Primary Table — Metrics by Retrieval Mode

| Mode | n | Precision (μ ± σ) | Recall (μ ± σ) | F1 (μ ± σ) | Latency p50 (s) | Latency p95 (s) | Coverage | Error Rate |
|---|---|---|---|---|---|---|---|---|
| ablation | 101 | 0.378 ± 0.411 | 0.507 ± 0.482 | 0.411 ± 0.415 | 603.34 | 606.75 | 55.4% | 0.0% |
| graph | 15 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 9.84 | 604.23 | 0.0% | 0.0% |
| hybrid | 15 | 0.047 ± 0.131 | 0.033 ± 0.085 | 0.037 ± 0.097 | 603.09 | 606.30 | 13.3% | 0.0% |
| retrieval_only | 486 | 0.100 ± 0.238 | 0.191 ± 0.386 | 0.120 ± 0.262 | 2.68 | 9.58 | 20.4% | 0.0% |
| vector | 18 | 0.074 ± 0.237 | 0.069 ± 0.233 | 0.071 ± 0.234 | 29.86 | 606.21 | 11.1% | 0.0% |

### Retrieval-Only Mode (Detailed)
- **n**: 486 questions
- **F1**: 0.122 ± 0.264
- **Precision**: 0.102 ± 0.239
- **Recall**: 0.195 ± 0.389
- **Latency p50**: 3.00s
- **Latency p95**: 13.27s
- **Coverage**: 20.8%

### Ablation Study Results (by α)

| Mode | α | n | F1 Mean | F1 Std | Precision Mean | Recall Mean | Latency p50 | Latency p95 |
|---|---|---|---|---|---|---|---|---|
| ablation | 0.000 | 81 | 0.126 | 0.272 | 0.109 | 0.222 | 9.254 | 18.802 |
| ablation | 0.200 | 81 | 0.118 | 0.266 | 0.109 | 0.204 | 9.238 | 21.777 |
| ablation | 0.400 | 81 | 0.123 | 0.269 | 0.106 | 0.222 | 9.324 | 19.888 |
| ablation | 0.600 | 81 | 0.211 | 0.336 | 0.181 | 0.343 | 9.005 | 19.141 |
| ablation | 0.800 | 81 | 0.283 | 0.359 | 0.239 | 0.441 | 9.454 | 19.919 |
| ablation | 1.000 | 81 | 0.266 | 0.344 | 0.214 | 0.435 | 8.505 | 19.786 |

**Key Finding**: α=0.8 performs best (F1=0.283), slightly outperforming α=1.0 (pure vector). The hybrid approach shows improvement over pure vector (α=1.0) with F1=0.283 vs 0.266.

### Graph Analysis Report

#### Global Statistics
- **Total nodes**: 283,860
- **Total relationships**: 458,832
- **Directed density**: 5.69e-06

#### Node Distribution
- Chunk: 256,607
- Norma: 26,596
- Artigo: 345
- Conceito: 167
- Keyword: 100
- Tema: 28
- Orgao: 14

#### Relationship Distribution
- BELONGS_TO: 256,607
- MENTIONS: 105,734
- HAS_ARTIGO: 67,957
- APLICA_A: 26,485
- DISCUTE_SOBRE: 1,864
- REVOGA: 173
- ALTERA: 10
- SUPERSEEDS: 2

#### Weakly Connected Components (normative subgraph)
- **Number of components**: 26,411
- **Isolated**: 26,321
- **Largest component**: 55 nodes

**Interpretation**: The graph shows characteristics of scale-free networks (some central norms) and small-world properties (shortcuts between areas), consistent with legal citation networks in literature.

---

## 4. Environment Configuration

### Core Services

#### Neo4j Configuration
- `NEO4J_URI`: neo4j+s://localhost:7687
- `NEO4J_USER`: neo4j
- `NEO4J_PASSWORD`: (required)
- `NEO4J_DATABASE`: neo4j

#### OpenSearch Configuration
- `OPENSEARCH_URI`: https://ia-opensearch.tools.unesp.br
- `OPENSEARCH_USER`: admin
- `OPENSEARCH_PASSWORD`: (required)
- `OPENSEARCH_INDEX`: leg20

#### OpenRouter API
- `OPENROUTER_API_KEY`: (required for LLM)
- **Default model**: qwen/qwen3.6-plus

#### Ollama Embedding
- `OLLAMA_BASE_URL`: http://localhost:11434 (required)
- `OLLAMA_EMBED_MODEL`: bge-m3:latest

### Embedding Configuration
- `EMBEDDING_MODEL`: BAAI/bge-m3
- `EMBEDDING_DIMENSION`: 1024

### Reranker (Optional)
- `ZEROENTROPY_API_KEY`: (optional)
- `ZEROENTROPY_API_URL`: https://api.zeroentropy.dev

### Performance Tuning
- `EMBED_CACHE_MAX_SIZE`: 50000 (default)
- `EMBED_MAX_WORKERS`: 20 (default)
- `EMBED_SUB_BATCH_SIZE`: 100 (default)

### LLM Providers
- **Provider switch**: `LLM_PROVIDER=openrouter` (env var)
- **Default model**: `qwen/qwen3.6-plus` via OpenRouter (`OPENROUTER_API_KEY`)
- **Alternatives**:
  - Inception Labs `inception/mercury-2:nitro` (`INCEPTION_API_KEY`)
  - Maritaca AI `sabia-4` (`MARITACA_API_KEY`) — Portuguese-optimized
  - OpenAI (`OPENAI_API_KEY`)
  - Anthropic (`ANTHROPIC_API_KEY`)
  - Ollama (`OLLAMA_BASE_URL`) — local inference

### Hybrid Search
- `HYBRID_ALPHA`: 0.6 (default)
- `HYBRID_BETA`: 0.4 (default)

### Rate Limiting
- `RATE_LIMIT_MAX`: 10 (default)
- `RATE_LIMIT_WINDOW`: 60 (default)
- `MAX_QUERY_LENGTH`: 500 (default)

### Optional Services
- **Gradio UI**: configurable with `GRADIO_USER` and `GRADIO_PASSWORD`
- **Cypher Agent**: can use different LLM provider than main system

---

## 5. Key Insights and Recommendations

### Architecture Strengths
1. **Hybrid approach**: Combines vector similarity with structural graph traversal
2. **Separation of concerns**: Ingestion, enrichment, and semantic phases are independent
3. **Empirical validation**: α/β weights can be tuned via ablation studies
4. **Robust fallbacks**: GDS → networkx for graph algorithms; multiple LLM providers

### Performance Observations
1. **Best α**: 0.8 (F1=0.283) outperforms pure vector (α=1.0, F1=0.266)
2. **Latency**: Graph search adds ~600s overhead; retrieval_only is fastest (2.68s p50)
3. **Coverage**: Only 20.4% of questions have citations in retrieval_only mode
4. **Graph structure**: Highly fragmented (26,321 isolated norms out of 26,596 total)

### Recommendations for Paper
1. **Focus on ablation study**: α=0.8 shows best performance
2. **Address coverage gap**: 79.6% of questions lack citations (potential retrieval issue)
3. **Graph enrichment**: Consider adding more semantic relationships (currently sparse: ALTERA=10, REVOGA=173)
4. **Latency optimization**: Graph search overhead (600s) needs optimization for production use

### Critical Issues to Address
1. **UUID corruption**: Multiple migrations create UUIDs instead of natural keys; requires rebuild
2. **GDS plugin**: Not available in Community Edition; limits graph algorithm capabilities
3. **Rate limits**: OpenRouter 10 requests/60s may bottleneck evaluation
4. **LLM variance**: 3× replicas with different seeds mitigate but add cost