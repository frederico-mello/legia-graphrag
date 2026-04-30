"""Script para verificar dados no Neo4J"""

from neo4j import GraphDatabase
import os

# Carrega variáveis de ambiente
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("✅ .env carregado")
except ImportError:
    print("⚠️  python-dotenv não instalado")

from src.constants import require_env

NEO4J_URI = os.getenv("NEO4J_URI", "neo4j+s://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

print(f"Conectando ao Neo4J em {NEO4J_URI}...")

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# 1. Verifica todos os índices
print("\n=== ÍNDICES ===")
with driver.session() as session:
    result = session.run('SHOW INDEXES')
    for record in result:
        print(f"  Nome: {record['name']}, Tipo: {record['type']}, Propriedades: {record.get('properties', [])}")

# 2. Conta nós por label
print("\n=== CONTAGEM DE NÓS POR LABEL ===")
with driver.session() as session:
    result = session.run('MATCH (n) RETURN labels(n) AS label, count(*) AS count ORDER BY count DESC')
    for record in result:
        print(f"  {record['label']}: {record['count']} nós")

# 3. Lista alguns nós Chunk e suas propriedades
print("\n=== NÓS CHUNK (primeiros 5) ===")
with driver.session() as session:
    result = session.run('MATCH (n:Chunk) RETURN n LIMIT 5')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 200:
                print(f"    {k}: {v[:200]}...")
            else:
                print(f"    {k}: {v}")

# 4. Lista todos os nós (sem filtro de label)
print("\n=== TODOS OS NÓS (primeiros 5) ===")
with driver.session() as session:
    result = session.run('MATCH (n) RETURN n LIMIT 5')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 200:
                print(f"    {k}: {v[:200]}...")
            else:
                print(f"    {k}: {v}")

# 5. Verifica nós com embedding
print("\n=== NÓS COM EMBEDDING ===")
with driver.session() as session:
    result = session.run('MATCH (n) WHERE n.embedding IS NOT NULL RETURN n LIMIT 5')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 200:
                print(f"    {k}: {v[:200]}...")
            else:
                print(f"    {k}: {v}")

driver.close()
print("\n✅ Verificação concluída!")
