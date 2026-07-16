## ADDED Requirements

### Requirement: Multi-provider LLM registry
The system MUST register `inception` as a supported LLM provider in `LLMFactory`, alongside the existing `openrouter`, `openai`, `anthropic`, and `ollama` providers. The factory MUST resolve the provider to an OpenAI-compatible client (`neo4j_graphrag.llm.OpenAILLM`) because the Inception Labs API implements the OpenAI Chat Completions protocol.

#### Scenario: Inception provider listed as supported
- **WHEN** `LLMFactory.supported_providers()` is called
- **THEN** the returned list MUST contain the string `"inception"`

#### Scenario: Inception provider uses OpenAILLM
- **WHEN** `LLMFactory.create(provider="inception", model_name="mercury-2", api_key="test-key")` is called
- **THEN** the factory MUST construct an instance backed by `OpenAILLM` from `neo4j_graphrag.llm`
- **AND** the instance's base URL MUST default to `https://api.inceptionlabs.ai/v1` when no override is provided

### Requirement: API key auto-detection for Inception
The system MUST auto-detect the `INCEPTION_API_KEY` environment variable when `LLM_PROVIDER=inception` and no explicit `api_key` was passed to `get_llm()`. Auto-detection MUST NOT raise if the variable is absent (it MUST mirror the existing `OPENROUTER_API_KEY` behaviour).

#### Scenario: Auto-detect INCEPTION_API_KEY
- **WHEN** `get_llm()` is called with provider `inception`, no explicit `api_key`, and `INCEPTION_API_KEY` is set in the environment
- **THEN** the constructed LLM MUST use that key as its `Authorization: Bearer` credential

#### Scenario: Explicit API key takes precedence
- **WHEN** `get_llm(api_key="explicit-key")` is called with provider `inception`
- **THEN** the constructed LLM MUST use `"explicit-key"` and MUST NOT consult `INCEPTION_API_KEY`

### Requirement: Config-driven LLM selection in main pipeline
The main LLM used by `query_hybrid_graphrag` MUST be selected from `LLM_PROVIDER` in the environment, NOT hardcoded to `openrouter`. Default behaviour MUST remain `openrouter` for backward compatibility.

#### Scenario: Default provider is openrouter
- **WHEN** `LLM_PROVIDER` is unset and `query_hybrid_graphrag` is called
- **THEN** the constructed LLM MUST use the `openrouter` provider (existing behaviour preserved)

#### Scenario: Provider switched to inception via env
- **WHEN** `LLM_PROVIDER=inception` and `INCEPTION_API_KEY=...` are set and `query_hybrid_graphrag` is called
- **THEN** the constructed LLM MUST target the Inception API endpoint, NOT OpenRouter

### Requirement: Config-driven LLM selection in Cypher Agent
The Cypher Agent (`src/retrieval/cypher_agent/agent.py`) MUST construct its LLM client from the same configuration mechanism as the main pipeline, instead of hardcoding OpenRouter. A dedicated `CYPHER_AGENT_PROVIDER` environment variable MUST override the inherited provider; absent that variable, the agent MUST inherit from `LLM_PROVIDER`.

#### Scenario: Cypher Agent inherits LLM_PROVIDER
- **WHEN** `LLM_PROVIDER=inception` is set and `CYPHER_AGENT_PROVIDER` is unset
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Inception API endpoint

#### Scenario: Cypher Agent uses dedicated override
- **WHEN** `LLM_PROVIDER=openrouter` and `CYPHER_AGENT_PROVIDER=inception` are both set
- **THEN** the Cypher Agent MUST construct an LLM client targeting the Inception API endpoint while the main pipeline continues to use OpenRouter

#### Scenario: Cypher Agent defaults to openrouter
- **WHEN** both `LLM_PROVIDER` and `CYPHER_AGENT_PROVIDER` are unset
- **THEN** the Cypher Agent MUST construct an LLM client targeting the OpenRouter API endpoint (existing behaviour preserved)

### Requirement: Provider documentation in environment template
`.env.example` MUST document the `inception` provider with the required environment variables (`LLM_PROVIDER=inception`, `LLM_MODEL=mercury-2`, `INCEPTION_API_KEY`) and a brief usage note explaining when to choose it over `openrouter`.

#### Scenario: env example lists Inception variables
- **WHEN** a developer reads `.env.example`
- **THEN** the file MUST contain commented lines documenting `LLM_PROVIDER=inception`, `LLM_MODEL=mercury-2`, and `INCEPTION_API_KEY=...` along with a short note about bypassing OpenRouter for evaluations
