"""
Script para regenerar TODOS os embeddings dos chunks existentes no Neo4J.
Usa o OpenRouter para gerar embeddings via API.
Reprocessa todos os chunks, inclusive os que já têm embedding antigo.
"""

import os
import asyncio
from typing import cast
from neo4j import Query
from dotenv import load_dotenv

# Carrega variáveis de ambiente
load_dotenv()

# Configurações
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legia")

# Modelo de embeddings no OpenRouter (mesmo usado em legia_graphrag.py)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_EMBEDDING_MODEL = os.getenv(
    "OPENROUTER_EMBEDDING_MODEL",
    "BAAI/bge-m3"  # 1536 dimensões, modelo padrão do OpenRouter Embedder
)

print("=" * 60)
print("🔄 REGENERANDO TODOS OS EMBEDDINGS NO NEO4J")
print("=" * 60)
print(f"  URI: {NEO4J_URI}")
print(f"  Índice: {VECTOR_INDEX_NAME}")
print(f"  Modelo OpenRouter: {OPENROUTER_EMBEDDING_MODEL}")

# Importa o embedder do OpenRouter
from openrouter_embedder import OpenRouterEmbedder
embedder = OpenRouterEmbedder(model_name=OPENROUTER_EMBEDDING_MODEL)
print(f"✅ Embedder carregado - {embedder.dimension} dimensões")

# Conecta ao Neo4J
from neo4j import GraphDatabase

def get_neo4j_connection():
    """Conecta ao Neo4J e retorna a driver."""
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    return driver

def close_connection(driver):
    """Fecha a conexão com o Neo4J."""
    driver.close()

def fetch_all_chunks(driver):
    """Busca todos os chunks do Neo4J, incluindo os que já têm embedding."""
    with driver.session() as session:
        result = session.run("""
            MATCH (c:Chunk)
            RETURN c.id AS id, c.text AS text, 
                   c.chunk_number AS chunk_number,
                   c.entity_type AS entity_type,
                   c.embedding AS has_embedding
            ORDER BY c.chunk_number ASC
        """)
        
        chunks = []
        for record in result:
            chunks.append({
                "id": record["id"],
                "text": record["text"],
                "chunk_number": record["chunk_number"],
                "entity_type": record["entity_type"] if record.get("entity_type") else None,
                "has_embedding": bool(record.get("has_embedding"))
            })
        
        return chunks

def update_embedding(driver, chunk_id, embedding):
    """Atualiza o embedding de um chunk no Neo4J."""
    with driver.session() as session:
        session.run("""
            MATCH (c:Chunk) WHERE c.id = $chunk_id
            CALL apoc.create.setNodeProperty(c, 'embedding', $embedding)
            YIELD node
            RETURN node
        """, chunk_id=chunk_id, embedding=embedding)

async def regenerate_all_embeddings():
    """Regenera todos os embeddings dos chunks."""
    driver = get_neo4j_connection()
    
    try:
        # Busca todos os chunks
        chunks = fetch_all_chunks(driver)
        print(f"\n📊 Total de chunks encontrados: {len(chunks)}")
        
        # Conta quantos já têm embedding
        chunks_with_embedding = sum(1 for c in chunks if c["has_embedding"])
        chunks_without_embedding = len(chunks) - chunks_with_embedding
        
        print(f"  - Com embedding: {chunks_with_embedding}")
        print(f"  - Sem embedding: {chunks_without_embedding}")
        
        if len(chunks) == 0:
            print("\n⚠️  Nenhum chunk encontrado. Saindo.")
            return
        
        # Processa embeddings em batches
        batch_size = 10
        success = 0
        errors = 0
        total = len(chunks)
        
        print(f"\n🔄 Iniciando regeneração de embeddings...")
        print(f"  Batch size: {batch_size}")
        print(f"  Modelo: {OPENROUTER_EMBEDDING_MODEL}")
        print(f"  Dimensões: {embedder.dimension}")
        print()
        
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i+batch_size]
            batch_num = i // batch_size + 1
            total_batches = (len(chunks) + batch_size - 1) // batch_size
            
            print(f"Processando lote {batch_num}/{total_batches} ({i+1}-{min(i+batch_size, len(chunks))}/{len(chunks)})")
            
            try:
                # Gera embeddings para o batch
                texts = [c["text"] for c in batch if c["text"]]
                if not texts:
                    print(f"  ⚠️  Pular lote vazio")
                    continue
                
                embeddings = embedder.embed(texts)
                
                # Atualiza no Neo4J
                for chunk, embedding in zip(batch, embeddings):
                    if not chunk["text"]:
                        continue
                    try:
                        update_embedding(driver, chunk["id"], embedding)
                        success += 1
                    except Exception as e:
                        errors += 1
                        print(f"  ❌ Erro ao atualizar chunk {chunk['id']}: {e}")
                
                print(f"  ✅ Lote {batch_num} concluído")
                
            except Exception as e:
                errors += len(batch)
                print(f"  ❌ Erro no lote {i // batch_size + 1}: {e}")
                print("  ⚠️  Tentando com batch menor...")
                
                # Tenta novamente com batch metade do tamanho
                try:
                    half_batch_size = max(1, batch_size // 2)
                    for chunk in batch:
                        text = chunk['text']
                        if not text:
                            continue
                        try:
                            embedding = embedder.embed_single(text)
                            update_embedding(driver, chunk['id'], embedding)
                            success += 1
                        except Exception as e2:
                            errors += 1
                            print(f"  ❌ Erro ao processar chunk individual: {e2}")
                except Exception as e2:
                    print(f"  ❌ Erro na tentativa com batch menor: {e2}")
                    
            # Atualiza batch_size para próxima iteração
            batch_size = max(1, batch_size // 2)
        
        print("\n" + "=" * 60)
        print("📈 RESULTADO FINAL")
        print("=" * 60)
        print(f"  Chunks processados: {success}")
        print(f"  Erros: {errors}")
        print(f"  Total: {success + errors}")
        
        if errors > 0:
            print(f"\n⚠️  {errors} chunks não puderam ser processados.")
        else:
            print(f"\n✅ Todos os chunks foram processados com sucesso!")
            
    finally:
        close_connection(driver)

if __name__ == "__main__":
    asyncio.run(regenerate_all_embeddings())
