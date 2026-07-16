## Why

OpenRouter is unreliable for the end-to-end LLM answer evaluation (Curva 2), causing failures or significant slowdowns when running `scripts/run_e2e_ablation.py`. Inception Labs offers an OpenAI-compatible API for the same Mercury 2 model, accessible directly. Adding `inception` as a first-class LLM provider lets us bypass OpenRouter entirely for evaluation runs, without rewriting any code paths.

## What Changes

- Add `inception` as a new provider in `src/llm_factory.py` (uses `OpenAILLM` from `neo4j_graphrag.llm`, same as `openrouter`/`openai`).
- Add `INCEPTION_API_KEY` to the API-key auto-detection logic in `src/config.py`.
- Stop hardcoding `provider="openrouter"` in `create_openrouter_llm()` (legacy wrapper in `src/legia_graphrag.py`) so it reads the active provider from config.
- Update the Cypher Agent (`src/retrieval/cypher_agent/agent.py`) so its LLM client is built from the same config system (`get_llm()` or `LLMConfig`) instead of hardcoded OpenRouter.
- Document the new provider in `.env.example` (and `.env` if needed).

## Capabilities

### New Capabilities

- `llm-provider-config`: Multi-provider LLM configuration covering the unified provider selection mechanism (OpenAI-compatible providers including `openrouter`, `openai`, `inception`, `ollama`, `anthropic`) consumed by both the main LLM path and the Cypher Agent.

### Modified Capabilities

- `retrieval-evaluation`: No requirement changes — this change only enables running the existing e2e ablation against a different LLM provider. Curva 2 behaviour remains identical.

## Impact

- **Code**:
  - `src/llm_factory.py` (+~10 lines: new provider entry, default base URL, init kwargs branch).
  - `src/config.py` (+~3 lines: `INCEPTION_API_KEY` fallback).
  - `src/legia_graphrag.py` (~5 lines: drop hardcoded provider in `create_openrouter_llm`).
  - `src/retrieval/cypher_agent/agent.py` (~15 lines: route `_create_llm()` through config).
- **Config**:
  - `.env.example` (+2 vars documented: `LLM_PROVIDER=inception`, `INCEPTION_API_KEY`).
- **No API or contract changes.** Existing `openrouter` flows remain the default and continue to work.
- **Tests**: Add a unit test for the new provider entry in `llm_factory`.
