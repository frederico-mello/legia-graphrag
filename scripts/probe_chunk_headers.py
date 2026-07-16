from src.legia_graphrag import get_neo4j_driver

d = get_neo4j_driver()
s = d.session()

# Chunk header de algumas normas
rows = s.run("""
MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
WHERE c.split = 0 OR c.split = '0'
RETURN n.id_norma AS norma_id, c.content AS content
LIMIT 8
""").data()

print("=== Primeiros chars de chunks (split=0) ===")
for r in rows:
    header = r["content"][:150].replace("\n", " ").replace("\r", "")
    print("  norma=%s | %s..." % (r["norma_id"], header))

print()
# Normas cujo primeiro chunk menciona "Resolucao"
rows = s.run("""
MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
WHERE (c.split = 0 OR c.split = '0')
  AND toLower(c.content) CONTAINS 'resolu'
RETURN n.id_norma AS norma_id, c.content AS content
LIMIT 5
""").data()

print("=== Chunks que mencionam 'resolu' ===")
for r in rows:
    header = r["content"][:200].replace("\n", " ")
    print("  norma=%s | %s" % (r["norma_id"], header))

s.close()
d.close()
