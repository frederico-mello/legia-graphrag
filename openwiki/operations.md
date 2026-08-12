---
type: Runbook
title: "Operations and Runbook"
description: "Unified CLI reference, graph build lifecycle, checkpointing, env configuration, scripts, and troubleshooting for Legia GraphRAG."
tags: [operations, runbook, cli, lifecycle, env, troubleshooting]
openwiki:
  roles: [operations, delivery]
  change_kinds: [lifecycle, public-api]
  source_paths: [main.py, src/checkpoint.py, src/config.py, src/llm_factory.py, src/enrich/cli.py, src/semantic/cli.py]
  symbols: [build_parser, cmd_migrate, cmd_repopulate, cmd_enrich, cmd_semantic, cmd_embeddings, cmd_query, cmd_ui, cmd_status, cmd_clear, CheckpointManager, get_llm, get_embeddings]
  invariants: ["NEO4J_PASSWORD is always required and aborts on absence via require_env.", "Lifecycle ordering is migrate -> repopulate -> embeddings -> enrich -> semantic; each phase has an independent checkpoint.", "embedding must use the same 1024d bge-m3 model at ingest and query time."]
  validation_commands: ["python main.py status", "python -m pytest tests/test_llm_factory.py tests/test_embedder_config.py -q"]
---

# Operations and Runbook

Operational guide for building and querying the Legia GraphRAG graph. The unified CLI in `main.py` (`build_parser`) dispatches all subcommands. Build phases realize the [graph schema](architecture.md); query subcommands invoke the [retrieval pipeline](retrieval.md).

## First-time build lifecycle

The graph is built in ordered, checkpointed phases. Each phase is idempotent and resumable via `CheckpointManager` (`src/checkpoint.py`), which persists step state as a `Checkpoint` node in Neo4j.

```bash
# 1. Migrate OpenSearch (leg20) -> Neo4j: Norma, Artigo, Chunk, Tema, Orgao + structural relationships
python main.py migrate

# 2. Repopulate ementa + full_text on Normas (re-extracts from OpenSearch chunks)
python main.py repopulate

# 3. Generate embeddings (ementa, chunks, temas) via Ollama bge-m3
python main.py embeddings --type all

# 4. Enrich: articles, themes, orgaos, keywords (TF-IDF), Norma-Norma relationships
python main.py enrich

# 5. Semantic relationships: DISCUTE_SOBRE, MENTIONS, SIMILAR_TO
python main.py semantic

# 6. Verify
python main.py status
```

The README also documents `python scripts/utils/recreate_neo4j_db.py` before `migrate` to wipe the DB first.

### Checkpointing

Each phase has its own `CheckpointManager` with a distinct `checkpoint_id` and ordered step list:

| Phase | checkpoint_id | Steps (order) |
|-------|---------------|---------------|
| migrate | `migration_v1` | `indexes_created`, `normas_migrated`, `chunks_migrated`, `artigos_migrated`, `temas_migrated`, `relationships_created` |
| repopulate | `repopulate_v1` | `verification_done`, `ementa_repopulated`, `full_text_repopulated`, `embeddings_generated` |
| embeddings | `embeddings_v1` | `ementa_embeddings_generated`, `chunk_embeddings_generated`, `tema_embeddings_generated` |
| enrich | `enrich_v1` | `constraints_created`, `keyword_indexes_created`, `vector_indexes_created`, `normas_enriched`, `articles_extracted`, `themes_enriched`, `orgaos_enriched`, `keywords_enriched`, `norma_relationships_created`, `chunk_embeddings_generated`, `tema_embeddings_generated` |
| semantic | `semantic_v1` | `discute_sobre_created`, `mentions_created`, `similar_to_created` |

All phases accept `--status` (print and exit), `--reset` (clear checkpoint), and `--force` (reset and re-run all steps). A completed phase skips unless `--force` is passed.

## CLI reference

