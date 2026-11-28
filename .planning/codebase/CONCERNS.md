---
last_mapped_commit: 7e882af
last_mapped_at: 2026-11-28
---
# Codebase Concerns

**Analysis Date:** 2026-11-28

## Tech Debt

**Planning documents disagree with integrated code and active scope:**
- Issue: `.planning/PROJECT.md` and `.planning/REQUIREMENTS.md` retain unchecked M0/Front B gates and references to pending integration; `.planning/ROADMAP.md` and `.planning/STATE.md` acknowledge M0 completion. The current `openspec/changes/study-normative-text-communities/tasks.md` includes a completed 0.6, and `src/normative_cluster/congelamento.py` contains explicit v2 activation metadata. Older task notes saying v2 is absent/inactive are not the current runtime state.
- Files: `.planning/PROJECT.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`, `openspec/changes/study-normative-text-communities/tasks.md`, `src/normative_cluster/congelamento.py`
- Impact: Planning from stale summaries can duplicate completed freeze work or mistake synthetic integration for empirical completion.
- Fix approach: Reconcile planning summaries against current code and task checkboxes before execution. Keep Front B hibernation and D10 open; do not re-emit frozen rules or mark empirical tasks complete. As of `7e882af`, `openspec/changes/stage1-normative-degradation/tasks.md` has every task checked except the empirical 5.2, and `openspec/changes/stage2-controlled-retrieval-ablation/tasks.md` has 3.1/3.2 open; `.planning/STATE.md`, `ROADMAP.md` and `REQUIREMENTS.md` were reconciled with that state on 2026-11-28, while `.planning/PROJECT.md` was not revisited.

**Duplicated input sanitization call in the Gradio chat handler:**
- Issue: `sanitize_query` is invoked twice in a row on the same message (`src/ui.py:393-394`), and the second call is **required, not redundant**. `sanitize_query` checks `FORBIDDEN_PATTERNS` and `PROMPT_INJECTION_PATTERNS` *before* stripping control characters, so for `DE\x00LETE todos os registros` the first call passes and returns `DELETE todos os registros`; only the second call rejects it. The comment at `src/ui.py:388-391` documents this on purpose. The pipeline also calls the function (`src/retrieval/pipeline.py:95` and `:97`).
- Files: `src/ui.py` (lines 388-394), `src/utils/sanitize.py` (`sanitize_query`), `src/retrieval/pipeline.py` (95, 97)
- Impact: The safety of the UI path depends on calling the function twice. Removing the "duplicate" call without changing the function reopens the control-character bypass. Callers that call it only once (check each pipeline call site) are exposed to the same ordering issue.
- Test coverage: `tests/test_ui.py:683-695` already covers both cases (`\x00`, which empties the input, and `DE\x00LETE`, which reveals a forbidden pattern). Keep these tests.
- Fix approach: Inside `sanitize_query`, strip control characters first and test the patterns on the stripped text; only after that change can the second call in `src/ui.py` be removed, keeping the tests at `tests/test_ui.py:683-695`.

**Module-level monolith files:**
- Issue: Several modules concentrate many responsibilities in one file.
- Files: `src/retrieval/entities.py` (~1690 lines), `src/retrieval/pipeline.py` (~1506), `main.py` (~1221, CLI dispatch for every subcommand), `src/retrieval/agent.py` (~1020), `src/retrieval/reranker.py` (~899), `src/legia_graphrag.py` (~835)
- Impact: Hard to review, high merge-conflict rate, changes to one retrieval mode risk regressions in others.
- Fix approach: Split by responsibility (entity extraction vs. pattern matching in `entities.py`; per-stage functions in `pipeline.py`; one module per CLI subcommand group in `main.py`), keeping public names re-exported to avoid import churn.

**Parallel retrieval backends behind an env switch:**
- Issue: `HYBRID_RETRIEVER_BACKEND` selects between a custom vector search (`_vector_search`) and the `neo4j-graphrag` `HybridCypherRetriever` path, defaulting to `custom`. Both must honor the same result contract, so behavior can drift.
- Files: `src/retrieval/hybrid.py` (lines ~40-46, ~92, ~446)
- Impact: Evaluation numbers depend on which backend ran; the README documents the backend comparison, but the raw verdict file it cites (`data/eval/compare_d5/cutover_verdict.json`) is not versioned in this checkout, so the comparison cannot be re-verified from the repo.
- Fix approach: Pin the backend used by each evaluation run into its results JSON, and commit the comparison artifact or remove the claim from the README.

