"""
Script de Migração: OpenSearch Remoto → Neo4J
Conecta diretamente ao servidor OpenSearch e migra o dado para o Neo4J.

Funcionalidades:
  - Conexão direta ao OpenSearch remoto usando Scroll API
  - Processamento em streaming (lote por lote) para economizar memória
  - Criação de constraints e índice vetorial no Neo4J
  - Migração em lotes com progresso visível
  - Opção de limpeza dos dados anteriores (--clean)
  - Verificação de integridade pós-migração

Uso:
  python opensearch_to_neo4j_migration.py          # migração normal
  python opensearch_to_neo4j_migration.py --clean   # limpa dados antigos antes
"""

import os
import sys
import json
import time
import argparse
from datetime import datetime
from dotenv import load_dotenv

# Carrega variáveis de ambiente do arquivo .env
load_dotenv()


# ============================================================================
# Configurações OpenSearch
# ============================================================================
OPENSEARCH_HOST = "ia-opensearch.tools.unesp.br"
OPENSEARCH_PORT = 443
OPENSEARCH_USER = "admin"
OPENSEARCH_PASSWORD = "giv86H15b42u4OBl1U9fbpxiqN$z8!vP#kE"
OPENSEARCH_INDEX = "leg20"

# ============================================================================
# Configurações Neo4J (lidas do .env)
# ============================================================================
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legia")

# ============================================================================
# Configurações de Processamento
# ============================================================================
OPENSEARCH_SCROLL_SIZE = 500  # Tamanho do batch do OpenSearch
NEO4J_BATCH_SIZE = 50         # Tamanho do batch para Neo4J


# ============================================================================
# OpenSearch Connection
# ============================================================================

def connect_opensearch():
    """Conecta ao servidor OpenSearch remoto"""
    try:
        from opensearchpy import OpenSearch
        
        print(f"🔌 Conectando ao OpenSearch em {OPENSEARCH_HOST}:{OPENSEARCH_PORT}...", flush=True)
        
        client = OpenSearch(
            hosts=[{'host': OPENSEARCH_HOST, 'port': OPENSEARCH_PORT}],
            http_auth=(OPENSEARCH_USER, OPENSEARCH_PASSWORD),
            use_ssl=True,
            verify_certs=True,
            ssl_show_warn=False
        )
        
        # Testa conexão
        info = client.info()
        print(f"✅ Conectado ao OpenSearch - Versão: {info.get('version', {}).get('distribution', 'N/A')}", flush=True)
        
        return client
        
    except ImportError:
        raise ImportError("opensearch-py não instalado. Instale com: pip install opensearch-py")
    except Exception as e:
        raise RuntimeError(f"Erro ao conectar OpenSearch: {e}")


def scroll_documents(client, index_name: str, scroll_size: int = 500):
    """
    Gera todos os documentos do índice usando Scroll API em streaming.
    Returns a tuple: (generator, total_count)
    """
    print(f"\n📚 Iniciando busca no índice '{index_name}'...", flush=True)
    
    # Primeira busca com scroll
    response = client.search(
        index=index_name,
        body={
            "query": {"match_all": {}},
            "size": scroll_size
        },
        scroll="5m"
    )
    
    scroll_id = response['_scroll_id']
    hits_total = response['hits']['total']['value']
    total_relation = response['hits']['total'].get('relation', 'eq')
    
    # Se relation é 'gte', precisamos contar exatamente
    if total_relation == 'gte':
        count_response = client.count(index=index_name)
        total_docs = count_response.get('count', hits_total)
        print(f"  📊 Total de documentos: {total_docs} (contagem exata)", flush=True)
    else:
        total_docs = hits_total
        print(f"  📊 Total de documentos: {hits_total}", flush=True)
    
    print(f"  📄 Tamanho do scroll: {scroll_size}", flush=True)
    
    # Cria o generator
    def _generator():
        yield from _yield_documents_internal(client, response, scroll_size, total_docs)
    
    return _generator(), total_docs


