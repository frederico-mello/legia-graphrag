---
last_mapped_commit: 7e882af
last_mapped_at: 2026-11-28
---
# External Integrations

**Analysis Date:** 2026-11-28

## APIs & External Services

**LLM providers (chat/completion):**
- OpenRouter (default) - Main LLM gateway; default model `qwen/qwen3.6-plus`.
  - Base URL: `https://openrouter.ai/api/v1` (`src/llm_factory.py` `DEFAULT_BASE_URLS`, `src/legia_graphrag.py` `OPENROUTER_API_URL`)
  - SDK/Client: `openai` (OpenAI-compatible) via `neo4j_graphrag` `OpenAILLM`
  - Auth: `OPENROUTER_API_KEY` (or `LLM_API_KEY`)
- OpenAI - Optional provider (`LLM_PROVIDER=openai`), base `https://api.openai.com/v1`.
  - SDK/Client: `openai`
  - Auth: `OPENAI_API_KEY`
- Anthropic - Optional provider (`LLM_PROVIDER=anthropic`), base `https://api.anthropic.com`.
  - SDK/Client: `neo4j_graphrag` `AnthropicLLM` (`src/llm_factory.py`)
  - Auth: `ANTHROPIC_API_KEY`
- Inception Labs - Optional OpenAI-compatible provider, base `https://api.inceptionlabs.ai/v1`, default model `mercury-2`.
  - SDK/Client: `DirectLLM` wrapper over `openai` (`src/llm_factory.py`)
  - Auth: `INCEPTION_API_KEY`
- Maritaca AI (Sabiá) - Optional OpenAI-compatible provider, base `https://chat.maritaca.ai/api/v1`.
  - SDK/Client: `DirectLLM` wrapper over `openai`
  - Auth: `MARITACA_API_KEY`
- Ollama (local) - Optional LLM and default embeddings backend, base `http://localhost:11434` (`OLLAMA_BASE_URL`).
  - SDK/Client: `neo4j_graphrag` `OllamaLLM`; direct HTTP in `src/embedder.py` (`/api/embed`)
  - Auth: none

**Cypher agent LLM:**
- `src/retrieval/cypher_agent/agent.py` has its own provider-to-URL map (openrouter, openai, inception, maritaca), overridable by `CYPHER_AGENT_PROVIDER`, `CYPHER_AGENT_MODEL`, `CYPHER_AGENT_BASE_URL`, `CYPHER_AGENT_API_KEY`. Built on `langgraph` and `openai`.

**Embeddings:**
- Ollama - Default embeddings provider (`EMBED_PROVIDER=ollama`, model `bge-m3:latest`), `src/embedder.py`. Reference: Ollama `/api/embed`.
  - Auth: none (`EMBED_BASE_URL` / `OLLAMA_BASE_URL`)
- OpenRouter embeddings - Fallback and alternative (`EMBED_PROVIDER=openrouter`, model `BAAI/bge-m3`), `src/embedder.py` (`OPENROUTER_BASE_URL` default `https://openrouter.ai/api/v1`).
  - Auth: `OPENROUTER_API_KEY` / `EMBED_API_KEY`
- Local `sentence-transformers` models - Used for keyword/similarity work in `src/enrich/` and `src/semantic/`; model weights are fetched from the Hugging Face hub on first use (no explicit endpoint in code).

**Reranking:**
- Cohere Rerank v2 - `https://api.cohere.com/v2/rerank`, default model `rerank-v4.0-fast` (`src/retrieval/reranker.py`).
  - Auth: `COHERE_API_KEY`
- ZeroEntropy - `https://api.zeroentropy.dev`, default model `zerank-2` (`src/retrieval/reranker.py`).
  - Auth: `ZEROENTROPY_API_KEY`
- Retry/backoff and timeouts are configured in `src/retrieval/reranker.py` (`DEFAULT_MAX_ATTEMPTS=3`, `DEFAULT_TIMEOUT=60.0`).

**Public data sources (ingest only):**
- `scripts/ingest_news.py` and `src/enrich/site_news.py` reference UNESP news pages (`https://www2.unesp.br/noticias/...`) as sample record URLs in the news ingestion format; no live HTTP fetch is wired in these files.
- `main.py` documents `OPENSEARCH_URI=https://ia-opensearch.tools.unesp.br` as an example deployment value in its help text.

**Normative study isolation:**
- Do not route normative Stage 1 through the application's LLM, embedding, live Neo4j or OpenSearch integrations. Its contract requires offline analysis, zero LLM calls and no source mutation (`openspec/changes/stage1-normative-degradation/proposal.md`, `tasks.md`).
- `src/normative_cluster/vetorizacao.py` uses local TF-IDF, `agrupamento.py` uses KMeans, and `comunidades.py` uses NetworkX Louvain rather than projecting GDS on the source instance.
- The integrated Stage 1 path (`src/normative_cluster/stage1.py` → `entrada_l1.py` → `diagnostico_normativo.py`) reads only a local package directory. `tests/test_normative_cluster_stage1.py` runs the integrated analysis with failing sentinels on socket resolution/connection and on `neo4j.GraphDatabase.driver` / `AsyncGraphDatabase.driver`, so any network or origin-driver use aborts the test.
- The Stage 2 reading (`src/evaluation/structural_stage2.py`) is pure computation over `structural_study.describe` output plus two repository files: the preregistration (hash-pinned) and `data/raw/testes-rag-tema-11.csv` (hash-pinned). It opens no service connection.

