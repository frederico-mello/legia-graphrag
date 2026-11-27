---
last_mapped_commit: ffd3aefd9669be9d88dd198c9b2852a14c161b54
last_mapped_at: 2026-11-27
---
# Codebase Structure

**Analysis Date:** 2026-11-27

## Directory Layout

```
legia-graphrag/
├── main.py                 # CLI dispatcher (argparse, cmd_* handlers)
├── src/                    # Application package (retrieval, ingestion, UI, config)
│   ├── retrieval/          # Online Q&A: pipeline, agent, hybrid/graph search, ranking
│   │   ├── cypher_agent/   # Cypher generation agent (tools, queries)
│   │   └── keywords/       # Keyword generation for retrieval
│   ├── enrich/             # Graph enrichment (articles, norms, themes, keywords, embeddings)
│   ├── semantic/           # Semantic relationships (MENTIONS, SIMILAR_TO, DISCUTE_SOBRE, ...)
│   ├── migrate_opensearch/ # OpenSearch -> Neo4j migration client and stats
│   ├── evaluation/         # Experimental harness (runner, metrics, cache, report)
│   ├── graph_analysis/     # Topology, centrality, communities, corpus stats, export
│   ├── prompts/            # Prompt templates (cypher_agent.py)
│   └── utils/              # sanitize.py (query sanitization)
├── scripts/                # Runnable tools (eval, migration, probes, reports)
│   └── utils/              # Neo4j maintenance and checks (wipe, clear, check_*)
├── tests/                  # pytest suite (test_*.py), flat layout
├── docs/                   # Architecture, schema, ADRs, guides, paper, presentation
│   ├── adrs/               # ADR-001 .. ADR-007
│   ├── guia-leigo/         # Plain-language reader's guide
│   ├── paper/              # Paper drafts
│   ├── presentation/       # Slides in progress
│   └── examples/           # Example material
├── openspec/               # OpenSpec change proposals (changes/, archive/)
├── data/                   # Dataset and evaluation artifacts
│   ├── eval/               # results/, figures/, graph reports (committed)
│   └── eval/raw/           # Raw eval inputs (gitkeep only in checkout)
├── graphify-out/           # Generated knowledge graph (graph.json, GRAPH_REPORT.md)
├── .github/workflows/      # tests.yml, mira-review.yml, mira-push-review.yml
├── .opencode/              # OpenCode commands, skills, and plugin for OpenSpec
├── .claude/                # Claude Code local settings
├── .codacy/                # Codacy CLI config
├── .task_orchestrator/     # Local SQLite task DB (db, -shm, -wal)
├── .planning/              # GSD planning artifacts (codebase/ docs live here)
├── requirements.txt        # Python dependencies
├── .env.example            # Required environment variable template
├── testes-rag.csv          # Annotated question dataset (root copy)
└── README.md
```

## Directory Purposes

**`src/` (top-level modules):**
- Purpose: Shared core used by `main.py`, the UI, and scripts.
- Contains: `legia_graphrag.py` (public query facade, 835 lines), `embedder.py` (embedding generation, 774 lines), `ui.py` (Gradio app, 582 lines), `config.py` (LLM/embedding config), `llm_factory.py`, `embeddings_factory.py`, `checkpoint.py`, `constants.py`, `graph_ops_safety.py`, `rate_limiter.py`.
- Key files: `src/legia_graphrag.py`, `src/config.py`, `src/constants.py`.

**`src/retrieval/`:**
- Purpose: Everything that answers a question online.
- Contains: `pipeline.py` (linear pipeline, ~1400 lines), `agent.py` (LangGraph agent), `hybrid.py` (vector + graph candidates), `cypher.py`, `ranking.py`, `reranker.py`, `chunks.py`, `entities.py`, `sources.py`, `constants.py`.
- Subpackages: `cypher_agent/` (`agent.py`, `queries.py`, `tools.py`, `__init__.py`), `keywords/` (`generator.py`, `__init__.py`).
- Public API: `src/retrieval/__init__.py` re-exports `create_retrieval_agent`, `run_retrieval_agent`, `extract_chunks_from_graph`, `execute_cypher`, `execute_cypher_queries`, entity helpers, `hybrid_retrieve` / `graph_retrieve`, and ranking helpers.

**`src/enrich/`:**
- Purpose: Add properties and nodes to the graph after migration.
- Contains: one module per enrichment concern (`articles.py`, `norms.py`, `themes.py`, `keywords.py`, `embeddings.py`, `constraints.py`, `patterns.py`, `site_news.py`, `progress.py`) plus `cli.py`.

**`src/semantic/`:**
- Purpose: Create semantic relationships between nodes.
- Contains: `mentions.py`, `similarity.py`, `regulamenta.py`, `discute.py`, `verify.py`, `cli.py`.

**`src/migrate_opensearch/`:**
- Purpose: Read from OpenSearch and write to Neo4j.
- Contains: `opensearch_client.py`, `config.py`, `stats.py`.

