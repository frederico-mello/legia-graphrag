<!-- GSD:project-start source:PROJECT.md -->

## Project

**Legia GraphRAG**

Sistema GraphRAG de perguntas e respostas sobre a legislação da UNESP e, ao mesmo tempo, plataforma de estudo empírico sobre o impacto da estrutura de grafo na recuperação de documentos jurídicos (`README.md`). Indexa ~26k nós `:Norma` em Neo4j e responde em português combinando busca vetorial (BAAI/bge-m3), padrões Cypher estruturais e combinação híbrida α/β, via CLI (`main.py`) e UI Gradio (`src/ui.py`). O público é a pessoa pesquisadora (estudo de Mineração de Dados / artigo acadêmico) e usuários de consulta normativa.

**Core Value:** Medições de recuperação reproduzíveis e auditáveis sobre o corpus normativo — nenhuma conclusão (artigo, slides, estudo) é publicada sem evidência reproduzível que a sustente.

*Fonte: quarentena acadêmica do PR #457 (rascunhos pré-auditoria não devem ser citados) e `proposal.md` do change `study-normative-text-communities` ("documentar versões, parâmetros e evidências sem inventar resultados").*

### Constraints

- **Processo**: toda mudança entra por PR em `main` com `tests.yml` e `mira-review.yml` — governança D6
- **WIP**: ≤ 2 macro-changes ativas e ≤ 3 worktrees de engenharia — governança D6
- **Dados**: leitura do grafo somente via fluxo D3 (retrato congelado, contêiner RO); sem mutação da instância principal — D3 e `proposal.md` da Frente B
- **Custo**: Estágio 1 do Modelo 1 a `$0` LLM — enquadramento aprovado
- **Especificação**: mudanças descritas como changes OpenSpec validadas com `--strict` e arquivadas após merge — D6 e prática dos PRs #456/#457
- **Cronograma**: datas da Frente B (11/11 e 17/11/2026) são alvos do plano, não compromisso de execução (`proposal.md`)

<!-- GSD:project-end -->

<!-- GSD:stack-start source:codebase/STACK.md -->

## Technology Stack

## Languages

- Python 3.12 - All application, CLI, retrieval, enrichment, evaluation, and script code (`main.py`, `src/`, `scripts/`, `tests/`). CI pins Python `3.12` in `.github/workflows/tests.yml`.
- Markdown / CSV - Corpus and evaluation data (`data/raw/testes-rag.csv`, `data/eval/`, `testes-rag.csv` at repo root).
- Cypher - Neo4j graph queries built in `src/retrieval/cypher.py`, `src/retrieval/cypher_agent/queries.py`, and `src/semantic/`.

## Runtime

- CPython 3.12 (per CI). No `.python-version`, `pyproject.toml`, `setup.py`, or Dockerfile is present.
- Entry point: `python main.py` with subcommands (`migrate`, `repopulate`, `embeddings`, `enrich`, `semantic`, `status`, and the default Gradio UI launch) defined in `main.py`.
- pip, driven by `requirements.txt` (unpinned lower bounds, except `neo4j-graphrag==1.19.*`).
- Lockfile: missing. No `requirements.lock`, `poetry.lock`, or `uv.lock` is tracked. Builds resolve to the latest compatible versions at install time.

## Frameworks