## Data Storage

**Graph database (primary):**
- Neo4j - Knowledge graph of legal norms (`Norma`, articles, concepts, themes, mentions) and vector/fulltext indexes.
  - Connection: `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`
  - Client: official `neo4j` driver (`GraphDatabase.driver`) with a shared singleton in `src/legia_graphrag.py` (pool size 50, acquisition timeout 30s, max lifetime 3600s, `verify_connectivity()` on creation). Also used in `main.py`, `src/enrich/cli.py`, `src/semantic/cli.py`, and `scripts/utils/*.py`.
  - GraphRAG layer: `neo4j-graphrag` (`VectorRetriever`, `HybridRetriever`, `SimpleKGPipeline`, `create_vector_index`).
  - Graph analytics: Neo4j Graph Data Science (optional, PageRank/community detection) with networkx fallback (`src/graph_analysis/`, `scripts/utils/probe_gds.py`).

**Search / legacy document store:**
- OpenSearch - Source of legal text chunks migrated into Neo4j (`src/migrate_opensearch/`, `scripts/migrate_opensearch_to_neo4j.py`, `scripts/migrate_opensearch_chunks.py`, `scripts/repopulate_normas.py`).
  - Connection: `OPENSEARCH_URI` (default `https://localhost:9200`), `OPENSEARCH_USER`, `OPENSEARCH_PASSWORD`, `OPENSEARCH_INDEX`, `OPENSEARCH_VERIFY_CERTS`
  - Client: `opensearch-py` (`opensearchpy.OpenSearch`, timeout 60s, `_source` filtering to skip `full_text`)
  - Hybrid retrieval backend selection: `HYBRID_RETRIEVER_BACKEND`

**Local file storage:**
- `data/raw/` - Input CSV datasets (`testes-rag.csv`, `testes-rag-annotated.csv`), described in `data/raw/DATASET.md`.
- `data/eval/` - Evaluation outputs: JSON (`graph_stats.json`, `smoke_e2e_result.json`), Markdown reports, PNG figures.
- `graphify-out/` - Knowledge graph artifacts (`graph.json`, `graph.html`, `GRAPH_REPORT.md`, `cache/`).
- `.task_orchestrator/` - Local task orchestration state.
- Embedding cache is in-process LRU (`src/embedder.py`, `EMBED_CACHE_MAX_SIZE`); no external cache service.

**Caching:**
- In-memory only (LRU in `src/embedder.py`, `src/evaluation/cache.py`). No Redis or Memcached.

**File Storage:**
- Local filesystem only. No S3/GCS/Blob integration detected.

**D3 evidence boundary (operational contract, not completed L1 integration):**
- `docs/ops/README.md` specifies **Dump L0 → ephemeral RO container + C2 facade → GPG-signed L1 packages**, replacing live RBAC as the study's approved reading strategy. L0 is a frozen Neo4j snapshot; L1 is the signed deterministic input/evidence for offline replay.
- `src/normative_cluster/leitura_local.py` validates local synthetic contracts/hashes but explicitly does not authenticate origin. Synthetic snapshot integrity is not proof of an authorized or signed empirical L1.
- `src/normative_cluster/__main__.py` retains `exportar --fonte real` with explicit credential modality and two TTY gates; `src/normative_cluster/exportacao_operacional.py` and `fontes_leitura.py` implement access plumbing. Its presence does not authorize source access, supersede D3 or complete GPG verification.
- Authenticated L1 verification is implemented in `src/normative_cluster/entrada_l1.py::ler_l1`: detached GPG signature checked with the system `gpg` binary in a throwaway home (no keyserver or key retrieval), trusted issuer fingerprint supplied by the operator, payload hashes, L0/C2 provenance, frozen references and an external D11 base hash, with refusal before analysis. It is verified with signed fixtures only (tasks 1.1–1.3 of `openspec/changes/stage1-normative-degradation/tasks.md`). No real D3 package has been read and the D3 chain that would emit one is not provisioned, so do not present the reader as exercised on empirical input.
- Exploratory RQ1 path (not D3): `src/normative_cluster/materializar_rq1.py` starts a disposable Neo4j from a selective copy of a researcher-supplied backup, read-only, bound to loopback (`127.0.0.1:17687`) inside a network namespace that must contain only `lo`, with HTTP, backup and metrics disabled. `src/normative_cluster/acesso.py` admits this as environment `copia_offline` only on that host. It never connects to the main instance and its output is labelled as a convenience, non-confirmatory input (`atestacao_d3: False`).
- Frente B is reversibly hibernated; reference capture is `captura-2026-11-26f`, with `U_cmp=74`. `docs/ops/README.md` documents local preservation refs, not remote backup. `.planning/PROJECT.md` and `.planning/ROADMAP.md` state that the preservation tag is not published on origin and D10 remains open. These measurements are preserved evidence, not a newly executed Stage 1.