| Command | Purpose | Key flags |
|---------|---------|-----------|
| `migrate` | OpenSearch → Neo4j migration | `--create-indexes-only`, `--skip-indexes`, `--with-embeddings`, `--batch-size` |
| `repopulate` | Repopulate ementa + full_text on Normas | `--dry-run`, `--no-embeddings`, `--check-only`, `--sample-size`, `--skip-check` |
| `enrich` | Articles, themes, orgaos, keywords, Norma-Norma relationships | `--skip-embeddings`, `--skip-articles`, `--skip-themes`, `--skip-orgaos`, `--skip-keywords`, `--skip-norma-relationships` |
| `semantic` | DISCUTE_SOBRE, MENTIONS, SIMILAR_TO | `--similarity-threshold`, `--skip-discute-sobre`, `--skip-mentions`, `--skip-similar-to` |
| `embeddings` | Generate pending embeddings | `--type {ementa\|chunks\|temas\|all}`, `--batch-size`, `--limit` |
| `query` | Query the graph | `--hybrid` (default), `--graph`, `--agent`, `--top-k`, `--alpha`, `--beta` |
| `ui` | Gradio web interface | `--port`, `--share` |
| `status` | Node/relationship/index counts and embedding coverage | — |
| `clear` | Delete all nodes and relationships | `--force` (skip confirmation) |

`query` modes: `hybrid` (default, `--hybrid`) calls `query_hybrid_graphrag`; `graph` (`--graph`) calls `query_graph_graphrag`; `agent` (`--agent`) calls `query_with_agent`. Defaults: `--top-k 5`, `--alpha` from `HYBRID_ALPHA` (0.6), `--beta` from `HYBRID_BETA` (0.4).

## Environment configuration

`src/constants.py` `require_env` aborts on missing required vars. `src/config.py` provides cached `LLMConfig` / `EmbeddingsConfig` factories read from env; `src/llm_factory.py` `LLMFactory` routes providers.

| Variable | Required | Default | Notes |
|----------|----------|---------|-------|
| `NEO4J_PASSWORD` | Always | — | Aborts if absent |
| `NEO4J_URI` | No | `bolt://127.0.0.1:7687` | `+s` schemes warn about routing errors |
| `NEO4J_USER` | No | `neo4j` | |
| `NEO4J_DATABASE` | No | `neo4j` | |
| `OPENSEARCH_PASSWORD` | migrate/repopulate | — | OpenSearch source data |
| `OPENSEARCH_URI` | No | `https://ia-opensearch.tools.unesp.br` | |
| `OPENSEARCH_INDEX` | No | `leg20` | |
| `OPENROUTER_API_KEY` | query/ui | — | Default LLM provider |
| `OLLAMA_BASE_URL` | embeddings | `http://localhost:11434` | |
| `OLLAMA_EMBED_MODEL` | No | `bge-m3:latest` | |
| `EMBEDDING_MODEL` | No | `BAAI/bge-m3` | |
| `EMBEDDING_DIMENSION` | No | `1024` | |
| `LLM_MODEL` | No | `qwen/qwen3.6-plus` | |
| `LLM_PROVIDER` | No | `openrouter` | `LLMFactory._PROVIDERS`: openrouter, openai, inception, maritaca, anthropic, ollama |
| `LLM_TEMPERATURE` | No | `0.0` | |
| `LLM_MAX_TOKENS` | No | `4096` | |
| `KEYWORD_LLM_MODEL` | No | falls back to `LLM_MODEL` | Cheaper model for keyword generation |
| `CYPHER_AGENT_MODEL` | No | `deepseek/deepseek-v4-flash` | Cypher tool-selection agent |
| `HYBRID_ALPHA` | No | `0.6` | Vector weight |
| `HYBRID_BETA` | No | `0.4` | Graph weight |
| `VECTOR_INDEX_NAME` | No | `chunk_embedding_index` | Legislation vector index |
| `ZEROENTROPY_API_KEY` | No | — | Optional reranker |
| `ZEROENTROPY_API_URL` | No | `https://api.zeroentropy.dev` | |
| `RATE_LIMIT_MAX` | No | `10` | Requests per window |
| `RATE_LIMIT_WINDOW` | No | `60` | Window seconds |
| `MAX_QUERY_LENGTH` | No | `500` | Query sanitization cap |
| `GRADIO_USER` / `GRADIO_PASSWORD` | No | — | Optional UI auth |
| `EMBED_CACHE_MAX_SIZE` | No | `50000` | Embedding LRU cache |
| `EMBED_MAX_WORKERS` | No | `20` | Embedding thread pool |