- `neo4j` (>=5.0) - Official Neo4j Python driver. Used directly in `src/legia_graphrag.py` (connection pool: `max_connection_pool_size=50`), `main.py`, `src/enrich/cli.py`, `src/semantic/cli.py`.
- `neo4j-graphrag` (==1.19.*) - GraphRAG building blocks: `SimpleKGPipeline`, `VectorRetriever`, `GraphRAG`, `HybridRetriever`, `create_vector_index`, and `Embedder`/`LLM` base classes. Imported in `src/legia_graphrag.py`, `src/retrieval/hybrid.py`, `src/embedder.py`, `src/prompts/__init__.py`.
- `langgraph` (>=0.2.0) - Stateful multi-agent orchestration for the Cypher agent (`src/retrieval/cypher_agent/agent.py`).
- `langchain` / `langchain-core` / `langchain-openai` (>=0.3.0) - Message types and the OpenAI-compatible chat model wrapper (`langchain_core` imported in `src/legia_graphrag.py`, `src/prompts/`, `src/retrieval/`).
- `langchain-community` (>=0.3.0) - Text splitters and document loaders.
- `gradio` (>=6.7.0) - Web UI served by `main.py` (`demo.launch(server_port=..., share=..., auth=...)`) and built in `src/ui.py`.
- `opensearch-py` (>=2.0) - OpenSearch client, `src/migrate_opensearch/opensearch_client.py` (imported as `opensearchpy`).
- `pytest` - Test runner. Installed ad hoc in CI (`pip install pytest`), not listed in `requirements.txt`. Command: `PYTHONPATH=src python -m pytest tests/ -q` (`.github/workflows/tests.yml`).
- `unittest` - Standard-library test base class used by many test modules in `tests/`.
- No build tool. Run scripts directly with `python`.
- `dependabot` - Dependency update bot configured in `.github/dependabot.yml`.

## Key Dependencies

- `neo4j-graphrag==1.19.*` - Pinned minor version; the whole retrieval and KG-build pipeline depends on its API. Note `src/llm_factory.py` documents that `neo4j_graphrag`'s `OpenAILLM` is incompatible with OpenAI SDK > 2.20, which is why `DirectLLM` bypasses it for OpenAI-compatible providers.
- `openai` (>=1.0) - Client for every OpenAI-compatible endpoint (OpenRouter, OpenAI, Inception, Maritaca, Cypher agent). Used by `src/llm_factory.py` (`DirectLLM`) and `src/retrieval/cypher_agent/agent.py`.
- `sentence-transformers` (>=2.2.0) and `scikit-learn` (>=1.3.0) - Local embedding and TF-IDF / similarity utilities (`src/enrich/keywords.py`, `src/semantic/similarity.py`).
- `numpy` (>=1.24) - Vector math for embeddings and similarity.
- `python-dotenv` (>=1.2.2) - Loads `.env` at startup (`from dotenv import ...` in `main.py`, `src/config.py` consumers).
- `matplotlib` (>=3.7) - Evaluation figures (`src/graph_analysis/visualize.py`, `src/evaluation/report.py`; figures under `data/eval/figures/`).
- `networkx` (>=3.0) - Graph analysis fallback when Neo4j GDS is unavailable (`src/graph_analysis/centrality.py`, `communities.py`, `topology.py`).
- `scipy` (>=1.10) and `pandas` (>=2.0) - Evaluation statistics and tabular reporting (`src/evaluation/`, `scripts/aggregate_paper_metrics.py`).
- `requests` - Direct HTTP calls (imported in the repo; used alongside `urllib`).
- `pydantic` - Imported in the codebase; not listed in `requirements.txt` (transitive via `langchain-core` / `gradio`).

## Configuration

- Configuration is read from environment variables, optionally loaded from a `.env` file via `python-dotenv`. Template: `.env.example` at repo root (exists; contents intentionally not reproduced here).
- Central config modules: `src/config.py` (dataclasses `LLMConfig`, `EmbeddingConfig`, `get_llm()`, `get_embeddings()`), `src/constants.py`, `src/retrieval/constants.py`, `src/migrate_opensearch/config.py`.
- Key env var groups (names only):
- `src/llm_factory.py` `LLMFactory._PROVIDERS` maps: `openrouter`, `openai` -> `OpenAILLM`; `inception`, `maritaca` -> `DirectLLM`; `anthropic` -> `AnthropicLLM`; `ollama` -> `OllamaLLM`.
- Default base URLs are in `src/llm_factory.py` (`DEFAULT_BASE_URLS`) and `src/config.py` (`LLM_BASE_URLS`).
- Embeddings: `src/embeddings_factory.py` supports `ollama`, `openrouter`, and `fake` (deterministic, for tests). `src/embedder.py` is the primary backend with LRU cache, `ThreadPoolExecutor`, and automatic Ollama -> OpenRouter fallback.
- No build configuration. Dependency intent lives in `requirements.txt`.
- Static analysis config: `.codacy/codacy.yaml`.
- Code review bot config: `.mira.yaml` (review tuning) and `.github/workflows/mira-review.yml` / `mira-push-review.yml`.

