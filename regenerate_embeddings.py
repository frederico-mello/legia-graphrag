"""
Script para regenerar TODOS os embeddings dos chunks existentes no Neo4J.
Usa o OpenRouter para gerar embeddings via API.
Reprocessa todos os chunks, inclusive os que já têm embedding antigo.
"""

import os
import asyncio
import time
import concurrent.futures
import random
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
    """Atualiza o embedding de um chunk no Neo4J usando Cypher nativo (sem APOC)."""
    with driver.session() as session:
        session.run("""
            MATCH (c:Chunk) WHERE c.id = $chunk_id
            SET c.embedding = $embedding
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
        
        # Configura concurrency para processamento paralelo
        batch_size = 50  # Reduzido para maior estabilidade com OpenRouter
        max_concurrent = 3  # Reduzido para evitar sobrecarga na API
        semaphore = asyncio.Semaphore(max_concurrent)
        
        # Divide chunks em batches
        batches = []
        for i in range(0, len(chunks), batch_size):
            batches.append(chunks[i:i+batch_size])
        
        total_batches = len(batches)
        total_chunks = len(chunks)
        
        # Contadores de progresso
        completed_batches = 0
        completed_chunks = 0
        failed_chunks = 0
        start_time = time.time()
        
        print(f"\n🔄 Iniciando regeneração de embeddings...")
        print(f"  Batch size: {batch_size}")
        print(f"  Total de batches: {total_batches}")
        print(f"  Total de chunks: {total_chunks}")
        print(f"  Concorrência máxima: {max_concurrent} batches simultâneos")
        print(f"  Modelo: {OPENROUTER_EMBEDDING_MODEL}")
        print(f"  Dimensões: {embedder.dimension}")
        print()
        
        async def process_batch(batch, batch_index):
            """Processa um único batch de chunks com retry e validação."""
            nonlocal completed_batches, completed_chunks, failed_chunks
            async with semaphore:
                batch_num = batch_index + 1
                print(f"▶️  Processando lote {batch_num}/{total_batches} ({batch_index*batch_size+1}-{min((batch_index+1)*batch_size, total_chunks)}/{total_chunks})")
                
                # Filtra chunks válidos (com texto não vazio)
                valid_chunks = [c for c in batch if c.get("text") and len(c["text"].strip()) > 0]
                if not valid_chunks:
                    print(f"  ⚠️  Pular lote vazio")
                    completed_batches += 1
                    return
                
                # Retry com backoff exponencial para geração de embeddings
                max_retries = 3
                embeddings = None
                # Truncar textos muito longos para evitar erros da API
                MAX_CHARS = 16000
                texts = []
                skipped_chunks = []
                for c in valid_chunks:
                    if len(c["text"]) > MAX_CHARS:
                        c["text"] = c["text"][:MAX_CHARS]
                    texts.append(c["text"])
                
                for attempt in range(max_retries):
                    try:
                        # Executa em thread para não bloquear o event loop
                        loop = asyncio.get_event_loop()
                        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                            embeddings = await loop.run_in_executor(executor, embedder.embed, texts)
                        
                        # Valida o número de embeddings retornados
                        if len(embeddings) != len(texts):
                            raise ValueError(f"Esperado {len(texts)} embeddings, recebido {len(embeddings)}")
                        
                        break  # Sucesso, sai do loop de retry
                    except Exception as e:
                        if attempt < max_retries - 1:
                            wait_time = (2 ** attempt) + random.uniform(0, 1)
                            print(f"  ⏳ Tentativa {attempt + 1}/{max_retries} falhou, aguardando {wait_time:.1f}s: {e}")
                            await asyncio.sleep(wait_time)
                        else:
                            # Após esgotar retries, conta como falha mas não interrompe o processamento
                            failed_chunks += len(texts)
                            print(f"  ❌ Falha após {max_retries} tentativas: {e}")
                            completed_batches += 1
                            elapsed = time.time() - start_time
                            avg_time = elapsed / completed_batches if completed_batches > 0 else 0
                            remaining = avg_time * (total_batches - completed_batches)
                            mins, secs = divmod(remaining, 60)
                            progress = completed_batches / total_batches * 100
                            bar = '█' * int(progress / 5) + '░' * (20 - int(progress / 5))
                            print(f"  [{bar}] {progress:.1f}% | Lote {completed_batches}/{total_batches} | ⏱️ ~{mins:.0f}m {secs:.0f}s restante | ✅ {completed_chunks} | ❌ {failed_chunks}")
                            return
                
                # Atualiza no Neo4J se embeddings foram gerados com sucesso
                if embeddings is not None:
                    loop = asyncio.get_event_loop()
                    for chunk, embedding in zip(valid_chunks, embeddings):
                        try:
                            await loop.run_in_executor(None, lambda cid=chunk["id"], emb=embedding: update_embedding(driver, cid, emb))
                            completed_chunks += 1
                        except Exception as e:
                            failed_chunks += 1
                            print(f"  ❌ Erro ao atualizar chunk {chunk['id']}: {e}")
                
                completed_batches += 1
                
                # Calcula tempo decorrido e estimativa
                elapsed = time.time() - start_time
                avg_time = elapsed / completed_batches if completed_batches > 0 else 0
                remaining = avg_time * (total_batches - completed_batches)
                mins, secs = divmod(remaining, 60)
                
                # Barra de progresso (usa newline para evitar conflito entre tasks)
                progress = completed_batches / total_batches * 100
                bar = '█' * int(progress / 5) + '░' * (20 - int(progress / 5))
                print(f"  [{bar}] {progress:.1f}% | Lote {completed_batches}/{total_batches} | ⏱️ ~{mins:.0f}m {secs:.0f}s restante | ✅ {completed_chunks} | ❌ {failed_chunks}")
        
        # Executa todos os batches em paralelo
        tasks = [process_batch(batch, i) for i, batch in enumerate(batches)]
        await asyncio.gather(*tasks)
        
        # Tempo final
        total_time = time.time() - start_time
        mins, secs = divmod(total_time, 60)
        
        print("\n" + "=" * 60)
        print("📈 RESULTADO FINAL")
        print("=" * 60)
        print(f"  Chunks processados: {completed_chunks}")
        print(f"  Erros: {failed_chunks}")
        print(f"  Total: {completed_chunks + failed_chunks}")
        print(f"  Tempo total: {mins:.0f}m {secs:.0f}s")
        print(f"  Taxa: {completed_chunks / total_time:.2f} chunks/seg")
        
        if failed_chunks > 0:
            print(f"\n⚠️  {failed_chunks} chunks não puderam ser processados.")
        else:
            print(f"\n✅ Todos os chunks foram processados com sucesso!")
            
    finally:
        close_connection(driver)

if __name__ == "__main__":
    asyncio.run(regenerate_all_embeddings())
