## Why

O Legia GraphRAG hoje roteia toda chamada de LLM por uma única camada de factory (`src/llm_factory.py` + `src/config.py`) que conhece apenas cinco provedores: `openrouter`, `openai`, `inception`, `anthropic` e `ollama`. Ao avaliar curvas adicionais de modelos brasileiros, precisamos adicionar **Maritaca AI** como provedor de primeira classe — tanto no pipeline principal (`query_hybrid_graphrag`) quanto no Cypher Agent — para que seja possível alternar entre `sabia-4` e outros modelos apenas mudando variáveis de ambiente, sem patches no código.

## What Changes

- Registrar `maritaca` em `LLMFactory._PROVIDERS` resolvendo para a classe local `DirectLLM` (a API `https://chat.maritaca.ai/api/chat/completions` é compatível com o protocolo OpenAI Chat Completions).
- Adicionar `https://chat.maritaca.ai/api/v1` em `DEFAULT_BASE_URLS` e em `_CYPHER_AGENT_BASE_URLS`.
- Detectar `MARITACA_API_KEY` automaticamente em `src.config.get_llm()` (e em `get_keyword_llm()`), seguindo o padrão já existente para `INCEPTION_API_KEY` e `OPENROUTER_API_KEY`.
- Construir kwargs para `maritaca` em `_build_init_kwargs` com a mesma estrutura dos provedores OpenAI-compatíveis.
- Documentar `MARITACA_API_KEY`, `MARITACA_BASE_URL`, `LLM_PROVIDER=maritaca` e `LLM_MODEL=sabia-4` em `.env.example`.
- Estender `tests/test_llm_factory.py` com cobertura paralela à do `inception`: registro, base URL, kwargs e auto-detecção da chave.
- Adicionar entradas na spec `llm-provider-config` para refletir o novo provedor como uma das alternativas válidas em todos os requisitos.

Sem mudanças de comportamento para usuários existentes: o default permanece `openrouter` e nenhum provider previamente registrado é removido.

## Capabilities

### New Capabilities
<!-- Nenhuma nova capability — a configuração de provedores continua centralizada em llm-provider-config. -->

### Modified Capabilities
- `llm-provider-config`: requisitos passam a listar `maritaca` ao lado de `inception`, `openrouter`, `openai`, `anthropic` e `ollama`; cenários adicionados para `LLM_PROVIDER=maritaca` no pipeline principal e no Cypher Agent, e para auto-detecção de `MARITACA_API_KEY`.

## Impact

- **Código**: `src/llm_factory.py`, `src/config.py`, `src/retrieval/cypher_agent/agent.py`, `.env.example`, `tests/test_llm_factory.py`.
- **API/config**: novas variáveis `MARITACA_API_KEY`, `MARITACA_BASE_URL` (opcional); `LLM_PROVIDER` e `LLM_MODEL` passam a aceitar `maritaca` / `sabia-4`.
- **Specs**: `openspec/specs/llm-provider-config/spec.md` ganha requisito adicional e os requisitos existentes citam `maritaca` como provedor válido.
- **Compatibilidade**: nenhum breaking change. Pipelines existentes continuam usando `openrouter` por padrão.