## Platform Requirements

- Python 3.12 with `pip install -r requirements.txt`.
- Reachable Neo4j instance (Graph Data Science plugin optional; `src/graph_analysis/` falls back to networkx) at `NEO4J_URI`.
- OpenSearch cluster for migration/hybrid retrieval (`OPENSEARCH_URI`, default `https://localhost:9200`).
- Either a local Ollama server (`http://localhost:11434`, default embedding and LLM path) or cloud API keys (OpenRouter and others).
- `sentence-transformers` may download model weights on first use.
- No deployment manifest is tracked (no Dockerfile, compose file, or IaC). The app runs as a local Gradio server (`python main.py --port ...`, optional `--share`) backed by external Neo4j and OpenSearch services.
- CI: GitHub Actions (`.github/workflows/tests.yml` on `ubuntu-latest`, Python 3.12).

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

## Naming Patterns

- Lowercase `snake_case.py` modules throughout `src/` and `scripts/` (e.g., `src/retrieval/hybrid.py`, `src/graph_ops_safety.py`, `scripts/run_retrieval_eval.py`).
- Packages are directories with an `__init__.py` that re-exports the public API (e.g., `src/retrieval/__init__.py`, `src/enrich/__init__.py`, `src/semantic/__init__.py`).
- CLI entry points are named `cli.py` inside a package (`src/enrich/cli.py`, `src/semantic/cli.py`) and run via `if __name__ == "__main__":`.
- Test files: `tests/test_<area>.py` (e.g., `tests/test_hybrid_retriever.py`, `tests/test_reranker_fallback.py`).
- `snake_case`. Module-private helpers are prefixed with a single underscore: `_vector_search` and `_should_use_agent` in `src/retrieval/hybrid.py`, `_is_canonical_id_format` in `src/enrich/norms.py`, `_get_env` in `src/config.py`.
- Public names used by other packages are exported through `__init__.py` `__all__`-style imports, not by renaming.
- `snake_case`. Module-level constants are `UPPER_SNAKE_CASE`: `HYBRID_RETRIEVER_BACKEND`, `FULLTEXT_INDEX_NAME` (`src/retrieval/hybrid.py`), `RELATION_WEIGHTS` (`src/constants.py`), `NORMA_TIPO_BOOST` (`src/retrieval/ranking.py`).
- Logger is always the module-level `logger = logging.getLogger(__name__)` (see `src/enrich/norms.py`, `src/retrieval/hybrid.py`, `src/retrieval/reranker.py`).
- Status/reason values that cross module boundaries are string constants, not enums: `BACKEND_ZEROENTROPY = "zeroentropy"`, `REASON_FALLBACK_FAILED = "cascata_falhou"` in `src/retrieval/reranker.py`; `STATUS_SEM_RESULTADOS`, `STATUS_ERRO_CONSULTA` in `src/retrieval/pipeline.py`.
- `PascalCase`: `LLMConfig`, `EmbeddingsConfig` (`src/config.py`), `CheckpointManager` (`src/checkpoint.py`), `RerankResult` (`src/retrieval/reranker.py`).
- Configuration objects are `@dataclass` with `from_env()` classmethods that read the environment (`src/config.py`).
- Exceptions end with `Error`: `LLMFactoryError(ValueError)` (`src/llm_factory.py`), `EmbeddingsFactoryError(ValueError)` (`src/embeddings_factory.py`), `RelationshipLossError(RuntimeError)` (`src/graph_ops_safety.py`).
- The codebase is bilingual by design and must stay consistent within each file. Domain terms are Portuguese: `norma`, `artigo`, `tema`, `orgao`, `resultado`, `classifica_resultado`, `preserva_chunk_id`, `valor_normativo`. Generic technical terms are English: `driver`, `session`, `chunk`, `embedding`, `reranker`.
- Docstrings and log/user messages are written in Portuguese (e.g., `"Erro ao executar query Cypher"` in `src/retrieval/cypher.py`). Write new docstrings and log lines in Portuguese to match the surrounding module.
- Accents are generally omitted in identifiers and in some docstrings (`funcao`, `recuperacao`, `Configuracao`), but present in others (`configuração` in `src/config.py`). Match the file you are editing.

