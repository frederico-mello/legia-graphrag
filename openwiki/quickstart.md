---
type: Reference
title: "Legia GraphRAG — Quickstart"
description: "Entry point for the UNESP legislation GraphRAG wiki: overview, task routing, setup, directory map, and links to architecture, retrieval, evaluation, operations, and testing."
tags: [quickstart, graphrag, navigation]
openwiki:
  roles: [repository, architecture]
  change_kinds: [public-api, lifecycle]
  source_paths: [main.py, src/legia_graphrag.py, src/retrieval/pipeline.py, src/evaluation/harness.py]
  symbols: [query_hybrid_graphrag, query_graph_graphrag, query_with_agent, build_parser]
  invariants: ["NEO4J_PASSWORD always required; OPENROUTER_API_KEY required for query/ui; OLLAMA_BASE_URL required for embeddings.", "Build lifecycle ordering: migrate -> repopulate -> embeddings -> enrich -> semantic."]
  validation_commands: ["python main.py status", "python -m pytest tests/ -q"]
---

# Legia GraphRAG — Quickstart

**GraphRAG Q&A system for São Paulo State University (UNESP) legislation.**
An empirical study on the impact of graph structure on legal document retrieval.

## What It Does

Legia GraphRAG indexes ~26,000 normative documents (normas) from UNESP into a Neo4j knowledge graph (~280K nodes, ~700K relationships) and answers Portuguese-language questions by combining:

- **Vector search** — BAAI/bge-m3 embeddings (1024d, native HNSW index in Neo4j)
- **Structural graph search** — Cypher patterns over relationships (REVOGA, ALTERA, REGULAMENTA, …)
- **Hybrid combination** — parameterized by α (vector weight) and β = 1 − α (graph weight)

Three canonical modes: `vector-only` (α=1.0), `hybrid` (α=0.6, default), `graph-only` (α=0.0).

## Why

Legislation is inherently relational — norms amend, revoke, and regulate other norms; themes group related norms; university organs apply specific rules. Pure vector RAG misses these structural connections. The research question is: *what is the quantitative gain of incorporating graph structure, and for which types of questions?*

## Quick Setup

```bash
git clone <repo> && cd legia-graphrag
cp .env.example .env                # fill NEO4J_PASSWORD, OPENROUTER_API_KEY, OLLAMA_BASE_URL
pip install -r requirements.txt
ollama pull bge-m3:latest && ollama serve
```

**Required env vars** (see `.env.example` for full list):

| Variable | Required | Notes |
|----------|----------|-------|
| `NEO4J_PASSWORD` | Always | Neo4j database password |
| `OPENROUTER_API_KEY` | Query/UI | OpenRouter API key for LLM |
| `INCEPTION_API_KEY` | Query/UI | Inception Labs direct API (alternative LLM) |
| `MARITACA_API_KEY` | Query/UI | Maritaca AI API (Portuguese-optimized LLM) |
| `OLLAMA_BASE_URL` | Embeddings | Ollama server URL |
| `OPENSEARCH_PASSWORD` | Migration only | OpenSearch source data |

## Core Commands

```bash
# Build the graph from scratch (first time or rebuild)
python main.py migrate          # OpenSearch → Neo4j migration
python main.py repopulate        # Fill ementas and full text
python main.py enrich            # Artigos, temas, keywords, embeddings
python main.py semantic          # DISCUTE_SOBRE, MENTIONS, SIMILAR_TO relationships

# Query
python main.py query "Quais normas regulamentam estágio na UNESP?"
python main.py query --hybrid "Normas sobre pós-graduação"   # explicit hybrid mode

# Interactive UI
python main.py ui

# Evaluation
python scripts/run_evaluation.py --smoke           # 9-run sanity check
python scripts/run_evaluation.py --full            # Full ablation study
python scripts/run_evaluation.py --report-only     # Regenerate reports from cache
python scripts/run_retrieval_eval.py                # Retrieval-only α ablation (no LLM)

# Graph analysis
python scripts/analyze_graph.py topology
python scripts/analyze_graph.py centrality
python scripts/analyze_graph.py communities
```

## Directory Map

```
src/
├── legia_graphrag.py          # Core entry point: query_hybrid_graphrag, query_graph_graphrag
├── config.py                  # Env-driven LLM/Embedding config factories
├── llm_factory.py             # Multi-provider LLM abstraction (OpenRouter, Ollama, Anthropic, ...)
├── embedder.py                # Ollama bge-m3 embedder with LRU cache and thread pool
├── ui.py                      # Gradio chat interface
├── retrieval/
│   ├── pipeline.py            # LCEL pipeline: sanitize → keywords → entities → retrieve → rerank → answer
│   ├── hybrid.py              # Vector + graph retrieval coordinator
│   ├── entities.py            # Regex + semantic entity extraction from Portuguese queries
│   ├── ranking.py             # Min-max normalization, graph scoring, norm-type authority boost
│   ├── reranker.py            # ZeroEntropy Zerank-2 cross-encoder reranking
│   ├── chunks.py              # Chunk extraction from Neo4j graph results
│   ├── cypher.py              # Direct Cypher query execution by entity type
│   ├── cypher_agent/          # LLM-driven Cypher query selection agent
│   └── agent.py               # LangGraph multi-step reasoning agent (optional)
├── evaluation/                # Evaluation harness: cache, metrics, runner, report
├── graph_analysis/            # Topology, centrality, communities (GDS/networkx)
├── enrich/                    # Graph enrichment: articles, norms, themes, keywords
├── semantic/                  # Semantic relationships: DISCUTE_SOBRE, MENTIONS, SIMILAR_TO
└── prompts/                   # Centralized prompt templates

scripts/                       # CLI utilities: evaluation, graph analysis, probes, migration helpers
data/raw/                      # Annotated evaluation dataset (testes-rag-annotated.csv)
data/eval/                     # Evaluation results, figures, graph state reports
docs/                          # Architecture, graph schema, 7 ADRs, paper draft
```