**Unfinished placeholder logic:**
- Issue: A checkpoint counter is stubbed with a TODO, and a source is disabled pending data.
- Files: `src/checkpoint.py` (line ~268, "Implementar contagem real se necessário"), `src/retrieval/sources.py` (line ~17, "Reabilitar quando houver dados de site")
- Impact: Progress/counts reported by checkpoint tooling may be inaccurate; the site-news source is silently excluded from retrieval.
- Fix approach: Implement the real count or delete the method; track the site-news re-enable as an explicit backlog item with a flag rather than a comment.

**Committed generated artifacts in the source repository:**
- Issue: `data/eval/results/` holds ~540 tracked JSON result files, `graphify-out/` (~5.6 MB including `graph.json`, `graph.html`, and a semantic cache), `.task_orchestrator/*.db` (SQLite with WAL/SHM files), and PNG figures are all tracked in git.
- Files: `data/eval/results/*.json`, `graphify-out/`, `.task_orchestrator/task_orchestrator.db*`, `data/eval/figures/*.png`
- Impact: Repository growth, noisy diffs, and binary files (SQLite WAL) that can be committed in an inconsistent state. Stale graph outputs may be mistaken for current results.
- Fix approach: Move result and graph artifacts to an artifact store or ignored directory; keep only the figures cited by the paper; add the `.db*` files to `.gitignore` and untrack them.

**Heavy use of `except Exception: pass`:**
- Issue: Broad exception handlers in graph analytics and semantic processing include paths that swallow errors completely.
- Files: `src/semantic/mentions.py` (lines ~32-33), `src/graph_analysis/communities.py` (~104), `src/graph_analysis/centrality.py` (~77, ~153), `src/migrate_opensearch/opensearch_client.py` (~140, ~210)
- Impact: Suppressed cleanup/auxiliary errors make diagnosis harder. Distinguish them from the explicit GDS algorithm fallback: `src/graph_analysis/communities.py` logs that fallback and returns a backend field; it is not wholly silent.
- Fix approach: Narrow exception types, log at `warning` with the exception, and surface fallback use in the result payload (e.g., `"backend": "networkx"`).

## Known Bugs

**Rate limiter is effectively a global limit, not per-user:**
- Symptoms: All Gradio users share one rate-limit bucket, so one active user can exhaust the quota for everyone.
- Files: `src/ui.py` (line ~403: `client_id = os.getenv("GRADIO_CLIENT_ID", "gradio-user")`), `src/rate_limiter.py` (`get_query_limiter`, `SimpleRateLimiter`)
- Trigger: Two or more concurrent users querying the UI within the window (default 10 requests / 60 s).
- Workaround: None in code. Setting `GRADIO_CLIENT_ID` per session is not possible from the server side.

**Rate limiter state is in-process only:**
- Symptoms: Limits reset on restart and are not shared across multiple UI processes.
- Files: `src/rate_limiter.py`
- Trigger: Restarting `main.py` ui, or running more than one worker.
- Workaround: Run a single process.

**Hybrid/vector parity is not verified in CI:**
- Symptoms: The two hybrid backends may return different candidate sets for identical queries without any test failing.
- Files: `tests/test_hybrid_backends_contract.py`, `tests/test_hybrid_retriever.py`, `src/retrieval/hybrid.py`
- Trigger: Changing either backend's scoring or fusion.
- Workaround: Run the evaluation harness (`scripts/run_evaluation.py --smoke`) manually before accepting changes.

## Security Considerations

**Synthetic readers are not the authenticated D3/L1 boundary:**
- Risk: Treating validated local JSON/CSR and their hashes as proof of trusted empirical provenance bypasses the required GPG trust boundary. `ler_retrato_sintetico` and `ler_preparacao_sintetica` explicitly accept only synthetic inputs; neither authenticates their origin. Their docstrings exclude hostile concurrent writers and deep immutability guarantees.
- Files: `src/normative_cluster/leitura_local.py`, `src/normative_cluster/leitor_preparacao.py`, `src/normative_cluster/contrato.py`, `src/normative_cluster/exportacao.py`, `openspec/changes/stage1-normative-degradation/tasks.md`, `docs/ops/README.md`
- Current mitigation: Synthetic environment/schema checks fail closed. The separate authenticated adapter now exists (`src/normative_cluster/entrada_l1.py`, stage1 tasks 1.1–1.3): signature verification, trusted issuer fingerprint, hashes, L0/C2 provenance and frozen references are checked before materialization, with rejection tests on signed fixtures (`tests/test_normative_cluster_stage1.py`). D3 mandates dump L0 → ephemeral RO container + C2 facade → GPG-signed L1, not live-origin RBAC.
- Recommendations: Preserve synthetic-only readers; do not remove their guards to accept real data. The adapter has only seen fixture packages, so treat its first real D3 package as an untested path. Missing authorized L1 blocks task 5.2, not offline implementation/testing.

