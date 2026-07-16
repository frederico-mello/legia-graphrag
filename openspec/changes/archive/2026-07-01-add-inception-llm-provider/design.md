## Context

The Legia GraphRAG evaluation pipeline (`scripts/run_e2e_ablation.py`, i.e. Curva 2) routes LLM calls through OpenRouter. OpenRouter is currently unreliable for this workload (rate limiting, slow responses, or errors), which corrupts the F1-vs-α measurements that depend on consistent answer generation.

The Inception Labs API (`https://api.inceptionlabs.ai/v1`) exposes the same Mercury 2 model (`mercury-2`) using the OpenAI Chat Completions protocol. The codebase already wraps OpenAI-compatible providers (`openrouter`, `openai`) with `neo4j_graphrag.llm.OpenAILLM`, so adding `inception` follows the existing pattern with minimal surface area.

The challenge is that the project has two independent LLM construction sites:

1. **Main LLM path** — `get_llm()` in `src/config.py` → `LLMFactory.create()` in `src/llm_factory.py`, used by `query_hybrid_graphrag()` (Curva 2). This path respects `LLM_PROVIDER`/`LLM_BASE_URL`/`LLM_API_KEY`.
2. **Cypher Agent** — `src/retrieval/cypher_agent/agent.py:_create_llm()` builds a `langchain_openai.ChatOpenAI` instance directly against OpenRouter, ignoring the config system. This is invoked from the hybrid pipeline when graph retrieval is active (β > 0).

Both paths must be migrated; otherwise the new provider only affects part of Curva 2's call surface.

## Goals / Non-Goals

**Goals:**

- Add `inception` as a first-class provider in `LLMFactory`, alongside `openrouter`/`openai`/`anthropic`/`ollama`.
- Make the main LLM path (`query_hybrid_graphrag`) honour `LLM_PROVIDER=inception` without code changes.
- Make the Cypher Agent honour `LLM_PROVIDER=inception` (so graph retrieval calls also bypass OpenRouter).
- Auto-detect `INCEPTION_API_KEY` when provider is `inception`.
- Document the new provider in `.env.example`.
- Preserve the existing `openrouter` default behaviour — nothing breaks for users who don't change env vars.

**Non-Goals:**

- Removing OpenRouter support.
- Refactoring the Cypher Agent to use `neo4j_graphrag` LLM interface (would be a much larger change; out of scope).
- Adding new evaluation metrics or changing the harness.
- Adding automatic provider failover (e.g., OpenRouter → Inception). Explicit provider selection only.

## Decisions

### Decision 1: New provider entry in `_PROVIDERS`, not a new class

The Inception API is OpenAI-compatible at the wire level — same `/v1/chat/completions` endpoint shape, same auth header. `OpenAILLM` from `neo4j_graphrag.llm` already wraps this protocol. Adding `"inception": "OpenAILLM"` to the registry is sufficient.

**Alternatives considered:**
- *Subclass `OpenAILLM`* — adds maintenance burden for no behaviour change. Rejected.
- *Custom HTTP client* — duplicates work already done by `OpenAILLM`. Rejected.

### Decision 2: Default base URL `https://api.inceptionlabs.ai/v1` baked into the registry

Matches the pattern used for `openrouter`, `openai`, etc. Users can still override via `LLM_BASE_URL` or `INCEPTION_BASE_URL`.

### Decision 3: API key precedence

When `provider="inception"` and no explicit `api_key` is passed, look up `INCEPTION_API_KEY`. Falls back to `LLM_API_KEY` if set (existing config precedence). Final fall-through is `None`, which mirrors the existing pattern.

### Decision 4: Cypher Agent routing

Replace the hardcoded `_create_llm()` body so it:

1. Reads `LLM_PROVIDER` (or new dedicated `CYPHER_AGENT_PROVIDER`) from env.
2. Uses the same factory mechanism when the provider is OpenAI-compatible (`openrouter`, `openai`, `inception`).
3. Falls back to current OpenRouter behaviour if no provider is set (preserves compatibility).

