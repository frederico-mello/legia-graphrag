---
type: Workflow
title: "Retrieval Pipeline"
description: "LCEL retrieval pipeline, hybrid vector+graph coordination, entity extraction, Cypher routing, ranking, reranking, and the optional LangGraph agent for Legia GraphRAG."
tags: [retrieval, pipeline, hybrid, cypher, agent, lcel]
openwiki:
  roles: [workflow, architecture, testing]
  change_kinds: [public-api, lifecycle]
  source_paths: [src/retrieval/pipeline.py, src/retrieval/hybrid.py, src/retrieval/entities.py, src/retrieval/ranking.py, src/retrieval/reranker.py, src/retrieval/agent.py, src/retrieval/cypher_agent/agent.py]
  symbols: [query_hybrid_graphrag, query_graph_graphrag, hybrid_retrieve, graph_retrieve, extract_entities, rerank_hybrid, create_retrieval_agent, run_retrieval_agent, execute_cypher_queries_agent]
  test_paths: [tests/test_hybrid_retriever.py, tests/test_agent.py]
  invariants: ["Entity strings carry a type prefix (artigo:, norma:, tema:, orgao:) when structured; bare values trigger brute-force verification against Neo4j.", "Direct Cypher path is used only for artigo/norma entities; tema/orgao or multi-type queries route to the LLM Cypher agent.", "Hybrid score = (alpha * vector + beta * graph) * norm-type authority boost."]
  validation_commands: ["python -m pytest tests/test_hybrid_retriever.py -q", "python -m pytest tests/test_agent.py -q"]
---

# Retrieval Pipeline

The retrieval pipeline answers Portuguese-language questions over the UNESP legislation graph by combining vector similarity with structural graph traversal. It is the query-time counterpart to the [graph build lifecycle](operations.md) and the subject of the [evaluation](evaluation.md) harness.

## Entrypoints

Three public functions in `src/legia_graphrag.py` are the query entrypoints invoked by `main.py query` and the Gradio UI:

| Function | Mode | Pipeline |
|----------|------|----------|
| `query_hybrid_graphrag` | hybrid (default) | `create_hybrid_pipeline` |
| `query_graph_graphrag` | graph-only | `create_graph_pipeline` |
| `query_with_agent` | agent | `run_retrieval_agent` (LangGraph) |

Each obtains the Neo4j driver (`get_neo4j_driver`), the embedder singleton (`get_embedder`), and an LLM (`create_openrouter_llm`) before invoking the pipeline. `SearchSource` (`src/retrieval/sources.py`) selects the vector index and whether graph search applies: `LEGISLATION` uses `chunk_embedding_index` with graph; `NEWS` uses `news_chunks` without graph.

## LCEL hybrid pipeline

`src/retrieval/pipeline.py` composes the hybrid query as LangChain LCEL `Runnable` steps. Steps are wrapped in a local `_CustomRunnable` that merges dict state (preserving full inputs) rather than the default `RunnableLambda` semantics.

```mermaid
flowchart LR
    S[Sanitize] --> K[Keyword generation]
    S --> E[Entity extraction]
    K --> R[Hybrid retrieve]
    E --> R
    R --> F[Format context]
    F --> G[Generate answer]
    G --> A[Assemble result]
```

| Step | Builder | Adds to state |
|------|---------|---------------|
| Sanitize | `create_sanitize_step` | `query_sanitized`, `query_wrapped` (anti-prompt-injection boundaries) |
| Keyword generation | `create_keyword_generation_step` | `keywords`, `concepts` (via `KeywordGenerator`, `src/retrieval/keywords/`) |
| Entity extraction | `create_entity_extraction_step` | `entities` (via `extract_entities`) |
| Hybrid retrieval | `create_hybrid_retrieval_step` | `hybrid_results`, `graph_metadata`, `graph_results` |
| Graph retrieval | `create_graph_retrieval_step` | graph-only variant (no vector) |
| Format context | `create_format_context_step` | formatted context string for the LLM |
| Generate answer | `create_generate_answer_step` | `resposta` |
| Validation | `create_validation_step` | hallucination / norm-reference / context checks (used by the with-validation variant) |
| Context assembly | `create_context_assembly_step` | keywords + results + metadata sections |