## Documentation Index

| Page | What It Covers |
|------|---------------|
| [Architecture](architecture.md) | System layers, graph schema, stack, ADRs, known limits |
| [Retrieval](retrieval.md) | Pipeline stages, entity extraction, hybrid retrieval, Cypher agent, ranking, LangGraph agent |
| [Evaluation](evaluation.md) | Harness, citation F1 metrics, cache, reporting, graph analysis, dataset |
| [Operations](operations.md) | Setup, CLI reference, env vars, enrichment/semantic pipelines, scripts, troubleshooting |
| [Testing](testing.md) | Test layout, focused suites, behavioral coverage, validation commands |

## Task Routing

Where to start for a given change or intent:

| Change area / intent | Wiki page | Source entry points | Important symbols / types | Focused tests | Validation |
|----------------------|-----------|----------------------|---------------------------|--------------|------------|
| Add/modify a query mode or pipeline step | [Retrieval](retrieval.md) | `src/retrieval/pipeline.py`, `src/legia_graphrag.py` | `query_hybrid_graphrag`, `create_hybrid_pipeline`, `hybrid_retrieve` | `tests/test_hybrid_retriever.py` | `python -m pytest tests/test_hybrid_retriever.py -q` |
| Add an entity extraction pattern | [Retrieval](retrieval.md) | `src/retrieval/entities.py` | `extract_entities`, `_extract_norm_entities` | `TestExtractEntities` | `python -m pytest tests/test_hybrid_retriever.py::TestExtractEntities -q` |
| Change hybrid scoring / authority boost | [Retrieval](retrieval.md) | `src/retrieval/ranking.py` | `rerank_hybrid`, `NORMA_TIPO_BOOST`, `normalize_min_max` | `TestRerankHybrid`, `TestApplyHybridScores` | `python -m pytest tests/test_hybrid_retriever.py::TestRerankHybrid -q` |
| Add a Cypher query / extend Cypher agent | [Retrieval](retrieval.md) | `src/retrieval/cypher_agent/queries.py`, `tools.py`, `agent.py` | `CypherQuery`, `execute_cypher_queries_agent` | `tests/test_hybrid_retriever.py` | `python -m pytest tests/test_hybrid_retriever.py -q` |
| Modify the LangGraph agent graph | [Retrieval](retrieval.md) | `src/retrieval/agent.py` | `create_retrieval_agent`, `run_retrieval_agent`, `RetrievalState` | `tests/test_agent.py` | `python -m pytest tests/test_agent.py -q` |
| Run / re-run a graph build phase | [Operations](operations.md) | `main.py`, `src/enrich/cli.py`, `src/semantic/cli.py` | `cmd_migrate`, `cmd_enrich`, `cmd_semantic`, `CheckpointManager` | — | `python main.py status` |
| Add a CLI subcommand or flag | [Operations](operations.md) | `main.py` | `build_parser`, `cmd_*` | — | `python main.py --help` |
| Change required env vars / LLM provider | [Operations](operations.md) | `src/config.py`, `src/llm_factory.py`, `src/constants.py` | `get_llm`, `LLMFactory`, `require_env` | `tests/test_llm_factory.py` | `python -m pytest tests/test_llm_factory.py -q` |
| Run evaluation / add a metric | [Evaluation](evaluation.md) | `src/evaluation/harness.py`, `metrics.py`, `cache.py`, `report.py` | `EvaluationHarness`, `compute_metrics`, `RunConfig`, `config_hash` | `tests/test_evaluation_metrics.py` | `python -m pytest tests/test_evaluation_metrics.py -q` |
| Run retrieval-only ablation | [Evaluation](evaluation.md) | `scripts/run_retrieval_eval.py` | — | — | `python scripts/run_retrieval_eval.py --smoke` |
| Add/modify graph analysis | [Evaluation](evaluation.md) | `src/graph_analysis/`, `scripts/analyze_graph.py` | `collect_basic_stats`, `choose_backend` | — | `python scripts/analyze_graph.py topology` |
| Add a unit test | [Testing](testing.md) | `tests/` | — | — | `python -m pytest tests/ -q` |

## Key Stats

| Metric | Value |
|--------|-------|
| Graph nodes | ~283,821 (256K Chunks, 26.5K Normas, 345 Artigos, 134 Conceitos, 28 Temas, 14 Orgaos) |
| Relationships | ~686,008 across 12 types |
| Embedding dimensions | 1024 (bge-m3) |
| Vector search latency | ~0.37s |
| Graph traversal latency | 0.03–0.08s |
| Evaluation dataset | 54 in-scope questions (from 127 total) |
| ADRs | 7 (GraphRAG vs pure RAG, embedding choice, Neo4j, hybrid weights, enrich vs semantic, LangGraph agent, Cypher vs graph algorithms) |

## Backlog

| Area | Source Anchor | Why Deferred |
|------|--------------|--------------|
| File-level source map | `src/` tree | Inline source refs per page suffice; detailed map adds maintenance cost |
| UI walkthrough | `src/ui.py` | Gradio UI is straightforward; low documentation ROI |
| Migration guide (OpenSearch → Neo4j) | `src/migrate_opensearch/` | Historical one-time operation; `docs/implementation-log.md` covers it |
| Paper/presentation docs | `docs/paper/`, `docs/presentation/` | Academic output separate from engineering wiki |
| Conception/Keyword enrichment detail | `src/enrich/keywords.py` | Minor subsystem; enrich cycle described at operations level |
| Rate limiter internals | `src/rate_limiter.py` | Simple env-driven throttle; not architecturally significant |