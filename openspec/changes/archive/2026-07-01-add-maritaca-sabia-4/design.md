## Context

O `LLMFactory` do Legia GraphRAG já implementa um padrão de "registry" simples: cada provedor tem um nome (chave) e uma classe-alvo (`OpenAILLM` da `neo4j_graphrag`, `AnthropicLLM`, `OllamaLLM` ou `DirectLLM` local). A `DirectLLM` foi introduzida justamente para provedores OpenAI-compatíveis que não se dão bem com a classe `neo4j_graphrag.llm.OpenAILLM` — caso exemplar: **Inception Labs**.

A Maritaca AI expõe `https://chat.maritaca.ai/api/chat/completions` (Sabiá-4), cuja interface é idêntica ao protocolo OpenAI Chat Completions, conforme quickstart oficial. O mesmo problema que motivou a `DirectLLM` (SDK version mismatch com `neo4j_graphrag`) se aplica aqui — então a solução natural é **reaproveitar a `DirectLLM` existente** e apenas adicionar uma nova chave no registry.

Stakes:
- Quem configura: pesquisador rodando `python main.py evaluate ...` ou programador do `legia_graphrag.py` (pipeline principal).
- Quem consome: `src.config.get_llm()` (principal), `src.retrieval.cypher_agent.agent._create_llm()` (agente).

## Goals / Non-Goals

**Goals:**
- Tratar `maritaca` como mais um provedor OpenAI-compatível de primeira classe, lado a lado com `inception`.
- Permitir `LLM_PROVIDER=maritaca` + `LLM_MODEL=sabia-4` + `MARITACA_API_KEY=...` no `.env` sem patches de código.
- Reaproveitar `DirectLLM` (já battle-tested com Inception) para evitar dois wrappers quase idênticos.
- Manter cobertura de testes paralela à do `inception`.

**Non-Goals:**
- Adicionar suporte de embeddings Maritaca (eles não oferecem embeddings públicos no mesmo endpoint).
- Adicionar suporte de streaming (não utilizado no pipeline atual — `DirectLLM.invoke` é sync).
- Trocar a classe-alvo de `inception` para `DirectLLM` (escopo desta change é só `maritaca`).
- Internacionalizar mensagens de erro.

## Decisions

### 1. Maritaca resolve para `DirectLLM`, não `neo4j_graphrag.llm.OpenAILLM`

**Decisão**: em `LLMFactory._PROVIDERS`, `"maritaca": "DirectLLM"`.

**Rationale**: o quickstart da Maritaca (`POST https://chat.maritaca.ai/api/chat/completions`, header `Authorization: Bearer ...`, body `{"model": "sabia-4", "messages": [...]}`) é 1:1 compatível com a interface que a `DirectLLM` local já implementa. Reaproveitar evita duplicar ~80 linhas de wrapper e mantém o caminho de código idêntico ao do `inception`, que é o precedente mais próximo.

**Alternativas consideradas**:
- Apontar para `neo4j_graphrag.llm.OpenAILLM` (como `inception` em tese poderia). Rejeitado porque a mesma razão que motivou criar `DirectLLM` para Inception (incompatibilidade entre versão do SDK `openai>=2.x` e a classe do `neo4j_graphrag`) afeta Maritaca igualmente — não vale o risco.
- Criar uma `MaritacaLLM` separada. Rejeitado por YAGNI: `DirectLLM` já cobre todos os campos relevantes (`model`, `messages`, `temperature`, `max_tokens`).

### 2. Base URL default = `https://chat.maritaca.ai/api/v1`

**Decisão**: adicionar `"maritaca": "https://chat.maritaca.ai/api/v1"` em `DEFAULT_BASE_URLS` (em `src/llm_factory.py`) e em `_CYPHER_AGENT_BASE_URLS` (em `src/retrieval/cypher_agent/agent.py`).

**Rationale**: o `DirectLLM` usa `openai.OpenAI(base_url=...)`, que anexa `/chat/completions` automaticamente. Portanto a base precisa terminar em `/v1`. O quickstart oficial usa `https://chat.maritaca.ai/api/chat/completions`; a base correta para o SDK OpenAI é `https://chat.maritaca.ai/api/v1` — esse é o padrão usado por `DirectLLM` desde sua introdução para Inception.

### 3. Auto-detecção de `MARITACA_API_KEY`

**Decisão**: em `src.config.get_llm()`, adicionar `elif provider == "maritaca": api_key = os.getenv("MARITACA_API_KEY")` ao lado do ramo de `inception`.

**Rationale**: o padrão atual varre explicitamente cada provedor. A spec exige auto-detecção sem raise (mesmo comportamento de `OPENROUTER_API_KEY` e `INCEPTION_API_KEY`).

