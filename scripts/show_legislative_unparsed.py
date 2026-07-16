from src.legia_graphrag import get_neo4j_driver
import json
d = get_neo4j_driver()
s = d.session()

# Pegar normas com id numerico que nao parsearam
rows = s.run("""
MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
WHERE c.split = 0 OR c.split = '0'
WITH n, head(collect(c)) AS fc
WHERE NOT n.id_norma STARTS WITH 'pag-'
  AND NOT n.id_norma STARTS WITH 'not-'
RETURN n.id_norma AS id, fc.content AS content
LIMIT 100
""").data()

parsed_ids = set(json.loads(open("data/eval/norma_lookup.json").read()).keys())
parsed_ids.discard("_stats")

print("Amostra de normas LEGISLATIVAS nao parseadas (excluindo pag-*, not-*):")
for r in rows:
    if r["id"] not in parsed_ids:
        content = r["content"][:200].replace("\n", " ")
        print(f"  {r['id']}: {content}")
s.close()
d.close()