def _yield_documents_internal(client, initial_response, scroll_size: int, total_docs: int):
    """
    Gera documentos um por um do OpenSearch com progresso visível.
    """
    scroll_id = initial_response['_scroll_id']
    processed = 0
    
    # Processa primeira página
    batch_count = 0
    for hit in initial_response['hits']['hits']:
        processed += 1
        batch_count += 1
        yield hit
        
        # Quando atinge o scroll_size, faz scroll
        if batch_count >= scroll_size:
            response = client.scroll(scroll_id=scroll_id, scroll="5m")
            scroll_id = response['_scroll_id']
            batch_count = 0
    
    # Scroll para buscar os próximos lotes
    scroll_page = 2
    while response['hits']['total']['value'] > 0:
        response = client.scroll(scroll_id=scroll_id, scroll="5m")
        scroll_id = response['_scroll_id']
        
        if not response['hits']['hits']:
            break
        
        batch_count = 0
        for hit in response['hits']['hits']:
            processed += 1
            batch_count += 1
            yield hit
            
            if batch_count >= scroll_size:
                response = client.scroll(scroll_id=scroll_id, scroll="5m")
                scroll_id = response['_scroll_id']
                batch_count = 0
        
        # Progresso a cada 20 páginas
        if scroll_page % 20 == 0:
            pct = (processed / total_docs) * 100 if total_docs > 0 else 0
            print(f"  📥 Progresso: {processed}/{total_docs} ({pct:.1f}%) - {batch_count} neste scroll", flush=True)
        
        scroll_page += 1
    
    print(f"  ✅ Total de documentos recuperados: {processed}", flush=True)


# ============================================================================
# Neo4J Connection
# ============================================================================

def connect_neo4j():
    """Conecta ao Neo4J e retorna o driver"""
    if not NEO4J_PASSWORD:
        raise ValueError("NEO4J_PASSWORD não configurado. Defina no .env")
    
    from neo4j import GraphDatabase
    
    print(f"🔌 Conectando ao Neo4J em {NEO4J_URI}...", flush=True)
    
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    # Testa conexão
    try:
        driver.verify_connectivity()
        print(f"✅ Conectado ao Neo4J em {NEO4J_URI}", flush=True)
    except Exception as e:
        raise RuntimeError(f"Erro ao conectar Neo4J: {e}")
    
    return driver


# ============================================================================
# Neo4J Schema
# ============================================================================

def create_constraints(driver):
    """Cria constraints únicas para os nós"""
    constraints = [
        {
            "name": "chunk_id_unique",
            "query": "CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE"
        },
        {
            "name": "doc_id_unique",
            "query": "CREATE CONSTRAINT doc_id_unique IF NOT EXISTS FOR (d:Document) REQUIRE d.idDocumento IS UNIQUE"
        }
    ]
    
    with driver.session(database="neo4j") as session:
        for constraint in constraints:
            try:
                session.run(constraint["query"])
                print(f"  ✅ Constraint '{constraint['name']}' criada/verificada", flush=True)
            except Exception as e:
                print(f"  ⚠️ Constraint '{constraint['name']}': {e}", flush=True)


def create_vector_index(driver, dimensions: int = 1536):
    """Cria índice vetorial para busca por similaridade"""
    with driver.session(database="neo4j") as session:
        try:
            # Verifica se índice já existe
            result = session.run(
                "SHOW INDEXES YIELD name WHERE name = $index_name",
                index_name=VECTOR_INDEX_NAME
            )
            exists = result.single() is not None
            
            if exists:
                print(f"  ℹ️ Índice vetorial '{VECTOR_INDEX_NAME}' já existe", flush=True)
                return
            
            # Cria índice vetorial
            create_query = f"""
            CREATE VECTOR INDEX {VECTOR_INDEX_NAME} IF NOT EXISTS
            FOR (c:Chunk)
            ON c.embedding
            OPTIONS {{
                indexConfig: {{
                    `vector.dimensions`: {dimensions},
                    `vector.similarity_function`: 'cosine'
                }}
            }}
            """
            session.run(create_query)
            print(f"  ✅ Índice vetorial '{VECTOR_INDEX_NAME}' criado ({dimensions} dimensões)", flush=True)
            
        except Exception as e:
            print(f"  ⚠️ Erro ao criar índice vetorial: {e}", flush=True)


# ============================================================================
# Data Cleaning
# ============================================================================