## Code Style

- No formatter configuration is committed (no `pyproject.toml`, `setup.cfg`, `.flake8`, `.pre-commit-config.yaml`, or `ruff`/`black` settings found).
- Follow the existing style: 4-space indentation, double quotes for strings, trailing commas in multi-line literals, and lines generally wrapped near 100 characters (a few files exceed this).
- No linter config in the repo. `.codacy/codacy.yaml` exists for Codacy analysis, and `.mira.yaml` configures the Mira AI review bot in CI (`.github/workflows/mira-review.yml`, `.github/workflows/mira-push-review.yml`).
- Suppress intentional import-order or unused-import warnings inline with `# noqa:` markers, e.g., `from src.retrieval import (  # noqa: E402` in `tests/test_hybrid_retriever.py` and `from neo4j_graphrag.retrievers import (  # noqa: F401` in `src/retrieval/hybrid.py`.
- Widely used (about 52 source files contain `->` return annotations).
- Two styles coexist. Prefer the modern form in new code, as used in `src/config.py`, `src/retrieval/reranker.py`, and `src/enrich/norms.py`:
- Older modules use `typing` generics (`Dict`, `List`, `Optional`, `Tuple`), e.g., `src/retrieval/hybrid.py`. Do not mass-rewrite these; match the module you are editing.
- `from __future__ import annotations` appears in 16 source files; add it when using `X | None` syntax in a module that must support older runtimes.

## Import Organization

- No path aliases. Code is run with `src/` on the import path: `PYTHONPATH=src` (see `.github/workflows/tests.yml`).
- Two import roots coexist and must be respected:
- Use relative imports (`from .module import ...`) only within a package, as in `src/retrieval/hybrid.py`.
- Packages expose their public surface via `__init__.py`. Import from the package, not from the private submodule, when the name is exported: `from src.retrieval import hybrid_retrieve, rerank_hybrid` (`tests/test_hybrid_retriever.py`).
- Internal helpers (underscore-prefixed) are imported from the submodule directly, e.g., `from src.retrieval.ranking import _merge_chunks` in tests.

## Error Handling

- Retrieval adapters must not convert an exception into an empty result silently. The contract (documented in `src/retrieval/hybrid.py` `_vector_search`) is: log the failure, return `None` as a distinct "failed" marker, and let the caller record `falhou`. An empty list means "search completed with no hits."
- Database helpers log with `logger.exception(...)` and return a safe default (`return []` in `src/retrieval/cypher.py`).
- Configuration parsing never raises on bad input. `_get_env_int` and `_get_env_float` in `src/config.py` return the default on empty or malformed values.
- Factories and validators raise typed errors for invalid configuration: `raise LLMFactoryError(...)` (`src/llm_factory.py`), `raise ValueError(...)` (`src/constants.py` lines ~120 and ~143), `raise RuntimeError(...)` (`src/embedder.py`).
- Data-integrity guards raise domain exceptions that callers must not swallow: `RelationshipLossError` in `src/graph_ops_safety.py`.
- Private provider errors are local classes: `class _ProviderError(Exception)` in `src/retrieval/reranker.py` is used to drive a retry/fallback cascade and never escapes the module.
- `except Exception:` is common (about 85 occurrences). Use it only at a boundary that logs and returns a documented fallback. Do not add bare `except:`.
- Log messages in retrieval code deliberately exclude queries, documents, request bodies, and API keys (see the contract header in `src/retrieval/reranker.py` and `tests/test_reranker_fallback.py`). Keep this rule for new code.

## Logging

