---
last_mapped_commit: 7e882af
last_mapped_at: 2026-11-28
---
# Technology Stack

**Analysis Date:** 2026-11-28

## Languages

**Primary:**
- Python 3.12 - All application, CLI, retrieval, enrichment, evaluation, and script code (`main.py`, `src/`, `scripts/`, `tests/`). CI pins Python `3.12` in `.github/workflows/tests.yml`.

**Secondary:**
- Markdown / CSV - Corpus and evaluation data (`data/raw/testes-rag.csv`, `data/eval/`, `testes-rag.csv` at repo root).
- Cypher - Neo4j graph queries built in `src/retrieval/cypher.py`, `src/retrieval/cypher_agent/queries.py`, and `src/semantic/`.

## Runtime

**Environment:**
- CPython 3.12 (per CI). No `.python-version`, `pyproject.toml`, `setup.py`, or Dockerfile is present.
- Entry point: `python main.py <subcommand>`, with subcommands `migrate`, `repopulate`, `enrich`, `semantic`, `embeddings`, `query`, `ui`, `status` and `clear` defined in `main.py`. The Gradio UI opens with `python main.py ui`; with no subcommand the program only prints the help and exits (`main.py`, `main()`).

**Package Manager:**
- pip, driven by `requirements.txt` (unpinned lower bounds, except `neo4j-graphrag==1.19.*`).
- Lockfile: missing. No `requirements.lock`, `poetry.lock`, or `uv.lock` is tracked. Builds resolve to the latest compatible versions at install time.
- Reproducibility remains proposed RISK-05 in `.planning/REQUIREMENTS.md` and Phase 5 in `.planning/ROADMAP.md`; pip caching in `.github/workflows/tests.yml` is not a lockfile.

## Frameworks

**Core:**
- `neo4j` (>=5.0) - Official Neo4j Python driver. Used directly in `src/legia_graphrag.py` (connection pool: `max_connection_pool_size=50`), `main.py`, `src/enrich/cli.py`, `src/semantic/cli.py`.
- `neo4j-graphrag` (==1.19.*) - GraphRAG building blocks: `SimpleKGPipeline`, `VectorRetriever`, `GraphRAG`, `HybridRetriever`, `create_vector_index`, and `Embedder`/`LLM` base classes. Imported in `src/legia_graphrag.py`, `src/retrieval/hybrid.py`, `src/embedder.py`, `src/prompts/__init__.py`.
- `langgraph` (>=0.2.0) - Stateful multi-agent orchestration for the Cypher agent (`src/retrieval/cypher_agent/agent.py`).
- `langchain` / `langchain-core` / `langchain-openai` (>=0.3.0) - Message types and the OpenAI-compatible chat model wrapper (`langchain_core` imported in `src/legia_graphrag.py`, `src/prompts/`, `src/retrieval/`).
- `langchain-community` (>=0.3.0) - Text splitters and document loaders.
- `gradio` (>=6.7.0) - Web UI served by `main.py` (`demo.launch(server_port=..., share=..., auth=...)`) and built in `src/ui.py`.
- `opensearch-py` (>=2.0) - OpenSearch client, `src/migrate_opensearch/opensearch_client.py` (imported as `opensearchpy`).

**Testing:**
- `pytest` - Test runner. Installed ad hoc in CI (`pip install pytest`), not listed in `requirements.txt`. Command: `PYTHONPATH=src python -m pytest tests/ -q` (`.github/workflows/tests.yml`).
- `unittest` - Standard-library test base class used by many test modules in `tests/`.

**Build/Dev:**
- No build tool. Run scripts directly with `python`.
- `dependabot` - Dependency update bot configured in `.github/dependabot.yml`.

## Key Dependencies

**Critical:**
- `neo4j-graphrag==1.19.*` - Pinned minor version; the whole retrieval and KG-build pipeline depends on its API. Note `src/llm_factory.py` documents that `neo4j_graphrag`'s `OpenAILLM` is incompatible with OpenAI SDK > 2.20, which is why `DirectLLM` bypasses it for OpenAI-compatible providers.
- `openai` (>=1.0) - Client for every OpenAI-compatible endpoint (OpenRouter, OpenAI, Inception, Maritaca, Cypher agent). Used by `src/llm_factory.py` (`DirectLLM`) and `src/retrieval/cypher_agent/agent.py`.
- `sentence-transformers` (>=2.2.0) and `scikit-learn` (>=1.3.0) - Local embedding and TF-IDF / similarity utilities (`src/enrich/keywords.py`, `src/semantic/similarity.py`).
- `numpy` (>=1.24) - Vector math for embeddings and similarity.
- `python-dotenv` (>=1.2.2) - Loads `.env` at startup (`from dotenv import ...` in `main.py`, `src/config.py` consumers).