def clean_existing_data(driver):
    """Remove todos os dados antigos (Chunks, Documents e relacionamentos)"""
    print("\n🧹 Limpando dados existentes...", flush=True)
    
    with driver.session(database="neo4j") as session:
        # Conta dados atuais
        chunks = session.run("MATCH (c:Chunk) RETURN count(c) AS cnt").single()["cnt"]
        docs = session.run("MATCH (d:Document) RETURN count(d) AS cnt").single()["cnt"]
        
        print(f"  📊 Dados atuais: {chunks} chunks, {docs} documentos", flush=True)
        
        # Apaga dados
        session.run("MATCH (c:Chunk) DETACH DELETE c")
        session.run("MATCH (d:Document) DETACH DELETE d")
        
        print(f"  ✅ {chunks} chunks e {docs} documentos removidos", flush=True)
    
    return chunks, docs


# ============================================================================
# Migration (Streaming)
# ============================================================================

def migrate_chunks_streaming(driver, document_generator, total_docs: int, batch_size: int = 50):
    """
    Migra os chunks do OpenSearch para o Neo4J em streaming.
    Processa documentos um por um sem carregar tudo na memória.
    
    Args:
        driver: Neo4J driver
        document_generator: Generator que yield documents from OpenSearch
        total_docs: Total de documentos no índice OpenSearch
        batch_size: Tamanho do batch para processar no Neo4J
    """
    migrated = 0
    errors = 0
    total_processed = 0
    
    print(f"\n🚀 Iniciando migração em streaming...", flush=True)
    print(f"  📊 Total esperado: {total_docs} documentos", flush=True)
    
    # Usamos um batch interno para processar no Neo4J
    batch_buffer = []
    
    # Timer para atualizações de progresso
    last_progress_time = time.time()
    progress_interval = 5  # Atualiza a cada 5 segundos
    
    for doc in document_generator:
        try:
            doc_id = doc["_id"]
            source = doc["_source"]
            
            # Extrai campos
            text = source.get("text", "")
            vector = source.get("vector", [])
            metadata = source.get("metadata", {})
            
            # Extrai metadados
            id_documento = metadata.get("idDocumento", "")
            split_num = metadata.get("split", "")
            url = metadata.get("url", "")
            update_ts = metadata.get("update", "")
            is_noticia = metadata.get("noticia", "false") == "true"
            is_custom = metadata.get("custom", "false") == "true"
            data_doc = metadata.get("data", "")
            id_conteudo = metadata.get("idConteudo", "")
            
            # Adiciona ao buffer
            batch_buffer.append({
                "doc_id": doc_id,
                "text": text,
                "vector": vector if vector else None,
                "split_num": split_num,
                "url": url,
                "update_ts": update_ts,
                "is_noticia": is_noticia,
                "is_custom": is_custom,
                "data_doc": data_doc,
                "id_conteudo": id_conteudo,
                "source_index": doc.get("_index", ""),
                "id_documento": id_documento
            })
            
            total_processed += 1
            
            # Quando o buffer atinge o batch_size, processa no Neo4J
            if len(batch_buffer) >= batch_size:
                _process_batch(driver, batch_buffer)
                migrated += len(batch_buffer)
                batch_buffer = []
                
                # Progresso baseado no tempo (para garantir atualizações regulares)
                current_time = time.time()
                if current_time - last_progress_time >= progress_interval or total_processed >= 500:
                    last_progress_time = current_time
                    pct = (total_processed / total_docs) * 100 if total_docs > 0 else 0
                    print(f"  📦 Processados: {total_processed}/{total_docs} ({pct:.1f}%) - {migrated} migrados, {errors} erros", flush=True)
        
        except Exception as e:
            errors += 1
            print(f"  ❌ Erro ao migrar chunk {doc.get('_id', '?')}: {e}", flush=True)
    
    # Processa restante do buffer
    if batch_buffer:
        _process_batch(driver, batch_buffer)
        migrated += len(batch_buffer)
    
    # Progresso final
    final_pct = (total_processed / total_docs) * 100 if total_docs > 0 else 0
    print(f"\n✅ Migração concluída: {total_processed}/{total_docs} ({final_pct:.1f}%) - {migrated} chunks migrados, {errors} erros", flush=True)
    return migrated, errors, total_processed


