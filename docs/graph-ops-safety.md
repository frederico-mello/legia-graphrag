# Operações destrutivas no grafo — execução protegida

> Spec: `graph-ops-safety` (change `2026-10-02-fix-discute-sobre-schema-and-restore`)

Toda operação que remove nós com seus relacionamentos (`DETACH DELETE` ou
equivalente) roda **dentro** de `src/graph_ops_safety.py:destructive_guard`.
O guard conta relacionamentos por tipo antes e depois, imprime o relatório e
**falha** quando algum tipo diminuiu — listando antes, depois e diferença de
cada tipo, mais a fase/comando que recria os fios perdidos.

## Fluxo protegido: reconstrução de Artigos

`scripts/rerun_articles.py` é o único local do pipeline com `DETACH DELETE`
(varredura por `DETACH DELETE` em `src/` e `scripts/`). Ele roda inteiro sob o
guard:

```python
from src.graph_ops_safety import destructive_guard

with destructive_guard(driver, "Reconstrução de nós Artigo (scripts/rerun_articles.py)"):
    session.run("MATCH (a:Artigo) DETACH DELETE a")
    ...
    print("\n[OK] Reconstrucao concluida")
```

O `DETACH DELETE` em Artigos apaga junto:

| Tipo | Por que some | Fase de restauração |
|---|---|---|
| `HAS_ARTIGO` (Chunk → Artigo) | a aresta pende do Artigo removido | é recriada pelo próprio script (passo 5) |
| `DISCUTE_SOBRE` (Artigo → Tema) | a aresta pende do Artigo removido | fase `semantic` → `python main.py semantic` |

O `[OK] Reconstrucao concluida` só é impresso se o guard não acusou perda:
estado zerado nunca é reportado como conclusão limpa.

## Leitura do relatório

```
🛡️  Salvaguarda pós-operação destrutiva: <descrição>
  Tipo                   Antes     Depois    Diferença
  DISCUTE_SOBRE            1864          0       -1864  ⬇️

❌ FALHA: 1 tipo(s) de relacionamento destruído(s):
  - DISCUTE_SOBRE: 1864 → 0 (perda de 1864)

🔁 Fases do pipeline que recriam os fios perdidos:
  - DISCUTE_SOBRE: fase `semantic` → `python main.py semantic`
```

A falha é um `RelationshipLossError` (exit code ≠ 0) — não é sucesso silencioso.

## Limpeza total do banco

`python main.py clear`, `scripts/utils/clear_neo4j.py` e
`scripts/utils/wipe_neo4j.py` apagam **todo** o banco — e também rodam sob o
guard, porque o delta exige registro por tipo e falha para **toda** remoção de
nós com relacionamentos. Como o banco fica vazio por definição, limpar um
banco que tinha fios **sempre** termina em `RelationshipLossError` (exit ≠ 0)
com a lista de tipos destruídos e a fase que os recria; só limpar um banco já
vazio conclui como sucesso.

Nos três fluxos a contagem final (`Nós: 0 / Relacionamentos: 0`) é impressa
**antes** do relatório, e a saída termina com a falha — nenhum deles reporta o
estado zerado como conclusão limpa:

| Fluxo | Guard | Saída com perda |
|---|---|---|
| `main.py clear` | `destructive_guard(driver, "Limpeza total (main.py clear)")` | `❌ FALHA` + exit 1 |
| `scripts/utils/clear_neo4j.py` | `destructive_guard(...)` em `clear_database_in_batches` | `❌ FALHA` + exit 1 |
| `scripts/utils/wipe_neo4j.py` | `destructive_guard(...)` em torno do wipe | relatório + `❌ FALHA` + exit 1 |

`scripts/utils/recreate_neo4j_db.py` fica fora do escopo: ele executa
`DROP DATABASE` (operação de nível de database, não remoção de nós com
relacionamentos), e não há contagem por tipo a registrar depois dela.

## Restauração rápida

```bash
python main.py semantic        # DISCUTE_SOBRE + REGULAMENTA (+ MENTIONS, SIMILAR_TO)
python main.py status          # contagens por tipo
```

A fase `semantic` é idempotente (MERGE por identidade) e reporta contagens
antes e depois em `data/eval/graph_state_post_restore.md`.