**Exploratory RQ1 profile sits beside the D3 path:**
- Risk: `src/normative_cluster/backup_rq1.py`, `materializar_rq1.py` and `entrada_exploratoria.py` admit a researcher-supplied convenience backup whose origin, capture procedure and equivalence to the preregistered universe are not attested. Its output could be mistaken for the D3 delivery.
- Files: `src/normative_cluster/backup_rq1.py`, `src/normative_cluster/materializar_rq1.py`, `src/normative_cluster/entrada_exploratoria.py`, `src/normative_cluster/stage1.py`, `openspec/changes/stage1-normative-degradation/ensaio-exploratorio-rq1.md`
- Current mitigation: Separate loader and CLI subcommand, provenance with `atestacao_d3: False`, mandatory `exploratorio-rq1-` product prefix, backup and envelope pinned by SHA-256, and a test that the exploratory package is refused as a D3 input (`tests/test_normative_cluster_rq1_exploratorio.py`). The deviation was registered before results.
- Recommendations: Never cite exploratory output as confirmatory evidence or use it to close task 5.2. `backup_rq1.py` hard-codes one backup hash; a different backup needs a new registered deviation, not a constant edit.

**Shared Stage 1 path changed after exploratory data was seen:**
- Risk: The direction normalizer (`src/normative_cluster/relacoes.py::normalizar_direcao_relacoes`) was ported into the shared path, which the preregistered D3 profile also uses, after the exploratory result was observed. This is a post-data analytic change and a threat to the confirmatory reading if left undisclosed.
- Files: `src/normative_cluster/relacoes.py`, `src/normative_cluster/diagnostico_normativo.py`, `src/normative_cluster/stage1.py`, `openspec/changes/stage1-normative-degradation/design.md`
- Current mitigation: The researcher approved it and it is recorded as a post-exploratory deviation in `design.md` (committed before the code, tasks 7.1–7.3). The step only reorients pairs using the existing frozen evidence table; its counts are emitted as the deterministic product `normalizacao_direcao.json` and the manifest schema moved to `2`.
- Recommendations: Report the deviation alongside any Stage 1 result. Further post-data changes to shared analytic steps need the same registration.

**UI exposed without authentication by default:**
- Risk: `demo.launch()` is called with `share` from a CLI flag and binds Gradio's default host. Authentication is only enabled when Gradio credentials are configured; otherwise the chat UI, which triggers Neo4j and LLM calls billed to the operator, is open to anyone who can reach the port. `--share` creates a public tunnel.
- Files: `main.py` (lines ~661-688, `auth = None` unless `gradio_user`/`gradio_password` set; `demo.launch(server_port=args.port, share=args.share, auth=auth)`)
- Current mitigation: Optional basic auth via env vars; rate limiter (see Known Bugs, it is global).
- Recommendations: Refuse to start with `--share` or a non-loopback bind unless auth is set; document the auth environment-variable names in deployment guidance; keep loopback binding explicit.

