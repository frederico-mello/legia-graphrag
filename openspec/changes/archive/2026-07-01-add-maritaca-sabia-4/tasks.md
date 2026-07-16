## 1. Registro do provedor no LLMFactory

- [x] 1.1 Adicionar `"maritaca": "https://chat.maritaca.ai/api/v1"` em `DEFAULT_BASE_URLS` (em `src/llm_factory.py`).
- [x] 1.2 Adicionar `"maritaca": "DirectLLM"` em `LLMFactory._PROVIDERS` (em `src/llm_factory.py`).
- [x] 1.3 Adicionar ramo `elif provider == "maritaca":` em `LLMFactory._build_init_kwargs` retornando `model_name`, `model_params`, `api_key`, `base_url`, `rate_limit_handler=None` (em `src/llm_factory.py`).

## 2. Auto-detecção da chave Maritaca em `get_llm()`

- [x] 2.1 Em `src/config.py::get_llm`, adicionar `elif provider == "maritaca": api_key = os.getenv("MARITACA_API_KEY")` ao lado do ramo `inception`.

## 3. Cypher Agent reconhece Maritaca

- [x] 3.1 Em `src/retrieval/cypher_agent/agent.py`, adicionar `"maritaca": "https://chat.maritaca.ai/api/v1"` em `_CYPHER_AGENT_BASE_URLS`.

## 4. Documentação no `.env.example`

- [x] 4.1 Inserir bloco `# Maritaca AI API (LLM provider alternativo)` abaixo do bloco do Inception, contendo `LLM_PROVIDER=maritaca`, `LLM_MODEL=sabia-4`, `MARITACA_API_KEY=...` e `MARITACA_BASE_URL` opcional comentado, com nota curta sobre uso para avaliações em português.

## 5. Testes em `tests/test_llm_factory.py`

- [x] 5.1 Adicionar `test_supported_providers_inclui_maritaca` no `TestLLMFactoryProviders`.
- [x] 5.2 Adicionar `test_default_base_url_maritaca` no `TestLLMFactoryProviders` (URL = `https://chat.maritaca.ai/api/v1`).
- [x] 5.3 Adicionar `test_maritaca_kwargs_possui_chaves_essenciais` no `TestLLMFactoryBuildInitKwargs` (paralelo ao `test_inception_kwargs_possui_chaves_essenciais`).
- [x] 5.4 Adicionar `TestGetLLMMaritacaKey` no fim do arquivo com três testes: detecção via env, `api_key` explícita sobrescreve env, env ausente passa `None`. Paralelo a `TestGetLLMInceptionKey`.

## 6. Verificação

- [x] 6.1 Rodar `pytest tests/test_llm_factory.py -v` e confirmar que todos os testes (incluindo os antigos de `inception`) passam.
- [x] 6.2 Rodar `openspec validate add-maritaca-sabia-4 --strict` e confirmar que os artefatos estão válidos.
