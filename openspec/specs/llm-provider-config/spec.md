# LLM Provider Configuration

## Purpose

Defines how LLM providers are registered, configured, and consumed across the Legia GraphRAG system — covering both the main query pipeline and the Cypher Agent. Supports multiple OpenAI-compatible providers (`openrouter`, `openai`, `inception`, `maritaca`), as well as `anthropic` and `ollama`, through a unified factory and environment-driven configuration.

## Requirements

### Requirement: Multi-provider LLM registry
The system MUST register `inception` and `maritaca` as supported LLM providers in `LLMFactory`, alongside the existing `openrouter`, `openai`, `anthropic`, and `ollama` providers. The factory MUST resolve both providers to an OpenAI-compatible client — `inception` resolves to `neo4j_graphrag.llm.OpenAILLM`, while `maritaca` resolves to the local `DirectLLM` shim (because Maritaca's SDK compatibility quirks warrant a thin wrapper without neo4j_graphrag coupling).

#### Scenario: Inception provider listed as supported
- **WHEN** `LLMFactory.supported_providers()` is called
- **THEN** the returned list MUST contain the string `"inception"`

#### Scenario: Maritaca provider listed as supported
- **WHEN** `LLMFactory.supported_providers()` is called
- **THEN** the returned list MUST contain the string `"maritaca"`

#### Scenario: Inception provider uses OpenAILLM
- **WHEN** `LLMFactory.create(provider="inception", model_name="mercury-2", api_key="test-key")` is called
- **THEN** the factory MUST construct an instance backed by `OpenAILLM` from `neo4j_graphrag.llm`
- **AND** the instance's base URL MUST default to `https://api.inceptionlabs.ai/v1` when no override is provided

#### Scenario: Maritaca provider uses DirectLLM
- **WHEN** `LLMFactory.create(provider="maritaca", model_name="sabia-4", api_key="test-key")` is called
- **THEN** the factory MUST construct an instance backed by the local `DirectLLM` class
- **AND** the instance's base URL MUST default to `https://chat.maritaca.ai/api/v1` when no override is provided
- **AND** the request payload sent to the API MUST set `model` to the literal string `"sabia-4"`

### Requirement: API key auto-detection per provider
The system MUST auto-detect provider-specific environment variables when `LLM_PROVIDER` is set and no explicit `api_key` was passed to `get_llm()`. The recognised variables are `OPENROUTER_API_KEY` (for `openrouter`), `INCEPTION_API_KEY` (for `inception`) and `MARITACA_API_KEY` (for `maritaca`). Auto-detection MUST NOT raise if the variable is absent — the corresponding provider key resolves to `None` and the caller decides how to handle the missing credential.

#### Scenario: Auto-detect INCEPTION_API_KEY
- **WHEN** `get_llm()` is called with provider `inception`, no explicit `api_key`, and `INCEPTION_API_KEY` is set in the environment
- **THEN** the constructed LLM MUST use that key as its `Authorization: Bearer` credential

#### Scenario: Auto-detect MARITACA_API_KEY
- **WHEN** `get_llm()` is called with provider `maritaca`, no explicit `api_key`, and `MARITACA_API_KEY` is set in the environment
- **THEN** the constructed LLM MUST use that key as its `Authorization: Bearer` credential

#### Scenario: Explicit inception API key takes precedence
- **WHEN** `get_llm(api_key="explicit-key")` is called with provider `inception`
- **THEN** the constructed LLM MUST use `"explicit-key"` and MUST NOT consult `INCEPTION_API_KEY`

#### Scenario: Explicit maritaca API key takes precedence
- **WHEN** `get_llm(api_key="explicit-key")` is called with provider `maritaca`
- **THEN** the constructed LLM MUST use `"explicit-key"` and MUST NOT consult `MARITACA_API_KEY`

### Requirement: Config-driven LLM selection in main pipeline
The main LLM used by `query_hybrid_graphrag` MUST be selected from `LLM_PROVIDER` in the environment, NOT hardcoded to `openrouter`. The recognised values are `openrouter`, `openai`, `inception`, `maritaca`, `anthropic` and `ollama`. Default behaviour MUST remain `openrouter` for backward compatibility.

#### Scenario: Default provider is openrouter
- **WHEN** `LLM_PROVIDER` is unset and `query_hybrid_graphrag` is called
- **THEN** the constructed LLM MUST use the `openrouter` provider (existing behaviour preserved)

#### Scenario: Provider switched to inception via env
- **WHEN** `LLM_PROVIDER=inception` and `INCEPTION_API_KEY=...` are set and `query_hybrid_graphrag` is called
- **THEN** the constructed LLM MUST target the Inception API endpoint, NOT OpenRouter

#### Scenario: Provider switched to maritaca via env
- **WHEN** `LLM_PROVIDER=maritaca` and `MARITACA_API_KEY=...` and `LLM_MODEL=sabia-4` are set and `query_hybrid_graphrag` is called
- **THEN** the constructed LLM MUST target the Maritaca AI endpoint (`https://chat.maritaca.ai/api/v1`) using `model="sabia-4"`, NOT OpenRouter

### Requirement: Config-driven LLM selection in Cypher Agent
The Cypher Agent (`src/retrieval/cypher_agent/agent.py`) MUST construct its LLM client from the same configuration mechanism as the main pipeline, instead of hardcoding OpenRouter. A dedicated `CYPHER_AGENT_PROVIDER` environment variable MUST override the inherited provider; absent that variable, the agent MUST inherit from `LLM_PROVIDER`. When the resolved provider is `maritaca`, the agent MUST use the Maritaca API endpoint and `MARITACA_API_KEY` for authentication.

#### Scenario: Cypher Agent inherits LLM_PROVIDER (inception)
- **WHEN** `LLM_PROVIDER=inception` is set and `CYPHER_AGENT_PROVIDER` is unset
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Inception API endpoint

#### Scenario: Cypher Agent inherits LLM_PROVIDER (maritaca)
- **WHEN** `LLM_PROVIDER=maritaca` is set and `CYPHER_AGENT_PROVIDER` is unset
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Maritaca AI endpoint (`https://chat.maritaca.ai/api/v1`)

#### Scenario: Cypher Agent uses dedicated override
- **WHEN** `LLM_PROVIDER=openrouter` and `CYPHER_AGENT_PROVIDER=inception` are both set
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Inception API endpoint while the main pipeline continues to use OpenRouter

#### Scenario: Cypher Agent uses maritaca independently
- **WHEN** `LLM_PROVIDER=openrouter` and `CYPHER_AGENT_PROVIDER=maritaca` and `CYPHER_AGENT_MODEL=sabia-4` are set
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Maritaca AI endpoint while the main pipeline continues to use OpenRouter

#### Scenario: Cypher Agent defaults to openrouter
- **WHEN** both `LLM_PROVIDER` and `CYPHER_AGENT_PROVIDER` are unset
- **THEN** the Cypher Agent MUST construct an LLM client targeting the OpenRouter API endpoint (existing behaviour preserved)

### Requirement: Provider documentation in environment template
`.env.example` MUST document all supported providers — `openrouter`, `inception`, `maritaca`, `openai`, `anthropic` and `ollama` — with the required environment variables (`LLM_PROVIDER`, `LLM_MODEL`, `<PROVIDER>_API_KEY`) and a brief usage note explaining when to choose each.

#### Scenario: env example lists Inception variables
- **WHEN** a developer reads `.env.example`
- **THEN** the file MUST contain commented lines documenting `LLM_PROVIDER=inception`, `LLM_MODEL=mercury-2`, and `INCEPTION_API_KEY=...` along with a short note about bypassing OpenRouter for evaluations

#### Scenario: env example lists Maritaca variables
- **WHEN** a developer reads `.env.example`
- **THEN** the file MUST contain commented lines documenting `LLM_PROVIDER=maritaca`, `LLM_MODEL=sabia-4`, `MARITACA_API_KEY=...` and an optional `MARITACA_BASE_URL` along with a short note about using Maritaca AI for Portuguese-language evaluations