### 4. Kwargs em `_build_init_kwargs`

**Decisão**: ramo `elif provider == "maritaca":` idêntico ao de `inception` (`model_name`, `model_params`, `api_key`, `base_url`, `rate_limit_handler=None`).

**Rationale**: `DirectLLM` ignora `rate_limit_handler`, mas mantê-lo segue o precedente e é à prova de futuro se algum dia trocarmos a classe-alvo.

### 5. Cypher Agent: adicionar `maritaca` ao mapa local

**Decisão**: em `_CYPHER_AGENT_BASE_URLS`, adicionar a chave `"maritaca": "https://chat.maritaca.ai/api/v1"`. A lógica de resolução (`f"{provider.upper()}_API_KEY"` → `MARITACA_API_KEY`) já funciona via interpolação de string — nenhuma alteração necessária no fluxo de chave.

**Rationale**: o helper `_create_llm()` do Cypher Agent deriva o nome da variável de ambiente da chave `provider.upper()` + `_API_KEY`, então `maritaca` resolve automaticamente para `MARITACA_API_KEY`. Apenas o mapa de URLs precisa do novo registro.

### 6. Testes paralelos aos de `inception`

**Decisão**: adicionar em `tests/test_llm_factory.py` quatro testes paralelos aos já existentes para `inception`:
- `test_supported_providers_inclui_maritaca`
- `test_default_base_url_maritaca`
- `test_maritaca_kwargs_possui_chaves_essenciais`
- `test_get_llm_detecta_maritaca_key_do_env` (e variantes explícita/ausente)

**Rationale**: o conjunto atual já trata `inception` como canônico para provedores OpenAI-compatíveis "não-canônicos". Replicar a estrutura garante paridade e previne regressão.

### 7. `.env.example` ganha bloco dedicado

**Decisão**: abaixo do bloco `# Inception Labs API ...`, inserir bloco `# Maritaca AI API (LLM provider alternativo)` com `LLM_PROVIDER=maritaca`, `LLM_MODEL=sabia-4`, `MARITACA_API_KEY=...` e `MARITACA_BASE_URL` opcional comentado.

**Rationale**: paridade visual com o bloco do Inception, que é o precedente.

## Risks / Trade-offs

- **[Risco]** Sabiá-4 não suporta todos os parâmetros aceitos por OpenAI (ex.: `tool_choice`, `tools`). → **Mitigação**: o pipeline atual não usa `tools` no `DirectLLM` (apenas `system+user` messages via `query_hybrid_graphrag`), portanto o impacto é nulo. Se o Cypher Agent passar a usar tools (atualmente usa `ChatOpenAI` da `langchain_openai`, NÃO o factory), esse cenário fica fora do escopo desta change.
- **[Risco]** Latência / rate limit da Maritaca diferentes do OpenRouter. → **Mitigação**: configuração fica a cargo do `.env` (timeout em chamadas HTTP vem do cliente `openai` default). Rate limiter (`src/rate_limiter.py`) é ortogonal.
- **[Risco]** Modelos diferentes do `sabia-4` (ex.: `sabia-3`, `sabiazinho-3`) podem ter quirks. → **Mitigação**: a constante é só o default; trocar para outro modelo é `LLM_MODEL=sabia-3` no env. Os testes usam `model_name="sabia-4"` para refletir o quickstart.
- **[Risco]** Duplicação do path `DirectLLM` para dois provedores — se a Maritaca divergir no futuro, podemos precisar de uma classe dedicada. → **Mitigação**: aceito como trade-off (YAGNI agora). Migrar para `MaritacaLLM` específica depois é trivial.

## Migration Plan

1. Editar `src/llm_factory.py`: adicionar `"maritaca"` em `DEFAULT_BASE_URLS`, `_PROVIDERS` e `_build_init_kwargs`.
2. Editar `src/config.py`: ramo `elif provider == "maritaca"` em `get_llm()`.
3. Editar `src/retrieval/cypher_agent/agent.py`: adicionar `"maritaca"` em `_CYPHER_AGENT_BASE_URLS`.
4. Editar `.env.example`: bloco Maritaca AI com defaults comentados.
5. Editar `tests/test_llm_factory.py`: 4 novos testes paralelos aos de `inception`.
6. Rodar `pytest tests/test_llm_factory.py -v` — todos os testes (incluindo os antigos de `inception`) devem passar.

**Rollback**: reverter os cinco arquivos (todos têm edição cirúrgica e nenhum remove funcionalidade). Não há migração de dados.

## Open Questions

- *(nenhuma)* — a integração segue um precedente claro (`inception`) e o quickstart oficial é suficiente para fechar todas as decisões.
