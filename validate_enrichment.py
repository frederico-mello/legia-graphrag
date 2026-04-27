"""Script para validar o enriquecimento do grafo Neo4J"""

import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

# Carrega variáveis de ambiente
load_dotenv()

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', '')

print(f'Conectando ao Neo4J em {NEO4J_URI}...')

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# 1. Verificar relacionamentos REGULAMENTA
print('\n=== REGULAMENTA RELATIONSHIPS ===')
with driver.session() as session:
    result = session.run('''
        MATCH (n:Norma)-[:REGULAMENTA]->(t:Tema)
        WITH t AS tema, count(n) AS normaCount
        ORDER BY normaCount DESC
        LIMIT 20
        RETURN tema.nome AS tema, normaCount
    ''')
    for record in result:
        print(f'  Tema: {record["tema"]} - Normas: {record["normaCount"]}')

# 2. Verificar relacionamentos APLICA_A (não existe)
print('\n=== APLICA_A RELATIONSHIPS ===')
with driver.session() as session:
    try:
        result = session.run('''
            MATCH (n:Norma)-[:APLICA_A]->(o:Orgao)
            RETURN o.nome AS orgao, count(n) AS normaCount
            ORDER BY normaCount DESC
            LIMIT 20
        ''')
        for record in result:
            print(f'  Órgão: {record["orgao"]} - Normas: {record["normaCount"]}')
    except Exception as e:
        print(f'  APLICA_A não existe: {e}')

# 3. Verificar temas existentes
print('\n=== TEMAS EXISTENTES ===')
with driver.session() as session:
    result = session.run('MATCH (t:Tema) RETURN t.nome AS nome ORDER BY nome')
    for record in result:
        print(f'  Tema: {record["nome"]}')

# 4. Verificar órgãos existentes
print('\n=== ÓRGÃOS EXISTENTES ===')
with driver.session() as session:
    result = session.run('MATCH (o:Orgao) RETURN o.nome AS nome ORDER BY nome')
    for record in result:
        print(f'  Órgão: {record["nome"]}')

# 5. Verificar artigos por norma
print('\n=== ARTIGOS POR NORMA ===')
with driver.session() as session:
    result = session.run('''
        MATCH (n:Norma)
        WITH n, count{(n)-[:HAS_ARTIGO]->(:Artigo)} AS artigoCount
        WHERE artigoCount > 0
        RETURN n.id_norma AS norma, artigoCount
        ORDER BY artigoCount DESC
        LIMIT 20
    ''')
    for record in result:
        print(f'  Norma {record["norma"]}: {record["artigoCount"]} artigos')

# 6. Verificar chunks com referência a artigos
print('\n=== CHUNKS COM REFERÊNCIA A ARTIGOS ===')
with driver.session() as session:
    result = session.run('''
        MATCH (c:Chunk)-[:HAS_ARTIGO]->(a:Artigo)
        WITH a.numero AS artigo, count(c) AS chunkCount
        ORDER BY chunkCount DESC
        LIMIT 20
        RETURN artigo, chunkCount
    ''')
    for record in result:
        print(f'  Artigo {record["artigo"]}: {record["chunkCount"]} chunks')

# 7. Verificar propriedades dos temas
print('\n=== PROPRIEDADES DOS TEMAS ===')
with driver.session() as session:
    result = session.run('MATCH (t:Tema) RETURN t LIMIT 1')
    for record in result:
        node = record['t']
        props = dict(node)
        print(f'Props: {list(props.keys())}')
        for k, v in props.items():
            if isinstance(v, (list, dict)):
                print(f'  {k}: <{type(v).__name__} ({len(v)})>')
            elif isinstance(v, str) and len(v) > 100:
                print(f'  {k}: {v[:100]}...')
            else:
                print(f'  {k}: {v}')

# 8. Verificar se há entidades não categorizadas
print('\n=== ENTIDADES NÃO CATEGORIZADAS ===')
with driver.session() as session:
    result = session.run('''
        MATCH (e)
        WHERE NOT labels(e) IN [['Chunk'], ['Document'], ['Norma'], ['Artigo'], ['Tema'], ['Orgao'], ['Entity'], ['SemanticLabel']]
        RETURN labels(e) AS label, count(*) AS count
        ORDER BY count DESC
    ''')
    for record in result:
        print(f'  {record["label"]}: {record["count"]}')

driver.close()
print('\n✅ Validação concluída!')
