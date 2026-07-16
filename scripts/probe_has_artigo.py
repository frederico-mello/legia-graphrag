from src.legia_graphrag import get_neo4j_driver
d = get_neo4j_driver()
s = d.session()
# Artigo mais conectado
r = s.run("MATCH (a:Artigo)<-[r:HAS_ARTIGO]-(c:Chunk) WITH a, count(r) AS cr RETURN a.numero AS artigo, cr ORDER BY cr DESC LIMIT 5").data()
print("Top 5 artigos por # relacionamentos HAS_ARTIGO:")
for row in r:
    print("  Artigo", row['artigo'], '->', row['cr'], 'relacionamentos')

# Quantas normas distintas conectadas a um artigo
r = s.run("MATCH (a:Artigo {numero: '1'})<-[:HAS_ARTIGO]-(c:Chunk)-[:BELONGS_TO]->(n:Norma) RETURN count(DISTINCT n) AS n_normas").single()
print("Artigo '1' tem", r['n_normas'], 'normas conectadas (via Chunk)')

# Top artigos por # normas distintas
r = s.run("""
MATCH (a:Artigo)<-[:HAS_ARTIGO]-(c:Chunk)-[:BELONGS_TO]->(n:Norma)
WITH a, count(DISTINCT n) AS n
ORDER BY n DESC LIMIT 5
RETURN a.numero AS artigo, n
""").data()
print("Top 5 artigos por # normas:")
for row in r:
    print("  Artigo", row['artigo'], '->', row['n'], 'normas')

s.close()
d.close()
