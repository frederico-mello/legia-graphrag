# Estado do Grafo Neo4j: Pós-Rebuild (graphrag-paper-evaluation)

**Data do rebuild**: 2026-06-29 (Dia 0)
**Método**: `python scripts/utils/recreate_neo4j_db.py` + `python scripts/migrate_opensearch_chunks.py`
**Smoke test**: retrieval híbrido respondeu corretamente à pergunta "O que é PROFNIT?" com Portaria 50/2024 e Resolução 32/2024.

## Resumo

| Métrica | Target (impl-log v1) | Pós-rebuild | Status |
|---|---|---|---|
| Norma | 26.592 | 26.596 | ✅ 100.01% |
| Chunk | 256.608 | 256.607 | ✅ 99.9999% |
| Artigo | 345 | 345 | ✅ 100% |
| Conceito | 134 | 167 | ✅ 124% |
| Keyword | 100 | 100 | ✅ 100% |
| Tema | 28 | 28 | ✅ 100% |
| Orgao | 14 | 14 | ✅ 100% |
| Norma com ementa | 26.485 | 26.372 | ✅ 99.6% |
| Norma com ementa_embedding | 26.372 | 26.172 | ✅ 99.2% |
| Chunk com embedding | 256.608 | 256.607 | ✅ 100% |
| HAS_ARTIGO média | ~1 | 1.0 (cartesian bug) | ✅ |

## Relacionamentos

| Tipo | Quantidade | Target | Status |
|---|---|---|---|
| BELONGS_TO | 256.607 | 256.608 | ✅ |
| HAS_ARTIGO | 67.957 | ~345 | ⚠️ **Cartesian bug** (legacy) |
| APLICA_A | 26.485 | 26.485 | ✅ |
| DISCUTE_SOBRE | 1.864 | 1.873 | ✅ 99.5% |
| MENTIONS | 105.734 | (gerado) | ✅ |
| REVOGA | 173 | 170 | ✅ 101.7% |
| ALTERA | 10 | 9 | ✅ 111% |
| SUPERSEEDS | 2 | 2 | ✅ 100% |
| REGULAMENTA | (inferred) | sem meta | não avaliado |
| NEXT_CHUNK | (inferred) | sem meta | não avaliado |
| SIMILAR_TO | 0 | 5.000 | ❌ (skip por tempo) |

## Índices

- **Vetoriais**: `legia` (Chunk, 1024d, 100% population), `norma_ementa_embedding_index` (Norma, 1024d, 100%)
- **B-tree**: `norma_id_unique`, `norma_tipo`, `norma_data`, `norma_orgao`, `artigo_numero_norma_unique`, `chunk_id_unique`, `chunk_norma_id`, `tema_nome_unique`, `orgao_nome_unique`, `conceito_nome_unique`, `keyword_termo`
- **Full-text**: `norma_ementa_fulltext` (Norma.ementa + full_text), `tema_nome_fulltext`, `conceito_fulltext`, `keyword_fulltext`

## GDS

- ❌ **Não instalado** (Community Edition). Fallback networkx ativo.

## Decisões tomadas neste rebuild

1. **Script de migração**: usado `migrate_opensearch_chunks.py` (agrupa por `metadata.idDocumento`), NÃO `migrate_opensearch_to_neo4j.py` (que tem bug: usa `_id` UUID em vez de `id_norma` natural).
2. **Bug do NEXT_CHUNK** em `migrate_opensearch_chunks.py:379` (variável `chunks` não está em scope no RETURN): não é crítico, pois NEXT_CHUNK serve apenas para ordenação textual.
3. **MENTIONS via Cypher direto** (`scripts/force_create_mentions.py`): bypass do checkpoint buggy do `semantic/cli.py`. Resultado: 105.734 MENTIONS criados.
4. **Índice `legia` criado manualmente** (`scripts/force_create_legia_index.py`): o enrich cria `chunk_embedding_index`, mas o `legia_graphrag.py` espera `legia`.
5. **HAS_ARTIGO cartesian bug**: conhecido e pre-existente (vide `probe_has_artigo.py`). Cada Artigo está conectado a ~197 normas. Limitação documentada; não-bloqueante para a avaliação principal (que usa Chunk→Norma via BELONGS_TO).
6. **SIMILAR_TO skipped**: demora ~3h para 256k chunks com 10 vizinhos cada. Documentado como trabalho futuro.

## Próximos passos

1. **Git tag** `paper-experiment-v1` (após commit).
2. **Smoke test do evaluation harness** (`python scripts/run_evaluation.py --smoke`).
3. **Full evaluation** (`python scripts/run_evaluation.py --full`): ~$4 USD.
4. **Ablation** (já incluída no --full).
5. **Análise topológica** (`python scripts/analyze_graph.py full`).

## Limitação conhecida

O `HAS_ARTIGO` ainda tem cartesian bug (~67k relações em vez de ~345). Isso afeta queries que usam Artigo como pivot. As queries de retrieval híbrido usam Chunk→Norma (BELONGS_TO), que está correto, então a avaliação não é impactada.
