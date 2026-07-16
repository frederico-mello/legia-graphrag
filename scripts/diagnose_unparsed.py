"""Investiga por que 67% das normas nao parseiam."""
from __future__ import annotations

import json
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.legia_graphrag import get_neo4j_driver

d = get_neo4j_driver()
s = d.session()

# Pegar normas SEM citacao no lookup
data = json.loads(Path("data/eval/norma_lookup.json").read_text(encoding="utf-8"))
parsed_ids = set(k for k in data if k != "_stats")
print(f"Total parsed: {len(parsed_ids)}")

# Pegar amostra de normas nao parseadas
rows = s.run("""
MATCH (n:Norma)
WHERE NOT EXISTS {
    MATCH (c:Chunk)-[:BELONGS_TO]->(n)
    WHERE c.split = 0 OR c.split = '0'
}
RETURN n.id_norma AS id
LIMIT 3
""").data()
print(f"\nNormas SEM chunk split=0: {len(rows)}")

# Pegar normas que TEM chunk split=0 mas nao parseou
rows = s.run("""
MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
WHERE c.split = 0 OR c.split = '0'
WITH n, head(collect(c)) AS fc
RETURN n.id_norma AS id, fc.content AS content
LIMIT 1000
""").data()

unparsed_examples = []
for r in rows:
    if r["id"] not in parsed_ids and not r["id"].startswith("pag-") and not r["id"].startswith("not-"):
        unparsed_examples.append((r["id"], r["content"][:300].replace("\n", " ")))
        if len(unparsed_examples) >= 10:
            break

print(f"\nExemplos de normas LEGISLATIVAS NAO parseadas (10):")
for id_, c in unparsed_examples:
    print(f"  {id_}: {c[:200]}...")

# Categoria: pag-* e not-* (noticias)
pag_unparsed = sum(1 for r in rows if r["id"] not in parsed_ids and r["id"].startswith("pag-"))
not_unparsed = sum(1 for r in rows if r["id"] not in parsed_ids and r["id"].startswith("not-"))
print(f"\nNormas 'pag-*' nao parseadas: {pag_unparsed}")
print(f"Normas 'not-*' nao parseadas: {not_unparsed}")

# Categoria: normas com header nao-convencional (excluindo noticias)
print("\nCategorias de id_norma nao parseadas:")
from collections import Counter
cats = Counter()
for r in rows:
    if r["id"] not in parsed_ids:
        id_ = r["id"]
        if id_.startswith("pag-"):
            cats["pag-* (noticias)"] += 1
        elif id_.startswith("not-"):
            cats["not-* (noticias)"] += 1
        elif id_.isdigit():
            cats["numeric (legislacao)"] += 1
        else:
            cats["other"] += 1
print(cats)

s.close()
d.close()
