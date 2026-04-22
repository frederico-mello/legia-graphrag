"""
Testa o SentenceTransformerEmbedder integrado com o VectorRetriever do Neo4J.
"""

import os
from typing import Any
from dotenv import load_dotenv

# Carrega variáveis de ambiente
load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legia")

def test_embedder():
    """Testa o SentenceTransformerEmbedder isoladamente."""
    print("=" * 60)
    print("TESTE 1: SentenceTransformerEmbedder isolado")
    print("=" * 60)
    
    from sentence_transformers_embedder import SentenceTransformerEmbedder
    
    embedder = SentenceTransformerEmbedder(model_name="mixedbread-ai/mxbai-embed-large-v1")
    
    # Testa embedding único
    texto = "Legislação sobre proteção de dados pessoais"
    embedding = embedder.embed_single(texto)
    print(f"✅ Embedding gerado para: '{texto}'")
    print(f"   Dimensões: {len(embedding)}")
    print(f"   Valores (primeiros 5): {embedding[:5]}")
    
    # Testa múltiplos textos
    textos = [
        "Lei de acesso à informação",
        "Proteção de dados pessoais",
        "Transparência pública"
    ]
    embeddings = embedder.embed(textos)
    print(f"\n✅ {len(embeddings)} embeddings gerados")
    for i, (texto, emb) in enumerate(zip(textos, embeddings)):
        print(f"   [{i}] '{texto}' -> {len(emb)} dimensões")
    
    return embedder

async def test_vector_retriever():
    """Testa o VectorRetriever com SentenceTransformerEmbedder."""
    print("\n" + "=" * 60)
    print("TESTE 2: VectorRetriever com SentenceTransformerEmbedder")
    print("=" * 60)
    
    from neo4j import GraphDatabase
    from neo4j_graphrag.retrievers import VectorRetriever
    from sentence_transformers_embedder import SentenceTransformerEmbedder
    
    # Conecta ao Neo4J
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("✅ Conectado ao Neo4J")
    except Exception as e:
        print(f"❌ Erro ao conectar Neo4J: {e}")
        return
    
    # Cria embedder
    embedder = SentenceTransformerEmbedder(model_name="mixedbread-ai/mxbai-embed-large-v1")
    print(f"✅ Embedder configurado ({embedder.dimensions} dimensões)")
    
    # Cria retriever
    retriever = VectorRetriever(driver, VECTOR_INDEX_NAME, embedder)
    print(f"✅ VectorRetriever criado para índice '{VECTOR_INDEX_NAME}'")
    
    # Testa busca
    query = "proteção de dados pessoais"
    print(f"\n🔍 Buscando: '{query}'")
    
    try:
        results = retriever.search(query_text=query, top_k=3)
        print(f"\n✅ Busca concluída com sucesso!")
        
        # Itera sobre os resultados
        results_list = list(results)
        print(f"   Total: {len(results_list)} chunks recuperados")
        
        for i, result in enumerate(results_list):
            # Cada result é um Record do Neo4J (ou tuple)
            # Tenta acessar como dict/Record
            texto = str(result)
            
            # Se é um Record, tenta extrair o texto
            # Usar isinstance para verificar se é um Neo4j Record
            if type(result).__name__ == 'Record':
                try:
                    # Converte Record para dict usando keys() e values()
                    props = dict(zip(result.keys(), result.values()))  # type: ignore
                    for key in ['text', 'content', 'body', 'chunk']:
                        if key in props:
                            texto = str(props[key])
                            break
                except Exception:
                    pass
            
            print(f"\n  [{i+1}] {texto[:200]}...")
    
    except Exception as e:
        print(f"❌ Erro na busca: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        driver.close()
        print("\n✅ Conexão encerrada")

def main():
    """Executa todos os testes."""
    print("\n🧪 INICIANDO TESTES DO SENTENCE TRANSFORMERS EMBEDDER\n")
    
    # Testa embedder isoladamente
    embedder = test_embedder()
    
    # Testa vector retriever
    import asyncio
    asyncio.run(test_vector_retriever())
    
    print("\n" + "=" * 60)
    print("TESTES CONCLUÍDOS")
    print("=" * 60)

if __name__ == "__main__":
    main()
