"""Cria os indices vetoriais e fulltext faltantes no Neo4j.

Apos `python main.py migrate` + `enrich` + `semantic`, o indice vetorial
e criado com o nome `chunk_embedding_index` (do create_indexes do enrich).
Mas o `legia_graphrag.py` espera o nome `legia`. Este script sincroniza
o nome esperado com o que existe.

Tambem cria os indices fulltext necessarios (se nao existirem).
Idempotente: pode ser rodado multiplas vezes sem efeito.
"""
import sys
sys.path.insert(0, r"C:\Users\Frederico\workspace\legia-graphrag")
from src.legia_graphrag import get_neo4j_driver
from neo4j import Query

d = get_neo4j_driver()
with d.session() as s:
    # === Vetoriais ===
    print("=== Indices vetoriais ===")
    r = s.run("SHOW INDEXES YIELD name WHERE name = 'legia' RETURN count(*) AS c").single()
    has_legia = r["c"] > 0
    r = s.run("SHOW INDEXES YIELD name WHERE name = 'chunk_embedding_index' RETURN count(*) AS c").single()
    has_chunk = r["c"] > 0

    if not has_legia and has_chunk:
        print("  Criando alias 'legia' para o indice chunk_embedding_index...")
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
            print("  OK")
        except Exception as e:
            print(f"  ERRO: {e}")
    elif has_legia:
        print("  'legia' ja existe.")
    else:
        print("  Nem 'legia' nem 'chunk_embedding_index' existem - rode main.py migrate primeiro.")

    # Norma ementa embedding
    r = s.run("SHOW INDEXES YIELD name WHERE name = 'norma_ementa_embedding_index' RETURN count(*) AS c").single()
    if r["c"] == 0:
        print("  Criando 'norma_ementa_embedding_index'...")
        s.run(Query("""
            CREATE VECTOR INDEX norma_ementa_embedding_index
            FOR (n:Norma)
            ON (n.ementa_embedding)
            OPTIONS {
                indexConfig: {
                    `vector.dimensions`: 1024,
                    `vector.similarity_function`: 'cosine'
                }
            }
        """))
        print("  OK")
    else:
        print("  'norma_ementa_embedding_index' ja existe.")

    # === Fulltext ===
    print("\n=== Indices fulltext ===")
    fulltext_indices = [
        ("norma_ementa_fulltext", "Norma", ["ementa", "full_text"]),
        ("tema_nome_fulltext", "Tema", ["nome", "descricao"]),
        ("conceito_fulltext", "Conceito", ["nome", "definicao"]),
    ]
    for name, label, props in fulltext_indices:
        r = s.run(f"SHOW INDEXES YIELD name WHERE name = '{name}' RETURN count(*) AS c").single()
        if r["c"] > 0:
            print(f"  {name} ja existe.")
            continue
        try:
            s.run(Query(f"DROP INDEX {name} IF EXISTS"))
            props_str = ", ".join([f"n.{p}" for p in props])
            s.run(Query(f"""
                CREATE FULLTEXT INDEX {name}
                FOR (n:{label})
                ON EACH [{props_str}]
            """))
            print(f"  Criado: {name}")
        except Exception as e:
            print(f"  ERRO {name}: {e}")

    # === Verificacao final ===
    print("\n=== Estado final ===")
    for row in s.run("SHOW INDEXES WHERE type IN ['VECTOR', 'FULLTEXT']"):
        name = row.get("name", "?")
        idx_type = row.get("type", "?")
        labels = row.get("labelsOrTypes", "?")
        state = row.get("state", "?")
        pop = row.get("populationPercent", "?")
        print(f"  {name} | {idx_type} | {labels} | {state} | pop={pop}")

d.close()
