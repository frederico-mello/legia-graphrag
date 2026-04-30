"""Script para verificar propriedades dos nós Tema, Artigo, Norma e Orgao"""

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

# 1. Verifica propriedades de nós Tema
print("\n=== PROPRIEDADES DE NÓS TEMA (primeiros 3) ===")
with driver.session() as session:
    result = session.run('MATCH (n:Tema) RETURN n LIMIT 3')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node Tema properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 100:
                print(f"    {k}: {v[:100]}...")
            else:
                print(f"    {k}: {v}")

# 2. Verifica propriedades de nós Artigo
print("\n=== PROPRIEDADES DE NÓS ARTIGO (primeiros 3) ===")
with driver.session() as session:
    result = session.run('MATCH (n:Artigo) RETURN n LIMIT 3')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node Artigo properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 100:
                print(f"    {k}: {v[:100]}...")
            else:
                print(f"    {k}: {v}")

# 3. Verifica propriedades de nós Norma
print("\n=== PROPRIEDADES DE NÓS NORMA (primeiros 3) ===")
with driver.session() as session:
    result = session.run('MATCH (n:Norma) RETURN n LIMIT 3')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node Norma properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 100:
                print(f"    {k}: {v[:100]}...")
            else:
                print(f"    {k}: {v}")

# 4. Verifica propriedades de nós Orgao
print("\n=== PROPRIEDADES DE NÓS ORGAO (primeiros 3) ===")
with driver.session() as session:
    result = session.run('MATCH (n:Orgao) RETURN n LIMIT 3')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node Orgao properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 100:
                print(f"    {k}: {v[:100]}...")
            else:
                print(f"    {k}: {v}")

# 5. Verifica exemplos de relações HAS_ARTIGO
print("\n=== EXEMPLOS DE RELAÇÕES HAS_ARTIGO ===")
with driver.session() as session:
    result = session.run('''
        MATCH (n:Norma)-[:HAS_ARTIGO]->(a:Artigo)
        LIMIT 5
        RETURN n.id_norma AS norma_id, a.numero AS artigo_num
    ''')
    for record in result:
        print(f"  Norma {record['norma_id']} -> Artigo {record['artigo_num']}")

driver.close()
print("\n✅ Verificação concluída!")
