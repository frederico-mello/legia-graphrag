---
last_mapped_commit: 7e882af
last_mapped_at: 2026-11-28
---
# Codebase Structure

**Analysis Date:** 2026-11-28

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
│   ├── normative_cluster/  # Isolated normative audit/text/graph comparison pipeline
│   │   └── congelado/     # Historical v1 and active v2 rule copies
│   ├── graph_analysis/     # Topology, centrality, communities, corpus stats, export
│   ├── prompts/            # Prompt templates (cypher_agent.py)
│   └── utils/              # sanitize.py (query sanitization)
├── scripts/                # Runnable tools (eval, migration, probes, reports)
│   └── utils/              # Neo4j maintenance and checks (wipe, clear, check_*)
├── tests/                  # pytest test_*.py plus nested synthetic fixtures
│   └── fixtures/           # Emission and structural pilot fixture inputs
├── docs/                   # Architecture, schema, ADRs, guides, paper, presentation
│   ├── adrs/               # ADR-001 .. ADR-007
│   ├── ops/                # D3, Avell operational gates, Front B hibernation, Mira suspension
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
- Fixture-only structural stack: `src/evaluation/structural_inputs.py` (frozen inputs/access gate), `src/evaluation/structural_retrieval.py` (paired in-memory replay), `src/evaluation/structural_study.py` (cohort/pilot/report), `src/evaluation/structural_pilot_bundle.py` (receipt-backed importer/evidence) and `src/evaluation/structural_pilot_rehearsal.py` (fixture capture/admission/rehearsal).
- Stage 2 (RQ2/MOD-02): `src/evaluation/structural_stage2.py` (preregistered controls, B-11 regime and report over `structural_study.describe`); `structural_inputs.py` also pins the preregistration hash and loads the supplementary cohort `data/raw/testes-rag-tema-11.csv`. Contract: `openspec/changes/stage2-controlled-retrieval-ablation/`.
- Do not place authenticated Stage 1 L1 ingestion behind these synthetic readers or equate question-based replay with norm-based analysis; Stage 1 ingestion lives in `src/normative_cluster/entrada_l1.py` under `openspec/changes/stage1-normative-degradation/tasks.md`.

**`src/normative_cluster/`:**
- Purpose: Isolated normative study components, the synthetic operational chain and, since 2026-11-28, the offline Stage 1 diagnosis verified with signed fixtures. The empirical Stage 1 run (task 5.2) has not happened.
- Entry/configuration: `src/normative_cluster/__main__.py`, `src/normative_cluster/parametros.py`, `src/normative_cluster/versoes.py`.
- Snapshot/export: `src/normative_cluster/contrato.py`, `src/normative_cluster/exportacao.py`, `src/normative_cluster/exportacao_operacional.py`, `src/normative_cluster/diretorio.py`.
- Explicit read source/consent: `src/normative_cluster/acesso.py`, `src/normative_cluster/fontes_leitura.py`, `src/normative_cluster/autorizacao_tty.py`. Real export availability is not authorization under D3.
- Identity/text: `src/normative_cluster/auditoria.py`, `src/normative_cluster/identidade.py`, `src/normative_cluster/texto.py`.
- Relations/evidence: `src/normative_cluster/relacoes.py`, `src/normative_cluster/extrator.py`, `src/normative_cluster/detectores.py`, `src/normative_cluster/janelas.py`, `src/normative_cluster/tabela.py`, `src/normative_cluster/pares.py`, `src/normative_cluster/indicadores.py`.
- Analysis: `src/normative_cluster/grafo.py`, `src/normative_cluster/vetorizacao.py`, `src/normative_cluster/agrupamento.py`, `src/normative_cluster/comunidades.py`, `src/normative_cluster/comparacao.py`, `src/normative_cluster/caracterizacao.py`.
- Synthetic operators/readers: `src/normative_cluster/preparacao_relacoes.py`, `src/normative_cluster/viabilidade_local.py`, `src/normative_cluster/preparacao_vetores.py`, `src/normative_cluster/comparacao_operacional.py`, `src/normative_cluster/leitura_local.py`, `src/normative_cluster/leitor_preparacao.py`.
- Reproducibility: `src/normative_cluster/congelamento.py`, `src/normative_cluster/congelado/regras_v1.md`, `src/normative_cluster/congelado/regras_v2.md`, `src/normative_cluster/stopwords.py`, `src/normative_cluster/lexico.py`, `src/normative_cluster/lexico_busca.json`, `src/normative_cluster/lexico_verificacao.py`. Active v2 metadata is explicit in `congelamento.py`; preserve both frozen copies.
- Emission boundaries: `src/normative_cluster/emissao.py`, `src/normative_cluster/emissao_sintetica.py`, `src/normative_cluster/emissao_versionada.py`; validation/materialization is not automatic activation or authorization.
- Synthetic source: `src/normative_cluster/driver_sintetico.py`, `src/normative_cluster/retrato_sintetico.py`.
- Stage 1 offline diagnosis: `src/normative_cluster/stage1.py` (module CLI, bundle, replay comparison), `src/normative_cluster/entrada_l1.py` (GPG-authenticated L1 boundary), `src/normative_cluster/diagnostico_normativo.py` (analytic composition), `src/normative_cluster/validacao_retrato.py` (confined reads and snapshot validation shared with `leitura_local.py`).
- Exploratory RQ1 profile (convenience, not D3): `src/normative_cluster/backup_rq1.py`, `src/normative_cluster/materializar_rq1.py`, `src/normative_cluster/entrada_exploratoria.py`. Operator notes: `openspec/changes/stage1-normative-degradation/ensaio-exploratorio-rq1.md`.

