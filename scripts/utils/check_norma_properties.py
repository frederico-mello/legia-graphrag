"""Script para verificar propriedades das Normas"""

import os

from dotenv import load_dotenv
from neo4j import GraphDatabase

from src.constants import require_env

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

print(f"Conectando ao Neo4J em {NEO4J_URI}...")

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# Verificar propriedades das Normas
print("\n=== PROPRIEDADES DAS NORMAS ===")
with driver.session() as session:
    result = session.run("MATCH (n:Norma) RETURN n LIMIT 5")
    for record in result:
        node = record["n"]
        props = dict(node)
        print(f"Props: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(
                    f"  {k}: <{type(v).__name__} ({len(v)})> = {v[:3] if len(v) > 3 else v}"
                )
            elif isinstance(v, str) and len(v) > 100:
                print(f"  {k}: {v[:100]}...")
            else:
                print(f"  {k}: {v}")
        print("---")

# Verificar se alguma Norma tem a propriedade 'temas'
print("\n=== NORMAS COM PROPRIEDADE TEMAS ===")
with driver.session() as session:
    result = session.run("""
        MATCH (n:Norma)
        WHERE n.temas IS NOT NULL
        RETURN count(n) AS normasComTemas
    """)
    for record in result:
        print(f"  Normas com propriedade temas: {record['normasComTemas']}")

# Verificar chunks com propriedade 'artigos'
print("\n=== CHUNKS COM PROPRIEDADE ARTIGOS ===")
with driver.session() as session:
    result = session.run("""
        MATCH (c:Chunk)
        WHERE c.artigos IS NOT NULL
        RETURN count(c) AS chunksComArtigos
    """)
    for record in result:
        print(f"  Chunks com propriedade artigos: {record['chunksComArtigos']}")

# Verificar exemplo de chunk com artigos
print("\n=== EXEMPLO DE CHUNK COM ARTIGOS ===")
with driver.session() as session:
    result = session.run("""
        MATCH (c:Chunk)
        WHERE c.artigos IS NOT NULL
        RETURN c LIMIT 1
    """)
    for record in result:
        node = record["c"]
        props = dict(node)
        print(f"Props: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(
                    f"  {k}: <{type(v).__name__} ({len(v)})> = {v[:5] if len(v) > 5 else v}"
                )
            elif isinstance(v, str) and len(v) > 100:
                print(f"  {k}: {v[:100]}...")
            else:
                print(f"  {k}: {v}")

driver.close()
print("\n✅ Verificação concluída!")
