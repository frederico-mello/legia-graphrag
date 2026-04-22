"""
Script de Migração: OpenSearch → Neo4j
Lê os chunks do arquivo JSON do OpenSearch e popula o servidor Neo4j.
"""

import os
import json
import time
from dotenv import load_dotenv

load_dotenv()

# Configurações Neo4j
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legia")


def load_opensearch_json(filepath: str = "opensearch.json") -> list:
    """Carrega todos os hits do arquivo JSON do OpenSearch"""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    hits = data.get("hits", {}).get("hits", [])
    total = data.get("hits", {}).get("total", {})
    
    print(f"📊 Total de documentos no OpenSearch: {total.get('value', len(hits))} (relation: {total.get('relation', 'N/A')})")
    print(f"📄 Hits carregados do JSON: {len(hits)}")
    
    return hits


def connect_neo4j():
    """Conecta ao Neo4j e retorna o driver"""
    from neo4j import GraphDatabase
    
    if not NEO4J_PASSWORD:
        raise ValueError("NEO4J_PASSWORD não configurado. Defina no .env")
    
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    # Testa conexão
    with driver.session() as session:
        result = session.run("RETURN 1 AS test")
        record = result.single()
        if record is not None and record["test"] == 1:
            print(f"✅ Conectado ao Neo4j em {NEO4J_URI}")
    
    return driver


def create_constraints(driver):
    """Cria constraints únicas para os nós"""
    constraints = [
        "CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE",
        "CREATE CONSTRAINT doc_id_unique IF NOT EXISTS FOR (d:Document) REQUIRE d.idDocumento IS UNIQUE",
    ]
    
    with driver.session() as session:
        for constraint in constraints:
            try:
                session.run(constraint)
                print(f"  ✅ Constraint criada/verificada")
            except Exception as e:
                print(f"  ⚠️ Constraint: {e}")


def create_vector_index(driver, dimensions: int = 1536):
    """Cria índice vetorial para busca por similaridade"""
    with driver.session() as session:
        try:
            # Verifica se índice já existe
            check_query = "SHOW INDEXES YIELD name WHERE name = $index_name"
            result = session.run(check_query, index_name=VECTOR_INDEX_NAME)
            exists = result.single() is not None
            
            if exists:
                print(f"  ℹ️ Índice vetorial '{VECTOR_INDEX_NAME}' já existe")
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
            print(f"  ✅ Índice vetorial '{VECTOR_INDEX_NAME}' criado ({dimensions} dimensões)")
            
        except Exception as e:
            print(f"  ⚠️ Erro ao criar índice vetorial: {e}")


def migrate_chunks(driver, hits: list, batch_size: int = 50):
    """Migra os chunks do OpenSearch para o Neo4j em lotes"""
    total = len(hits)
    migrated = 0
    errors = 0
    
    print(f"\n🚀 Iniciando migração de {total} chunks...")
    
    for i in range(0, total, batch_size):
        batch = hits[i:i + batch_size]
        
        with driver.session() as session:
            for hit in batch:
                try:
                    doc_id = hit["_id"]
                    source = hit["_source"]
                    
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
                        doc_id=doc_id,
                        text=text,
                        vector=vector if vector else None,
                        split_num=split_num,
                        url=url,
                        update_ts=update_ts,
                        is_noticia=is_noticia,
                        is_custom=is_custom,
                        data_doc=data_doc,
                        id_conteudo=id_conteudo,
                        source_index=hit.get("_index", "")
                    )
                    
                    # Cria nó Document e relacionamento se houver idDocumento
                    if id_documento:
                        doc_query = """
                        MERGE (d:Document {idDocumento: $id_documento})
                        SET d.updated_at = datetime()
                        WITH d
                        MATCH (c:Chunk {id: $doc_id})
                        MERGE (c)-[:BELONGS_TO]->(d)
                        """
                        session.run(doc_query, 
                            id_documento=id_documento,
                            doc_id=doc_id
                        )
                    
                    migrated += 1
                    
                except Exception as e:
                    errors += 1
                    print(f"  ❌ Erro ao migrar chunk {hit.get('_id', '?')}: {e}")
        
        # Progresso
        progress = min(i + batch_size, total)
        print(f"  📦 Lote {i // batch_size + 1}: {progress}/{total} processados ({migrated} migrados, {errors} erros)")
    
    print(f"\n✅ Migração concluída: {migrated} chunks migrados, {errors} erros")
    return migrated, errors


def create_document_relationships(driver):
    """Cria relacionamentos entre chunks do mesmo documento"""
    print("\n🔗 Criando relacionamentos entre chunks do mesmo documento...")
    
    with driver.session() as session:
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
        print(f"  ✅ {count} relacionamentos NEXT_CHUNK criados")


def verify_migration(driver):
    """Verifica a migração contando nós e relacionamentos"""
    print("\n🔍 Verificando migração...")
    
    with driver.session() as session:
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
        result = session.run(f"SHOW INDEXES YIELD name WHERE name = '{VECTOR_INDEX_NAME}'")
        has_vector_index = result.single() is not None
        
        print(f"  📊 Chunks: {chunk_count}")
        print(f"  📄 Documentos: {doc_count}")
        print(f"  🔗 Relacionamentos BELONGS_TO: {belongs_count}")
        print(f"  🔗 Relacionamentos NEXT_CHUNK: {next_count}")
        print(f"  🧮 Índice vetorial: {'✅ Existe' if has_vector_index else '❌ Não encontrado'}")
        
        return {
            "chunks": chunk_count,
            "documents": doc_count,
            "belongs_to": belongs_count,
            "next_chunk": next_count,
            "has_vector_index": has_vector_index
        }


def main():
    """Função principal"""
    print("=" * 60)
    print("🔄 MIGRAÇÃO OPENSEARCH → NEO4J")
    print("=" * 60)
    
    start_time = time.time()
    
    # 1. Carrega dados do OpenSearch
    print("\n📂 Carregando dados do OpenSearch...")
    hits = load_opensearch_json("opensearch.json")
    
    if not hits:
        print("❌ Nenhum dado encontrado no arquivo opensearch.json")
        return
    
    # 2. Conecta ao Neo4j
    print("\n🔌 Conectando ao Neo4j...")
    driver = connect_neo4j()
    
    try:
        # 3. Cria constraints
        print("\n🔒 Criando constraints...")
        create_constraints(driver)
        
        # 4. Cria índice vetorial
        print("\n🧮 Criando índice vetorial...")
        # Detecta dimensões do primeiro vetor
        first_vector = hits[0].get("_source", {}).get("vector", [])
        dimensions = len(first_vector) if first_vector else 1536
        print(f"  📐 Dimensões detectadas: {dimensions}")
        create_vector_index(driver, dimensions)
        
        # 5. Migra chunks
        migrated, errors = migrate_chunks(driver, hits)
        
        # 6. Cria relacionamentos
        create_document_relationships(driver)
        
        # 7. Verifica migração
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
        print("=" * 60)
        
    finally:
        driver.close()
        print("\n👋 Conexão Neo4j fechada")


if __name__ == "__main__":
    main()