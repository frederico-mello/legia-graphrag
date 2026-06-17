"""Teste correto do VectorRetriever com neo4j-graphrag"""

from dotenv import load_dotenv
from neo4j_graphrag.retrievers import VectorRetriever

from src.embedder import get_embedder
from src.legia_graphrag import get_neo4j_driver, VECTOR_INDEX_NAME

load_dotenv()

# Usa o embedder configurado do projeto (compativel com o indice Neo4j)
embedder = get_embedder()

# Conecta ao Neo4J (usa singleton com pool gerenciado pela aplicação)
driver = get_neo4j_driver()

# Inicializa o retriever com o índice correto
retriever = VectorRetriever(driver, VECTOR_INDEX_NAME, embedder)

# Teste: busca vetorial usando query_text (síncrono, não async)
print("\n=== Teste VectorRetriever.search ===")
result = retriever.search(query_text="O que é legia", top_k=5)

print(f"Type result: {type(result)}")
print(f"Result: {result}")
print()

for i, r in enumerate(result):
    print(f"Result {i}:")
    # Use getattr to avoid Pylance type inference issues with tuple[str, Any]
    node = getattr(r, "node", None)
    print(f"  Node: {node}")
    distance = getattr(r, "distance", None)
    if distance is not None:
        print(f"  Distance: {distance}")
    score = getattr(r, "score", None)
    if score is not None:
        print(f"  Score: {score}")
    print()

# Driver é singleton gerenciado pela aplicação — não fechar manualmente
print("✅ Teste concluído com sucesso!")