- Use `logger.exception(...)` inside `except` blocks to keep the traceback.
- Use `logger.info` for completed-stage milestones, `logger.debug` for expected configuration absence (`CONFIGURATION_REASONS` in `src/retrieval/reranker.py` is logged at DEBUG, not as an anomaly).
- `print(...)` (about 21 files) is used in CLI scripts, `scripts/`, and `src/checkpoint.py` docstring examples. Do not use `print` for diagnostics in library modules under `src/retrieval/`, `src/enrich/`, or `src/semantic/` (use `logger`).
- Log with %-style arguments, not f-strings, when the call is on a hot path: `log.info("reranking aplicado pelo backend %s", resultado.backend)`.

## Comments

- Section banners using `# ====` blocks separate major concerns in long modules (`src/retrieval/hybrid.py`, `src/retrieval/reranker.py`).
- Comments explain *why* and reference the design decision or spec (e.g., `design D1 / spec hybrid-retrieval`, `Fix 6`, `APPLY-FIX-A` in tests). Preserve these references when editing.
- Explain constants with a short Portuguese comment on the line above (`# Índice full-text de chunks no server real ...`).
- Module docstring is standard: purpose, then a `Uso:` example block (see `src/config.py`, `src/checkpoint.py`, `src/retrieval/reranker.py`).
- Function docstrings in Portuguese, using Google-style `Args:` / `Returns:` sections for public functions (see `_vector_search` in `src/retrieval/hybrid.py`, `src/retrieval/reranker.py`). Small helpers use a single-line docstring.

## Function Design

- Keyword arguments for optional or tuning values (`top_k: int`, `alpha`, `beta`); pass `driver` and config explicitly rather than reading globals in new functions.
- Configuration is read from the environment at construction time through `from_env()` or a `get_*_config()` function (`src/config.py`), not at import time, except for a few module-level `os.getenv` constants (`HYBRID_RETRIEVER_BACKEND` in `src/retrieval/hybrid.py`). Avoid adding more import-time env reads; tests then need to patch `os.environ` before import.
- Result objects are dataclasses (`RerankResult` in `src/retrieval/reranker.py`) rather than tuples. Use `None` to mean "failed" and `[]` to mean "succeeded with no results" where that distinction matters (see the Error Handling section).
- Status payloads are dicts with string status constants (`src/retrieval/pipeline.py`).

## Module Design

## Where New Code Follows These Conventions

- New retrieval backend or adapter: follow the failure contract in `src/retrieval/hybrid.py` (`None` on failure), add a test in the style of `tests/test_retrieval_failure_contract.py`.
- New configuration value: add a `_get_env*` read in `src/config.py` with a safe default; do not raise on bad env input.
- New CLI: put it in `<package>/cli.py` with an `if __name__ == "__main__":` guard, logging through `logger`.

<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

## System Overview

```text

```

## Pattern Overview

- Command-driven CLI: `main.py` builds an `argparse` parser in `build_parser()` and dispatches each subcommand via `args.func(args)`. Subcommands (`migrate`, `repopulate`, `enrich`, `semantic`, `embeddings`, `query`, `ui`, `status`, `clear`) are implemented as `cmd_*` functions in `main.py`.
- Heavy imports are deferred: each `cmd_*` function imports its `src/` module inside the function body (e.g. `from src.ui import build_ui` in `cmd_ui`, `from src.legia_graphrag import query_with_agent` in `cmd_query`). Keep this pattern when adding commands so `python main.py status` does not load Gradio or LangGraph.
- Idempotent, checkpointed ingestion: `src/checkpoint.py` (`CheckpointManager`) records progress so stages can resume; `main.py` wires it through `_setup_checkpoint_and_early_exit`.
- Destructive-operation guard: writes that can delete relationships go through `src/graph_ops_safety.py` (`destructive_guard`, `RelationshipLossError`), which compares relationship counts before and after.
- Provider abstraction: LLM, keyword LLM, and embeddings are built only through factories (`src/llm_factory.py`, `src/embeddings_factory.py`) and config accessors in `src/config.py` (`get_llm`, `get_keyword_llm`, `get_embeddings`). Callers never instantiate provider SDK clients directly.
- Environment-driven configuration: secrets and endpoints come from env vars via `src/constants.py::require_env` and `src/config.py::_get_env*`. Retrieval defaults (α/β weights, backend selection `HYBRID_RETRIEVER_BACKEND`) are also env-driven.