**`src/evaluation/`:**
- Purpose: Run and score the experiments reported in the paper.
- Contains: `runner.py`, `harness.py`, `metrics.py`, `cache.py`, `report.py`.

**`src/graph_analysis/`:**
- Purpose: Analyze the graph structure.
- Contains: `topology.py`, `centrality.py`, `communities.py`, `corpus_stats.py`, `export.py`, `visualize.py`.

**`scripts/`:**
- Purpose: Operational and experimental commands, usually run by hand.
- Contains: evaluation drivers (`run_evaluation.py`, `run_e2e_ablation.py`, `launch_e2e_ablation.py`, `run_retrieval_eval.py`, `aggregate_paper_metrics.py`, `build_paper_bundle.py`), graph tools (`analyze_graph.py`, `generate_graph_report.py`, `analyze_integrity.py`, `create_*`, `force_create_*`), migration and rebuild (`migrate_opensearch_to_neo4j.py`, `migrate_opensearch_chunks.py`, `repopulate_normas.py`, `create_vector_index.py`, `create_fulltext_indexes.py`), probes and diagnostics (`probe_*.py`, `diagnose_unparsed.py`, `quick_probe.py`, `smoke_*.py`).
- Subdirectory `scripts/utils/`: Neo4j maintenance (`wipe_neo4j.py`, `clear_neo4j.py`, `recreate_neo4j_db.py`, `check_*.py`, `probe_gds.py`).

**`tests/`:**
- Purpose: Unit and contract tests.
- Naming: `test_<area>.py`, flat layout, no per-feature subfolders. Examples: `tests/test_hybrid_retriever.py`, `tests/test_reranker_fallback.py`, `tests/test_retrieval_failure_contract.py`, `tests/test_llm_factory.py`, `tests/test_ui.py`.

**`docs/`:**
- Purpose: Human documentation.
- Key files: `docs/architecture.md` (high-level diagram), `docs/graph-schema.md` (Neo4j schema), `docs/reranker.md`, `docs/graph-ops-safety.md`, `docs/corpus-statistics.md`, `docs/implementation-guide.md`, `docs/implementation-log.md`.

**`openspec/`:**
- Purpose: Change proposals for the OpenSpec workflow (`.opencode/commands/opsx-*.md` drive it).
- Contains: `openspec/changes/` (active) and `openspec/changes/archive/` (dated folders such as `2026-09-24-graphrag-performance-overhaul/`).

**`data/`:**
- Purpose: Evaluation inputs and outputs.
- Contains: `data/eval/results/` (one JSON per run, named by a 16-hex hash), `data/eval/figures/` (PNG charts), and `data/eval/*.md` reports such as `graph_analysis_report.md` and `graph_integrity.md`.
- Generated: Yes (results, figures). Committed: Yes in this checkout.

**`graphify-out/`:**
- Purpose: Persistent knowledge graph of the repo.
- Contains: `graph.json`, `graph.html`, `GRAPH_REPORT.md`, `manifest.json`, `cost.json`, `cache/`.
- Generated: Yes. Committed: Yes in this checkout.

**`.planning/`:**
- Purpose: GSD workflow state. `.planning/codebase/` holds these mapping documents.
- Generated: Yes. Committed: depends on the orchestrator's git policy.

## Key File Locations

**Entry Points:**
- `main.py`: CLI dispatcher (`main()`).
- `src/ui.py`: Gradio app (`build_ui`).
- `src/legia_graphrag.py`: Library entry for queries (`query_hybrid_graphrag`, `query_graph_graphrag`, `query_with_agent`).
- `src/enrich/cli.py`, `src/semantic/cli.py`: Module CLIs.

**Configuration:**
- `.env.example`: Template for required variables (`NEO4J_*`, `OPENROUTER_API_KEY`, `OLLAMA_BASE_URL`, `HYBRID_RETRIEVER_BACKEND`, `VECTOR_INDEX_NAME`, Gradio auth).
- `src/config.py`: Typed LLM and embedding settings.
- `src/constants.py`: `require_env`, Neo4j identifier validators, `RELATION_WEIGHTS`.
- `src/retrieval/constants.py`: `DEFAULT_ALPHA`, `DEFAULT_BETA`.
- `requirements.txt`: Python dependencies.
- `.mira.yaml`: Mira review configuration.
- `.codacy/codacy.yaml`: Codacy configuration.
- `.github/dependabot.yml`: Dependency updates.

**Core Logic:**
- `src/retrieval/pipeline.py`: Linear hybrid pipeline and validation.
- `src/retrieval/agent.py`: LangGraph agent.
- `src/retrieval/hybrid.py`: Vector and graph candidate generation.
- `src/retrieval/ranking.py`: Score merging and dedupe.
- `src/retrieval/reranker.py`: External rerankers.
- `src/embedder.py`: Embedding generation.
- `src/graph_ops_safety.py`: Relationship-loss guard.