`create_hybrid_pipeline_with_validation` adds a validation step that can trigger answer regeneration (`_invoke_regeneration`) when hallucination indicators or missing norm references are detected. The graph-only pipeline (`create_graph_pipeline`) omits vector search and keyword generation.

## Hybrid retrieval coordination

`src/retrieval/hybrid.py` (`hybrid_retrieve`) runs vector search and graph search, then merges via `rerank_hybrid`:

1. **Vector search** (`_vector_search`) — `db.index.vector.queryNodes` against the configured index, filtered by `MIN_VECTOR_SIMILARITY`, joining `BELONGS_TO` to the parent `Norma`.
2. **Graph search** — entity-driven Cypher, routed by `_should_use_agent`:
   - **Direct path** (`execute_cypher_queries_direct`, `src/retrieval/cypher.py`): fixed Cypher with exact match, used when all entities are `artigo` and/or `norma`.
   - **Agent path** (`execute_cypher_queries_agent`, `src/retrieval/cypher_agent/`): LLM selects from parameterized Cypher tools, used for `tema`/`orgao` or multi-type queries where flexible matching (`CONTAINS`, fulltext) is more effective.
3. **Semantic fallback** (`semantic_fallback` in `src/retrieval/entities.py`) — fulltext chunk search when entity extraction yields nothing usable.

`graph_retrieve` is the graph-only variant that skips vector search.

## Entity extraction

`src/retrieval/entities.py` (`extract_entities`) uses Portuguese-domain regex heuristics to find four entity kinds, emitting strings prefixed by type:

| Extractor | Prefix | Pattern examples |
|-----------|--------|------------------|
| `_extract_article_entities` | `artigo:` | "art. 12", "artigo 57-A" |
| `_extract_norm_entities` | `norma:` | "Lei 10.261/1968", "Res 9/2024", "Portaria 50/24" |
| `_extract_theme_entities` | `tema:` | normalized theme keywords |
| `_extract_acronym_entities` | `orgao:` | capitalized acronyms (UNESP, CEPE) |

`identify_entity_type` / `verify_entity_type` brute-force verify a value against Neo4j when no type prefix is present (`_ENTITY_BRUTE_FORCE_TYPES`). Year tokens are extracted separately (`_extract_year_tokens`) and semantic terms via `extract_semantic_terms`.

## Ranking and reranking

`src/retrieval/ranking.py`:

- `normalize_min_max` — min-max normalizes vector and graph scores independently so they are comparable.
- `calculate_graph_score` — aggregates graph chunk scores per `node_id` using `RELATION_WEIGHTS`.
- `rerank_hybrid` — merges vector and graph chunks, deduplicates by content (`deduplicate_by_content`), computes `hybrid_score = (α·vector + β·graph) · NORMA_TIPO_BOOST`, returns top_k.
- `_compute_effective_weights` — handles alpha/beta edge cases (e.g. when one source is empty).

`src/retrieval/reranker.py` provides an optional `ZeroEntropyReranker` (Zerank-2 cross-encoder) via `get_reranker`, configured from `ZEROENTROPY_API_KEY` / `ZEROENTROPY_API_URL`. It is a no-op when the API key is absent.

## Cypher agent

`src/retrieval/cypher_agent/` exposes 9 parameterized `CypherQuery` objects (`src/retrieval/cypher_agent/queries.py`), grouped by `QUERIES_BY_ENTITY_TYPE` and `QUERIES_BY_NAME`. `src/retrieval/cypher_agent/tools.py` wraps them as LangChain tools via `create_cypher_tools(driver)`. `src/retrieval/cypher_agent/agent.py`:

- Selects tools via an LLM (`CYPHER_AGENT_MODEL`, default `deepseek/deepseek-v4-flash`, `CYPHER_AGENT_REASONING = "medium"`).
- Executes selected tools per entity and converts results to the legacy format expected by `hybrid.py` (`_convert_to_legacy_format`).
- Returns an aggregated result dict compatible with the direct path.

## LangGraph agent (optional)

`src/retrieval/agent.py` defines a multi-step LangGraph `StateGraph` over `RetrievalState`, used by `query_with_agent` (ADR-006). It is outside the quantitative evaluation scope because of its ~30s latency and high variance.

