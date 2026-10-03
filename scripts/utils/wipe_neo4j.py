#!/usr/bin/env python3
"""
Wipe completo do Neo4j para rebuild determinístico.

Faz:
    1. Deleta todos os relacionamentos em lotes
    2. Deleta todos os nós em lotes
    3. Dropa todos os índices e constraints
    4. Imprime contagens finais (devem ser 0/0/0)

Execução protegida (spec graph-ops-safety): os passos 1 e 2 rodam dentro de
`src.graph_ops_safety.destructive_guard`, que registra contagens por tipo de
relacionamento antes e depois e FALHA listando todo tipo reduzido com a
fase/comando de restauração.

NÃO toca no OpenSearch. Após rodar, execute:
    python main.py migrate --force     # SEM re-executar depois!
    python main.py status              # verificar contagens

Importante:
    Após o wipe + migração, NUNCA re-execute migrate sem --reset
    (que wipe novamente). Re-runs sem wipe acumulam duplicatas.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.graph_ops_safety import RelationshipLossError, destructive_guard

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD") or sys.exit("❌ NEO4J_PASSWORD ausente")

BATCH = 10_000


def confirm() -> bool:
    print("⚠️  ISTO VAI APAGAR TODOS OS DADOS DO NEO4J.")
    print(f"   URI: {NEO4J_URI}")
    resp = input("   Digite 'WIPE' para confirmar: ").strip()
    return resp == "WIPE"


def run(session, cypher: str, **params):
    return session.run(cypher, **params)


def step(session, label: str, cypher: str, **params) -> int:
    """Executa cypher que retorna count de operações."""
    result = run(session, cypher, **params)
    return result.single()["cnt"]


def wipe_in_batches(session, total: int, what: str, cypher_template: str, batch: int = 10_000) -> int:
    """Executa DELETE em lotes até zerar."""
    deleted = 0
    while True:
        cnt = step(session, "cnt", cypher_template, batch=batch)
        if cnt == 0:
            break
        deleted += cnt
        pct = (deleted / total * 100) if total else 0
        print(f"  {what}: {deleted:>10} ({pct:5.1f}%)", end="\r")
    print()
    return deleted


def main() -> None:
    if not confirm():
        print("Cancelado.")
        sys.exit(0)

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
        with destructive_guard(
            driver, "Wipe completo (scripts/utils/wipe_neo4j.py)"
        ):
            with driver.session() as session:
                print("\n📊 Estado antes do wipe:")
                n_nodes = step(session, "cnt", "MATCH (n) RETURN count(n) AS cnt")
                n_rels = step(
                    session, "cnt", "MATCH ()-[r]->() RETURN count(r) AS cnt"
                )
                print(f"  Nós: {n_nodes:,}")
                print(f"  Relacionamentos: {n_rels:,}")

                print("\n🗑️  Limpando relacionamentos...")
                if n_rels > 0:
                    wipe_in_batches(
                        session,
                        n_rels,
                        "rels",
                        "MATCH ()-[r]->() WITH r LIMIT $batch DELETE r "
                        "WITH count(*) AS deleted RETURN deleted AS cnt",
                        batch=BATCH,
                    )

                print("\n🗑️  Limpando nós...")
                if n_nodes > 0:
                    wipe_in_batches(
                        session,
                        n_nodes,
                        "nodes",
                        "MATCH (n) WITH n LIMIT $batch DELETE n "
                        "WITH count(*) AS deleted RETURN deleted AS cnt",
                        batch=BATCH,
                    )

                print("\n🗑️  Dropando índices e constraints...")
                try:
                    indexes = list(
                        run(
                            session,
                            "SHOW INDEXES YIELD name RETURN collect(name) AS names",
                        ).single()["names"]
                    )
                    for name in indexes:
                        try:
                            run(session, f"DROP INDEX {name} IF EXISTS")
                        except Exception as e:
                            print(f"  ⚠️  index {name}: {str(e)[:80]}")
                    print(f"  {len(indexes)} índices processados")
                except Exception as e:
                    print(f"  ⚠️  mostrando/dropando índices: {str(e)[:120]}")

                try:
                    constraints = list(
                        run(
                            session,
                            "SHOW CONSTRAINTS YIELD name RETURN collect(name) AS names",
                        ).single()["names"]
                    )
                    for name in constraints:
                        try:
                            run(session, f"DROP CONSTRAINT {name} IF EXISTS")
                        except Exception as e:
                            print(f"  ⚠️  constraint {name}: {str(e)[:80]}")
                    print(f"  {len(constraints)} constraints processadas")
                except Exception as e:
                    print(f"  ⚠️  mostrando/dropando constraints: {str(e)[:120]}")

                print("\n✅ Estado após wipe:")
                n_nodes = step(session, "cnt", "MATCH (n) RETURN count(n) AS cnt")
                n_rels = step(
                    session, "cnt", "MATCH ()-[r]->() RETURN count(r) AS cnt"
                )
                try:
                    n_idx = step(
                        session, "cnt", "SHOW INDEXES YIELD name RETURN count(*) AS cnt"
                    )
                except Exception:
                    n_idx = "?"
                print(f"  Nós: {n_nodes}")
                print(f"  Relacionamentos: {n_rels}")
                print(f"  Índices: {n_idx}")

                if n_nodes != 0 or n_rels != 0:
                    print("\n⚠️  Ainda há resíduos. Rode novamente.")
                    sys.exit(1)
    except RelationshipLossError as e:
        # O guard já listou cada tipo reduzido e a fase que o recria; a
        # perda não pode terminar como "wipe limpo".
        print("\n➡️  Para reconstruir: python main.py migrate --force")
        print(f"❌ FALHA: {e}")
        sys.exit(1)
    finally:
        driver.close()

    print("\n✅ Wipe completo. Próximo passo:")
    print("   python main.py migrate --force")
    print("   python main.py status")


if __name__ == "__main__":
    main()
