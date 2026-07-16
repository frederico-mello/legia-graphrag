"""Cobertura real sobre normas legislativas (excluindo noticias)."""
import json
from src.legia_graphrag import get_neo4j_driver

d = get_neo4j_driver()
s = d.session()

# Total de normas com id numerico (excluindo pag-*, not-*)
total_legis = s.run("""
MATCH (n:Norma)
WHERE NOT n.id_norma STARTS WITH 'pag-'
  AND NOT n.id_norma STARTS WITH 'not-'
RETURN count(n) AS c
""").single()["c"]

# Com chunk split=0
with_chunk = s.run("""
MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
WHERE (c.split = 0 OR c.split = '0')
  AND NOT n.id_norma STARTS WITH 'pag-'
  AND NOT n.id_norma STARTS WITH 'not-'
RETURN count(DISTINCT n) AS c
""").single()["c"]

# Parseadas
data = json.loads(open("data/eval/norma_lookup.json").read())
parsed_ids = set(k for k in data if k != "_stats")
parsed_legis = sum(
    1 for k in parsed_ids
    if not k.startswith("pag-") and not k.startswith("not-")
)

print(f"Normas legislativas (excluindo pag-*, not-*):")
print(f"  Total: {total_legis}")
print(f"  Com chunk split=0: {with_chunk}")
print(f"  Com citation parseada: {parsed_legis}")
print(f"  Cobertura: {100 * parsed_legis / total_legis:.1f}%")

# Cobertura total
print(f"\nGeral:")
print(f"  Total normas: 26485")
print(f"  Com citation: {len(parsed_ids)}")
print(f"  Cobertura: {100 * len(parsed_ids) / 26485:.1f}%")
s.close()
d.close()
