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
print("\n🔌 Conectando ao Neo4J...")
driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# 1. Verifica o total de chunks
print("\n🔍 Verificando total de chunks...")
with driver.session() as session:
    result = session.run('''
        MATCH (n:Chunk)
        RETURN count(n) AS total_chunks
    ''')
    record = result.single()
    total_chunks = record['total_chunks'] if record else 0  # type: ignore[index]
    print(f"  Total de chunks: {total_chunks}")

# 2. Carrega todos os chunks
print("\n📥 Carregando chunks...")
with driver.session() as session:
    result = session.run('''
        MATCH (n:Chunk)
        WHERE n.text IS NOT NULL AND n.text <> ''
        RETURN n.id AS id, n.text AS text
    ''')
    chunks_data = {}
    for record in result:
        chunks_data[record['id']] = record['text']
    chunks_to_process = list(chunks_data.keys())

print(f"  Total de chunks com texto: {len(chunks_data)}")

if len(chunks_data) == 0:
    print("\n❌ Nenhum chunk com texto encontrado!")
    driver.close()
    exit()

# 3. Regenera embeddings em lotes
print("\n🔄 Regenerando embeddings...")
batch_size = 20  # OpenRouter API — sem limite de memória GPU
total_chunks = len(chunks_data)
processed = 0
errors = 0
skipped = 0

# Prepara os chunks como lista de dicts para compatibilidade com o código anterior
chunks_list = [{'id': chunk_id, 'text': text} for chunk_id, text in chunks_data.items()]

for i in range(0, total_chunks, batch_size):
    batch = chunks_list[i:i + batch_size]
    
    # Extrai textos do lote
    texts = [chunk['text'] for chunk in batch if chunk['text']]
    ids = [chunk['id'] for chunk in batch]
    
    if not texts:
        skipped += len(batch)
        continue
    
    # Gera embeddings com o novo modelo
    try:
        embeddings = embedder.embed(texts)
        
        # Atualiza os chunks no Neo4J
        with driver.session() as session:
            for j, chunk in enumerate(batch):
                query = """
                MATCH (n:Chunk {id: $chunk_id})
                SET n.embedding = $embedding,
                    n.embedding_model = $model_name,
                    n.embedding_updated_at = datetime()
                """
                session.run(query, 
                    chunk_id=chunk['id'],
                    embedding=embeddings[j],
                    model_name=OPENROUTER_EMBEDDING_MODEL
                )
        
        processed += len(batch)
        print(f"  📦 Lote {i // batch_size + 1}: {processed}/{total_chunks} processados")
        
    except Exception as e:
        errors += len(batch)
        print(f"  ❌ Erro no lote {i // batch_size + 1}: {e}")
        print(f"  ⚠️  Tentando com batch menor...")
        
        # Tenta novamente com batch metade do tamanho
        try:
            half_batch_size = max(1, batch_size // 2)
            for chunk in batch:
                text = chunk['text']
                if not text:
                    continue
                try:
                    embedding = embedder.embed_single(text)
                    with driver.session() as session:
                        query = """
                        MATCH (n:Chunk {id: $chunk_id})
                        SET n.embedding = $embedding,
                            n.embedding_model = $model_name,
                            n.embedding_updated_at = datetime()
                        """
                        session.run(query,
                            chunk_id=chunk['id'],
                            embedding=embedding,
                            model_name=OPENROUTER_EMBEDDING_MODEL
                        )
                    processed += 1
                except Exception as inner_e:
                    errors += 1
                    print(f"    ❌ Erro ao processar chunk {chunk['id']}: {inner_e}")
        except Exception as retry_e:
            print(f"  ❌❌ Falha ao re-tentar com batch menor: {retry_e}")

print(f"\n✅ Regeneração concluída!")
print(f"  Processados: {processed}")
print(f"  Erros: {errors}")
print(f"  Pulados: {skipped}")

# 4. Verifica o resultado
print("\n🔍 Verificando resultado...")
with driver.session() as session:
    # Conta chunks com embedding
    result = session.run('''
        MATCH (n:Chunk)
        WHERE n.embedding IS NOT NULL
        RETURN count(n) AS total_com_embedding
    ''')
    record = result.single()
    total_with = record['total_com_embedding'] if record else 0  # type: ignore[index]
    print(f"  Chunks com embedding: {total_with}")
    
    # Conta chunks sem embedding
    result = session.run('''
        MATCH (n:Chunk)
        WHERE n.embedding IS NULL
        RETURN count(n) AS total_sem_embedding
    ''')
    record = result.single()
    total_without = record['total_sem_embedding'] if record else 0  # type: ignore[index]
    print(f"  Chunks SEM embedding: {total_without}")
    
    # Verifica propriedades do modelo
    result = session.run('''
        MATCH (n:Chunk) 
        WHERE n.embedding_model IS NOT NULL 
        RETURN n.embedding_model AS modelo, count(*) AS total
        LIMIT 1
    ''')
    record = result.single()
    if record:
        print(f"  Modelo usado: {record['modelo']} ({record['total']} chunks)")

# 5. Recria o índice vetorial
print(f"\n🗂️  Recriando índice vetorial '{VECTOR_INDEX_NAME}'...")
with driver.session() as session:
    # Primeiro, remove o índice existente se houver
    try:
        session.run(
            cast(Query, 'DROP VECTOR INDEX ' + VECTOR_INDEX_NAME + ' IF EXISTS')
        )
    except Exception:
        pass
    
    # Cria o novo índice
    session.run(
        cast(Query, f'''
            CREATE VECTOR INDEX {VECTOR_INDEX_NAME} FOR (n:Chunk)
            OPTIONS {{
                indexConfig: {{
                    bmw.dimensions: {embedder.dimension},
                    bmw.candidates: 16,
                    bmw.duplicateFilter: 0.01
                }}
            }}
        '''))
    print("  ✅ Índice vetorial recriado!")

# 6. Verificação final
print("\n🔍 Verificação final...")
with driver.session() as session:
    result = session.run(
        cast(Query, f'''
            CALL db.index.fulltext.queryNodes({VECTOR_INDEX_NAME}, "test") YIELD node
            RETURN count(*) AS resultados
        '''))
    record = result.single()
    test_results = record['resultados'] if record else 0  # type: ignore[index]
    print(f"  Consultas de teste no índice: {test_results}")

print("\n" + "=" * 60)
print("🎉 EMBEDS REGENERADOS COM SUCESSO!")
print("=" * 60)

driver.close()
