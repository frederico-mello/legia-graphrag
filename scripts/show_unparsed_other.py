"""Amostra de normas nao parseadas (categoria 'other')."""
from src.legia_graphrag import get_neo4j_driver
d = get_neo4j_driver()
s = d.session()

rows = s.run("""
MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
WHERE c.split = 0 OR c.split = '0'
  AND NOT n.id_norma STARTS WITH 'pag-'
  AND NOT n.id_norma STARTS WITH 'not-'
WITH n, head(collect(c)) AS fc
WHERE NOT (toLower(fc.content) CONTAINS 'resolu'
   OR toLower(fc.content) CONTAINS 'portaria'
   OR toLower(fc.content) CONTAINS 'lei '
   OR toLower(fc.content) CONTAINS 'delib')
RETURN n.id_norma AS id, fc.content AS content
LIMIT 5
""").data()
for r in rows:
    print("id=", r["id"])
    print("  content:", r["content"][:250].replace("\n", " "))
    print()
s.close()
d.close()
