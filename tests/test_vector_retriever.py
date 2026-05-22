"""Teste correto do VectorRetriever com neo4j-graphrag"""

from dotenv import load_dotenv
from neo4j_graphrag.embeddings import OpenAIEmbeddings
from neo4j_graphrag.retrievers import VectorRetriever

from src.legia_graphrag import OPENROUTER_API_KEY, OPENROUTER_API_URL, get_neo4j_driver

load_dotenv()

if not OPENROUTER_API_KEY:
    raise RuntimeError(
        "OPENROUTER_API_KEY nao configurada. "
        "Defina no .env: OPENROUTER_API_KEY=sk-or-v1-..."
    )

embedder = OpenAIEmbeddings(
    model="openai/text-embedding-3-small",
    api_key=OPENROUTER_API_KEY,
    base_url=OPENROUTER_API_URL,
)

# Conecta ao Neo4J (usa singleton com pool gerenciado pela aplicação)
driver = get_neo4j_driver()

# Inicializa o retriever com o índice correto
retriever = VectorRetriever(driver, "legia", embedder)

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