**`src/graph_analysis/`:**
- Purpose: Analyze the graph structure.
- Contains: `topology.py`, `centrality.py`, `communities.py`, `corpus_stats.py`, `export.py`, `visualize.py`.

**`scripts/`:**
- Purpose: Operational and experimental commands, usually run by hand.
- Contains: evaluation drivers (`run_evaluation.py`, `run_e2e_ablation.py`, `launch_e2e_ablation.py`, `run_retrieval_eval.py`, `aggregate_paper_metrics.py`, `build_paper_bundle.py`), graph tools (`analyze_graph.py`, `generate_graph_report.py`, `analyze_integrity.py`, `create_*`, `force_create_*`), migration and rebuild (`migrate_opensearch_to_neo4j.py`, `migrate_opensearch_chunks.py`, `repopulate_normas.py`, `create_vector_index.py`, `create_fulltext_indexes.py`), probes and diagnostics (`probe_*.py`, `diagnose_unparsed.py`, `quick_probe.py`, `smoke_*.py`).
- Subdirectory `scripts/utils/`: Neo4j maintenance (`wipe_neo4j.py`, `clear_neo4j.py`, `recreate_neo4j_db.py`, `check_*.py`, `probe_gds.py`).

**`tests/`:**
- Purpose: Unit and contract tests.
- Naming: test modules use `test_<area>.py` at top level; reusable data lives in `tests/fixtures/`. Examples: `tests/test_hybrid_retriever.py`, `tests/test_reranker_fallback.py`, `tests/test_retrieval_failure_contract.py`, `tests/test_llm_factory.py`, `tests/test_ui.py`.
- Normative integration: `tests/test_normative_cluster_cadeia_cli_e2e.py`, `tests/test_normative_cluster_tabela.py`, `tests/test_normative_cluster_pares.py`; the `tests/test_normative_cluster_*.py` family follows package concerns.
- Stage 1: `tests/test_normative_cluster_stage1.py` (signed-fixture L1, refusals, integrated analysis, D5 limits, cross-process replay) and `tests/test_normative_cluster_rq1_exploratorio.py` (selective copy, exploratory profile, D3 refusal); shared helper `tests/stage1_l1_fixtures.py` (fictitious norms and a disposable GPG issuer).
- Structural contracts: `tests/test_structural_noise_inputs.py`, `tests/test_structural_noise_retrieval.py`, `tests/test_structural_noise_study.py`, `tests/test_structural_pilot_bundle.py`, `tests/test_structural_pilot_rehearsal.py`.
- Stage 2: `tests/test_structural_stage2_manifest.py` and `tests/test_structural_stage2_report.py`.
- Fixtures: `tests/fixtures/emissao_sintetica/X.md` and `tests/fixtures/emissao_sintetica/lexico.json`; `tests/fixtures/structural_pilot_bundle/bundle.json`, `content-vectors.json`, `origin.json`; `tests/fixtures/structural_pilot_rehearsal/scenarios.py`. These are synthetic evidence, not L1 authenticated empirical inputs.

**`docs/`:**
- Purpose: Human documentation.
- Key files: `docs/architecture.md` (high-level diagram), `docs/graph-schema.md` (Neo4j schema), `docs/reranker.md`, `docs/graph-ops-safety.md`, `docs/corpus-statistics.md`, `docs/implementation-guide.md`, `docs/implementation-log.md`.

**`openspec/`:**
- Purpose: Change proposals for the OpenSpec workflow (`.opencode/commands/opsx-*.md` drive it).
- Contains: `openspec/changes/` (active) and `openspec/changes/archive/` (dated folders such as `2026-09-24-graphrag-performance-overhaul/`).
- Active Stage 1 contract: `openspec/changes/stage1-normative-degradation/proposal.md`, `design.md`, `tasks.md`; tasks remain open, including authenticated L1 integration.
- Hibernated Front B: `openspec/changes/study-normative-text-communities/proposal.md`, `design.md`, `tasks.md`, `regras.md`. Hibernation does not delete reusable implementation or close empirical/human tasks.
- Dated archive includes `openspec/changes/archive/2026-11-27-study-structural-noise-legal-retrieval/`, `2026-11-27-prepare-structural-noise-pilot-bundle/`, `2026-11-27-add-materialized-structural-pilot-input/`, `2026-11-27-rehearse-structural-pilot-offline/`, `2026-11-27-consolidate-normative-study-main/`, `2026-11-27-fix-normative-suite-test-harness/`.
- Shared retrieval-evaluation contract: `openspec/specs/retrieval-evaluation/spec.md`.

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
- `.planning/PROJECT.md` owns scope/decisions; `.planning/REQUIREMENTS.md` owns requirement identifiers; `.planning/ROADMAP.md` owns phases; `.planning/STATE.md` owns continuity. `.planning/codebase/` is the implementation map, not a task-completion ledger.
- Stage 1 is norm-based and open; Front B is hibernated. Read these files alongside the actual local OpenSpec change, not as proof that every planning statement about file availability or completion is synchronized.