## Layers

- Purpose: Parse commands, start the Gradio UI, drive batch scripts.
- Location: `main.py`, `src/ui.py`, `scripts/`
- Contains: `cmd_*` handlers, Gradio `build_ui` / `respond` / `clear_conversation`, one-off scripts and eval runners.
- Depends on: `src/legia_graphrag.py`, `src/retrieval/pipeline.py`, `src/rate_limiter.py`, `src/checkpoint.py`, ingestion packages.
- Used by: End users (CLI, browser), evaluation runs.
- Purpose: Single public entry for answering questions, hiding Neo4j driver, OpenRouter setup, and vector-index creation.
- Location: `src/legia_graphrag.py`
- Contains: `get_neo4j_driver`, `setup_vector_index`, `query_hybrid_graphrag`, `query_graph_graphrag`, `query_neo4j_graphrag`, `query_with_agent`, `main_hybrid`. Also `ChatMessage` TypedDict and the `sanitize_query` re-exports.
- Depends on: `src/retrieval/pipeline.py`, `src/retrieval/agent.py`, `src/config.py`, `src/utils/sanitize.py`.
- Used by: `main.py::cmd_query`, `src/ui.py`.
- Note: this module runs side effects at import time (loads `.env` with `load_dotenv()` and reads `NEO4J_PASSWORD` / `OPENROUTER_API_KEY` via `require_env`). Import it only when the command needs the database or LLM.
- Purpose: Sanitize → extract entities → generate keywords → hybrid retrieval → format context → generate answer → validate.
- Location: `src/retrieval/pipeline.py`
- Contains: step factories `create_sanitize_step`, `create_keyword_generation_step`, `create_entity_extraction_step`, `create_hybrid_retrieval_step`, `create_graph_retrieval_step`, `create_format_context_step`, `create_generate_answer_step`, `create_validation_step`, `create_evidence_step`, `create_context_assembly_step`. Pipeline builders `create_hybrid_pipeline`, `create_hybrid_pipeline_with_validation`, `create_graph_pipeline`; runners `run_hybrid_pipeline`, `run_graph_pipeline`. Turn-level evidence payloads: `montar_payload_turno`, `extrair_payload_turno`, `montar_evidencias`.
- Depends on: `src/retrieval/hybrid.py`, `src/retrieval/entities.py`, `src/retrieval/ranking.py`, `src/retrieval/sources.py`, `src/prompts/`.
- Used by: `src/legia_graphrag.py::query_hybrid_graphrag`, `src/ui.py`.
- Purpose: Optional multi-step LangGraph workflow (ADR-006 in `docs/adrs/`), used when entities look unstructured.
- Location: `src/retrieval/agent.py`, `src/retrieval/cypher_agent/`
- Contains: `RetrievalState` (TypedDict), nodes `decompose_query_node`, `classify_query_node`, `retrieve_node`, `retrieve_parallel_node`, `evaluate_sufficiency_node`, `refine_query_node`, `format_context_node`, `generate_answer_node`, `validate_answer_node`, `synthesize_answer_node`; routers `route_after_decompose`, `route_after_synthesize`, `should_refine`, `should_regenerate`. `create_retrieval_agent()` builds the `StateGraph`; `run_retrieval_agent()` runs it.
- Depends on: `langgraph`, `src/retrieval/hybrid.py`, `src/retrieval/cypher_agent/`, `src/prompts/cypher_agent.py`.
- Used by: `src/legia_graphrag.py::query_with_agent`.
- Routing: `src/retrieval/hybrid.py::_should_use_agent` chooses the agent path based on entity structure (`_entities_are_structured`).
- Purpose: Vector search, Cypher graph search, ranking, dedupe, reranking.
- Location: `src/retrieval/hybrid.py` (`hybrid_retrieve`, `graph_retrieve`, `_vector_search`, `_get_graphrag_retriever`), `src/retrieval/cypher.py` (`execute_cypher_queries`, `execute_cypher`), `src/retrieval/ranking.py` (`rerank_hybrid`, `deduplicate_by_content`, `calculate_graph_score`, `normalize_min_max`), `src/retrieval/reranker.py` (`Reranker`, `ZeroEntropyReranker`, `CohereReranker`, `get_reranker`), `src/retrieval/chunks.py`, `src/retrieval/entities.py`, `src/retrieval/keywords/`.
- Constants: `src/retrieval/constants.py` (`DEFAULT_ALPHA`, `DEFAULT_BETA`); `src/constants.py` (`RELATION_WEIGHTS`).
- Depends on: Neo4j driver, `src/embedder.py` / `src/embeddings_factory.py`, `src/llm_factory.py`.
- Purpose: Build and enrich the graph.
- Location:
- Depends on: `src/checkpoint.py`, `src/graph_ops_safety.py`, `src/config.py`.
- Used by: `main.py` subcommands `migrate`, `repopulate`, `embeddings`, `enrich`, `semantic`.
- Purpose: Experimental harness for the paper (F1 vs α, modes vector-only / hybrid / graph-only), and graph topology stats.
- Location: `src/evaluation/` (`runner.py`, `harness.py`, `metrics.py`, `cache.py`, `report.py`), `src/graph_analysis/` (`topology.py`, `centrality.py`, `communities.py`, `corpus_stats.py`, `export.py`, `visualize.py`).
- Used by: `scripts/run_evaluation.py`, `scripts/analyze_graph.py`, `scripts/run_e2e_ablation.py`.
- Caching: `src/evaluation/cache.py` keys results by a SHA-256 of the run configuration, writing to `data/eval/results/`.
- `src/rate_limiter.py`: `get_query_limiter()` used by the UI before each query.
- `src/utils/sanitize.py`: `sanitize_query`, `wrap_query_with_boundaries`, prompt-injection patterns.
- `src/prompts/`: Prompt templates (`cypher_agent.py`).
- `src/constants.py`: env access (`require_env`), Neo4j identifier validation (`validate_neo4j_label`, `validate_neo4j_property`), relation weights.

