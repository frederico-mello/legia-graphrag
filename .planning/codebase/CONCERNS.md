---
last_mapped_commit: ffd3aefd9669be9d88dd198c9b2852a14c161b54
last_mapped_at: 2026-11-27
---
# Codebase Concerns

**Analysis Date:** 2026-11-27

## Tech Debt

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
- Issue: About 38 bare or broad `except` clauses in `src/` and `main.py`, several of which swallow errors completely.
- Files: `src/semantic/mentions.py` (lines ~32-33), `src/graph_analysis/communities.py` (~104), `src/graph_analysis/centrality.py` (~77, ~153), `src/migrate_opensearch/opensearch_client.py` (~140, ~210)
- Impact: Failures in graph analytics (e.g., GDS community or PageRank calls falling back silently) produce plausible but wrong metrics with no signal.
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

**UI exposed without authentication by default:**
- Risk: `demo.launch()` is called with `share` from a CLI flag and binds Gradio's default host. Authentication is only enabled when Gradio credentials are configured; otherwise the chat UI, which triggers Neo4j and LLM calls billed to the operator, is open to anyone who can reach the port. `--share` creates a public tunnel.
- Files: `main.py` (lines ~661-688, `auth = None` unless `gradio_user`/`gradio_password` set; `demo.launch(server_port=args.port, share=args.share, auth=auth)`)
- Current mitigation: Optional basic auth via env vars; rate limiter (see Known Bugs, it is global).
- Recommendations: Refuse to start with `--share` or a non-loopback bind unless auth is set; document the auth env vars in `.env.example`; bind to `127.0.0.1` by default.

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
- Risk: `.env` is loaded through `python-dotenv`; the repo ships `.env.example` only and `.gitignore` excludes `.env`. Credentials used: `NEO4J_PASSWORD`, `OPENROUTER_API_KEY`, `OLLAMA_BASE_URL`, Gradio credentials. No hard-coded secret literals were found in `src/`, `main.py`, or `scripts/`.
- Files: `.env.example`, `.gitignore`, `src/config.py`, `src/llm_factory.py`
- Current mitigation: Environment-variable configuration; `.env` ignored.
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
- Problem: Centrality and community detection fall back to NetworkX when GDS is unavailable, and the full ~280k-node graph is loaded into memory.
- Files: `src/graph_analysis/centrality.py` (`_pagerank_networkx`), `src/graph_analysis/communities.py`, `src/graph_analysis/topology.py`
- Cause: The fallback loads the complete graph through Python; `max_iterations` defaults to 1000.
- Improvement path: Require GDS for full-graph runs, use sampled subgraphs for the networkx path, and record which backend ran.

**Embedding requests sized by text count:**
- Problem: Request timeouts scale with `len(texts) * 0.5` seconds, and batches are sent serially.
- Files: `src/embedder.py` (lines ~605, ~657)
- Cause: One HTTP call per batch with timeouts proportional to batch size, so a single stuck batch blocks the whole run.
- Improvement path: Bounded concurrency and per-batch retry with backoff.

## Fragile Areas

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

**Neo4j graph size:**
- Current capacity: ~26k norms, ~280k nodes, ~700k relationships (README).
- Limit: Single-instance Neo4j with vector index on 1024-d `bge-m3` embeddings; memory for in-process NetworkX analytics is the first limit reached.
- Scaling path: Use GDS for analytics; keep NetworkX only for sampled subgraphs.

**Rate limiter capacity:**
- Current capacity: 10 requests per 60 s, global (see Known Bugs).
- Limit: Breaks down with more than one concurrent user.
- Scaling path: Key by a real per-session identifier from Gradio request context and move state to a shared store if more than one process is run.

## Dependencies at Risk

**Unbounded or wide version ranges in `requirements.txt`:**
- Risk: Most entries use lower bounds only (`neo4j>=5.0`, `gradio>=6.7.0`, `openai>=1.0`, `langchain>=0.3.0`, `langgraph>=0.2.0`, `sentence-transformers>=2.2.0`). Only `neo4j-graphrag==1.19.*` is pinned. LangChain and Gradio have had breaking releases.
- Files: `requirements.txt`
- Impact: Fresh installs can pull incompatible majors; CI (`.github/workflows/tests.yml`) installs unpinned, so test results can change without code changes.
- Migration plan: Generate a lockfile (`pip-compile` or `uv lock`) and pin CI to it.

**Dependabot is configured but no lockfile exists:**
- Files: `.github/dependabot.yml`, `requirements.txt`
- Impact: Dependabot updates cannot be reproduced locally or in CI.
- Migration plan: Commit a constraints file used by both CI and local setup.

## Missing Critical Features

**No end-to-end test of the chat path:**
- Problem: The Gradio chat flow, retrieval pipeline, and Neo4j are not exercised together in CI; `tests.yml` runs `pytest tests/` with no Neo4j service.
- Blocks: Confident refactoring of `src/retrieval/pipeline.py` and `src/ui.py`.

**No observability for LLM and Neo4j latency or failures:**
- Problem: Logging is `logging` plus `print` statements (e.g., `src/semantic/mentions.py` prints `[INFO]` lines); there is no metrics or tracing.
- Blocks: Diagnosing the latency regressions described in the performance section.

## Test Coverage Gaps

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
- The suite has 17 test modules (`tests/test_*.py`) with 427 test functions, all under `tests/`. `src/graph_analysis/visualize.py` and `src/migrate_opensearch/` have no dedicated test file; `src/semantic/` is covered only by `tests/test_semantic_verify_and_safeguard.py`.
- Priority: Medium

---

*Concerns audit: 2026-11-27*