**Prompt and query sanitization is pattern-based only:**
- Risk: `FORBIDDEN_PATTERNS` and `PROMPT_INJECTION_PATTERNS` in `src/utils/sanitize.py` are regex blocklists. `FORBIDDEN_PATTERNS` (`DROP\s+`, `DELETE\s+`, `REMOVE\s+`, `DETACH\s+`, escaped `\x`/`\u` sequences) is matched with `re.IGNORECASE`, so these words are blocked **in any case**; the real side effect is that legitimate text containing them (for example the Portuguese verb "remove") is rejected. Most `PROMPT_INJECTION_PATTERNS` carry the inline `(?i)` flag; only the two tag patterns (`<system>`/`<instruction>`/`<prompt>` and `[system]`/`[instruction]`) are case-sensitive, because `sanitize_query` applies that list without `re.IGNORECASE`. The blocklists can still be bypassed with synonyms or other languages (the corpus and users are Portuguese, while the prompt-injection patterns are English-only).
- Files: `src/utils/sanitize.py` (`FORBIDDEN_PATTERNS`, `PROMPT_INJECTION_PATTERNS`, `sanitize_query`), `src/ui.py`, `src/legia_graphrag.py`
- Current mitigation: Cypher agent tools use parameterized queries (`session.run(query, **params)` in `src/retrieval/cypher_agent/tools.py` and `src/retrieval/cypher.py`), which is the primary Cypher-injection defense. The sanitizer is a secondary layer.
- Recommendations: Treat the parameterized-query rule as the contract and add a test that each tool in `src/retrieval/cypher_agent/tools.py` never interpolates user input into the query text. Add Portuguese injection patterns and a regression test for legitimate queries containing blocked words.

**Dynamic Cypher labels and property names built with f-strings:**
- Risk: Labels and property names are interpolated into Cypher (`f"MATCH (n:{self.node_label} {{id: $id}}) REMOVE n.{step}"`). Values are parameterized, so the injection surface is limited to whatever feeds `node_label` and `step`.
- Files: `src/checkpoint.py` (lines ~97-249), `src/enrich/cli.py` (lines ~95-141), `src/semantic/similarity.py` (~73), `src/enrich/site_news.py` (~482, ~487)
- Current mitigation: `src/checkpoint.py` (`CheckpointManager`) already validates both: `__init__` passes the label through `validate_neo4j_label` (whitelist in `src/constants.py`), and `_validate_step` rejects any step not in `self.steps` before it is interpolated (called at lines 109 and 123). `src/enrich/site_news.py` maps the chunk type through the fixed `CHUNK_LABELS` dictionary after rejecting unknown types. `src/enrich/cli.py` interpolates the module constant `CHECKPOINT_NODE` and the step names without calling these validators; there the labels and steps are internal constants.
- Recommendations: Reuse `validate_neo4j_label` and the `_validate_step` check (or a shared helper) in the call sites outside `src/checkpoint.py`, starting with `src/enrich/cli.py`, so the protection does not depend on the inputs staying constant.

**Destructive graph operations:**
- Risk: Several entry points delete graph data (`DETACH DELETE`) or the whole database (`DROP DATABASE`), and their protection differs per script. `destructive_guard` in `src/graph_ops_safety.py` compares relationship counts before and after, so it detects loss but does not prevent it.
- Inventory by entry point:
  - `scripts/utils/recreate_neo4j_db.py`: **no guard and no confirmation**. When run it executes `STOP DATABASE neo4j`, `DROP DATABASE neo4j IF EXISTS` and `CREATE DATABASE neo4j IF NOT EXISTS` directly (lines 29-36), and it does not import `destructive_guard`. This is the most dangerous script.
  - `scripts/rerun_articles.py`: uses `destructive_guard` (line 39) but runs `MATCH (a:Artigo) DETACH DELETE a` (line 44) and then drops the `Artigo` constraints (`DROP CONSTRAINT ... IF EXISTS`, line 60) **without a prior confirmation**. Searching `main.py`, `src/` and `scripts/`, it is the only executable command with a literal `DETACH DELETE` (the other occurrence, in `src/graph_ops_safety.py`, is a docstring example).
  - `scripts/utils/clear_neo4j.py`: uses `destructive_guard` (line 38) but deletes everything **without a prior confirmation**.
  - `scripts/utils/wipe_neo4j.py`: asks for confirmation (`confirm()`, typing `WIPE`, lines 49 and 81) and then uses `destructive_guard` (line 87).
  - `main.py clear` (`LIMPAR TODO o banco Neo4j`, ~804-816): interactive `SIM` confirmation, skippable with the "Pular confirmação interativa" flag, and then `destructive_guard`.
