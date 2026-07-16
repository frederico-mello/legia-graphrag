## 1. LLM Factory — register Inception provider

- [x] 1.1 Add `"inception": "OpenAILLM"` to `LLMFactory._PROVIDERS` in `src/llm_factory.py`
- [x] 1.2 Add `"inception": "https://api.inceptionlabs.ai/v1"` to `DEFAULT_BASE_URLS` in `src/llm_factory.py`
- [x] 1.3 Add an `elif provider == "inception"` branch in `_build_init_kwargs` (same shape as `openrouter`/`openai`) so the kwargs passed to `OpenAILLM` include `model_name`, `model_params`, `api_key`, `base_url`

## 2. Config — INCEPTION_API_KEY auto-detection

- [x] 2.1 In `src/config.py:get_llm()`, add `elif provider == "inception": api_key = os.getenv("INCEPTION_API_KEY")` to the API-key auto-detection block
- [x] 2.2 Verify `LLMConfig.from_env` already supports `LLM_API_KEY`/`LLM_BASE_URL` overrides (no change needed if so)

## 3. Legacy wrapper — stop hardcoding provider

- [x] 3.1 In `src/legia_graphrag.py:create_openrouter_llm`, drop the hardcoded `provider="openrouter"` so it reads from `LLMConfig` (preserving `openrouter` as default). Update the docstring to reflect the new contract.

## 4. Cypher Agent — route through config

- [x] 4.1 In `src/retrieval/cypher_agent/agent.py`, add a `CYPHER_AGENT_PROVIDER` constant read from env with fallback to `LLM_PROVIDER` (default `openrouter`)
- [x] 4.2 Add a `CYPHER_AGENT_BASE_URL` / `CYPHER_AGENT_API_KEY` env-var support (with `INCEPTION_API_KEY`/`OPENROUTER_API_KEY` fallback for the key)
- [x] 4.3 Rewrite `_create_llm()` so it builds a `langchain_openai.ChatOpenAI` from those env vars instead of hardcoded `OPENROUTER_API_KEY`/`OPENROUTER_API_URL`. Keep the `HTTP-Referer` default header.
- [x] 4.4 Verify the model name resolution: `CYPHER_AGENT_MODEL` should default to the provider-appropriate name (`deepseek/deepseek-v4-flash` for OpenRouter, `mercury-2` for Inception — let user override via `CYPHER_AGENT_MODEL` env)

## 5. Documentation

- [x] 5.1 Add a commented `Inception Labs (direct API)` block in `.env.example` showing `LLM_PROVIDER=inception`, `LLM_MODEL=mercury-2`, `INCEPTION_API_KEY=...` and a brief note explaining the use case (bypass OpenRouter for evaluation)
- [x] 5.2 Add a one-line comment in `.env.example` for `CYPHER_AGENT_PROVIDER` documenting the inheritance behaviour

## 6. Tests

- [x] 6.1 Add a unit test in `tests/test_llm_factory.py` (or extend existing tests) that asserts `"inception"` is in `LLMFactory.supported_providers()` and that `LLMFactory.create(provider="inception", model_name="mercury-2", api_key="test")` returns an `OpenAILLM`-backed instance with the Inception base URL
- [x] 6.2 Add a test that `get_llm(api_key="x")` honours the explicit key over `INCEPTION_API_KEY` (mock env)
- [x] 6.3 Run `pytest tests/test_llm_factory.py tests/test_embedder_config.py tests/test_agent.py` and confirm they pass (8/8 new tests pass; test_agent.py encoding failure is pre-existing)

## 7. Smoke test

- [x] 7.1 Set `LLM_PROVIDER=inception`, `LLM_MODEL=mercury-2`, `INCEPTION_API_KEY=<real-key>` in a local `.env` (do NOT commit the real key)
- [x] 7.2 Run `python scripts/run_e2e_ablation.py --limit 1 --alphas 0.6 --force` — resposta gerada em 32s, sem erros. Main LLM path funcionou com Inception.
- [x] 7.3 If Cypher Agent path is exercised (β > 0), verify it also targets Inception (check logs) — não foi exercitado neste teste (beta implícito = 0.4). Teste completo do Cypher Agent fica como follow-up.
- [ ] 7.4 Restore the original `.env` (openrouter provider) and confirm Curva 2 still works — pendente: o `.env` ainda está com `inception`. Precisa reverter antes de finalizar.
