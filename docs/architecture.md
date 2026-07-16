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
│            │ LLM         │ (OpenRouter inception/mercury-2:nitro)        │
│            │ Resposta +  │                                               │
│            │ citações    │                                               │
│            └─────────────┘                                               │
└──────────────────────────────────────────────────────────────────────────┘
```

## Camadas

### 1. Ingestão (offline, idempotente)

- **OpenSearch** é a fonte de verdade inicial (`leg20` index).
- **Neo4j Loader** aplica batches com constraint UNIQUE em `Norma.id_norma` (criada em `create_indexes()` antes do primeiro batch — defesa contra cartesian bug).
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
- **LLM**: OpenRouter API; modelo default `inception/mercury-2:nitro`.

### 3. Avaliação (offline, this change)

- **Harness** itera sobre `data/raw/testes-rag-annotated.csv` × (modo, α, replica).
- **Cache determinístico** (SHA-256) em `data/eval/results/<hash>.json`.
- **Métricas**: F1 de citações (parser regex) + latência.
- **Reports**: CSV + Markdown + PNG (matplotlib).

## Decisões-chave

- **Por que Neo4j e não Postgres+pgvector?** — ver ADR-003.
- **Por que bge-m3?** — ver ADR-002.
- **Por que α/β em env vars e não hardcoded?** — para ablação empírica sem mudar código.
- **Por que cache determinístico?** — para iteração barata (mudar parser de métrica, refazer relatório) sem custo de API.

## Limites conhecidos

- **Múltiplas migrações** corrompem o grafo (UUIDs em vez de natural keys). Rebuild único é mandatório.
- **Conceitos e Keywords** não migrados por padrão (depende de `enrich`).
- **GDS plugin não instalado** (Community Edition). Análise topológica usa networkx via export.
- **OpenRouter rate limits** — `RATE_LIMIT_MAX=10/60s` por padrão.
- **LLM variance** — réplicas 3× com seeds distintas mitigam.

## Stack

| Camada | Tech |
|---|---|
| Banco de grafo | Neo4j 5.x (Community) |
| Vector index | Neo4j nativo (HNSW + cosine, 1024d) |
| Embeddings | BAAI/bge-m3 via Ollama local |
| LLM | OpenRouter (default inception/mercury-2:nitro) |
| Pipeline | LangChain LCEL |
| Agent (opcional) | LangGraph |
| Source | OpenSearch (leg20) |
| UI | Gradio |
| Avaliação | matplotlib + networkx (este change) |