See `.env.example` for the canonical placeholder list. **Never commit a real `.env`.**

## Scripts

Operational and analysis CLIs in `scripts/` (run from repo root):

| Script | Purpose |
|--------|---------|
| `run_evaluation.py` | Orchestrate experimental evaluation (see [Evaluation](evaluation.md)) |
| `run_retrieval_eval.py` | Retrieval-only α ablation (no LLM) |
| `analyze_graph.py` | Topology / centrality / communities |
| `categorize_dataset.py` | Tag evaluation dataset categories |
| `build_norma_lookup.py` | Build `data/eval/norma_lookup.json` for retrieval eval |
| `migrate_opensearch_to_neo4j.py` | Standalone migration (used by `main.py migrate`) |
| `repopulate_normas.py` | Standalone repopulate (used by `main.py repopulate`) |
| `generate_ementa_embeddings.py` | Ementa embedding generation (used by `main.py embeddings --type ementa`) |
| `ingest_news.py` | News chunk ingestion into `NewsChunk` nodes |
| `utils/probe_gds.py` | Probe Neo4j GDS plugin availability |
| `utils/wipe_neo4j.py`, `utils/clear_neo4j.py`, `utils/recreate_neo4j_db.py` | Destructive DB utilities |
| `utils/check_schema.py`, `utils/check_relationships.py` | Schema/relationship validation |

## Gradio UI

`python main.py ui` launches `src/ui.py` `build_ui()` on port 7860 (override with `--port`). Optional `GRADIO_USER`/`GRADIO_PASSWORD` enable basic auth. The UI dispatches to `query_hybrid_graphrag` / `query_graph_graphrag` via `_dispatch_query` and supports multi-turn chat history (`_formatar_historico_gradio`).

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `Unable to retrieve routing information` | Neo4j URI uses `+s` (SSL) scheme | Switch to `bolt://` or `neo4j://` (no `+s`); `main.py` warns on this |
| `Variavel de ambiente X nao configurada` and exit 1 | Missing required env var | Set in `.env`; `require_env` aborts on empty values |
| Phase "já concluída" | Checkpoint marks pipeline complete | `python main.py <phase> --force` to re-run; `--reset` to start from zero |
| GDS algorithms unavailable | Neo4j Community Edition lacks GDS | Graph analysis auto-falls back to networkx (`src/graph_analysis/export.py`) |
| Low-confidence agent answers | `query_with_agent` confidence < 0.3 | A warning is appended to context; consider hybrid mode instead |
| Rate limit (OpenRouter 429) | `RATE_LIMIT_MAX` / `RATE_LIMIT_WINDOW` too aggressive for provider | Tune env vars; `SimpleRateLimiter` enforces the window |
| Embedding latency / timeouts | Ollama not running or overloaded | Ensure `ollama serve`; tune `EMBED_MAX_WORKERS`, `EMBED_BATCH_SIZE` |

## When to consult this page

- Running or re-running a build phase.
- Adding a new CLI subcommand or flag.
- Changing required env vars or provider defaults.
- Debugging checkpoint resume behavior.
- Operating the Gradio UI or destructive DB utilities.

## Change recipes

### Add a CLI subcommand

1. Add `cmd_<name>(args)` in `main.py` (see existing `cmd_*` for the checkpoint + driver pattern).
2. Register a subparser in `build_parser` with `set_defaults(func=cmd_<name>)`.
3. If the phase is long-running, give it a `CheckpointManager` with a unique `checkpoint_id` and ordered steps, and expose `--status`/`--reset`/`--force`.
4. Add focused tests if the command has non-trivial logic (existing CLI commands are thin wrappers around `src/` modules that own the tests).

### Add a build phase step

1. Append the step name to the phase's step list (e.g. `PIPELINE_STEPS` in `src/enrich/cli.py`).
2. Implement the step function and wire it into the phase runner with `_run_step` / `_execute_step`.
3. Existing `--skip-*` flags map to individual steps; add one if the step should be optional.
4. Re-run the phase with `--force` to exercise the new step end-to-end.
