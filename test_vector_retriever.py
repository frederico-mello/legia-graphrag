"""Teste correto do VectorRetriever com neo4j-graphrag"""

import os
import asyncio
from legia_graphrag import setup_neo4j_connection, setup_openrouter_env
from neo4j_graphrag.retrievers import VectorRetriever
from neo4j_graphrag.embeddings import OpenAIEmbeddings

# Configura OpenRouter
setup_openrouter_env()
embedder = OpenAIEmbeddings(
    model='openai/text-embedding-3-small',
    api_key=os.getenv('OPENROUTER_API_KEY', 'sk-1'),
    base_url='https://openrouter.ai/api/v1'
)

# Conecta ao Neo4J
driver = setup_neo4j_connection()

# Inicializa o retriever com o índice correto
retriever = VectorRetriever(driver, 'legia', embedder)

# Teste: busca vetorial usando query_text (síncrono, não async)
print("\n=== Teste VectorRetriever.search ===")
result = retriever.search(query_text='O que é legia', top_k=5)

print(f'Type result: {type(result)}')
print(f'Result: {result}')
print()

for i, r in enumerate(result):
    print(f'Result {i}:')
    print(f'  Node: {r.node}')
    if hasattr(r, 'distance'):
        print(f'  Distance: {r.distance}')
    if hasattr(r, 'score'):
        print(f'  Score: {r.score}')
    print()

# Fecha a conexão
driver.close()
print("✅ Teste concluído com sucesso!")