**Testing:**
- `tests/`: All tests. Run from the repo root so `src` imports resolve.
- `.github/workflows/tests.yml`: CI test workflow.

## Naming Conventions

**Files:**
- Python modules: `snake_case.py`, e.g. `hybrid_retrieve` is defined in `src/retrieval/hybrid.py`.
- Test files: `test_<area>.py` in `tests/`.
- Scripts: verb-first names, e.g. `run_evaluation.py`, `build_norma_lookup.py`, `create_semantic_relationships.py`; probes use `probe_*.py`, checks use `check_*.py`.
- Diagnostics: `diagnose_*.py`, `show_*.py`.
- ADRs: `docs/adrs/ADR-00N-<slug>.md`.
- OpenSpec changes: `openspec/changes/archive/YYYY-MM-DD-<slug>/`.

**Directories:**
- Package directories are lowercase with underscores (`migrate_opensearch`, `graph_analysis`, `cypher_agent`).
- Every `src/` package has an `__init__.py`; `tests/` and `scripts/` have one too.

**Identifiers:**
- Portuguese and English are mixed. Domain terms stay in Portuguese (`norma`, `artigo`, `tema`, `montar_evidencias`, `RESULTADO_FALHOU`). Framework-facing names are in English (`create_*_step`, `run_*_pipeline`).
- Neo4j labels and relationship types are uppercase (`REGULAMENTA`, `ALTERA`, `DISCUTE_SOBRE`, `MENTIONS`, `SIMILAR_TO`).

## Where to Add New Code

**New online retrieval step or stage:**
- Implementation: `src/retrieval/pipeline.py` as a `create_*_step` factory, wired into `create_hybrid_pipeline` (or `create_graph_pipeline`). Add the agent node in `src/retrieval/agent.py` only if it needs the agent's routing.
- Tests: `tests/test_<area>.py` (follow `tests/test_retrieval_failure_contract.py` for failure contracts).

**New search backend or ranking rule:**
- Implementation: `src/retrieval/hybrid.py` (candidates) or `src/retrieval/ranking.py` (scoring). Add settings to `src/retrieval/constants.py` and read them via env with the defaults pattern used in `src/retrieval/reranker.py`.
- Tests: `tests/test_hybrid_retriever.py` or `tests/test_hybrid_backends_contract.py`.

**New reranker provider:**
- Implementation: a class in `src/retrieval/reranker.py` alongside `ZeroEntropyReranker` / `CohereReranker`, wired through `Reranker` and `get_reranker`.
- Tests: `tests/test_reranker_fallback.py`.

**New LLM or embedding provider:**
- Implementation: `src/llm_factory.py` / `src/embeddings_factory.py`, plus config in `src/config.py`.
- Tests: `tests/test_llm_factory.py`, `tests/test_embedder_config.py`.

**New enrichment or semantic relationship:**
- Implementation: a new module in `src/enrich/` or `src/semantic/`, registered in that package's `cli.py`. Expose the step to users via a new `add_parser` in `main.py` only if it must run from `python main.py`.
- Tests: new `tests/test_<name>.py`.

**New CLI subcommand:**
- Implementation: a `cmd_<name>(args)` in `main.py`, its parser in `build_parser()`, with the module import inside the handler.

**New evaluation or analysis script:**
- Implementation: `scripts/<verb>_<noun>.py`. Shared logic goes in `src/evaluation/` or `src/graph_analysis/`, not in the script.
- Tests: `tests/test_evaluation_metrics.py`, `tests/test_corpus_stats.py` as models.

**New Neo4j maintenance tool:**
- Implementation: `scripts/utils/`. Wrap destructive operations in `destructive_guard` from `src/graph_ops_safety.py`.

**New UI feature:**
- Implementation: `src/ui.py`. Keep query calls going through `_dispatch_query`.
- Tests: `tests/test_ui.py`.

**Shared helpers:**
- Query sanitization and text utilities: `src/utils/`.
- Env and Neo4j identifier helpers: `src/constants.py`.
- Prompt text: `src/prompts/`.

## Special Directories

**`data/eval/results/`:**
- Purpose: One JSON result per evaluation run, keyed by a SHA-256 config hash (cache).
- Generated: Yes.
- Committed: Yes in this checkout.

**`data/eval/raw/`:**
- Purpose: Raw evaluation inputs.
- Generated: No.
- Committed: Only the `.gitkeep` placeholder is tracked. The README notes that `data/eval/compare_d5/cutover_verdict.json` (cited by the archived D5 design) is not versioned in this checkout.

**`graphify-out/`:**
- Purpose: Knowledge graph artifacts.
- Generated: Yes.
- Committed: Yes in this checkout.

**`.task_orchestrator/`:**
- Purpose: Local SQLite task database and WAL files.
- Generated: Yes.
- Committed: Yes in this checkout. Treat as runtime state.

**`__pycache__/`:**
- Purpose: Python bytecode.
- Generated: Yes.
- Committed: No (ignored by `.gitignore`).

---

*Structure analysis: 2026-11-27*
