"""
Script para corrigir o índice vetorial do Neo4J.
Verifica as dimensões dos embeddings existentes e recria o índice corretamente.
"""

from neo4j import GraphDatabase
import os

NEO4J_URI = os.environ.get('NEO4J_URI', 'neo4j://localhost:7687')
NEO4J_USER = 'neo4j'
NEO4J_PASSWORD = os.environ.get('NEO4J_PASSWORD', 'giv86H15b42u4OBl1U9fbpxiqN$z8!vP#kE')

VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legia")

print('=' * 60)
print('🔧 CORRIGINDO ÍNDICE VETORIAL NEO4J')
print('=' * 60)
print(f'  URI: {NEO4J_URI}')
print(f'  Índice: {VECTOR_INDEX_NAME}')

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# 1. Verifica dimensões dos embeddings existentes
print('\n🔍 Verificando dimensões dos embeddings existentes...')
with driver.session() as session:
    result = session.run('''
        MATCH (n:Chunk) 
        WHERE n.embedding IS NOT NULL 
        LIMIT 1
        RETURN size(n.embedding) as embedding_size
    ''')
    record = result.single()
    if record:
        existing_dims = record['embedding_size']
        print(f'  ✅ Embeddings existentes têm {existing_dims} dimensões')
    else:
        print('  ⚠️  Nenhum Chunk com embedding encontrado!')
        existing_dims = None

# 2. Deleta o índice existente se existir
print('\n🗑️  Deletando índice vetorial existente...')
with driver.session() as session:
    try:
        session.run(f'DROP INDEX `{VECTOR_INDEX_NAME}` IF EXISTS')  # type: ignore[arg-type]
        print(f'  ✅ Índice "{VECTOR_INDEX_NAME}" deletado (ou não existia)')
    except Exception as e:
        print(f'  ⚠️  Erro ao deletar: {e}')

# 3. Usa as dimensões existentes ou padrão
if existing_dims:
    dimensions = existing_dims
else:
    dimensions = 1536  # fallback para text-embedding-3-small

print(f'\n🧮 Criando índice vetorial correto...')
print(f'  Nome: {VECTOR_INDEX_NAME}')
print(f'  Dimensões: {dimensions}')
print(f'  Rotação: cosine')

with driver.session() as session:
    cypher_query = (
        f"CREATE VECTOR INDEX `{VECTOR_INDEX_NAME}` "
        "FOR (n:Chunk) "
        "ON n.embedding "
        "OPTIONS {"
        "  indexConfig: {"
        "    `vector.similarity_function`: $sim, "
        "    `vector.dimensions`: $dims"
        "  }"
        "}"
    )
    try:
        session.run(cypher_query, dims=dimensions, sim='cosine')  # type: ignore[arg-type]
        print('  ✅ Índice vetorial criado com sucesso!')
    except Exception as e:
        print(f'  ⚠️  Erro ao criar índice: {e}')
        print('  Tentando criar sem especificar dimensões...')
        session.run(f'CREATE VECTOR INDEX `{VECTOR_INDEX_NAME}` FOR (n:Chunk) ON n.embedding')  # type: ignore[arg-type]
        print('  ✅ Índice criado sem dimensões especificadas (auto-detect)')

# 4. Verifica os índices
print('\n📋 Verificando índices criados...')
with driver.session() as session:
    result = session.run('SHOW INDEXES')
    for record in result:
        print(f"  Nome: {record['name']}, Tipo: {record['type']}")

# 5. Testa a busca vetorial
print('\n🔎 Testando busca vetorial...')
with driver.session() as session:
    # Gera um embedding simples para testar
    import random
    test_embedding = [random.uniform(-1, 1) for _ in range(dimensions)]
    
    try:
        result = session.run('''
            CALL db.index.vector.queryNodes($index_name, $k, $query_vector)
            YIELD node, score
            RETURN node, score
            LIMIT 3
        ''', index_name=VECTOR_INDEX_NAME, k=3, query_vector=test_embedding)
        
        count = 0
        for record in result:
            node = record['node']
            props = dict(node)
            count += 1
            # Mostra o texto do chunk
            if 'text' in props:
                text = props['text']
                if isinstance(text, str) and len(text) > 100:
                    text = text[:100] + '...'
                print(f'  Resultado {count}: text="{text}"')
            else:
                print(f'  Resultado {count}: {list(props.keys())}')
        
        if count == 0:
            print('  ⚠️  Nenhum resultado encontrado na busca vetorial!')
        else:
            print(f'  ✅ {count} resultados encontrados!')
    except Exception as e:
        print(f'  ⚠️  Erro na busca vetorial: {e}')

driver.close()
print('\n✅ Processo concluído!')
