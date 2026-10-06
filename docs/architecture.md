# Arquitetura do Legia GraphRAG

Documento de alto nível da arquitetura do sistema. Para detalhes de schema do grafo, ver [`graph-schema.md`](graph-schema.md).

## Visão geral

```
┌──────────────────────────────────────────────────────────────────────────┐
│                            INGESTÃO (offline)                            │
│                                                                          │
│  OpenSearch (leg20)                                                      │
│       │                                                                  │
│       ▼                                                                  │
│  ┌─────────────────┐    ┌──────────────────┐    ┌──────────────────┐    │
│  │ Extractor       │───▶│ Transformer      │───▶│ Neo4j Loader     │    │
│  │ (scroll API)    │    │ (id_norma, ementa│    │ (batch, create_  │    │
│  │                 │    │  full_text, etc) │    │  indexes first)  │    │
│  └─────────────────┘    └──────────────────┘    └─────────┬────────┘    │
│                                                          │              │
│  ┌─────────────────┐                                     │              │
│  │ Ollama bge-m3   │──── embedder ───────────────────────▶│              │
│  └─────────────────┘                                     │              │
└──────────────────────────────────────────────────────────┼──────────────┘
                                                           ▼
                                          ┌─────────────────────────┐
                                          │      Neo4j 5.x          │
                                          │                         │
                                          │  Norma (26k)            │
                                          │  Artigo (345)           │
                                          │  Chunk (256k)           │
                                          │  Tema (28)              │
                                          │  Orgao (14)             │
                                          │  Conceito (134)         │
                                          │  Keyword (100)          │
                                          │                         │
                                          │  REL: HAS_ARTIGO,       │
                                          │       BELONGS_TO,       │
                                          │       REGULAMENTA,      │
                                          │       APLICA_A,         │
                                          │       MENTIONS, ...     │
                                          │                         │
                                          │  Vector index: legia    │
                                          └────────────┬────────────┘
                                                       │
┌──────────────────────────────────────────────────────┼──────────────────┐
│                            RETRIEVAL (online)        │                  │
│                                                      ▼                  │
│  Pergunta (PT-BR)                                                       │
│       │                                                                  │
│       ▼                                                                  │
│  ┌────────────┐                                                          │
│  │ Sanitizar  │ (anti-prompt-injection)                                 │
│  └─────┬──────┘                                                          │
│        ▼                                                                 │
│  ┌────────────────┐                                                     │
│  │ Extrair entid. │ (regex + LLM keywords)                              │
│  └─────┬──────────┘                                                     │
│        ▼                                                                 │
│        ├────────────────────┐                                            │
│        ▼                    ▼                                            │
│  ┌─────────────┐    ┌────────────────┐                                   │
│  │ Vetor (α·)  │    │ Grafo (β·)     │                                   │
│  │ HNSW top-K  │    │ Cypher patterns│                                   │
│  └──────┬──────┘    └────────┬───────┘                                   │
│         │                    │                                           │
│         └─────────┬──────────┘                                           │
│                   ▼                                                      │
│            ┌─────────────┐                                               │
│            │ Combinar    │ α·vet + β·grafo                               │
│            │ Rerank      │ (BM25 + heurística)                           │
│            └──────┬──────┘                                               │
│                   ▼                                                      │
│            ┌─────────────┐                                               │
│            │ LLM         │ (padrão qwen/qwen3.6-plus)                    │
│            │ Resposta +  │                                               │
│            │ citações    │                                               │
│            └─────────────┘                                               │
└──────────────────────────────────────────────────────────────────────────┘
```

## Camadas

### 1. Ingestão (offline, idempotente)

- **OpenSearch** é a fonte de verdade inicial (`leg20` index).
- **Neo4j Loader** aplica batches com constraint UNIQUE em `Norma.id_norma` (criada em `create_indexes()` antes do primeiro batch, como defesa contra cartesian bug).
- **Ollama bge-m3** gera embeddings de Norma (ementa), Chunk, Tema, Conceito. Vector index `legia` (Chunk) criado em `create_indexes()`.
- **Enrichment** (artigos, temas, keywords) usa TF-IDF amostrado (10k chunks) para evitar OOM.
- **Semantic** (DISCUTE_SOBRE, MENTIONS, SIMILAR_TO) depende de embeddings estáveis.

### 2. Retrieval (online)

- **Sanitização**: regex + LLM-detected prompt injection.
- **Entity extraction**: regex para `Res/Por/Artigo/etc` + LLM keyword generator.
- **Vector search**: `db.index.vector.queryNodes('legia', top_k, embedding)` no índice HNSW.
- **Graph search**: padrões Cypher parametrizados por entidades detectadas.
- **Combinação**: `α × vector_score + β × graph_score` (β = 1 − α).
- **Rerank**: BM25 term overlap (substituível por cross-encoder).
- **LLM**: API compatível com OpenRouter (provedores `openrouter`, `openai`, `anthropic`, `ollama`, `inception`, `maritaca` via `LLM_PROVIDER`); modelo padrão `qwen/qwen3.6-plus`. O harness de avaliação (`src/evaluation/harness.py`) mantém `inception/mercury-2:nitro`.