## Authentication & Identity

**Application auth (UI):**
- Gradio basic auth, enabled when both `GRADIO_USER` and `GRADIO_PASSWORD` are set (`main.py`, around lines 659-663). Otherwise the UI is unauthenticated.
- Process-wide, in-memory rate limiting (not per session): `src/rate_limiter.py`, tuned by `RATE_LIMIT_WINDOW` and `RATE_LIMIT_MAX`. `src/ui.py:403` keys the limiter by `os.getenv("GRADIO_CLIENT_ID", "gradio-user")`, a single value per process, so all users share one quota.
- Query length cap: `MAX_QUERY_LENGTH`.

**Service auth:**
- API-key bearer tokens for each LLM, embedding, and reranker provider (see env var names above).
- Username/password basic auth for Neo4j and OpenSearch.
- OpenSearch TLS verification toggled by `OPENSEARCH_VERIFY_CERTS`.
- Study-specific reading configuration uses separate `NEO4J_LEITURA_URI`, `NEO4J_LEITURA_USER`, `NEO4J_LEITURA_PASSWORD`, and `NEO4J_LEITURA_DATABASE`, explicitly supplied to the reading layer rather than falling back to application credentials (`src/normative_cluster/fontes_leitura.py`, `acesso.py`). This existing credential path is distinct from future authenticated L1 provenance.

**Identity provider:**
- None. No OAuth/OIDC/SSO integration.

## Monitoring & Observability

**Error Tracking:**
- None detected (no Sentry or similar SDK).

**Logs:**
- Python `logging` module across `src/` and `main.py`; progress and status printed to stdout (`src/enrich/progress.py`). Structured log sink not configured.

**Code quality / review integrations:**
- Codacy - Static analysis config in `.codacy/codacy.yaml`.
- Mira - Tracked review workflow definitions (`.github/workflows/mira-review.yml`, `mira-push-review.yml`), tuned by `.mira.yaml`, are **suspended**, not active review gates. `docs/ops/README.md` §3 records manual disabling since 2026-10-25 and continuing lack of OpenCode Go quota (`OPENCODE_GO_API_KEY`). Internal Orchestrator review is not a formal GitHub check.

## CI/CD & Deployment

**Hosting:**
- Not deployed by repo configuration. Runs locally or on a developer machine as a Gradio app (`python main.py ui`; without a subcommand, `main.py` only prints the help).

**CI Pipeline:**
- GitHub Actions:
  - `.github/workflows/tests.yml` - Runs `PYTHONPATH=src python -m pytest tests/ -q` on push to `main`/`master` and on PRs, Python 3.12, `actions/checkout@v7`, `actions/setup-python@v7` with pip cache.
  - `.github/workflows/mira-review.yml` and `mira-push-review.yml` - Suspended review definitions; only `tests.yml` is mandatory while suspension lasts (`docs/ops/README.md`, `AGENTS.md`). Mira becomes mandatory again when quota and workflow activation return.
- Dependabot - `.github/dependabot.yml`.
- CI resolves open dependency constraints anew with pip; there is no lockfile or database service in `.github/workflows/tests.yml`. RISK-05/RISK-06 remain proposed work in `.planning/REQUIREMENTS.md`, not delivered reproducibility/integration guarantees.

## Environment Configuration

**Required env vars (at least one LLM path and the graph store):**
- `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` - Graph database access (required for almost all commands)
- `LLM_PROVIDER` plus the matching key (`OPENROUTER_API_KEY` for the default path) - Chat model
- `EMBED_PROVIDER` / `OLLAMA_BASE_URL` (default local Ollama) or `OPENROUTER_API_KEY` - Embeddings
- `OPENSEARCH_URI`, `OPENSEARCH_USER`, `OPENSEARCH_PASSWORD` - Only for migration and OpenSearch-backed retrieval

**Optional:**
- `GRADIO_USER`, `GRADIO_PASSWORD` - Enable UI login
- `COHERE_API_KEY` or `ZEROENTROPY_API_KEY` - Enable a reranker

**Secrets location:**
- `.env` file loaded by `python-dotenv` at process start (local only). A template `.env.example` is tracked at repo root; `.env` is git-ignored (`.gitignore`). Secrets are not checked into the repository.
- CI secrets are held in GitHub repository secrets.

## Webhooks & Callbacks

**Incoming:**
- None in application code. GitHub Actions workflows are triggered by GitHub events (`pull_request`, `issue_comment`, `push`) and not by app endpoints.

**Outgoing:**
- None beyond the provider API calls listed above.

---

*Integration audit: 2026-11-28 (refreshed at `7e882af`; previous map at `d547842`, 2026-11-27)*