- Files: `src/graph_ops_safety.py`, `main.py` (~804-816), `scripts/utils/recreate_neo4j_db.py`, `scripts/rerun_articles.py`, `scripts/utils/clear_neo4j.py`, `scripts/utils/wipe_neo4j.py`
- Current mitigation: Confirmation prompts only in `main.py clear` and `scripts/utils/wipe_neo4j.py`; `destructive_guard` reports relationship loss in `main.py clear`, `scripts/rerun_articles.py`, `clear_neo4j.py` and `wipe_neo4j.py`; nothing in `recreate_neo4j_db.py`.
- Recommendations: Give every destructive entry point, including `DROP DATABASE` in `recreate_neo4j_db.py` and `DETACH DELETE` in `scripts/rerun_articles.py`, a prior confirmation (or an explicit `--yes` for non-interactive use) and a backup/export step before the destructive command. Scripts in `scripts/utils/` should share the confirmation path.

**Secrets handling:**
- Risk: Environment-based credentials can leak through logs or exception payloads. `python-dotenv` configuration is used; environment-file contents are outside this audit.
- Files: `.env.example`, `.gitignore`, `src/config.py`, `src/llm_factory.py`
- Current mitigation: Environment-variable configuration; `.env` exclusion in `.gitignore`. This is not a credential-content audit.
- Recommendations: Keep secrets out of logs; `logger.exception` calls (e.g., `src/retrieval/cypher_agent/tools.py`) write full tracebacks to logs; confirm they never include the API key or connection URI with credentials.

**Silent exception swallowing hides security-relevant failures:**
- Risk: Broad `except Exception` in `src/migrate_opensearch/opensearch_client.py` (lines ~140, ~210) and `src/semantic/mentions.py` (~32) can hide authentication or TLS failures against OpenSearch and Neo4j.
- Files: as listed under Tech Debt.
- Current mitigation: None.
- Recommendations: Narrow the exception types and fail loudly on connection and auth errors.

## Performance Bottlenecks

**Hybrid retrieval latency depends on the backend:**
- Problem: The `graphrag` backend (`HybridCypherRetriever`) has p50 ~1.7 s versus ~0.11 s for `custom`, per the README.
- Files: `src/retrieval/hybrid.py`, `README.md` (section 1.1)
- Cause: Full-text plus vector fusion inside Cypher, executed per query.
- Improvement path: Cache query embeddings, and reuse the vector index result set between fusion arms when both backends are active.

**Single-threaded in-memory graph analytics:**
- Problem: Centrality and community detection fall back to NetworkX when GDS is unavailable, materializing the selected graph in process memory; actual footprint depends on the labels and source snapshot.
- Files: `src/graph_analysis/centrality.py` (`_pagerank_networkx`), `src/graph_analysis/communities.py`, `src/graph_analysis/topology.py`
- Cause: The fallback loads the complete graph through Python; `max_iterations` defaults to 1000.
- Improvement path: For general application analytics, use GDS or bounded subgraphs and preserve backend reporting. Do not introduce GDS into the normative Stage1 offline path: `openspec/changes/stage1-normative-degradation/tasks.md` explicitly excludes origin/GDS calls.

**Embedding requests sized by text count:**
- Problem: Request timeouts scale with `len(texts) * 0.5` seconds, and batches are sent serially.
- Files: `src/embedder.py` (lines ~605, ~657)
- Cause: One HTTP call per batch with timeouts proportional to batch size, so a single stuck batch blocks the whole run.
- Improvement path: Bounded concurrency and per-batch retry with backoff.

## Fragile Areas

**Frozen normative rules and activation are an integrity contract, not a missing feature:**
- Files: `src/normative_cluster/congelamento.py`, `src/normative_cluster/congelado/regras_v1.md`, `src/normative_cluster/congelado/regras_v2.md`, `src/normative_cluster/lexico_verificacao.py`, `openspec/changes/study-normative-text-communities/regras.md`
- Why fragile: v1 remains historical; v2 is explicitly activated by metadata in `congelamento.py`. Partial v2 metadata, modified frozen bytes, stopwords or lexicon must fail closed. A copied v2 alone is not activation, and the live rules document is not the runtime authority.
- Safe modification: Preserve both frozen files and hashes. Reuse `bloco_congelamento` and `exigir_v2`; never silently fall back to v1 or rewrite hashes to accept divergent content. Stage1 task 1.3 requires integration without emitting a new version.
- Test coverage: `tests/test_normative_cluster_emissao_materializacao.py` and `tests/test_normative_cluster_lexico_verificacao.py` exercise freeze-related contracts; external snapshot tests have explicit skips and do not prove an empirical run occurred.

