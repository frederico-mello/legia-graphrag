"""Script para verificar qual modelo de embedding foi usado"""

from neo4j import GraphDatabase
import os

# Carrega variáveis de ambiente
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("✅ .env carregado")
except ImportError:
    print("⚠️  python-dotenv não instalado")

NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")

print(f"Conectando ao Neo4J em {NEO4J_URI}...")

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# Verifica todos os nós Chunk e suas propriedades
print("\n=== VERIFICANDO EMBEDDINGS ===")
with driver.session() as session:
    result = session.run('''
        MATCH (n:Chunk) 
        WHERE n.embedding IS NOT NULL 
        LIMIT 3
        RETURN n
    ''')
    for record in result:
        node = record['n']
        props = dict(node)
        embedding_size = len(props.get('embedding', []))
        text_preview = props.get('text', '')[:100]
        print(f"\n  Embedding size: {embedding_size}")
        print(f"  Text preview: {text_preview}")

# Verifica se há alguma propriedade que indique o modelo usado
print("\n=== VERIFICANDO PROPRIEDADES DO CHUNK ===")
with driver.session() as session:
    result = session.run('''
        MATCH (n:Chunk) 
        WHERE n.embedding IS NOT NULL 
        LIMIT 1
        RETURN n
    ''')
    for record in result:
        node = record['n']
        props = dict(node)
        # Remove 'embedding' para ver as outras propriedades
        props_without_embedding = {k: v for k, v in props.items() if k != 'embedding'}
        print(f"  Propriedades: {props_without_embedding}")

driver.close()
print("\n✅ Verificação concluída!")