#### Evidências por turno

Cada consulta registra um payload de evidências por turno. O payload é
montado em `src/retrieval/pipeline.py` (`montar_payload_turno`) logo após a
recuperação, trafega como `graph_metadata["turn_evidence"]` no retorno
triplo dos runners e é guardado pela UI em `src/ui.py` no estado de sessão,
sob a chave `turn_id`.

O `turn_id` também é gravado em `metadata.id` da mensagem do assistente. O
Gradio preserva `metadata` (inclusive `id` e `log`) e descarta campos
arbitrários da mensagem, por isso a mensagem carrega apenas o
identificador e o payload permanece no estado da sessão; a mensagem e o
turno são relacionados por esse ID.

Contrato do payload:

| Campo | Conteúdo |
|---|---|
| `turn_id` | Identificador do turno; igual a `metadata.id` da mensagem do assistente |
| `status` | `com_evidencias`, `sem_resultados_apos_busca_concluida` ou `erro_ou_consulta_nao_concluida` |
| `evidencias` | Lista de evidências; vazia fora de `com_evidencias` |
| `filtros_usados` | Filtros aplicados: modo, `top_k`, fontes e `alpha`/`beta` no Hybrid |
| `procurado` | O que foi procurado (texto da busca) |
| `resultado_por_fonte` | Mapa `fonte -> ok`/`vazio`/`falhou` das fontes efetivamente executadas na busca |
| `mensagem` | Mensagem segura quando o status é `erro_ou_consulta_nao_concluida`; vazia nos demais status |

Os adaptadores de recuperação nunca convertem exceção em lista vazia: a
falha é logada no próprio adaptador e devolvida como marcador `None`,
distinto de `[]` (busca concluída sem itens). Cada fonte executada entra
no payload em `resultado_por_fonte`; a fronteira só emite
`erro_ou_consulta_nao_concluida` quando alguma fonte falhou e nenhum
resultado chegou — `metadata["sources"]` não serve para isso, porque
contagem de itens é zero tanto para vazio quanto para falha.

Cada evidência contém `norma_tipo`, `norma_numero`, `norma_id`, `score` e
`trecho`, e `chunk_id` somente quando o caminho de recuperação informa um:

- `norma_id` identifica a norma e `chunk_id` identifica o chunk; `chunk_id`
  nunca substitui `norma_id` e `id` ambíguo de um caminho não é inferido
  como norma nem como chunk (normalização na fronteira da evidência);
- `score` é o `hybrid_score` quando existe, senão o score do caminho que
  produziu o resultado (`score` vetorial ou `graph_score` do grafo e do
  fallback semântico);
- `trecho` tem no máximo 400 caracteres e termina com reticências quando
  truncado; identificadores normativos vêm de campos próprios e não são
  cortados junto com o trecho.

Os três estados de um turno:

| Status | Quando é registrado |
|---|---|
| `com_evidencias` | a busca concluiu e devolveu um ou mais itens |
| `sem_resultados_apos_busca_concluida` | a busca concluiu com zero itens |
| `erro_ou_consulta_nao_concluida` | a execução falhou ou não chegou ao fim; preserva `procurado` e filtros conhecidos e não é apresentada como ausência de resultados |

**Limpar conversa** zera na mesma ação o histórico do chatbot, o painel de
contexto e o estado de evidências da sessão.

### 3. Avaliação (offline)

- **Harness** itera sobre `data/raw/testes-rag-annotated.csv` × (modo, α, replica).
- **Cache determinístico** (SHA-256) em `data/eval/results/<hash>.json`.
- **Métricas**: F1 de citações (parser regex) + latência.
- **Reports**: CSV + Markdown + PNG (matplotlib).

## Decisões-chave

- **Por que Neo4j e não Postgres+pgvector?** Veja ADR-003.
- **Por que bge-m3?** Veja ADR-002.
- **Por que α/β em env vars e não hardcoded?** Para ablação empírica sem mudar código.
- **Por que cache determinístico?** Para iteração barata (mudar parser de métrica, refazer relatório) sem custo de API.

## Limites conhecidos

- **Múltiplas migrações** corrompem o grafo (UUIDs em vez de natural keys). Rebuild único é mandatório.
- **Conceitos e Keywords** não migrados por padrão (depende de `enrich`).
- **GDS plugin não instalado** (Community Edition). Análise topológica usa networkx via export.
- **OpenRouter rate limits:** `RATE_LIMIT_MAX=10/60s` por padrão.
- **LLM variance:** réplicas 3× com seeds distintas mitigam.

## Stack

| Camada | Tech |
|---|---|
| Banco de grafo | Neo4j 5.x (Community) |
| Vector index | Neo4j nativo (HNSW + cosine, 1024d) |
| Embeddings | BAAI/bge-m3 via Ollama local |
| LLM | OpenRouter e compatíveis (padrão qwen/qwen3.6-plus) |
| Pipeline | LangChain LCEL |
| Agent (opcional) | LangGraph |
| Source | OpenSearch (leg20) |
| UI | Gradio |
| Avaliação | matplotlib + networkx |