**`docs/ops/`:**
- Purpose: Operational authority/runbooks, confined to `docs/ops/README.md` in this checkout.
- D3 defines L0 → ephemeral RO/C2 → GPG-signed L1; section 2 records reversible Front B hibernation; section 3 records Mira suspension. Keep operational gates here rather than creating parallel blocking branches.

## Key File Locations

**Entry Points:**
- `src/normative_cluster/__main__.py`: `python -m src.normative_cluster`; exports and synthetic preparation/comparison commands.
- `src/normative_cluster/stage1.py`: `python -m src.normative_cluster.stage1`; `executar` (signed L1, profile `fixture` or `d3`), `executar-exploratorio` and `comparar` (replay check).
- `src/normative_cluster/backup_rq1.py` and `src/normative_cluster/materializar_rq1.py`: module CLIs of the exploratory RQ1 preparation, run by the researcher on a local backup copy.
- `src/evaluation/structural_pilot_rehearsal.py`: fixture-only offline producer/rehearsal module.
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

**Normative rule or analysis change:**
- Implementation: extend the corresponding module in `src/normative_cluster/`; preserve identity/evidence/graph contracts rather than duplicating them in operators.
- Tests: `tests/test_normative_cluster_*.py`; extend `tests/test_normative_cluster_cadeia_cli_e2e.py` for persisted CLI chain changes.
- Frozen rules are not ordinary editable configuration: preserve `src/normative_cluster/congelado/regras_v1.md`, `src/normative_cluster/congelado/regras_v2.md` and their guards.

**Authenticated Stage 1 integration:**
- Start from `openspec/changes/stage1-normative-degradation/design.md` and `tasks.md`. Existing analytic APIs in `src/normative_cluster/` are reuse points, not a reason to weaken synthetic-only readers.
- The authenticated L1 adapter is `src/normative_cluster/entrada_l1.py`; the composition is `diagnostico_normativo.py` and the bundle/replay is `stage1.py`. Extend those and `tests/test_normative_cluster_stage1.py`. Keep verification/materialization distinct from `src/normative_cluster/leitura_local.py` and `src/evaluation/structural_pilot_bundle.py`; prove trust before analysis.
- A change to a shared-path analytic step after data has been observed is a registered deviation, not an ordinary edit: record it in the change before the code, as done for the direction normalizer (`design.md`, tasks 7.1–7.3).
- Record operational prerequisites in `docs/ops/README.md`; do not provision/access the source merely to complete a mapping or offline test.

**Structural replay or bundle fixture change:**
- Implementation: `src/evaluation/structural_inputs.py`, `structural_retrieval.py`, `structural_study.py`, `structural_pilot_bundle.py` or `structural_pilot_rehearsal.py` according to responsibility.
- Tests/data: corresponding `tests/test_structural_*.py` and `tests/fixtures/structural_pilot_bundle/` / `tests/fixtures/structural_pilot_rehearsal/`.
- Stage 2 reading: `src/evaluation/structural_stage2.py`, layered on `structural_study.describe` without reimplementing grouping or aggregation. Editing `preregistration.md` (including a deviation row) requires updating `PREREGISTRATION_SHA256` in `structural_inputs.py`; `data/raw/testes-rag-tema-11.csv` is frozen by `B11_SHA256`.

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

**`src/normative_cluster/congelado/`:**
- Purpose: Historical v1 and active v2 rule copies checked by `src/normative_cluster/congelamento.py`.
- Generated: Through controlled emission, not runtime rebuilding.
- Committed: Yes.

**`tests/fixtures/`:**
- Purpose: Committed synthetic inputs for emission and structural pilot contracts; not real graph snapshots.
- Generated: Fixture-specific; `tests/fixtures/structural_pilot_rehearsal/scenarios.py` supplies scenarios.
- Committed: Yes.

**Normative execution output (outside source):**
- Purpose: Per-exec snapshot/preparation/comparison products under `normative-cluster-comparison/<exec_id>/`, managed by `src/normative_cluster/diretorio.py`.
- Generated: Yes, through exclusive confined directories and manifests.
- Committed: Not source; the default root is external, and in-repository output requires ignore coverage. Do not put empirical outputs in `tests/fixtures/`.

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

*Structure analysis: 2026-11-28 (refreshed at `7e882af`; previous map at `d547842`, 2026-11-27)*