```mermaid
stateDiagram-v2
    [*] --> classify_query
    classify_query --> decompose_query
    decompose_query --> retrieve_parallel: decomposed
    decompose_query --> retrieve: single
    retrieve_parallel --> synthesize
    synthesize --> validate: sufficient
    synthesize --> evaluate: needs more
    retrieve --> evaluate
    evaluate --> refine_query: insufficient
    evaluate --> format_context: sufficient
    refine_query --> decompose_query
    format_context --> generate
    generate --> validate
    validate --> generate: low confidence
    validate --> [*]: accepted
```

Nodes: `classify_query_node`, `decompose_query_node`, `retrieve_parallel_node`, `retrieve_node`, `evaluate_sufficiency_node`, `refine_query_node`, `format_context_node`, `generate_answer_node`, `validate_answer_node`, `synthesize_answer_node`. Runtime config (driver, embedder, alpha, beta, top_k, llm) is injected via the `RetrievalState` dict at invocation, not at graph construction — `create_retrieval_agent` takes no arguments.

## Tests

| Behavior | Test file | Suites / cases |
|----------|-----------|----------------|
| Entity extraction, year tokens, semantic terms | `tests/test_hybrid_retriever.py` | `TestExtractEntities`, `TestExtractYearTokens`, `TestExtractSemanticTermsYears` |
| Min-max normalization, hybrid rerank, effective weights, merge, scoring | `tests/test_hybrid_retriever.py` | `TestNormalizeMinMax`, `TestRerankHybrid`, `TestComputeEffectiveWeights`, `TestMergeChunks`, `TestApplyHybridScores`, `TestCalculateGraphScore` |
| Graph chunk extraction, integration, relation weights | `tests/test_hybrid_retriever.py` | `TestExtractChunksFromGraph`, `TestHybridRetrieveIntegration`, `TestRelationWeights` |
| LangGraph agent public contract (AST-based, no runtime deps) | `tests/test_agent.py` | `TestCreateRetrievalAgentContract` |

`tests/test_agent.py` validates `create_retrieval_agent` / `run_retrieval_agent` signatures by AST-parsing `src/retrieval/agent.py`, so it runs without `langgraph`/`neo4j` installed.

## When to consult this page

- Changing query routing (direct Cypher vs Cypher agent).
- Adding a new entity type or extraction pattern.
- Modifying the hybrid scoring formula or authority boosts.
- Extending the LangGraph agent graph.
- Adding a new Cypher query to the agent's tool set.

## Change recipes

### Add a Cypher query to the agent

1. Define a `CypherQuery` in `src/retrieval/cypher_agent/queries.py` with `name`, `query`, `description`, `entity_type`, `params_schema`, `result_key`.
2. Register it in `ALL_QUERIES`, `QUERIES_BY_NAME`, and the relevant `QUERIES_BY_ENTITY_TYPE` group.
3. Verify it is selectable: the agent's LLM picks tools by name from the descriptions; a missing description makes it unreachable.
4. Add a focused unit test in `tests/test_hybrid_retriever.py` for any result-shape assumption the new query introduces.
5. Validate: `python -m pytest tests/test_hybrid_retriever.py -q`.

### Add an entity extraction pattern

1. Add the regex to the relevant extractor in `src/retrieval/entities.py` (e.g. `_extract_norm_entities`).
2. Ensure the emitted string uses the correct type prefix (`artigo:`, `norma:`, `tema:`, `orgao:`) so `_should_use_agent` and `_entities_are_structured` route correctly.
3. Add a case to the matching `TestExtract*` suite in `tests/test_hybrid_retriever.py`.
4. Validate: `python -m pytest tests/test_hybrid_retriever.py::TestExtractEntities -q`.

### Change hybrid scoring

1. Edit `rerank_hybrid` / `_apply_hybrid_scores` in `src/retrieval/ranking.py`; update `NORMA_TIPO_BOOST` for authority changes.
2. `TestRerankHybrid`, `TestApplyHybridScores`, and `TestComputeEffectiveWeights` assert the formula — update them in the same change.
3. For alpha/beta ablation impact, re-run the retrieval-only eval (see [Evaluation](evaluation.md)): `python scripts/run_retrieval_eval.py --smoke`.