**Infrastructure:**
- `matplotlib` (>=3.7) - Evaluation figures (`src/graph_analysis/visualize.py`, `src/evaluation/report.py`; figures under `data/eval/figures/`).
- `networkx` (>=3.0) - Graph analysis fallback when Neo4j GDS is unavailable (`src/graph_analysis/centrality.py`, `communities.py`, `topology.py`).
- `networkx>=3.0` is also the direct offline normative graph/community engine, not just a fallback: `src/normative_cluster/grafo.py` and `src/normative_cluster/comunidades.py` use induced graphs and NetworkX Louvain (seed 42, resolution 1.0, no weights). `src/normative_cluster/vetorizacao.py`, `agrupamento.py`, and `comparacao.py` use scikit-learn TF-IDF, KMeans, silhouette and partition metrics.
- `scipy` (>=1.10) and `pandas` (>=2.0) - Evaluation statistics and tabular reporting (`src/evaluation/`, `scripts/aggregate_paper_metrics.py`).
- `requests` - Direct HTTP calls (imported in the repo; used alongside `urllib`).
- `pydantic` - Imported in the codebase; not listed in `requirements.txt` (transitive via `langchain-core` / `gradio`).
- `threadpoolctl` - Imported directly by `src/normative_cluster/stage1.py` (`threadpool_limits(limits=1)`, `threadpool_info` recorded in the Stage 1 manifest); not listed in `requirements.txt` (transitive via `scikit-learn`).
- GnuPG (`gpg` system binary) - Invoked through `subprocess` by `src/normative_cluster/entrada_l1.py` to verify the detached L1 signature, and by `tests/stage1_l1_fixtures.py` to create a disposable issuer. It is not a Python dependency; `.github/workflows/tests.yml` does not install it explicitly and relies on the runner image.
- Neo4j server binaries (`neo4j`, `neo4j-admin`), Java and `ip`/`unshare` - Used only by the exploratory RQ1 materialization (`src/normative_cluster/materializar_rq1.py` and the commands in `openspec/changes/stage1-normative-degradation/ensaio-exploratorio-rq1.md`), on the researcher's machine. Not exercised in CI.

**Constraints versus recorded versions:**
- Treat `requirements.txt` as install constraints, not an inventory of installed versions: `neo4j>=5.0`, `scikit-learn>=1.3.0`, `networkx>=3.0`, and `gradio>=6.7.0` have no upper bounds. `neo4j-graphrag==1.19.*` pins a release series, not a single patch.
- `src/normative_cluster/versoes.py` records reference measurements: Python 3.12.3, Neo4j driver 6.1.0, scikit-learn 1.8.0, NetworkX 3.6.1, SciPy 1.17.1, pandas 3.0.2, NumPy 2.4.4, python-dotenv 1.2.2, and server Neo4j 2026.04.0 enterprise. These are documented measurements, not resolver constraints or verified current installations; Gradio is not included in that measurement table.
- `python -m src.normative_cluster versoes --json` compares installed distribution metadata against those references; it does not connect to or verify the server (`src/normative_cluster/versoes.py`). CI installs `requirements.txt` plus unpinned pytest on Python 3.12 without a Neo4j service (`.github/workflows/tests.yml`).

## Configuration

**Environment:**
- Configuration is read from environment variables, optionally loaded from a `.env` file via `python-dotenv`. Template: `.env.example` at repo root (exists; contents intentionally not reproduced here).
- Central config modules: `src/config.py` (dataclasses `LLMConfig`, `EmbeddingConfig`, `get_llm()`, `get_embeddings()`), `src/constants.py`, `src/retrieval/constants.py`, `src/migrate_opensearch/config.py`.
- Key env var groups (names only):
  - Neo4j: `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`
  - OpenSearch: `OPENSEARCH_URI`, `OPENSEARCH_USER`, `OPENSEARCH_PASSWORD`, `OPENSEARCH_INDEX`, `OPENSEARCH_VERIFY_CERTS`
  - LLM selection: `LLM_PROVIDER` (default `openrouter`), `LLM_MODEL` (default `qwen/qwen3.6-plus`), `LLM_API_KEY`, `LLM_BASE_URL`, `KEYWORD_LLM_MODEL`
  - Embeddings: `EMBED_PROVIDER` (default `ollama`), `EMBED_MODEL_NAME` (default `bge-m3:latest`), `EMBED_BASE_URL`, `EMBED_API_KEY`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION`, `EMBED_MAX_WORKERS`, `EMBED_SUB_BATCH_SIZE`, `EMBED_CACHE_MAX_SIZE`, `EMBEDDING_BATCH_SIZE`
  - Provider keys: `OPENROUTER_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `INCEPTION_API_KEY`, `MARITACA_API_KEY`, `COHERE_API_KEY`, `ZEROENTROPY_API_KEY`
  - Cypher agent: `CYPHER_AGENT_PROVIDER`, `CYPHER_AGENT_MODEL`, `CYPHER_AGENT_BASE_URL`, `CYPHER_AGENT_API_KEY`
  - Local Ollama: `OLLAMA_BASE_URL` (default `http://localhost:11434`), `OLLAMA_EMBED_MODEL`, `OLLAMA_EMBED_DIMENSIONS`
  - Retrieval tuning: `HYBRID_RETRIEVER_BACKEND`, `HYBRID_ALPHA`, `HYBRID_BETA`, `SIMILARITY_THRESHOLD`, `VECTOR_INDEX_NAME`, `FULLTEXT_INDEX_NAME`, `CHUNK_SIZE`
  - UI: `GRADIO_USER`, `GRADIO_PASSWORD` (enables basic auth in `main.py`), `GRADIO_CLIENT_ID`, `MAX_QUERY_LENGTH`, `RATE_LIMIT_WINDOW`, `RATE_LIMIT_MAX` (rate limiter in `src/rate_limiter.py`)
  - Misc: `MAX_SIMILAR_PAIRS`, `CONCEITOS_BATCH_SIZE`, `MIGRATION_BATCH_SIZE`, `HYBRID_BETA`

