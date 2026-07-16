"""Cria indices fulltext faltantes."""
import sys
sys.path.insert(0, r"C:\Users\Frederico\workspace\legia-graphrag")
from src.legia_graphrag import get_neo4j_driver
from neo4j import Query

d = get_neo4j_driver()
with d.session() as s:
    indices = [
        ("norma_ementa_fulltext", "Norma", ["ementa", "full_text"]),
        ("tema_nome_fulltext", "Tema", ["nome", "descricao"]),
        ("conceito_fulltext", "Conceito", ["nome", "definicao"]),
    ]
    for name, label, props in indices:
        try:
            s.run(Query(f"DROP INDEX {name} IF EXISTS"))
            props_str = ", ".join([f"n.{p}" for p in props])
            cy = f"""
                CREATE FULLTEXT INDEX {name}
                FOR (n:{label})
                ON EACH [{props_str}]
            """
            s.run(Query(cy))
            print(f"  Criado: {name} ({label} -> {props})")
        except Exception as e:
            print(f"  ERRO {name}: {e}")
    print("\n=== Fulltext indices ===")
    for row in s.run("SHOW INDEXES WHERE type = 'FULLTEXT'"):
        print("  %s | %s | %s" % (row.get("name"), row.get("entityType"), row.get("labelsOrTypes")))
d.close()
