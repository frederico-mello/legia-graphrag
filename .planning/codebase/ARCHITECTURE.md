---
last_mapped_commit: 7e882af
last_mapped_at: 2026-11-28
---
<!-- refreshed: 2026-11-28 -->
# Architecture

**Analysis Date:** 2026-11-28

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

**Scope boundary:** The online application, synthetic structural-retrieval experiment and normative pipeline are distinct execution paths. The existing normative implementation is reusable code, not delivery of the authenticated Stage 1 study. `openspec/changes/stage1-normative-degradation/tasks.md` keeps its integration and empirical tasks open.

**Overall:** Layered pipeline with two offline stages (ingest/enrich, evaluation) and one online stage (retrieval + generation). The online stage exists in two equivalent forms: a linear LCEL-style pipeline and a LangGraph agent.

**Key Characteristics:**
- Command-driven CLI: `main.py` builds an `argparse` parser in `build_parser()` and dispatches each subcommand via `args.func(args)`. Subcommands (`migrate`, `repopulate`, `enrich`, `semantic`, `embeddings`, `query`, `ui`, `status`, `clear`) are implemented as `cmd_*` functions in `main.py`.
- Heavy imports are deferred: each `cmd_*` function imports its `src/` module inside the function body (e.g. `from src.ui import build_ui` in `cmd_ui`, `from src.legia_graphrag import query_with_agent` in `cmd_query`). Keep this pattern when adding commands so `python main.py status` does not load Gradio or LangGraph.
- Idempotent, checkpointed ingestion: `src/checkpoint.py` (`CheckpointManager`) records progress so stages can resume; `main.py` wires it through `_setup_checkpoint_and_early_exit`.
- Destructive-operation guard: `src/graph_ops_safety.py` (`destructive_guard`, `RelationshipLossError`) compares relationship counts before and after a write. It detects loss but does not prevent it, and it is **not applied everywhere**: `main.py clear`, `scripts/rerun_articles.py` (its `DETACH DELETE` of `Artigo` nodes, without confirmation), `scripts/utils/clear_neo4j.py` and `scripts/utils/wipe_neo4j.py` use it, while `scripts/utils/recreate_neo4j_db.py` runs `DROP DATABASE neo4j` with no guard and no confirmation (see `CONCERNS.md` → Destructive graph operations).
- Provider abstraction: LLM, keyword LLM, and embeddings are built only through factories (`src/llm_factory.py`, `src/embeddings_factory.py`) and config accessors in `src/config.py` (`get_llm`, `get_keyword_llm`, `get_embeddings`). Callers never instantiate provider SDK clients directly.
- Environment-driven configuration: secrets and endpoints come from env vars via `src/constants.py::require_env` and `src/config.py::_get_env*`. Retrieval defaults (α/β weights, backend selection `HYBRID_RETRIEVER_BACKEND`) are also env-driven.

## Layers