**Defaults and provider selection:**
- `src/llm_factory.py` `LLMFactory._PROVIDERS` maps: `openrouter`, `openai` -> `OpenAILLM`; `inception`, `maritaca` -> `DirectLLM`; `anthropic` -> `AnthropicLLM`; `ollama` -> `OllamaLLM`.
- Default base URLs are in `src/llm_factory.py` (`DEFAULT_BASE_URLS`) and `src/config.py` (`LLM_BASE_URLS`).
- Embeddings: `src/embeddings_factory.py` supports `ollama`, `openrouter`, and `fake` (deterministic, for tests). `src/embedder.py` is the primary backend with LRU cache, `ThreadPoolExecutor`, and automatic Ollama -> OpenRouter fallback.

**Build:**
- No build configuration. Dependency intent lives in `requirements.txt`.
- Static analysis config: `.codacy/codacy.yaml`.
- Code review bot config: `.mira.yaml` (review tuning) and `.github/workflows/mira-review.yml` / `mira-push-review.yml`.

**Offline normative study boundary:**
- `src/normative_cluster/__main__.py` exposes version/frozen-rule checks, synthetic export, relation/vector preparation, viability and comparison commands. `leitura_local.py` explicitly reads trusted synthetic snapshots and does not authenticate origin; hashes do not make it an authenticated L1 reader.
- `openspec/changes/stage1-normative-degradation/proposal.md` and `tasks.md` define the active Stage 1 contract. GPG verification, L1 materialization and repeat-run hashes are implemented in `src/normative_cluster/entrada_l1.py`, `diagnostico_normativo.py` and `stage1.py` and verified with signed fixtures; the empirical run over an authorized D3 L1 package (task 5.2) is open. Reuse the algorithms in `src/normative_cluster/`, but do not relabel their synthetic readers as empirical access.
- `python -m src.normative_cluster.stage1` records the code SHA (`git rev-parse` via `subprocess`), a hash of the package sources, effective versions and the numeric/BLAS/thread environment in each manifest, so a replay is only comparable under the same pinned environment.
- `openspec/changes/study-normative-text-communities/` remains present but hibernated, not resumed by publication of its code. `.planning/STATE.md` and `.planning/ROADMAP.md` distinguish completed M0, the offline integration of Stages 1 and 2 with their open empirical tasks, and hibernated Frente B.
- Published consolidation and test-harness changes are archived in `openspec/changes/archive/2026-11-27-consolidate-normative-study-main/` and `openspec/changes/archive/2026-11-27-fix-normative-suite-test-harness/`. The retrieval-noise pilot in `openspec/changes/archive/2026-11-27-study-structural-noise-legal-retrieval/` is not normative Stage 1.

## Platform Requirements

**Development:**
- Python 3.12 with `pip install -r requirements.txt`.
- Reachable Neo4j instance (Graph Data Science plugin optional; `src/graph_analysis/` falls back to networkx) at `NEO4J_URI`.
- OpenSearch cluster for migration/hybrid retrieval (`OPENSEARCH_URI`, default `https://localhost:9200`).
- Either a local Ollama server (`http://localhost:11434`, default embedding and LLM path) or cloud API keys (OpenRouter and others).
- `sentence-transformers` may download model weights on first use.

**Production:**
- No deployment manifest is tracked (no Dockerfile, compose file, or IaC). The app runs as a local Gradio server (`python main.py ui`, with optional `--port` and `--share`) backed by external Neo4j and OpenSearch services.
- CI: GitHub Actions (`.github/workflows/tests.yml` on `ubuntu-latest`, Python 3.12).
- Study operations require D3: frozen dump L0 → ephemeral read-only container plus C2 facade → GPG-signed L1 packages (`docs/ops/README.md`). This documented operational contract is not a tracked container deployment or completed authenticated ingestion implementation.
- Mira workflows remain tracked but suspended; only `tests.yml` is the mandatory PR gate during suspension (`docs/ops/README.md`, `AGENTS.md`).

---

*Stack analysis: 2026-11-28 (refreshed at `7e882af`; previous map at `d547842`, 2026-11-27)*
