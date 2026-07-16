"""Cria o indice vetorial 'legia' no Neo4j (FORÇADO)."""
import sys
sys.path.insert(0, r"C:\Users\Frederico\workspace\legia-graphrag")
from src.legia_graphrag import get_neo4j_driver
from neo4j import Query

d = get_neo4j_driver()
with d.session() as s:
    # Drop se existir
    print("Drop 'legia' se existir...")
    s.run(Query("DROP INDEX legia IF EXISTS"))
    print("Drop 'chunk_embedding_index' se existir...")
    s.run(Query("DROP INDEX chunk_embedding_index IF EXISTS"))

    print("Criando 'legia'...")
    try:
        s.run(Query("""
            CREATE VECTOR INDEX legia
            FOR (n:Chunk)
            ON (n.embedding)
            OPTIONS {
                indexConfig: {
                    `vector.dimensions`: 1024,
                    `vector.similarity_function`: 'cosine'
                }
            }
        """))
        print("OK")
    except Exception as e:
        print("ERRO:", e)

    # Verificar
    print("\n=== Vector indexes ===")
    for row in s.run("SHOW INDEXES"):
        name = row.get("name", "?")
        idx_type = row.get("type", "?")
        if "VECTOR" in idx_type:
            print("  %s | state=%s | pop=%s" % (name, row.get("state"), row.get("populationPercent")))

d.close()