**Local-only preservation of hibernated Front B:**
- Files: `docs/ops/README.md`, `.planning/PROJECT.md`, `openspec/changes/study-normative-text-communities/tasks.md`
- Why fragile: The runbook records a local orphan archive plus four base tags; restoration needs both patches and their base commits. It explicitly states that loss of the local clone loses this archive; these refs are not a published remote preservation guarantee.
- Safe modification: Preserve and verify the archive/base refs and checksums before cleanup. Do not delete archive tags as ordinary merged-branch debris. Front B is hibernated from 2026-11-27; D10 and empirical/human tasks remain open. Integrated code does not imply authorization to resume the study.
- Test coverage: Ordinary CI tests repository code, not recoverability of the local archive.

**Retrieval pipeline and entity extraction:**
- Files: `src/retrieval/entities.py` (regexes such as the `Portaria Unesp-XXX` pattern near line 126 and 766), `src/retrieval/pipeline.py`
- Why fragile: Legal-citation regexes depend on exact Portuguese formatting (e.g., `25-7-2012` date forms, `Unesp-XXX` numbering). Small corpus formatting changes break extraction silently.
- Safe modification: Add a fixture test per citation form before changing a regex; run `tests/test_theme_retrieval_queries.py` and `tests/test_context_labels.py`.
- Test coverage: Unit tests exist, but there is no corpus-level regression for extraction recall.

**Graph schema coupling:**
- Files: `src/checkpoint.py`, `src/enrich/cli.py`, `src/semantic/similarity.py`, `src/graph_analysis/*.py`, `src/retrieval/cypher_agent/queries.py`
- Why fragile: Node labels (`Norma`, `Artigo`, `Conceito`, `Tema`, `Orgao`) and relationship types (`REVOGA`, `ALTERA`, `REGULAMENTA`, `MENTIONS`) are string literals repeated across modules. A rename touches many files.
- Safe modification: Centralize labels and relationship types in `src/constants.py` and reference them; run `scripts/utils/check_schema.py` after schema changes.
- Test coverage: No test asserts that the Cypher strings and the schema constants agree.

**Migration and destructive scripts:**
- Files: `scripts/migrate_opensearch_to_neo4j.py`, `scripts/migrate_opensearch_chunks.py`, `scripts/utils/recreate_neo4j_db.py`, `scripts/repopulate_normas.py`
- Why fragile: Multi-step, non-idempotent flows that depend on the `checkpoint` state; the repo's `data/eval/graph_state_*.md` files record past inconsistent states (pre-apply, post-restore, after rebuild).
- Safe modification: Run `scripts/analyze_integrity.py` before and after each step; use `destructive_guard`.
- Test coverage: None for the scripts.

**Gradio UI state handling:**
- Files: `src/ui.py` (582 lines), `tests/test_ui.py`
- Why fragile: Chat history, filters, and rate-limit responses are assembled inline in the event handler, with error paths duplicated.
- Safe modification: Test handler outputs through `tests/test_ui.py` before changing their return tuple shape.
- Test coverage: Partial.

## Scaling Limits

**Synthetic persisted preparations have no RAM ceiling:**
- Current capacity: No explicit input-memory ceiling is promised by `src/normative_cluster/leitor_preparacao.py`; retained buffers and sparse matrices are process-local.
- Limit: Large packages can exhaust memory; local integrity validation does not make untrusted empirical ingestion safe.
- Scaling path: Keep trusted synthetic scope; define package-size/resource limits in the authenticated L1 adapter and validate before allocation where possible (`openspec/changes/stage1-normative-degradation/tasks.md`).

**Neo4j graph size:**
- Current capacity: `docs/ops/README.md` documents Front B composition/esparsity and a specific frozen capture, not a benchmark capacity. `docs/paper/paper.md` warns that topology claims conflict with the post-restore 338,350-node/531,659-relationship snapshot.
- Limit: Single-instance Neo4j with vector index on 1024-d `bge-m3` embeddings; memory for in-process NetworkX analytics is the first limit reached.
- Scaling path: Measure the selected snapshot's memory footprint before a full in-process run; use bounded graphs for application analytics. Keep normative analysis offline under D3 rather than adding origin-side GDS projections.

**Rate limiter capacity:**
- Current capacity: 10 requests per 60 s, global (see Known Bugs).
- Limit: Breaks down with more than one concurrent user.
- Scaling path: Key by a real per-session identifier from Gradio request context and move state to a shared store if more than one process is run.