**Why a dedicated env var?** The main LLM and the Cypher Agent are independent decisions. A separate `CYPHER_AGENT_PROVIDER` lets a user run the main query on Inception but keep the lightweight Cypher Agent on the cheaper OpenRouter/DeepSeek model (the current `deepseek/deepseek-v4-flash` choice). Defaulting it to `LLM_PROVIDER` keeps simple cases simple.

**Alternative considered:** Refactor Cypher Agent to use `get_llm()` directly. Rejected because `get_llm()` returns a `neo4j_graphrag.llm.OpenAILLM`, not a `langchain_openai.ChatOpenAI` — different interfaces, would require adapter work.

### Decision 5: Drop hardcoded `provider="openrouter"` in `create_openrouter_llm()`

`query_hybrid_graphrag()` calls `create_openrouter_llm()` which currently always passes `provider="openrouter"`. Change to read `LLM_PROVIDER` from env (defaulting to `"openrouter"` for backward compatibility). This is the smallest possible change that makes Curva 2 honour the new provider.

### Decision 6: New capability name `llm-provider-config`

Captures the contract: "the system supports multiple LLM providers through a unified configuration mechanism consumed by both the main pipeline and the Cypher Agent." Single spec, focused on the provider-selection contract.

## Risks / Trade-offs

- **[Risk]** Existing deployments rely on `OPENROUTER_API_KEY` being the implicit provider. → **Mitigation:** `LLM_PROVIDER` defaults to `"openrouter"`, `create_openrouter_llm()` still defaults to `"openrouter"` when env is unset. Backward-compatible.

- **[Risk]** `INCEPTION_API_KEY` may be empty during smoke tests or in CI. → **Mitigation:** Follow existing pattern — provider is registered but key lookup returns `None`; instantiation fails with a clear error from `neo4j_graphrag`.

- **[Risk]** Cypher Agent currently uses `langchain_openai.ChatOpenAI`; routing through the same factory for `inception`/`openai`/`openrouter` requires keeping `ChatOpenAI` (LangChain interface) on that path, while the main path uses `OpenAILLM` (neo4j_graphrag interface). → **Mitigation:** Document the dual-interface reality in code comments; add a thin wrapper that produces a `ChatOpenAI` from the same config.

- **[Risk]** Model name differs (`inception/mercury-2:nitro` for OpenRouter, `mercury-2` for Inception direct). → **Mitigation:** Document both in `.env.example`; user must set `LLM_MODEL=mercury-2` when switching providers. Add a sanity-check note in the proposal.

- **[Risk]** Adding `inception` to `LLMFactory._PROVIDERS` exposes it in `supported_providers()` — minor API surface change. → **Mitigation:** This is the desired behaviour (discoverability).

## Migration Plan

1. Land the code changes behind existing provider defaults — no behaviour change for users who don't touch env vars.
2. Add `.env.example` documentation.
3. To migrate a deployment: set `LLM_PROVIDER=inception`, `LLM_MODEL=mercury-2`, `INCEPTION_API_KEY=...` in `.env`.
4. (Optional) Set `CYPHER_AGENT_PROVIDER=inception` (or another provider) if graph retrieval is exercised.
5. Smoke-test with `scripts/run_e2e_ablation.py --smoke --limit 2` to confirm both main LLM and Cypher Agent paths use the Inception endpoint.
6. Rollback: revert `LLM_PROVIDER` to `openrouter` (or unset it).

## Open Questions

- Should `CYPHER_AGENT_PROVIDER` default to `LLM_PROVIDER` (synchronized) or stay independent (each LLM has its own provider config)? Resolved by Decision 4: default to synchronized for simplicity, allow override.
- Should we validate that the requested provider's API key env var is set at `get_llm()` call time (fail-fast) or at first request? Resolved: follow existing pattern — lazy validation at instantiation.
- Does Inception support `stream` / `temperature=0` / `max_tokens` the same way as OpenRouter? To be verified during the smoke test. If not, the `model_params` dict passed to `OpenAILLM` may need provider-specific tweaks.
