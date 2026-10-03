# Estado do Grafo Neo4j — Pós-Restauração (fix-discute-sobre-schema-and-restore)

**Data da restauração**: 2026-10-02 (change `2026-10-02-fix-discute-sobre-schema-and-restore`)
**Banco**: Neo4j local desta máquina (CPU-524) — `neo4j://127.0.0.1:7687`, database `neo4j`
**Método**: fase `semantic` (`python main.py semantic`) — step `discute_sobre_created`
(DISCUTE_SOBRE, Artigo → Tema) + step novo `regulamenta_created` (REGULAMENTA, Norma → Tema)
**Duração observada**: ~2 min (DISCUTE_SOBRE, 54.946 artigos) + ~1,5 min (REGULAMENTA, 26.485 normas)

## Resumo das contagens

| Relacionamento | Antes (pré) | Após restauração | Histórico | Divergência |
|---|---|---|---|---|
| DISCUTE_SOBRE | **0** | **42.720** | 1.864 (2026-06-29) | +40.856 — esperado: junho tinha 345 Artigos, hoje há 54.946 (design D2 previa "> 1.864") |
| REGULAMENTA | **0** | **32.017** | 32.017 (`docs/implementation-log.md` §3.5) | **0 — idêntico ao histórico** |
| MENTIONS | 105.734 | 105.734 | 105.734 | 0 |
| SIMILAR_TO | 0 | 0 | 0 (skip por tempo) | 0 |
| HAS_ARTIGO | 67.957 | 67.957 | 67.957 | 0 |
| BELONGS_TO | 256.607 | 256.607 | 256.607 | 0 |
| APLICA_A | 26.485 | 26.485 | 26.485 | 0 |
| REVOGA | 134 | 134 | 173 | −39 — fora do escopo (limpeza de nós-fantasma da change `fix-graph-and-rerun-eval`) |
| ALTERA | 5 | 5 | 10 | −5 — fora do escopo (idem) |
| SUPERSEEDS | 0 | 0 | 2 | −2 — fora do escopo (non-goal do design D2) |

| Nó | Antes | Após | Histórico (2026-06-29) |
|---|---|---|---|
| Norma | 26.485 | 26.485 | 26.596 (−111 = nós-fantasma removidos) |
| Artigo | 54.946 | 54.946 | 345 (rebuild com chave composta `(id_norma, numero)`) |
| Chunk | 256.607 | 256.607 | 256.607 |
| Tema | 28 | 28 | 28 |
| Orgao | 14 | 14 | 14 |
| Keyword | 100 | 100 | 100 |
| Conceito | 167 | 167 | 167 |
| **Total nós** | 338.350 | 338.350 | 283.860 |
| **Total relacionamentos** | 456.922 | **531.659** | 458.832 |

Delta total: +74.737 = 42.720 (DISCUTE_SOBRE) + 32.017 (REGULAMENTA) — nenhuma outra
contagem de relacionamento foi alterada pela restauração.

## Verificação

- `verify_relationships` (fase `semantic`) reporta contagens **antes** e **depois** de cada
  execução; contagem zero em DISCUTE_SOBRE/REGULAMENTA emite `⚠️ AVISO` com o comando de
  restauração (não silência).
- Com o checkpoint marcado como concluído e contagens zeradas, a fase imprime
  `CHECKPOINT CONCLUÍDO, MAS CONTAGENS ZERADAS` e reexecuta **somente** as etapas afetadas
  (`discute_sobre_created`, `regulamenta_created`) — MENTIONS/SIMILAR_TO não são tocados.
- **Re-execução idempotente** (mesma fase rodada 2× seguidas sobre o banco já restaurado):
  `CONTAGENS IGUAIS ANTES/APOS: True` — DISCUTE_SOBRE 42.720 → 42.720, REGULAMENTA 32.017 →
  32.017, 0 fios duplicados (MERGE por identidade).
- **Os dois caminhos de consulta retornam as Normas esperadas** no banco restaurado:

| Verificação | Resultado |
|---|---|
| `execute_cypher_queries(["tema:pos-graduacao"])` (só REGULAMENTA) | 50 normas (LIMIT 50) |
| `execute_cypher_queries(["tema:pesquisa"])` (só DISCUTE_SOBRE + REGULAMENTA) | 50 normas |
| `search_norms_via_themes` (fallback, caminho Artigo/Chunk) | 5 normas, `source=tema`, com amostra de conteúdo |
| Testes `tests/test_theme_retrieval_queries.py` (transação com ROLLBACK) | 12 passando |

## Baseline por Tema (contagens de fios e de resultados)

Legs: `reg` = normas via REGULAMENTA; `disc` = artigos via DISCUTE_SOBRE.
`theme_norms` = linhas retornadas pela expansão de Tema (LIMIT 50).

| Tema | reg | disc | theme_norms |
|---|---:|---:|---:|
| pesquisa | 11408 | 7589 | 50 |
| ensino | 7201 | 5879 | 50 |
| estudos | 4045 | 2309 | 50 |
| normas | 1597 | 7576 | 50 |
| funcionamento | 1131 | 4076 | 50 |
| documentos | 1476 | 4448 | 50 |
| credenciamento | 744 | 3577 | 50 |
| licenciatura | 963 | 2931 | 50 |
| bolsa | 1413 | 2248 | 50 |
| diretrizes | 711 | 1395 | 50 |
| reconhecimento | 877 | 433 | 50 |
| atestado | 169 | 259 | 50 |
| pos-graduacao | 203 | 0 | 50 |
| extensao | 59 | 0 | 50 |
| avaliacao | 15 | 0 | 15 |
| atualizacao | 2 | 0 | 2 |
| migracao | 2 | 0 | 2 |
| renovacao | 1 | 0 | 1 |
| adesao / capacicao / iniciacao_didactica / estudos_de_posgraduacao / regimento_da_unesp / regulamento_do_grace / regulamento_da_pgs / programa_de_posgraduacao / pre_posu / codestrovertido | 0 | 0 | 0 |

Os 10 temas sem nenhum fio também antes não tinham (REGULAMENTA=DISCUTE_SOBRE=0 desde o
rebuild) — `DADO AUSENTE` na caracterização de comunidades cobre exatamente o caso em que
**ambos** os totais zeram; aqui os totais globais são não-zero, então a caracterização roda.

## Evidência de execução protegida

`scripts/rerun_articles.py` (único `DETACH DELETE` executável do pipeline) roda inteiro sob
`src.graph_ops_safety.destructive_guard`: contagens por tipo antes/depois, relatório com
antes/depois/diferença e falha explícita (`RelationshipLossError`) listando a fase/comando
de restauração de cada tipo reduzido. Ver `docs/graph-ops-safety.md`.

## Comandos

```bash
python main.py semantic     # DISCUTE_SOBRE + REGULAMENTA (+ MENTIONS, SIMILAR_TO), idempotente
python main.py status       # contagens por tipo
```
