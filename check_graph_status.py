"""Script para verificar o estado do grafo Neo4J"""

import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

# Carrega variáveis de ambiente
load_dotenv()

from src.constants import require_env

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j+s://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')

print(f'Conectando ao Neo4J em {NEO4J_URI}...')

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# Contagem de nodes por label
print('\n=== CONTAGEM DE NÓS POR LABEL ===')
with driver.session() as session:
    result = session.run('MATCH (n) RETURN labels(n) AS label, count(*) AS count ORDER BY count DESC')
    for record in result:
        print(f'  {record["label"]}: {record["count"]} nós')

# Verificar relacionamentos
print('\n=== RELATIONSHIPS ===')
with driver.session() as session:
    result = session.run('MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS count ORDER BY count DESC')
    for record in result:
        print(f'  {record["type"]}: {record["count"]}')

# Verificar nós Norma
print('\n=== EXEMPLOS DE NÓS NORMA ===')
with driver.session() as session:
    result = session.run('MATCH (n:Norma) RETURN n LIMIT 3')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f'Props: {list(props.keys())}')
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f'  {k}: <{type(v).__name__} ({len(v)})>')
            elif isinstance(v, str) and len(v) > 100:
                print(f'  {k}: {v[:100]}...')
            else:
                print(f'  {k}: {v}')

# Verificar nós Artigo
print('\n=== EXEMPLOS DE NÓS ARTIGO ===')
with driver.session() as session:
    result = session.run('MATCH (n:Artigo) RETURN n LIMIT 3')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f'Props: {list(props.keys())}')
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f'  {k}: <{type(v).__name__} ({len(v)})>')
            elif isinstance(v, str) and len(v) > 100:
                print(f'  {k}: {v[:100]}...')
            else:
                print(f'  {k}: {v}')

driver.close()
