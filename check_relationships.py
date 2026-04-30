"""Script para verificar relacionamentos no Neo4J"""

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

# 1. Verifica relacionamentos BELONGS_TO
print("\n=== RELACIONAMENTOS BELONGS_TO ===")
with driver.session() as session:
    result = session.run('''
        MATCH (c:Chunk)-[:BELONGS_TO]->(d:Document)
        RETURN d.idDocumento AS doc_id, count(c) AS chunk_count
        ORDER BY chunk_count DESC
    ''')
    for record in result:
        print(f"  Documento {record['doc_id']}: {record['chunk_count']} chunks")

# 2. Verifica relacionamentos NEXT_CHUNK
print("\n=== RELACIONAMENTOS NEXT_CHUNK ===")
with driver.session() as session:
    result = session.run('''
        MATCH ()-[r:NEXT_CHUNK]->()
        RETURN count(r) AS total
    ''')
    for record in result:
        print(f"  Total: {record['total']} relacionamentos NEXT_CHUNK")

# 3. Lista alguns relacionamentos NEXT_CHUNK
print("\n=== Exemplo de NEXT_CHUNK ===")
with driver.session() as session:
    result = session.run('''
        MATCH (c1:Chunk)-[:NEXT_CHUNK]->(c2:Chunk)
        LIMIT 5
        RETURN c1.id AS from, c2.id AS to, c1.split AS split1, c2.split AS split2
    ''')
    for record in result:
        print(f"  {record['from']} (split {record['split1']}) -> {record['to']} (split {record['split2']})")

# 4. Verifica chunks sem BELONGS_TO
print("\n=== Chunks sem BELONGS_TO ===")
with driver.session() as session:
    result = session.run('''
        MATCH (c:Chunk)
        WHERE NOT (c)-[:BELONGS_TO]->()
        RETURN count(c) AS chunks_sem_doc
    ''')
    for record in result:
        print(f"  Chunks sem documento: {record['chunks_sem_doc']}")

# 5. Verifica documentos sem chunks
print("\n=== Documentos sem chunks ===")
with driver.session() as session:
    result = session.run('''
        MATCH (d:Document)
        WHERE NOT (d)<-[:BELONGS_TO]-(:Chunk)
        RETURN d.idDocumento AS doc_id
    ''')
    for record in result:
        print(f"  Documento sem chunks: {record['doc_id']}")

driver.close()
print("\n✅ Verificação concluída!")
