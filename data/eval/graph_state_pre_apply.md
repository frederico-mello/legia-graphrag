# Estado do Grafo Neo4j — Pré-Aplicação (graphrag-paper-evaluation)

**Data do probe**: 2026-06-29
**Script**: `python scripts/utils/probe_gds.py`

## Resumo

| Métrica | Estado atual | Target (implementation-log §2) | Status |
|---|---|---|---|
| Total nós | 480.290 | ~283.821 | ⚠️ Sobra (1.7×) |
| Norma | 160.658 | 26.592 | ❌ **6× duplicado** |
| Artigo | 40.724 | 345 | ❌ **118× duplicado** |
| Chunk | 278.874 | 256.608 | ⚠️ 1.09× (margem pequena) |
| Tema | 25 | 28 | ⚠️ Faltam 3 |
| Orgao | 8 | 14 | ⚠️ Faltam 6 |
| Conceito | 0 | 134 | ❌ Não migrado |
| Keyword | 0 | 100 | ❌ Não migrado |
| Total relacionamentos | 2.020.178 | 686.008 | ⚠️ Sobra (2.9×) |
| HAS_ARTIGO média/Artigo | 1.0 | ~1 | ✅ Cartesiano OK |

## Diagnóstico de `id_norma` (corrupção por múltiplas migrações)

Amostra de `id_norma` (deveria ser natural key, ex: "10.261/1968"):

```
'c99831dc-8bfe-4b8c-8a94-3b5d2a8b23a4'
'43d99458-6ff9-44d7-9d0f-b688089feea8'
'f3f17900-5821-4210-8bdd-00f0cf6deb06'
'40d31e85-5dde-4dfb-b199-a69107e95f7c'
'573fbae9-85fa-49d6-9d70-d35ef9395ee3'
```

→ **Migração usava OpenSearch `_id` (UUID) em vez de `id_norma` (chave natural).**

## GDS (Graph Data Science)

- **Status**: ❌ Não instalado
- **Plano de fallback**: networkx (Tasks 6.4-6.6 do change)

## Tipos de Relacionamento (atuais)

| Tipo | Quantidade | Observação |
|---|---|---|
| APLICA_A | 1.285.208 | Inflado por Norma-UUIDs |
| REGULAMENTA | 297.156 | Inflado |
| BELONGS_TO | 278.874 | Esperado ~1× Chunk count |
| NEXT_CHUNK | 118.216 | < Chunk count (pode ser real) |
| HAS_ARTIGO | 40.724 | Esperado ~345 |

## Tipos de Relacionamento Faltando (esperados)

- MENTIONS (~295.886) — não foi enriquecido
- DISCUTE_SOBRE (~1.873) — não foi enriquecido
- SIMILAR_TO (~5.000) — não foi enriquecido
- REVOGA, ALTERA, SUPERSEEDS (~181) — não foi enriquecido

## Decisão Requerida (Task 0.3-0.9)

O grafo precisa ser **reconstruído do zero** (wipe + migração única) antes de qualquer avaliação:
- 0.3 `python main.py migrate --force`
- 0.5 `python main.py repopulate --force`
- 0.6 `python main.py embeddings --type ementa --force`
- 0.7 `python main.py enrich --force`
- 0.8 `python main.py semantic --force`
- 0.9 re-probe

**A migração é destrutiva** (apaga `data/databases` do Neo4j). **NÃO foi executada** — aguarda confirmação explícita do usuário.

**Estimativa de tempo**: 30-90 min (depende do `OpenSearch → Neo4j` throughput + `Ollama bge-m3` para embeddings).

## Estado dos Índices / Embeddings

- Conceito, Keyword, MENTIONS, DISCUTE_SOBRE, SIMILAR_TO: **ausentes** (rebuild necessário)
- Embeddings de Norma (ementa): **desconhecido** (não checado)
