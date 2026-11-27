---
last_mapped_commit: ffd3aefd9669be9d88dd198c9b2852a14c161b54
last_mapped_at: 2026-11-27
---
<!-- refreshed: 2026-11-27 -->
# Architecture

**Analysis Date:** 2026-11-27

## System Overview

```text
┌──────────────────────────────────────────────────────────────────────┐
│                 Entry points (CLI and Gradio UI)                     │
│  `main.py` (argparse dispatcher)   `src/ui.py` (Gradio `build_ui`)   │
│  `scripts/*.py` and `scripts/utils/*.py` (one-off / eval tools)      │
└───────────┬───────────────────────────────┬──────────────────────────┘
            │ offline ingest / enrich        │ online Q&A
            ▼                               ▼
┌──────────────────────────┐   ┌────────────────────────────────────────┐
│ Ingestion & enrichment   │   │ Facade `src/legia_graphrag.py`          │
│ `src/migrate_opensearch/`│   │  query_hybrid_graphrag / query_graph_… │
│ `src/embedder.py`        │   │  query_with_agent                       │
│ `src/enrich/`            │   └───────────────┬────────────────────────┘
│ `src/semantic/`          │                   ▼
│ `src/checkpoint.py`      │   ┌────────────────────────────────────────┐
└───────────┬──────────────┘   │ Retrieval `src/retrieval/`              │
            │ writes           │  pipeline.py (linear hybrid pipeline)   │
            ▼                  │  agent.py (LangGraph StateGraph)        │
┌──────────────────────────┐   │  hybrid.py / cypher.py / cypher_agent/  │
│ Neo4j graph (~26k normas)│◀──│  ranking.py / reranker.py / chunks.py   │
│ vector index `legia`     │   └───────────────┬────────────────────────┘
│ full-text indexes        │                   │ LLM / embeddings calls
└──────────────────────────┘                   ▼
                              ┌────────────────────────────────────────┐
                              │ Providers via `src/llm_factory.py`,     │
                              │ `src/embeddings_factory.py`,            │
                              │ `src/config.py` (OpenRouter, Ollama,   │
                              │ ZeroEntropy / Cohere rerankers)         │
                              └────────────────────────────────────────┘
```

## Pattern Overview

**Overall:** Layered pipeline with two offline stages (ingest/enrich, evaluation) and one online stage (retrieval + generation). The online stage exists in two equivalent forms: a linear LCEL-style pipeline and a LangGraph agent.

**Key Characteristics:**
- Command-driven CLI: `main.py` builds an `argparse` parser in `build_parser()` and dispatches each subcommand via `args.func(args)`. Subcommands (`migrate`, `repopulate`, `enrich`, `semantic`, `embeddings`, `query`, `ui`, `status`, `clear`) are implemented as `cmd_*` functions in `main.py`.
- Heavy imports are deferred: each `cmd_*` function imports its `src/` module inside the function body (e.g. `from src.ui import build_ui` in `cmd_ui`, `from src.legia_graphrag import query_with_agent` in `cmd_query`). Keep this pattern when adding commands so `python main.py status` does not load Gradio or LangGraph.
- Idempotent, checkpointed ingestion: `src/checkpoint.py` (`CheckpointManager`) records progress so stages can resume; `main.py` wires it through `_setup_checkpoint_and_early_exit`.
- Destructive-operation guard: `src/graph_ops_safety.py` (`destructive_guard`, `RelationshipLossError`) compares relationship counts before and after a write. It detects loss but does not prevent it, and it is **not applied everywhere**: `main.py clear`, `scripts/rerun_articles.py` (its `DETACH DELETE` of `Artigo` nodes, without confirmation), `scripts/utils/clear_neo4j.py` and `scripts/utils/wipe_neo4j.py` use it, while `scripts/utils/recreate_neo4j_db.py` runs `DROP DATABASE neo4j` with no guard and no confirmation (see `CONCERNS.md` → Destructive graph operations).
- Provider abstraction: LLM, keyword LLM, and embeddings are built only through factories (`src/llm_factory.py`, `src/embeddings_factory.py`) and config accessors in `src/config.py` (`get_llm`, `get_keyword_llm`, `get_embeddings`). Callers never instantiate provider SDK clients directly.
- Environment-driven configuration: secrets and endpoints come from env vars via `src/constants.py::require_env` and `src/config.py::_get_env*`. Retrieval defaults (α/β weights, backend selection `HYBRID_RETRIEVER_BACKEND`) are also env-driven.

## Layers

**Entry / Presentation:**
- Purpose: Parse commands, start the Gradio UI, drive batch scripts.
- Location: `main.py`, `src/ui.py`, `scripts/`
- Contains: `cmd_*` handlers, Gradio `build_ui` / `respond` / `clear_conversation`, one-off scripts and eval runners.
- Depends on: `src/legia_graphrag.py`, `src/retrieval/pipeline.py`, `src/rate_limiter.py`, `src/checkpoint.py`, ingestion packages.
- Used by: End users (CLI, browser), evaluation runs.

**Facade:**
- Purpose: Single public entry for answering questions, hiding Neo4j driver, OpenRouter setup, and vector-index creation.
- Location: `src/legia_graphrag.py`
- Contains: `get_neo4j_driver`, `setup_vector_index`, `query_hybrid_graphrag`, `query_graph_graphrag`, `query_neo4j_graphrag`, `query_with_agent`, `main_hybrid`. Also `ChatMessage` TypedDict and the `sanitize_query` re-exports.
- Depends on: `src/retrieval/pipeline.py`, `src/retrieval/agent.py`, `src/config.py`, `src/utils/sanitize.py`.
- Used by: `main.py::cmd_query`, `src/ui.py`.
- Note: this module runs side effects at import time (loads `.env` with `load_dotenv()` and reads `NEO4J_PASSWORD` / `OPENROUTER_API_KEY` via `require_env`). Import it only when the command needs the database or LLM.

**Retrieval (linear pipeline):**
- Purpose: Sanitize → extract entities → generate keywords → hybrid retrieval → format context → generate answer → validate.
- Location: `src/retrieval/pipeline.py`
- Contains: step factories `create_sanitize_step`, `create_keyword_generation_step`, `create_entity_extraction_step`, `create_hybrid_retrieval_step`, `create_graph_retrieval_step`, `create_format_context_step`, `create_generate_answer_step`, `create_validation_step`, `create_evidence_step`, `create_context_assembly_step`. Pipeline builders `create_hybrid_pipeline`, `create_hybrid_pipeline_with_validation`, `create_graph_pipeline`; runners `run_hybrid_pipeline`, `run_graph_pipeline`. Turn-level evidence payloads: `montar_payload_turno`, `extrair_payload_turno`, `montar_evidencias`.
- Depends on: `src/retrieval/hybrid.py`, `src/retrieval/entities.py`, `src/retrieval/ranking.py`, `src/retrieval/sources.py`, `src/prompts/`.
- Used by: `src/legia_graphrag.py::query_hybrid_graphrag`, `src/ui.py`.

**Retrieval (agent):**
- Purpose: Optional multi-step LangGraph workflow (ADR-006 in `docs/adrs/`), used when entities look unstructured.
- Location: `src/retrieval/agent.py`, `src/retrieval/cypher_agent/`
- Contains: `RetrievalState` (TypedDict), nodes `decompose_query_node`, `classify_query_node`, `retrieve_node`, `retrieve_parallel_node`, `evaluate_sufficiency_node`, `refine_query_node`, `format_context_node`, `generate_answer_node`, `validate_answer_node`, `synthesize_answer_node`; routers `route_after_decompose`, `route_after_synthesize`, `should_refine`, `should_regenerate`. `create_retrieval_agent()` builds the `StateGraph`; `run_retrieval_agent()` runs it.
- Depends on: `langgraph`, `src/retrieval/hybrid.py`, `src/retrieval/cypher_agent/`, `src/prompts/cypher_agent.py`.
- Used by: `src/legia_graphrag.py::query_with_agent`.
- Routing: `src/retrieval/hybrid.py::_should_use_agent` chooses the agent path based on entity structure (`_entities_are_structured`).

**Retrieval primitives:**
- Purpose: Vector search, Cypher graph search, ranking, dedupe, reranking.
- Location: `src/retrieval/hybrid.py` (`hybrid_retrieve`, `graph_retrieve`, `_vector_search`, `_get_graphrag_retriever`), `src/retrieval/cypher.py` (`execute_cypher_queries`, `execute_cypher`), `src/retrieval/ranking.py` (`rerank_hybrid`, `deduplicate_by_content`, `calculate_graph_score`, `normalize_min_max`), `src/retrieval/reranker.py` (`Reranker`, `ZeroEntropyReranker`, `CohereReranker`, `get_reranker`), `src/retrieval/chunks.py`, `src/retrieval/entities.py`, `src/retrieval/keywords/`.
- Constants: `src/retrieval/constants.py` (`DEFAULT_ALPHA`, `DEFAULT_BETA`); `src/constants.py` (`RELATION_WEIGHTS`).
- Depends on: Neo4j driver, `src/embedder.py` / `src/embeddings_factory.py`, `src/llm_factory.py`.

**Ingestion and enrichment (offline):**
- Purpose: Build and enrich the graph.
- Location:
  - `src/migrate_opensearch/`: copy documents from OpenSearch into Neo4j (`opensearch_client.py`, `config.py`, `stats.py`), driven by `scripts/migrate_opensearch_to_neo4j.py`.
  - `src/embedder.py`: produce embeddings (norm ementa, chunks, temas) for the `legia` vector index.
  - `src/enrich/`: `articles.py`, `norms.py`, `themes.py`, `keywords.py`, `embeddings.py`, `constraints.py`, `patterns.py`, `site_news.py`, `progress.py`; entry `src/enrich/cli.py::main`.
  - `src/semantic/`: relationship derivation (`mentions.py`, `similarity.py`, `regulamenta.py`, `discute.py`, `verify.py`); entry `src/semantic/cli.py::main`.
- Depends on: `src/checkpoint.py`, `src/graph_ops_safety.py`, `src/config.py`.
- Used by: `main.py` subcommands `migrate`, `repopulate`, `embeddings`, `enrich`, `semantic`.

**Evaluation and analysis (offline):**
- Purpose: Experimental harness for the paper (F1 vs α, modes vector-only / hybrid / graph-only), and graph topology stats.
- Location: `src/evaluation/` (`runner.py`, `harness.py`, `metrics.py`, `cache.py`, `report.py`), `src/graph_analysis/` (`topology.py`, `centrality.py`, `communities.py`, `corpus_stats.py`, `export.py`, `visualize.py`).
- Used by: `scripts/run_evaluation.py`, `scripts/analyze_graph.py`, `scripts/run_e2e_ablation.py`.
- Caching: `src/evaluation/cache.py` keys results by a SHA-256 of the run configuration, writing to `data/eval/results/`.

**Cross-cutting utilities:**
- `src/rate_limiter.py`: `get_query_limiter()` used by the UI before each query.
- `src/utils/sanitize.py`: `sanitize_query`, `wrap_query_with_boundaries`, prompt-injection patterns.
- `src/prompts/`: Prompt templates (`cypher_agent.py`).
- `src/constants.py`: env access (`require_env`), Neo4j identifier validation (`validate_neo4j_label`, `validate_neo4j_property`), relation weights.

## Data Flow

### Primary Request Path (CLI `query`, hybrid mode)

1. `main.py::main` parses args and calls `cmd_query` (`main.py`, around line 583).
2. `cmd_query` imports `query_hybrid_graphrag` from `src/legia_graphrag.py` (line ~618) and calls it.
3. `query_hybrid_graphrag` lazily imports `create_hybrid_pipeline` / `run_hybrid_pipeline` from `src/retrieval/pipeline.py` (line ~651) and runs them (line ~685).
4. The pipeline sanitizes the query (`create_sanitize_step`), extracts entities (`create_entity_extraction_step`), generates keywords via the keyword LLM (`create_keyword_generation_step`).
5. `create_hybrid_retrieval_step` calls `src/retrieval/hybrid.py::hybrid_retrieve`, which runs vector search (`_vector_search`, index `legia`, α weight) and Cypher pattern search (`execute_cypher_queries`, β weight). Results merge through `rerank_hybrid` in `src/retrieval/ranking.py`, with an optional rerank from `src/retrieval/reranker.py`.
6. `create_format_context_step` / `create_context_assembly_step` build the prompt context; `create_generate_answer_step` calls the answer LLM.
7. `create_validation_step` checks for hallucination indicators and norm references; `_invoke_regeneration` retries when validation fails (`create_hybrid_pipeline_with_validation`).
8. The answer plus evidence payload (`montar_payload_turno`) returns to `cmd_query`, which prints it.

### Gradio Chat Path

1. `src/ui.py::build_ui` constructs the Gradio Blocks app; `cmd_ui` in `main.py` launches it (optional `GRADIO_USER` / `GRADIO_PASSWORD` auth).
2. Each user turn calls `src/ui.py::respond`, which applies `get_query_limiter()` from `src/rate_limiter.py`.
3. `respond` delegates through `_dispatch_query` to one of the `src/legia_graphrag.py` query functions based on the selected search source (`src/retrieval/sources.py::SearchSource`, normalized by `_normalize_sources`).
4. Turn evidence is stored in Gradio state and reattached to history via `turn_id_da_mensagem`, `evidencias_do_historico`.

### Agent Path

1. `cmd_query` (agent mode) calls `query_with_agent` in `src/legia_graphrag.py` (line ~784).
2. `run_retrieval_agent` (`src/retrieval/agent.py`) executes the `StateGraph`: decompose → classify → retrieve (or parallel retrieve) → evaluate sufficiency → optional `refine_query` loop → format context → generate → validate → optional regenerate.

### Ingestion Path

1. `main.py migrate` → `scripts/migrate_opensearch_to_neo4j.py` → `src/migrate_opensearch/*` copies OpenSearch documents into Neo4j.
2. `main.py repopulate` → `scripts/repopulate_normas.py::RepopulatePipeline`, verified by `_cmd_repopulate_verify`.
3. `main.py embeddings` → `src/embedder.py` writes vectors (`_run_ementa_embedding`, `_run_chunk_embedding`, `_run_tema_embedding`).
4. `main.py enrich` → `src/enrich/cli.py::main`; `main.py semantic` → `src/semantic/cli.py::main`.
5. Each stage records progress in `CheckpointManager`; destructive steps should pass through `destructive_guard`, but not every destructive script does (see the guard note under Key Characteristics).

**State Management:**
- Query state: per-call dicts (`graph_metadata`, `RetrievalState`). Chat state lives in Gradio session state.
- Ingestion state: checkpoint files managed by `src/checkpoint.py`.
- Global singletons: the Neo4j driver (`get_neo4j_driver` in `src/legia_graphrag.py`, with `atexit` cleanup via `close_neo4j_driver`), the reranker (`get_reranker` / `reset_reranker` in `src/retrieval/reranker.py`), and the query rate limiter (`get_query_limiter`). Config caches are cleared by `src/config.py::clear_caches`.

## Key Abstractions

**Retrieval pipeline step:**
- Purpose: Each stage of the online flow is a LangChain-style `Runnable` built by a `create_*_step` factory.
- Examples: `src/retrieval/pipeline.py` (`_CustomRunnable` base at line 38, factories at lines 83–1011).
- Pattern: Factory function returns a runnable; the pipeline builder composes them in order.

**SearchSource:**
- Purpose: Declares which retrieval backends are active for a request (vector, graph, or both).
- Examples: `src/retrieval/sources.py`; resolved in `src/retrieval/hybrid.py::_resolve_search_config` and `_resolve_use_graph`.
- Pattern: Normalized input object shared by UI, facade, and pipeline.

**Reranker:**
- Purpose: Reorder merged candidates with an external reranker, with fallback.
- Examples: `src/retrieval/reranker.py` (`ZeroEntropyReranker`, `CohereReranker`, wrapper `Reranker`). `docs/reranker.md` documents retry and fallback policy.
- Pattern: Provider classes wrapped by one `Reranker` with env-driven settings (`_env_*` helpers).

**LLMConfig / EmbeddingsConfig:**
- Purpose: Typed settings for LLM and embedding providers.
- Examples: `src/config.py` (`LLMConfig` line 57, `EmbeddingsConfig` line 102).
- Pattern: Read env once via `get_llm_config()` / `get_embeddings_config()`, then build the client through `get_llm()` / `get_embeddings()`.

**CheckpointManager:**
- Purpose: Resume long ingestion jobs and avoid repeating completed work.
- Examples: `src/checkpoint.py`.
- Pattern: Named checkpoints per stage, created via `_setup_checkpoint_and_early_exit` in `main.py`.

**Evidence payload (turn):**
- Purpose: Structured evidence returned with each answer (identity, score, trecho) for the UI and evaluation.
- Examples: `src/retrieval/pipeline.py` (`_identidade_da_evidencia`, `_score_da_evidencia`, `montar_payload_turno`, `extrair_payload_turno`).

## Entry Points

**`main.py`:**
- Location: `main.py` (`main()` near line 1207; `if __name__ == "__main__"` at line 1220).
- Triggers: `python main.py <subcommand>`.
- Responsibilities: Parse subcommands via `build_parser()`; dispatch to `cmd_*`. Subcommands: `migrate`, `repopulate`, `enrich`, `semantic`, `embeddings`, `query`, `ui`, `status`, `clear`.

**Gradio UI:**
- Location: `src/ui.py` (`build_ui` at line 450, `respond` at line 354).
- Triggers: `python main.py ui`.
- Responsibilities: Chat interface, auth, rate limiting, evidence display.

**Standalone scripts:**
- Location: `scripts/*.py` (e.g. `scripts/run_evaluation.py`, `scripts/analyze_graph.py`, `scripts/smoke_e2e.py`) and `scripts/utils/*.py` (Neo4j maintenance: `clear_neo4j.py`, `recreate_neo4j_db.py`, `check_schema.py`).
- Triggers: Manual invocation; `scripts/launch_e2e_ablation.py` launches long ablation runs.

**Module-level CLIs:**
- `src/enrich/cli.py::main` and `src/semantic/cli.py::main` take argparse namespaces, so they can be run standalone or via `main.py`.

## Architectural Constraints

- **Threading:** Gradio serves requests from its worker threads. `src/legia_graphrag.py` imports `threading` and guards shared driver and reranker state; the reranker and driver are process-wide singletons.
- **Global state:** `src/legia_graphrag.py` (module-level `NEO4J_URI`, `NEO4J_PASSWORD`, `VECTOR_INDEX_NAME`, driver singleton); `src/retrieval/reranker.py` (`get_reranker` singleton); `src/config.py` (cached configs cleared by `clear_caches`); `src/rate_limiter.py` (query limiter singleton).
- **Import-time side effects:** `src/legia_graphrag.py` calls `load_dotenv()` and `require_env(...)` at import. Importing it without the env set fails fast by design.
- **Circular imports:** No cycle was confirmed in this analysis. `src/legia_graphrag.py` imports `src/retrieval/*` lazily inside its query functions (e.g. line ~651, ~809), so keep new imports of retrieval modules inside functions when they would otherwise create a cycle.
- **Language mix:** Identifiers and public function names mix Portuguese and English (`montar_evidencias`, `query_hybrid_graphrag`). Match the surrounding module.

## Anti-Patterns

### Interpolated Neo4j labels without validation

**What happens:** Labels built from runtime values are interpolated into Cypher strings.
**Why it's wrong:** Labels and property keys cannot be parameterized in Cypher, so an unchecked value is an injection vector.
**Do this instead:** Validate with `validate_neo4j_label` / `validate_neo4j_property` from `src/constants.py` before interpolating (the pattern used in `src/retrieval/entities.py`, `src/enrich/constraints.py`, `src/checkpoint.py`), and pass values as query parameters.

### Top-level imports of heavy modules in `main.py`

**What happens:** Subcommand modules are imported inside `cmd_*` functions in `main.py`.
**Why it's wrong:** Adding a module-level import of `src/legia_graphrag.py` or `src/ui.py` makes every subcommand (including `status`) load the Neo4j driver setup and `.env` side effects.
**Do this instead:** Keep the deferred `from src.x import y` inside the handler, as `cmd_ui` and `cmd_query` already do.

### Destructive writes without `destructive_guard`

**What happens:** Scripts that delete or rewrite relationships can run without a relationship-count check.
**Why it's wrong:** Silent relationship loss corrupts the graph used by the evaluation.
**Do this instead:** Wrap the write in `destructive_guard(driver, description)` from `src/graph_ops_safety.py`, as `main.py` does for its `clear` command (line ~816) and `scripts/utils/clear_neo4j.py` does.

## Error Handling

**Strategy:** Fail fast on missing configuration; degrade gracefully in retrieval and reranking.

**Patterns:**
- Missing env vars raise from `require_env` in `src/constants.py` at startup.
- Reranker transient failures are retried with `_post_with_retry` and then fall back to the next provider (`src/retrieval/reranker.py`, `_ProviderError`).
- Failed retrieval is represented by the sentinel `RESULTADO_FALHOU` (`src/retrieval/entities.py`, imported by `src/retrieval/pipeline.py`); the UI renders empty-result answers through `src/ui.py::_e_texto_de_ausencia` and `_resposta_para_exibir`.
- Answers failing validation are regenerated via `_invoke_regeneration` (`src/retrieval/pipeline.py`, called from the validating pipeline around line 1237).
- Query errors shown in the UI are mapped by `src/ui.py::_handle_error_response`.

## Cross-Cutting Concerns

**Logging:** Standard `logging` with a module-level `logger = logging.getLogger(__name__)` (for example in `src/legia_graphrag.py`). Some startup messages are printed to stdout.
**Validation:** Query sanitization and length limits in `src/utils/sanitize.py` (`MAX_QUERY_LENGTH`); identifier validation in `src/constants.py`; answer validation in `create_validation_step`.
**Authentication:** Neo4j credentials via env (`NEO4J_PASSWORD`); OpenRouter key via env (`OPENROUTER_API_KEY`); optional Gradio login via `GRADIO_USER` / `GRADIO_PASSWORD` in `cmd_ui`.

---

*Architecture analysis: 2026-11-27*