def _process_batch(driver, batch_items):
    """Processa um batch de itens no Neo4J"""
    with driver.session(database="neo4j") as session:
        for item in batch_items:
            # Query de merge para o Chunk
            chunk_query = """
            MERGE (c:Chunk {id: $doc_id})
            SET c.text = $text,
                c.embedding = $vector,
                c.split = $split_num,
                c.url = $url,
                c.update_timestamp = $update_ts,
                c.is_noticia = $is_noticia,
                c.is_custom = $is_custom,
                c.data_documento = $data_doc,
                c.id_conteudo = $id_conteudo,
                c.source_index = $source_index,
                c.migrated_at = datetime()
            """
            
            session.run(chunk_query, 
                doc_id=item["doc_id"],
                text=item["text"],
                vector=item["vector"],
                split_num=item["split_num"],
                url=item["url"],
                update_ts=item["update_ts"],
                is_noticia=item["is_noticia"],
                is_custom=item["is_custom"],
                data_doc=item["data_doc"],
                id_conteudo=item["id_conteudo"],
                source_index=item["source_index"]
            )
            
            # Cria nó Document e relacionamento se houver idDocumento
            if item["id_documento"]:
                doc_query = """
                MERGE (d:Document {idDocumento: $id_documento})
                SET d.updated_at = datetime()
                WITH d
                MATCH (c:Chunk {id: $doc_id})
                MERGE (c)-[:BELONGS_TO]->(d)
                """
                session.run(doc_query, 
                    id_documento=item["id_documento"],
                    doc_id=item["doc_id"]
                )


def create_document_relationships(driver):
    """Cria relacionamentos entre chunks do mesmo documento"""
    print("\n🔗 Criando relacionamentos entre chunks do mesmo documento...", flush=True)
    
    with driver.session(database="neo4j") as session:
        # Relaciona chunks sequenciais do mesmo documento
        query = """
        MATCH (c1:Chunk)-[:BELONGS_TO]->(d:Document)<-[:BELONGS_TO]-(c2:Chunk)
        WHERE c1.split IS NOT NULL AND c2.split IS NOT NULL
          AND toInteger(c1.split) = toInteger(c2.split) - 1
          AND c1.id <> c2.id
        MERGE (c1)-[:NEXT_CHUNK]->(c2)
        RETURN count(*) AS relationships_created
        """
        result = session.run(query)
        count = result.single()["relationships_created"]
        print(f"  ✅ {count} relacionamentos NEXT_CHUNK criados", flush=True)


# ============================================================================
# Verification
# ============================================================================

def verify_migration(driver):
    """Verifica a migração contando nós e relacionamentos"""
    print("\n🔍 Verificando migração...", flush=True)
    
    with driver.session(database="neo4j") as session:
        # Conta chunks
        result = session.run("MATCH (c:Chunk) RETURN count(c) AS total")
        chunk_count = result.single()["total"]
        
        # Conta documentos
        result = session.run("MATCH (d:Document) RETURN count(d) AS total")
        doc_count = result.single()["total"]
        
        # Conta relacionamentos
        result = session.run("MATCH ()-[r:BELONGS_TO]->() RETURN count(r) AS total")
        belongs_count = result.single()["total"]
        
        result = session.run("MATCH ()-[r:NEXT_CHUNK]->() RETURN count(r) AS total")
        next_count = result.single()["total"]
        
        # Verifica índice vetorial
        result = session.run(
            "SHOW INDEXES YIELD name WHERE name = $index_name",
            index_name=VECTOR_INDEX_NAME
        )
        has_vector_index = result.single() is not None
        
        # Verifica chunks com embedding
        result = session.run(
            "MATCH (c:Chunk) WHERE c.embedding IS NOT NULL RETURN count(c) AS total"
        )
        chunks_with_embedding = result.single()["total"]
        
        print(f"  📊 Chunks: {chunk_count}", flush=True)
        print(f"  📄 Documentos: {doc_count}", flush=True)
        print(f"  🔗 Relacionamentos BELONGS_TO: {belongs_count}", flush=True)
        print(f"  🔗 Relacionamentos NEXT_CHUNK: {next_count}", flush=True)
        print(f"  🧮 Índice vetorial: {'✅ Existe' if has_vector_index else '❌ Não encontrado'}", flush=True)
        print(f"  🧠 Chunks com embedding: {chunks_with_embedding}", flush=True)
        
        return {
            "chunks": chunk_count,
            "documents": doc_count,
            "belongs_to": belongs_count,
            "next_chunk": next_count,
            "has_vector_index": has_vector_index,
            "chunks_with_embedding": chunks_with_embedding
        }


