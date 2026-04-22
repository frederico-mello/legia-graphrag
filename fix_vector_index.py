"""
Script para corrigir o índice vetorial do Neo4J.
Deleta o índice incorreto e cria um novo com 1536 dimensões.
"""

from neo4j import GraphDatabase, text
import os

NEO4J_URI = os.environ.get('NEO4J_URI', 'neo4j://localhost:44222')
NEO4J_USER = 'neo4j'
NEO4J_PASSWORD = os.environ.get('NEO4J_PASSWORD', 'giv86H15b42u4OBl1U9fbpxiqN$z8!vP#kE')

VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legislacao_unesp_index")
CORRECT_DIMENSIONS = 1536  # openai/text-embedding-3-small

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

print('=' * 60)
print('🔧 CORRIGINDO ÍNDICE VETORIAL NEO4J')
print('=' * 60)

# 1. Deleta todos os índices vetoriais existentes
print('\n🗑️  Deletando índices vetoriais existentes...')
with driver.session() as session:
    # Deleta o índice "legia" se existir
    session.run('DROP INDEX legia IF EXISTS')
    print('  ✅ Índice "legia" deletado (ou não existia)')

# 2. Cria novo índice correto com 1536 dimensões
print('\n🧮 Criando índice vetorial correto...')
print(f'  Nome: {VECTOR_INDEX_NAME}')
print(f'  Dimensões: {CORRECT_DIMENSIONS}')
print(f'  Rotação: cosine')

with driver.session() as session:
    # Construir a query Cypher corretamente
    cypher_query = (
        "CREATE VECTOR INDEX `" + VECTOR_INDEX_NAME + "` "
        "FOR (n:Chunk) "
        "ON n.embedding "
        "OPTIONS {"
        "  indexConfig: {"
        "    `vector.similarity_function`: $sim, "
        "    `vector.dimensions`: $dims"
        "  }"
        "}"
    )
    session.run(text(cypher_query), dims=CORRECT_DIMENSIONS, sim='cosine')
    print('  ✅ Índice vetorial criado com sucesso!')

# 3. Verifica os índices
print('\n📋 Índices após correção:')
with driver.session() as session:
    result = session.run('SHOW INDEXES')
    for record in result:
        print(f"  Nome: {record['name']}, Tipo: {record['type']}")

driver.close()
print('\n✅ Correção concluída!')