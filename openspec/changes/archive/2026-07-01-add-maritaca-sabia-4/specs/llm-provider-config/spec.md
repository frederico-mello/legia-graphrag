# Spec Delta — llm-provider-config (add Maritaca AI Sabiá-4)

Este delta adiciona o provedor `maritaca` à spec existente `llm-provider-config`.
A estrutura base da spec permanece inalterada — apenas os requisitos individuais
passam a incluir `maritaca` (modelo `sabia-4`, endpoint
`https://chat.maritaca.ai/api/v1`) como mais uma alternativa válida.

## MODIFIED Requirements

### Requirement: Registro de provedores no LLMFactory

The system MUST register `inception` and `maritaca` as supported LLM providers in `LLMFactory`, alongside the existing `openrouter`, `openai`, `anthropic`, and `ollama` providers. The factory MUST resolve both providers to an OpenAI-compatible client — `inception` and `maritaca` both implement the OpenAI Chat Completions protocol. `inception` resolves to `neo4j_graphrag.llm.OpenAILLM`, while `maritaca` resolves to the local `DirectLLM` shim (because Maritaca's SDK compatibility quirks warrant a thin wrapper without neo4j_graphrag coupling).

#### Scenario: Lista de provedores inclui inception
- **WHEN** `LLMFactory.supported_providers()` is called
- **THEN** the returned list MUST contain the string `"inception"`

#### Scenario: Lista de provedores inclui maritaca
- **WHEN** `LLMFactory.supported_providers()` is called
- **THEN** the returned list MUST contain the string `"maritaca"`

#### Scenario: Criação de inception via factory
- **WHEN** `LLMFactory.create(provider="inception", model_name="mercury-2", api_key="test-key")` is called
- **THEN** the factory MUST construct an instance backed by `OpenAILLM` from `neo4j_graphrag.llm`
- **AND** the instance's base URL MUST default to `https://api.inceptionlabs.ai/v1` when no override is provided

#### Scenario: Criação de maritaca via factory
- **WHEN** `LLMFactory.create(provider="maritaca", model_name="sabia-4", api_key="test-key")` is called
- **THEN** the factory MUST construct an instance backed by the local `DirectLLM` class
- **AND** the instance's base URL MUST default to `https://chat.maritaca.ai/api/v1` when no override is provided
- **AND** the request payload sent to the API MUST set `model` to the literal string `"sabia-4"`

### Requirement: Auto-detecção de chaves por provedor

The system MUST auto-detect provider-specific environment variables when `LLM_PROVIDER` is set and no explicit `api_key` was passed to `get_llm()`. The recognised variables are `OPENROUTER_API_KEY` (for `openrouter`), `INCEPTION_API_KEY` (for `inception`) and `MARITACA_API_KEY` (for `maritaca`). Auto-detection MUST NOT raise if the variable is absent — the corresponding provider key resolves to `None` and the caller decides how to handle the missing credential.

#### Scenario: Auto-detecção de INCEPTION_API_KEY
- **WHEN** `get_llm()` is called with provider `inception`, no explicit `api_key`, and `INCEPTION_API_KEY` is set in the environment
- **THEN** the constructed LLM MUST use that key as its `Authorization: Bearer` credential

#### Scenario: Auto-detecção de MARITACA_API_KEY
- **WHEN** `get_llm()` is called with provider `maritaca`, no explicit `api_key`, and `MARITACA_API_KEY` is set in the environment
- **THEN** the constructed LLM MUST use that key as its `Authorization: Bearer` credential

#### Scenario: api_key explícita sobrescreve INCEPTION_API_KEY
- **WHEN** `get_llm(api_key="explicit-key")` is called with provider `inception`
- **THEN** the constructed LLM MUST use `"explicit-key"` and MUST NOT consult `INCEPTION_API_KEY`

#### Scenario: api_key explícita sobrescreve MARITACA_API_KEY
- **WHEN** `get_llm(api_key="explicit-key")` is called with provider `maritaca`
- **THEN** the constructed LLM MUST use `"explicit-key"` and MUST NOT consult `MARITACA_API_KEY`

### Requirement: Pipeline principal seleciona provedor via LLM_PROVIDER

The main LLM used by `query_hybrid_graphrag` MUST be selected from `LLM_PROVIDER` in the environment, NOT hardcoded to `openrouter`. The recognised values are `openrouter`, `openai`, `inception`, `maritaca`, `anthropic` and `ollama`. Default behaviour MUST remain `openrouter` for backward compatibility.

#### Scenario: Default continua sendo openrouter
- **WHEN** `LLM_PROVIDER` is unset and `query_hybrid_graphrag` is called
- **THEN** the constructed LLM MUST use the `openrouter` provider (existing behaviour preserved)

#### Scenario: LLM_PROVIDER=inception redireciona o pipeline
- **WHEN** `LLM_PROVIDER=inception` and `INCEPTION_API_KEY=...` are set and `query_hybrid_graphrag` is called
- **THEN** the constructed LLM MUST target the Inception API endpoint, NOT OpenRouter

#### Scenario: LLM_PROVIDER=maritaca redireciona o pipeline
- **WHEN** `LLM_PROVIDER=maritaca` and `MARITACA_API_KEY=...` and `LLM_MODEL=sabia-4` are set and `query_hybrid_graphrag` is called
- **THEN** the constructed LLM MUST target the Maritaca AI endpoint (`https://chat.maritaca.ai/api/v1`) using `model="sabia-4"`, NOT OpenRouter

### Requirement: Cypher Agent compartilha configuração com o pipeline principal

The Cypher Agent (`src/retrieval/cypher_agent/agent.py`) MUST construct its LLM client from the same configuration mechanism as the main pipeline, instead of hardcoding OpenRouter. A dedicated `CYPHER_AGENT_PROVIDER` environment variable MUST override the inherited provider; absent that variable, the agent MUST inherit from `LLM_PROVIDER`. When the resolved provider is `maritaca`, the agent MUST use the Maritaca API endpoint and `MARITACA_API_KEY` for authentication.

#### Scenario: Cypher Agent herda LLM_PROVIDER=inception
- **WHEN** `LLM_PROVIDER=inception` is set and `CYPHER_AGENT_PROVIDER` is unset
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Inception API endpoint

#### Scenario: Cypher Agent herda LLM_PROVIDER=maritaca
- **WHEN** `LLM_PROVIDER=maritaca` is set and `CYPHER_AGENT_PROVIDER` is unset
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Maritaca AI endpoint (`https://chat.maritaca.ai/api/v1`)

#### Scenario: CYPHER_AGENT_PROVIDER sobrescreve LLM_PROVIDER
- **WHEN** `LLM_PROVIDER=openrouter` and `CYPHER_AGENT_PROVIDER=inception` are both set
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Inception API endpoint while the main pipeline continues to use OpenRouter

#### Scenario: Cypher Agent pode usar maritaca independentemente
- **WHEN** `LLM_PROVIDER=openrouter` and `CYPHER_AGENT_PROVIDER=maritaca` and `CYPHER_AGENT_MODEL=sabia-4` are set
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Maritaca AI endpoint while the main pipeline continues to use OpenRouter

#### Scenario: Default do Cypher Agent permanece openrouter
- **WHEN** both `LLM_PROVIDER` and `CYPHER_AGENT_PROVIDER` are unset
- **THEN** the Cypher Agent MUST construct an LLM client targeting the OpenRouter API endpoint (existing behaviour preserved)

### Requirement: Documentação no .env.example

`.env.example` MUST document all supported providers — `openrouter`, `inception`, `maritaca`, `openai`, `anthropic` and `ollama` — with the required environment variables (`LLM_PROVIDER`, `LLM_MODEL`, `<PROVIDER>_API_KEY`) and a brief usage note explaining when to choose each.

#### Scenario: .env.example documenta inception
- **WHEN** a developer reads `.env.example`
- **THEN** the file MUST contain commented lines documenting `LLM_PROVIDER=inception`, `LLM_MODEL=mercury-2`, and `INCEPTION_API_KEY=...` along with a short note about bypassing OpenRouter for evaluations

#### Scenario: .env.example documenta maritaca
- **WHEN** a developer reads `.env.example`
- **THEN** the file MUST contain commented lines documenting `LLM_PROVIDER=maritaca`, `LLM_MODEL=sabia-4`, `MARITACA_API_KEY=...` and an optional `MARITACA_BASE_URL` along with a short note about using Maritaca AI for Portuguese-language evaluations
