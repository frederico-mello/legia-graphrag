"""Script para investigar o schema completo do Neo4J"""

from neo4j import GraphDatabase
import os

# Carrega variáveis de ambiente
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("✅ .env carregado")
except ImportError:
    print("⚠️  python-dotenv não instalado")

from src.constants import require_env

NEO4J_URI = os.getenv("NEO4J_URI", "neo4j+s://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

print(f"Conectando ao Neo4J em {NEO4J_URI}...")

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# 1. Verifica todos os índices
print("\n=== ÍNDICES ===")
with driver.session() as session:
    result = session.run('SHOW INDEXES')
    for record in result:
        print(f"  Nome: {record['name']}, Tipo: {record['type']}, Propriedades: {record.get('properties', [])}")

# 2. Mostra todos os labels (existência e contagem)
print("\n=== LABELS E CONTAGEM DE NÓS ===")
with driver.session() as session:
    result = session.run('MATCH (n) RETURN labels(n) AS label, count(*) AS count ORDER BY count DESC')
    for record in result:
        print(f"  Label: {record['label']}, Contagem: {record['count']} nós")

# 3. Mostra todas as relações (tipos e contagem)
print("\n=== TIPOS DE RELAÇÕES ===")
with driver.session() as session:
    result = session.run('MATCH ()-[r]->() RETURN type(r) AS rel_type, count(*) AS count ORDER BY count DESC')
    for record in result:
        print(f"  Relação: {record['rel_type']}, Contagem: {record['count']}")

# 4. Mostra propriedades de alguns nós Chunk
print("\n=== PROPRIEDADES DE NÓS CHUNK (primeiros 3) ===")
with driver.session() as session:
    result = session.run('MATCH (n:Chunk) RETURN n LIMIT 3')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 200:
                print(f"    {k}: {v[:200]}...")
            else:
                print(f"    {k}: {v}")

# 5. Mostra propriedades de alguns nós Document
print("\n=== PROPRIEDADES DE NÓS DOCUMENT (primeiros 3) ===")
with driver.session() as session:
    result = session.run('MATCH (n:Document) RETURN n LIMIT 3')
    for record in result:
        node = record['n']
        props = dict(node)
        print(f"\n  Node properties: {list(props.keys())}")
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f"    {k}: <{type(v).__name__} ({len(v)})>")
            elif isinstance(v, str) and len(v) > 200:
                print(f"    {k}: {v[:200]}...")
            else:
                print(f"    {k}: {v}")

# 6. Verifica se os labels esperados pelo hybrid_retriever.py existem
print("\n=== VERIFICAÇÃO DE LABELS ESPERADOS ===")
expected_labels = ["Tema", "Artigo", "Norma", "Orgao", "Chunk", "Document"]
with driver.session() as session:
    for label in expected_labels:
        try:
            result = session.run(f'MATCH (n:{label}) RETURN count(n) AS count')
            record = result.single()
            count = record['count'] if record else 0
            print(f"  Label '{label}': {count} nós")
        except Exception as e:
            print(f"  Label '{label}': ❌ NÃO EXISTE (erro: {e})")

# 7. Verifica se as propriedades esperadas existem nos nós
print("\n=== VERIFICAÇÃO DE PROPRIEDADES ESPERADAS ===")
# Para Tema: nome
# Para Artigo: numero
# Para Norma: id_norma
# Para Orgao: nome
# Para Chunk: id, split, embedding
# Para Document: idDocumento

properties_to_check = {
    "Chunk": ["id", "split", "embedding", "content", "chunk_id"],
    "Document": ["idDocumento", "titulo", "texto"],
    "Tema": ["nome"],
    "Artigo": ["numero"],
    "Norma": ["id_norma"],
    "Orgao": ["nome"]
}

for node_label, props in properties_to_check.items():
    try:
        # Tenta encontrar nós com este label
        result = session.run(f'MATCH (n:{node_label}) RETURN n LIMIT 1')
        record = result.single()
        if record:
            node = record['n']
            actual_props = list(node.keys())
            print(f"\n  Label '{node_label}' encontrado:")
            print(f"    Propriedades reais: {actual_props}")
            missing = [p for p in props if p not in actual_props]
            if missing:
                print(f"    ⚠️ Propriedades faltantes: {missing}")
        else:
            print(f"\n  Label '{node_label}': ❌ Nenhum nó encontrado")
    except Exception as e:
        print(f"\n  Label '{node_label}': ❌ NÃO EXISTE (erro: {e})")

# 8. Mostra exemplos de relações NEXT_CHUNK
print("\n=== EXEMPLOS DE RELAÇÕES NEXT_CHUNK ===")
with driver.session() as session:
    result = session.run('''
        MATCH (c1:Chunk)-[:NEXT_CHUNK]->(c2:Chunk)
        LIMIT 3
        RETURN c1.id AS from_id, c2.id AS to_id, c1.split AS from_split, c2.split AS to_split
    ''')
    for record in result:
        print(f"  {record['from_id']} (split {record['from_split']}) -> {record['to_id']} (split {record['to_split']})")

# 9. Mostra exemplos de relações BELONGS_TO
print("\n=== EXEMPLOS DE RELAÇÕES BELONGS_TO ===")
with driver.session() as session:
    result = session.run('''
        MATCH (c:Chunk)-[:BELONGS_TO]->(d:Document)
        LIMIT 3
        RETURN c.id AS chunk_id, d.idDocumento AS doc_id
    ''')
    for record in result:
        print(f"  Chunk {record['chunk_id']} -> Documento {record['doc_id']}")

driver.close()
print("\n✅ Verificação de schema concluída!")