## Dependencies at Risk

**RISK-05 — dependency drift without a lockfile, with a verified CI incident:**
- Risk: Most entries use lower bounds only (`neo4j>=5.0`, `gradio>=6.7.0`, `openai>=1.0`, `langchain>=0.3.0`, `langgraph>=0.2.0`, `sentence-transformers>=2.2.0`). Only `neo4j-graphrag==1.19.*` is pinned. LangChain and Gradio have had breaking releases.
- Files: `requirements.txt`, `.github/workflows/tests.yml`, `tests/test_normative_cluster_comunidades.py`, `openspec/changes/study-normative-text-communities/tasks.md`
- Impact: Fresh installs can pull incompatible majors; CI (`.github/workflows/tests.yml`) installs unpinned, so test results can change without code changes.
- Verified evidence (read-only GitHub Actions logs, 2026-11-27): Tests run `46044035684` at `8842b867a5b3027679ebfde07da93218f7e2fd58` installed `networkx-3.7`. Its test step failed `GrafoSemArestasTest::test_biblioteca_lanca_zero_division_sem_arestas_o_que_justifica_a_guarda` with `AssertionError: ZeroDivisionError not raised`. The study task 3.5 documents the 3.6.1 exception assumption. This incident is directly verified, not solely a user report; the same run also had four separate fault-injection failures, not attributed here to NetworkX.
- Current mitigation: `tests/test_normative_cluster_comunidades.py` now tests the application guard independently of library behavior, including mocked 0.0/1.0/NaN results and `assert_not_called`. The fix is visible in commit `e049f41316ea4980483c2f9b188250fe076d7021`; the failing historical test is not a current known bug. The then-HEAD `d547842` had successful Tests run `46055055372`. The dependency reproducibility risk remains: `networkx>=3.0`, no lockfile and CI installs `pip install -r requirements.txt` plus unpinned pytest.
- Migration plan: Generate a reviewed lock/constraints file (`pip-compile` or equivalent) and use it in CI and local replays. The Stage 1 manifest already records effective versions and the numeric/BLAS/thread environment (`src/normative_cluster/stage1.py`), which detects drift between replays but does not prevent it; `threadpoolctl` is imported directly there without being listed in `requirements.txt`. Preserve semantic guard tests rather than restoring a dependency-internal exception assertion. RISK-05 is proposed in `.planning/REQUIREMENTS.md`; no new priority is assigned here.

**Dependabot is configured but no lockfile exists:**
- Files: `.github/dependabot.yml`, `requirements.txt`
- Impact: Dependabot updates cannot be reproduced locally or in CI.
- Migration plan: Commit a constraints file used by both CI and local setup.

## Missing Critical Features

**Stage 1 and Stage 2 are implemented offline; the empirical runs and the D3 chain are missing:**
- Problem: The authenticated deterministic Stage 1 bundle (authenticated L1, composition of existing normative algorithms, deterministic products separate from clock/path/exec-id receipts, environment/provenance manifests and exact-hash replays) is implemented and verified with signed fixtures, and the Stage 2 manifest, controls and report are implemented in fixtures. Neither has run on empirical input: Stage 1 task 5.2 and Stage 2 tasks 3.1/3.2 are open. Both need GPG-signed L1 packages from the D3 chain, which is not provisioned, and explicit authorization.
- Files: `openspec/changes/stage1-normative-degradation/tasks.md`, `openspec/changes/stage2-controlled-retrieval-ablation/tasks.md`, `src/normative_cluster/stage1.py`, `src/normative_cluster/entrada_l1.py`, `src/evaluation/structural_stage2.py`, `docs/ops/README.md`, `.planning/ROADMAP.md`
- Blocks: Claiming MOD-01..MOD-04 complete. Use norms, not 54 questions, as Stage1 units; distinguish 8,764 numeric IDs from usable post-exclusion U_corpus. Preserve D5 inconclusion and do not invent later retrieval stages. Stage 2 output without authorization is `synthetic_offline_mechanism_only`.

**Academic conclusions remain quarantined:**
- Problem: Warnings in `docs/paper/paper.md`, `docs/presentation/slides.md`, `docs/paper/paper_metrics.md` and `data/eval/retrieval_only_validation.md` prohibit citing/submitting the drafts. Their documented sample, replication and topology defects are not resolved by synthetic tests.
- Blocks: Academic publication or reuse of draft H1–H3 conclusions as evidence. `docs/ops/README.md` records Front B coverage U_cmp=74 (0.87%) and D9 single evaluator; do not extrapolate that coverage or manufacture inter-rater agreement.