## Data Flow

### Primary Request Path (CLI `query`, hybrid mode)

### Gradio Chat Path

### Agent Path

### Ingestion Path

- Query state: per-call dicts (`graph_metadata`, `RetrievalState`). Chat state lives in Gradio session state.
- Ingestion state: checkpoint files managed by `src/checkpoint.py`.
- Global singletons: the Neo4j driver (`get_neo4j_driver` in `src/legia_graphrag.py`, with `atexit` cleanup via `close_neo4j_driver`), the reranker (`get_reranker` / `reset_reranker` in `src/retrieval/reranker.py`), and the query rate limiter (`get_query_limiter`). Config caches are cleared by `src/config.py::clear_caches`.

## Key Abstractions

- Purpose: Each stage of the online flow is a LangChain-style `Runnable` built by a `create_*_step` factory.
- Examples: `src/retrieval/pipeline.py` (`_CustomRunnable` base at line 38, factories at lines 83–1011).
- Pattern: Factory function returns a runnable; the pipeline builder composes them in order.
- Purpose: Declares which retrieval backends are active for a request (vector, graph, or both).
- Examples: `src/retrieval/sources.py`; resolved in `src/retrieval/hybrid.py::_resolve_search_config` and `_resolve_use_graph`.
- Pattern: Normalized input object shared by UI, facade, and pipeline.
- Purpose: Reorder merged candidates with an external reranker, with fallback.
- Examples: `src/retrieval/reranker.py` (`ZeroEntropyReranker`, `CohereReranker`, wrapper `Reranker`). `docs/reranker.md` documents retry and fallback policy.
- Pattern: Provider classes wrapped by one `Reranker` with env-driven settings (`_env_*` helpers).
- Purpose: Typed settings for LLM and embedding providers.
- Examples: `src/config.py` (`LLMConfig` line 57, `EmbeddingsConfig` line 102).
- Pattern: Read env once via `get_llm_config()` / `get_embeddings_config()`, then build the client through `get_llm()` / `get_embeddings()`.
- Purpose: Resume long ingestion jobs and avoid repeating completed work.
- Examples: `src/checkpoint.py`.
- Pattern: Named checkpoints per stage, created via `_setup_checkpoint_and_early_exit` in `main.py`.
- Purpose: Structured evidence returned with each answer (identity, score, trecho) for the UI and evaluation.
- Examples: `src/retrieval/pipeline.py` (`_identidade_da_evidencia`, `_score_da_evidencia`, `montar_payload_turno`, `extrair_payload_turno`).

