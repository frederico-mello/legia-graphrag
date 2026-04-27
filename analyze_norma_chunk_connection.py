"""Script para analisar como as Normas estão conectadas aos Chunks"""

import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

# Carrega variáveis de ambiente
load_dotenv()

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', '')

print(f'Conectando ao Neo4J em {NEO4J_URI}...')

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# 1. Verificar conexões de uma Norma específica
print('\n=== CONEXÕES DE UMA NORMA ESPECÍFICA ===')
with driver.session() as session:
    result = session.run('''
        MATCH (n:Norma {id_norma: 106366})
        CALL {
            MATCH (n)-[r]-()
            RETURN r.type AS rel_type, count(*) AS count
        }
        CALL {
            MATCH (n)-[]-()
            RETURN count(*) AS connectedNodes
        }
        RETURN collect({type: r.type, count: count}) AS relationships, connectedNodes
    ''')
    for record in result:
        print(f'  Connected nodes: {record["connectedNodes"]}')
        for rel in record['relationships']:
            print(f'  - {rel["type"]}: {rel["count"]}')

# 2. Verificar conexões de um Chunk específico
print('\n=== CONEXÕES DE UM CHUNK ESPECÍFICO ===')
with driver.session() as session:
    result = session.run('''
        MATCH (c:Chunk)
        WHERE c.id IS NOT NULL
        WITH c LIMIT 1
        CALL {
            MATCH (c)-[r]-()
            RETURN r.type AS rel_type, count(*) AS count
        }
        RETURN collect({type: rel_type, count: count}) AS relationships
    ''')
    for record in result:
        for rel in record['relationships']:
            print(f'  - {rel["type"]}: {rel["count"]}')

# 3. Verificar se existe o relacionamento BELONGS_TO
print('\n=== BELONGS_TO RELATIONSHIPS ===')
with driver.session() as session:
    result = session.run('MATCH ()-[r:BELONGS_TO]->() RETURN count(r) AS count')
    for record in result:
        print(f'  BELONGS_TO: {record["count"]}')

# 4. Verificar como as Normas estão conectadas aos chunks
print('\n=== CAMINHO ENTRE NORMA E CHUNK ===')
with driver.session() as session:
    result = session.run('''
        MATCH path = (n:Norma {id_norma: 106366})-[*1..3]-()
        RETURN length(path) AS pathLength, count(*) AS count
        ORDER BY pathLength
    ''')
    for record in result:
        print(f'  Path length {record["pathLength"]}: {record["count"]} conexões')

# 5. Verificar conexões de normas com chunks via HAS_CHUNK
print('\n=== HAS_CHUNK RELATIONSHIPS ===')
with driver.session() as session:
    result = session.run('MATCH ()-[r:HAS_CHUNK]->() RETURN count(r) AS count')
    for record in result:
        print(f'  HAS_CHUNK: {record["count"]}')

# 6. Verificar conexões de normas com chunks via CONTAINS
print('\n=== CONTAINS RELATIONSHIPS ===')
with driver.session() as session:
    result = session.run('MATCH ()-[r:CONTAINS]->() RETURN count(r) AS count')
    for record in result:
        print(f'  CONTAINS: {record["count"]}')

# 7. Verificar conexões de normas com chunks via PART_OF
print('\n=== PART_OF RELATIONSHIPS ===')
with driver.session() as session:
    result = session.run('MATCH ()-[r:PART_OF]->() RETURN count(r) AS count')
    for record in result:
        print(f'  PART_OF: {record["count"]}')

# 8. Verificar conexões de normas com chunks via REFERENCED
print('\n=== REFERENCED RELATIONSHIPS ===')
with driver.session() as session:
    result = session.run('MATCH ()-[r:REFERENCED]->() RETURN count(r) AS count')
    for record in result:
        print(f'  REFERENCED: {record["count"]}')

# 9. Verificar conexões de normas com chunks via EM
print('\n=== EM RELATIONSHIPS ===')
with driver.session() as session:
    result = session.run('MATCH ()-[r:EM]->() RETURN count(r) AS count')
    for record in result:
        print(f'  EM: {record["count"]}')

# 10. Verificar conexões de normas com chunks via VARIOUS
print('\n=== VÁRIOS TIPOS DE RELACIONAMENTOS ===')
with driver.session() as session:
    result = session.run('''
        MATCH ()-[r]->()
        RETURN r.type AS rel_type, count(*) AS count
        ORDER BY count DESC
        LIMIT 20
    ''')
    for record in result:
        print(f'  {record["rel_type"]}: {record["count"]}')

driver.close()
print('\n✅ Análise concluída!')