# ============================================================================
# Main
# ============================================================================

def main():
    """Função principal de migração"""
    parser = argparse.ArgumentParser(description="Migra dados do OpenSearch para Neo4J")
    parser.add_argument("--clean", action="store_true", help="Limpa dados antigos antes da migração")
    parser.add_argument("--sample", type=int, default=0, help="Limita a migração a N documentos (para teste)")
    args = parser.parse_args()
    
    print("=" * 60)
    print("🔄 MIGRAÇÃO OPENSEARCH REMOTO → NEO4J (STREAMING)")
    print("=" * 60)
    
    start_time = time.time()
    
    # 1. Conecta ao OpenSearch
    print("\n📂 Conectando ao OpenSearch remoto...")
    opensearch_client = connect_opensearch()
    
    # 2. Obtém contagem total
    total_response = opensearch_client.count(index=OPENSEARCH_INDEX)
    total_docs = total_response.get("count", 0)
    print(f"  📊 Total de documentos no índice: {total_docs}", flush=True)
    
    # 3. Conecta ao Neo4J
    print("\n🔌 Conectando ao Neo4J...")
    driver = connect_neo4j()
    
    try:
        # 4. Limpa dados antigos se solicitado
        if args.clean:
            clean_existing_data(driver)
        
        # 5. Cria constraints
        print("\n🔒 Criando constraints...")
        create_constraints(driver)
        
        # 6. Cria índice vetorial (precisamos de um documento para detectar dimensões)
        print("\n🧮 Preparando índice vetorial...")
        
        # Obtém dimensões do primeiro documento
        first_response = opensearch_client.search(
            index=OPENSEARCH_INDEX,
            body={"query": {"match_all": {}}, "size": 1}
        )
        first_doc = first_response['hits']['hits'][0]
        first_vector = first_doc.get("_source", {}).get("vector", [])
        dimensions = len(first_vector) if first_vector else 1536
        print(f"  📐 Dimensões detectadas: {dimensions}", flush=True)
        create_vector_index(driver, dimensions)
        
        # 7. Inicia streaming migration
        print("\n📡 Iniciando streaming de dados...")
        
        # Usa scroll_documents que retorna (generator, total_count)
        doc_gen, scroll_total = scroll_documents(opensearch_client, OPENSEARCH_INDEX, OPENSEARCH_SCROLL_SIZE)
        
        # Se sample foi especificado, limita
        if args.sample > 0:
            print(f"  🎯 Modo amostra: limitando a {args.sample} documentos", flush=True)
            from itertools import islice
            doc_gen = islice(doc_gen, args.sample)
            # Para sample, usamos o sample size como total para cálculo de progresso
            effective_total = args.sample
        else:
            effective_total = scroll_total
        
        migrated, errors, total_processed = migrate_chunks_streaming(
            driver, doc_gen, effective_total, NEO4J_BATCH_SIZE
        )
        
        # 8. Cria relacionamentos
        create_document_relationships(driver)
        
        # 9. Verifica migração
        stats = verify_migration(driver)
        
        # Resumo final
        elapsed = time.time() - start_time
        print("\n" + "=" * 60)
        print("📊 RESUMO DA MIGRAÇÃO")
        print("=" * 60)
        print(f"  ⏱️  Tempo total: {elapsed:.2f}s")
        print(f"  📦 Chunks migrados: {migrated}")
        print(f"  ❌ Erros: {errors}")
        print(f"  📄 Documentos únicos: {stats['documents']}")
        print(f"  🔗 Relacionamentos: {stats['belongs_to'] + stats['next_chunk']}")
        print(f"  🧮 Índice vetorial: {'✅' if stats['has_vector_index'] else '❌'}")
        print(f"  🧠 Chunks com embedding: {stats['chunks_with_embedding']}")
        print("=" * 60)
        
    finally:
        # Fecha conexões
        driver.close()
        print("\n✅ Conexões fechadas.", flush=True)


if __name__ == "__main__":
    main()