## Entry Points

- Location: `main.py` (`main()` near line 1207; `if __name__ == "__main__"` at line 1220).
- Triggers: `python main.py <subcommand>`.
- Responsibilities: Parse subcommands via `build_parser()`; dispatch to `cmd_*`. Subcommands: `migrate`, `repopulate`, `enrich`, `semantic`, `embeddings`, `query`, `ui`, `status`, `clear`.
- Location: `src/ui.py` (`build_ui` at line 450, `respond` at line 354).
- Triggers: `python main.py ui`.
- Responsibilities: Chat interface, auth, rate limiting, evidence display.
- Location: `scripts/*.py` (e.g. `scripts/run_evaluation.py`, `scripts/analyze_graph.py`, `scripts/smoke_e2e.py`) and `scripts/utils/*.py` (Neo4j maintenance: `clear_neo4j.py`, `recreate_neo4j_db.py`, `check_schema.py`).
- Triggers: Manual invocation; `scripts/launch_e2e_ablation.py` launches long ablation runs.
- `src/enrich/cli.py::main` and `src/semantic/cli.py::main` take argparse namespaces, so they can be run standalone or via `main.py`.

## Architectural Constraints

- **Threading:** Gradio serves requests from its worker threads. `src/legia_graphrag.py` imports `threading` and guards shared driver and reranker state; the reranker and driver are process-wide singletons.
- **Global state:** `src/legia_graphrag.py` (module-level `NEO4J_URI`, `NEO4J_PASSWORD`, `VECTOR_INDEX_NAME`, driver singleton); `src/retrieval/reranker.py` (`get_reranker` singleton); `src/config.py` (cached configs cleared by `clear_caches`); `src/rate_limiter.py` (query limiter singleton).
- **Import-time side effects:** `src/legia_graphrag.py` calls `load_dotenv()` and `require_env(...)` at import. Importing it without the env set fails fast by design.
- **Circular imports:** No cycle was confirmed in this analysis. `src/legia_graphrag.py` imports `src/retrieval/*` lazily inside its query functions (e.g. line ~651, ~809), so keep new imports of retrieval modules inside functions when they would otherwise create a cycle.
- **Language mix:** Identifiers and public function names mix Portuguese and English (`montar_evidencias`, `query_hybrid_graphrag`). Match the surrounding module.

## Anti-Patterns

### Interpolated Neo4j labels without validation

### Top-level imports of heavy modules in `main.py`

### Destructive writes without `destructive_guard`

## Error Handling

- Missing env vars raise from `require_env` in `src/constants.py` at startup.
- Reranker transient failures are retried with `_post_with_retry` and then fall back to the next provider (`src/retrieval/reranker.py`, `_ProviderError`).
- Failed retrieval is represented by the sentinel `RESULTADO_FALHOU` (`src/retrieval/entities.py`, imported by `src/retrieval/pipeline.py`); the UI renders empty-result answers through `src/ui.py::_e_texto_de_ausencia` and `_resposta_para_exibir`.
- Answers failing validation are regenerated via `_invoke_regeneration` (`src/retrieval/pipeline.py`, called from the validating pipeline around line 1237).
- Query errors shown in the UI are mapped by `src/ui.py::_handle_error_response`.

## Cross-Cutting Concerns

<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-fast` for a trivial task inline, with no subagents and no PLAN.md
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