**Normative study (isolated offline domain):**
- Location: `src/normative_cluster/`; entry: `src/normative_cluster/__main__.py::main`.
- Keep domain rules in the package rather than importing live enrichment or retrieval. `src/normative_cluster/extrator.py` contains an isolated citation parser with explicit corrections rather than importing `src/evaluation/metrics.py`; `src/normative_cluster/stopwords.py` copies the effective legacy list rather than importing `src/enrich/keywords.py` and its infrastructure side effects.
- Public operational consumers are deliberately synthetic: `src/normative_cluster/leitura_local.py::ler_retrato_sintetico` and `src/normative_cluster/leitor_preparacao.py::ler_preparacao_sintetica` retain validated bytes and check schemas, hashes and alignment. Neither authenticates a real source. They assume trusted local inputs, lack RAM ceilings and hostile-writer snapshot guarantees, and return shallow-frozen structures.
- `src/normative_cluster/acesso.py` owns read access; `src/normative_cluster/fontes_leitura.py` selects an explicitly supplied configuration source. `src/normative_cluster/autorizacao_tty.py` and `src/normative_cluster/exportacao_operacional.py` isolate consent, driver ownership and sanitized failure categories. The real-export path exists but does not authorize its own use or unlock synthetic-only downstream consumers.
- Stage 1 offline diagnosis (integrated 2026-11-28, PRs #481/#483): `src/normative_cluster/stage1.py` is a separate module CLI (`python -m src.normative_cluster.stage1`, subcommands `executar`, `executar-exploratorio`, `comparar`), not a subcommand of `__main__.py`. `src/normative_cluster/entrada_l1.py::ler_l1` is the authenticated L1 boundary; `src/normative_cluster/diagnostico_normativo.py::analisar_l1` composes the existing audit/relation/graph/vector/cluster/community/comparison modules without reimplementing them. `src/normative_cluster/validacao_retrato.py` holds the confined descriptor reads and snapshot content validation that `leitura_local.py`, `entrada_l1.py` and `stage1.py` share; it carries no origin policy.
- Exploratory RQ1 profile (convenience, not D3): `src/normative_cluster/backup_rq1.py` (selective copy of a researcher-supplied backup store plus receipt), `src/normative_cluster/materializar_rq1.py` (export from a disposable read-only Neo4j in a loopback-only network namespace) and `src/normative_cluster/entrada_exploratoria.py` (local envelope pinned by hash). Its provenance records `atestacao_d3: False`, and every product name carries the `exploratorio-rq1-` prefix. It never substitutes for the signed D3 profile.

**Structural retrieval experiment (fixture-only):**
- `src/evaluation/structural_inputs.py` freezes dataset/cohort/protocol inputs; `access_gate` always rejects non-synthetic execution with `offline_build_no_real_reader`.
- `src/evaluation/structural_pilot_bundle.py::load_bundle` validates fixture-profile bundles against an independently obtained receipt digest; `freeze_bundle` retains immutable evidence. A digest is not a GPG trust boundary.
- `src/evaluation/structural_pilot_rehearsal.py::FixtureReader` implements named fixture reads, not Cypher/Neo4j. `produce` captures and seals evidence; `admit` enters through the public importer/study; `rehearse` exercises the offline flow.
- `src/evaluation/structural_retrieval.py` prepares common candidates and paired ranking arms through `replay_pair` / `replay_materialized_pair`. `src/evaluation/structural_study.py` owns cohort-bound pilot/full synthetic gates and descriptive paired reports, not inference of real-study authorization.
- `src/evaluation/structural_stage2.py` is the Stage 2 (RQ2/MOD-02) reading layered on the JSON-ready output of `structural_study.describe`: frozen-manifest gate (`stage2_manifest`, `require_stage2_frozen`), exact-fraction procedural control (`procedural_control`), coupling diagnostic over candidate pools, exact sign-flip enumeration for the supplementary B-11 cohort and `stage2_report`. Thresholds come from `openspec/changes/stage2-controlled-retrieval-ablation/preregistration.md`; none is defined in code. `structural_inputs.py` pins that file's SHA-256 (`PREREGISTRATION_SHA256`, `require_preregistration`) and loads the B-11 cohort (`load_supplementary_dataset`, `Slot`). Without authorization the report scope is `synthetic_offline_mechanism_only`.
- Keep this question-based replay separate from norm-based Stage 1 in `openspec/changes/stage1-normative-degradation/`.

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| Snapshot contract | Normalize snapshot records, serialize and verify consistency | `src/normative_cluster/contrato.py` |
| Execution directory | Confinement, exclusive creation, safe serialization, hashes and publication | `src/normative_cluster/diretorio.py` |
| Identity/text audit | Header identity, collisions, exclusions and usable corpus | `src/normative_cluster/auditoria.py`, `src/normative_cluster/identidade.py`, `src/normative_cluster/texto.py` |
| Relation evidence | Citation extraction, windows, voice/cardinality decisions and provenance | `src/normative_cluster/relacoes.py`, `src/normative_cluster/extrator.py`, `src/normative_cluster/tabela.py` |
| Fixed rules | Frozen rule references, parameters, lexicon and stopwords | `src/normative_cluster/congelamento.py`, `src/normative_cluster/parametros.py`, `src/normative_cluster/lexico.py`, `src/normative_cluster/stopwords.py` |
| Persisted comparison | Validate preparation, run analytic stages without TF-IDF refit and publish products | `src/normative_cluster/comparacao_operacional.py` |
| Authenticated L1 boundary | Verify detached GPG signature against a trusted fingerprint, L0/C2 provenance, payload hashes, frozen references and the external D11 base before returning records | `src/normative_cluster/entrada_l1.py`, `src/normative_cluster/validacao_retrato.py` |
| Stage 1 composition | Norm-unit diagnosis over a validated L1: direction normalization, audit, graph, TF-IDF, k selection, Louvain, comparison, permutation null, report | `src/normative_cluster/diagnostico_normativo.py` |
| Stage 1 bundle and replay | Deterministic products + manifest, separate clock/path receipt, byte-for-byte replay comparison | `src/normative_cluster/stage1.py` |
| Exploratory RQ1 input | Selective backup copy, isolated read-only materialization, hash-pinned local envelope (not D3) | `src/normative_cluster/backup_rq1.py`, `src/normative_cluster/materializar_rq1.py`, `src/normative_cluster/entrada_exploratoria.py` |
| Stage 2 reading | Preregistered controls and report over `structural_study.describe`; B-11 supplementary regime | `src/evaluation/structural_stage2.py`, `src/evaluation/structural_inputs.py` |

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

### Normative Snapshot and Audit

1. `src/normative_cluster/__main__.py::main` dispatches `versoes`, `congelamento`, `exportar`, `preparar-relacoes`, `avaliar-viabilidade`, `preparar-vetores` and `comparar-agrupamentos`. This is independent of `main.py`.
2. Synthetic export builds `gerar_grafo_sintetico` (`src/normative_cluster/retrato_sintetico.py`) and `FakeDriver` (`src/normative_cluster/driver_sintetico.py`), passed through `AcessoLeitura`. Real export requires explicit credential modality and two TTY gates before configuration/SDK access (`src/normative_cluster/__main__.py::_exportar_real_protegido`).
3. `src/normative_cluster/exportacao.py::exportar_retrato` checks freezing, reserves an exclusive output directory, collects in one read transaction, builds records, runs C1–C10 contract checks, writes temporary products, rereads hashes and publishes a manifest. Failure is not an accepted snapshot.
4. Opt-in synthetic `--auditoria` uses the same validated records through `src/normative_cluster/auditoria.py::auditar_normas`, adding `auditoria.csv` and `resumo_auditoria.json`. It is identity/text audit, not human judgment.
5. `src/normative_cluster/identidade.py::ler_cabecalho` reads the bounded chunk-0 header; `chave_canonica` does not invent missing years. `src/normative_cluster/texto.py::selecionar_texto` prefers full text, then ordered chunks. Audit preserves accumulated exclusions and collisions rather than guessing identity or using ementa as full text.

### Normative Relations, Graph and Vector Preparation

1. `src/normative_cluster/preparacao_relacoes.py::preparar_relacoes` accepts only a validated synthetic snapshot, derives records and emits integral JSONL, consultation CSV and separate local inputs.
2. `src/normative_cluster/relacoes.py::derivar_registros` produces one record per source relation with closed decisions/reasons. Evidence combines `src/normative_cluster/janelas.py` original-text windows, `src/normative_cluster/extrator.py`, `src/normative_cluster/detectores.py`, frozen `src/normative_cluster/lexico.py` and `src/normative_cluster/tabela.py`. Keep original character offsets distinct from normalized matching coordinates.
3. `src/normative_cluster/pares.py` consolidates unordered search pairs and captured/uncaptured frames. `src/normative_cluster/indicadores.py` requires applicable human judgments and scope before calculating frame-level Wilson intervals; synthetic fixtures are not human review or corpus-wide recall.
4. `src/normative_cluster/grafo.py::construir_grafo_induzido` preserves relation records, assigns graph situations and constructs a simple undirected unweighted graph. Include all `U_corpus` nodes before counting isolates; `U_cmp` contains non-isolates. Opposite directions and different relation types collapse to one simple edge with deterministic representative selection.
5. `src/normative_cluster/viabilidade_local.py::avaliar_retrato` publishes a preliminary synthetic diagnosis, not permission to run the study. `src/normative_cluster/agrupamento.py::avaliar_viabilidade` requires at least 30 comparison nodes and 10 simple edges.
6. `src/normative_cluster/preparacao_vetores.py::preparar_vetores` audits/derives, fixes the corpus, calls `src/normative_cluster/vetorizacao.py::vetorizar` once on usable corpus texts, excludes zero rows, rebuilds graph/universes and slices comparison rows without refitting IDF. It writes CSRJSON matrices, vocabulary, universes, exclusions, post-zero viability and manifest with alignment/hash checks.
7. `src/normative_cluster/leitor_preparacao.py::ler_preparacao_sintetica` validates persisted products before returning; it does not fit, rerun text history or infer original years from matrices.

### Normative Partitions and Characterization

1. `src/normative_cluster/comparacao_operacional.py::comparar_preparacao` consumes the persisted synthetic preparation without TF-IDF refit; viability/inconclusive states stop unavailable analytic stages.
2. `src/normative_cluster/agrupamento.py::selecionar_k` fits KMeans with fixed seed/n_init; chooses k by cosine silhouette on the fixed sample, breaking ties toward smaller k. Do not select k using ARI, NMI or community counts.
3. `src/normative_cluster/comunidades.py::detectar_comunidades` uses fixed-parameter Louvain with no weights and reports topology/components/granularity. The zero-edge guard precedes library modularity and yields null modularity.
4. `src/normative_cluster/comparacao.py::comparar_particoes` aligns identical ID sets, computes contingency and informative ARI/arithmetic NMI. Constant/all-singleton partitions are non-informative and the main result is inconclusive; do not turn library-perfect scores into empirical agreement.
5. `src/normative_cluster/caracterizacao.py` supplies automatic TF-IDF terms, available years and traceable links, with granularity before metrics and human verification pending. Persisted comparison cannot reconstruct years or reconfirm original text evidence.
6. Operational output is six products plus manifest: `config.json`, `normas_atribuidas.csv`, `contingencia.csv`, `metricas.json`, `caracterizacao.json`, `resumo.md` (`src/normative_cluster/comparacao_operacional.py::PRODUTOS`). Exit 0 means validated delivery, including inconclusive delivery, not empirical success.

### Stage 1 Offline Diagnosis (authenticated L1)

1. `src/normative_cluster/stage1.py::executar` reserves a confined destination (`diretorio.preparar_destino`), refuses overlapping input/output paths and calls `entrada_l1.py::ler_l1` with the package directory, the issuer public key, the trusted fingerprint, the external D11 base hash and a profile (`fixture` or `d3`).
2. `ler_l1` reads `l1.json` and `l1.json.sig` through confined descriptors, verifies the signature with the system `gpg` binary in a throwaway home (no keyserver, no agent autostart), checks L0/C2 provenance, the snapshot manifest, per-file payload hashes and the frozen rules/stopwords/lexicon references (v2 must be active; the v1 copy must be intact), then checks the numeric base against the external hash. The `d3` profile additionally requires the full D11 reference count. Any failure raises before analysis; there is no fallback to the origin.
3. `diagnostico_normativo.py::analisar_l1` first applies `relacoes.py::normalizar_direcao_relacoes` (raw graph direction → semantic direction using the frozen evidence table, without creating, removing or reclassifying relations), then composes `auditoria`, `relacoes.derivar_registros`, `grafo.construir_grafo_induzido`, `vetorizacao`, `agrupamento.selecionar_k`, `comunidades.detectar_comunidades`, `comparacao.comparar_particoes` and `caracterizacao`. D5 inconclusion suppresses ARI/NMI and the permutation null (1,000 permutations, seed 42, same `U_cmp`, fixed Louvain partition).
4. `stage1.py::_executar` runs the analysis under `threadpool_limits(limits=1)`, checks the product inventory against `PRODUTOS` (13 products in manifest schema `2`, which adds `normalizacao_direcao.json` to the 12 of schema `1`), and publishes through `DiretorioExecucao`: products, `manifest.json` (code SHA, source hashes, versions, numeric/BLAS/thread environment, provenance, frozen references, parameters), `manifest.sha256` and a `recibo.json` that holds the clock, exec-id, paths and pid and is excluded from the comparable set by contract.
5. `stage1.py::comparar_reensaios` requires two distinct directories, revalidates each bundle's checksum, inventory and per-file hashes, and fails on any SHA-256 difference with no tolerance.
6. `executar-exploratorio` takes the same path with `entrada_exploratoria.py::ler_exploratorio` as loader (envelope pinned by an operator-held hash, base D11 derived from the copy), and prefixes every product name.

The empirical run over an authorized D3 L1 package (task 5.2) has not happened; everything above is verified with signed fixtures only.

### Stage 2 Preregistered Reading (fixture-only)

1. `structural_inputs.py::require_preregistration` refuses a comparison when `preregistration.md` is absent or its SHA-256 differs from the manifest; `preregistration_path` falls back to the single archived copy once the change is archived.
2. `structural_stage2.py::require_stage2_frozen` blocks execution on any divergence of arms, weights, cut-off, answer-key hash, frame or pilot IDs from the frozen protocol; there is no in-code override.
3. `procedural_control` rebuilds B−A in exact fractions from the integer counts of `structural_study.describe` and marks a protocol error if any unexposed question or listed control differs from zero.
4. For the supplementary B-11 cohort, `coupling_diagnostic` reports pool overlap without consulting metrics, components are formed from shared exposure Temas, and `sign_flip_enumeration` enumerates all sign assignments in exact arithmetic within the preregistered component range; below it the report stays descriptive without p-values, above it execution blocks until a deviation is registered.
5. `stage2_report` emits the descriptive paired report; the primary cohort never receives a p-value. Real execution (tasks 3.1/3.2) is open.

### Freezing and Emission

- `src/normative_cluster/congelamento.py::bloco_congelamento` checks frozen copies, effective stopwords and lexicon content/hash. `src/normative_cluster/congelado/regras_v1.md` is historical; `src/normative_cluster/congelado/regras_v2.md` is active through explicit complete v2 metadata in `congelamento.py`. A copy alone does not activate v2; partial/divergent v2 references fail closed without v1 fallback.
- `src/normative_cluster/emissao.py` validates prepared-document preconditions without activation. `src/normative_cluster/emissao_sintetica.py::ensaiar_emissao` confines rehearsal to disposable temporary material and simulated checking.
- `src/normative_cluster/emissao_versionada.py::materializar_versionada` validates and materializes the closed versioned mechanism; `preparar_ativacao` returns checked metadata. Neither executes Git nor activates runtime constants. Keep emission receipts distinct from manual authorization and from the active metadata already present in `congelamento.py`.

### Authenticated L1 Boundary and Planning State

- `docs/ops/README.md` defines the exclusive D3 study read route: dump L0 → ephemeral read-only container + C2 facade → GPG-signed L1. The existing real-export CLI is not an alternative authorized Stage 1 route.
- The authenticated L1 verifier with trusted issuer fingerprint, the L1 adapter, the integrated norm-based analysis and the byte-identical cross-process bundles are implemented and verified with signed fixtures (`src/normative_cluster/entrada_l1.py`, `diagnostico_normativo.py`, `stage1.py`; tasks 1.1–5.1 and 5.3 of `openspec/changes/stage1-normative-degradation/tasks.md`). Task 5.2, the empirical run over an authorized D3 L1 package, is open and no D3 chain is provisioned. Do not relabel `ler_retrato_sintetico`, `ler_preparacao_sintetica`, fixture bundle receipts or the exploratory RQ1 profile as authenticated empirical readers.
- `openspec/changes/stage2-controlled-retrieval-ablation/` is the active Stage 2 change: tasks 1.1–1.3 and 2.1–2.4 are done in fixtures, 3.1/3.2 (real pilot and full round) are open.
- `.planning/PROJECT.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md` and `.planning/STATE.md` hold scope, requirements, phases and continuity. Their Stage 1 unit is the norm in frozen `U_corpus`, not the 54 retrieval questions; the 8,764-ID base is not automatically the final usable corpus. This map inventories implementation, not completion of their unchecked requirements.
- `openspec/changes/study-normative-text-communities/` remains present with mixed/open tasks and frozen rules; `docs/ops/README.md` declares reversible Front B hibernation. Existing code and historical task notes do not imply its empirical/human gates are closed.
- Completed implementation records are in `openspec/changes/archive/2026-11-27-study-structural-noise-legal-retrieval/`, `openspec/changes/archive/2026-11-27-prepare-structural-noise-pilot-bundle/`, `openspec/changes/archive/2026-11-27-add-materialized-structural-pilot-input/`, `openspec/changes/archive/2026-11-27-rehearse-structural-pilot-offline/`, `openspec/changes/archive/2026-11-27-consolidate-normative-study-main/` and `openspec/changes/archive/2026-11-27-fix-normative-suite-test-harness/`.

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

- **Study authority:** Preserve the authenticated-L1 boundary and frozen bytes; implementation availability does not grant consent, human judgments or academic approval (`openspec/changes/stage1-normative-degradation/tasks.md`, `docs/ops/README.md`).
- **Operational governance:** `docs/ops/README.md` centralizes Avell gates and hibernation; its section 3 documents suspended Mira workflows. While suspended, `.github/workflows/tests.yml` is the mandatory PR gate, not an assumed successful Mira check.
- **Offline resources:** Local synthetic readers retain full bytes without a RAM ceiling and assume trusted filesystem inputs (`src/normative_cluster/leitura_local.py`, `src/normative_cluster/leitor_preparacao.py`). Do not advertise adversarial-input isolation or fsync guarantees.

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

*Architecture analysis: 2026-11-28 (refreshed at `7e882af`; previous map at `d547842`, 2026-11-27)*
