from neo4j import GraphDatabase
import os

NEO4J_URI = 'neo4j://localhost:7687'
NEO4J_USER = 'neo4j'
NEO4J_PASSWORD = os.environ.get('NEO4J_PASSWORD', 'giv86H15b42u4OBl1U9fbpxiqN$z8!vP#kE')

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

print('=== Creating vector index legia (auto-detects 1536 dimensions) ===')
with driver.session() as session:
    session.run(
        'CREATE VECTOR INDEX legia FOR (n:Document) ON n.embedding'
    )
    print('Vector index legia created (Neo4J will auto-detect dimension from vectors)')

print('\n=== Indexes after creation ===')
with driver.session() as session:
    result = session.run('SHOW INDEXES')
    for record in result:
        print(f"Name: {record['name']}, Type: {record['type']}, Properties: {record['properties']}")

driver.close()
print('\nDone!')