**No end-to-end test of the chat path:**
- Problem: The Gradio chat flow, retrieval pipeline, and Neo4j are not exercised together in CI; `tests.yml` runs `pytest tests/` with no Neo4j service.
- Blocks: Confident refactoring of `src/retrieval/pipeline.py` and `src/ui.py`.

**No observability for LLM and Neo4j latency or failures:**
- Problem: Logging is `logging` plus `print` statements (e.g., `src/semantic/mentions.py` prints `[INFO]` lines); there is no metrics or tracing.
- Blocks: Diagnosing the latency regressions described in the performance section.

## Test Coverage Gaps

**External inputs and service integration are not guaranteed by a green offline suite:**
- What's not tested: Authorized D3 extraction and the empirical Stage 1 and Stage 2 runs. GPG trust/provenance checks are tested, but only against a disposable issuer and fixture packages (`tests/test_normative_cluster_stage1.py`); no real D3 package or production issuer key has been exercised. `src/normative_cluster/materializar_rq1.py` (disposable Neo4j in a network namespace) has no CI coverage beyond the offline-metadata contract in `tests/test_normative_cluster_rq1_exploratorio.py`.
- Files: `tests/normative_emissao_fixtures.py`, `tests/test_normative_emissao_fixtures.py`, `tests/test_normative_cluster_acesso.py`, `tests/test_normative_cluster_cadeia_cli_e2e.py`, `.github/workflows/tests.yml`
- Risk: `snapshot_externo` skips when `NORMATIVE_SNAPSHOT` is absent. The five `DriverRealSemServidorTest` cases skip if the neo4j Python package is absent; even when run, they construct/validate driver objects without connecting, not live-server RO enforcement. CI defines no Neo4j service or external snapshot provisioning. Do not interpret these as authenticated source acceptance.
- Priority: High for empirical acceptance; preserve offline execution without provisioning or querying the source.

**Mira is suspended, not a passing review gate:**
- What's not tested: Independent automated Mira review is unavailable while its workflows are manually disabled.
- Files: `docs/ops/README.md`, `AGENTS.md`, `.github/workflows/mira-review.yml`, `.github/workflows/mira-push-review.yml`
- Risk: During the documented quota suspension, `tests.yml` is the only mandatory workflow. Internal Orchestrator review is explicitly non-formal and cannot be reported as a GitHub check or branch-protection satisfaction.
- Priority: Follow the documented suspension; do not add a blocking Mira requirement or reactivation claim without evidence.

**Graph write scripts:**
- What's not tested: `scripts/migrate_opensearch_to_neo4j.py`, `scripts/utils/*.py`, `scripts/create_semantic_relationships.py`, `scripts/repopulate_normas.py`.
- Files: `scripts/`
- Risk: Data loss or relationship loss during migrations; `destructive_guard` has no test assertion for the report path beyond its own module.
- Priority: High

**Enrichment pipeline:**
- What's not tested: `src/enrich/articles.py`, `src/enrich/site_news.py`, `src/enrich/norms.py` (batch MERGE behavior and checkpoint resume).
- Files: `src/enrich/`
- Risk: Duplicate nodes or incomplete resumes after interruption.
- Priority: High

**Rate limiter and sanitizer edge cases:**
- What's not tested: Per-client limiting and Portuguese prompt-injection variants. (The double-sanitize behavior in `src/ui.py` *is* covered by `tests/test_ui.py:683-695`, for `\x00` and `DE\x00LETE`.)
- Files: `src/rate_limiter.py`, `src/utils/sanitize.py`
- Risk: Regressions in input protection go unnoticed.
- Priority: Medium

**Scale of the suite:**
- The checkout tracks 84 `tests/test_*.py` modules, including extensive normative synthetic coverage. Test-file count is not empirical acceptance or coverage percentage. `tests/test_semantic_verify_and_safeguard.py` covers semantic safeguard behavior; graph writes and real service paths require separate evidence.
- Priority: Medium

---

*Concerns audit: 2026-11-28 (refreshed at `7e882af`; previous map at `d547842`, 2026-11-27)*
