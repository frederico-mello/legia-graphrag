"""Quick probe: imprime contagens pós-migração."""
from src.legia_graphrag import get_neo4j_driver

d = get_neo4j_driver()
s = d.session()

print("=== Nos por label ===")
for row in s.run("MATCH (n) RETURN labels(n)[0] AS l, count(n) AS c ORDER BY c DESC"):
    print("  %s: %s" % (row["l"], row["c"]))

print("=== Rels por tipo ===")
for row in s.run("MATCH ()-[r]->() RETURN type(r) AS t, count(r) AS c ORDER BY c DESC"):
    print("  %s: %s" % (row["t"], row["c"]))

print("=== id_norma samples (deve ser natural key) ===")
for row in s.run("MATCH (n:Norma) RETURN n.id_norma AS id LIMIT 10"):
    print("  %s" % row["id"])

print("=== HAS_ARTIGO sanity (cartesian bug) ===")
result = s.run(
    "MATCH (a:Artigo)<-[r:HAS_ARTIGO]-(n:Norma) "
    "WITH a, count(r) AS c WHERE c > 1 RETURN count(a) AS corrupted"
).single()
print("  Artigos com >1 HAS_ARTIGO: %s" % result["corrupted"])

# Média HAS_ARTIGO por Artigo
result = s.run(
    "MATCH (a:Artigo)<-[r:HAS_ARTIGO]-(n:Norma) "
    "WITH a, count(r) AS c RETURN avg(c) AS avg_per_artigo, max(c) AS max"
).single()
print("  Media HAS_ARTIGO por Artigo: %s" % result["avg_per_artigo"])
print("  Max HAS_ARTIGO por Artigo: %s" % result["max"])

# Norma com ementa
result = s.run(
    "MATCH (n:Norma) WHERE n.ementa IS NOT NULL AND n.ementa <> '' RETURN count(n) AS c"
).single()
print("  Norma com ementa: %s" % result["c"])

# Norma com ementa_embedding
result = s.run(
    "MATCH (n:Norma) WHERE n.ementa_embedding IS NOT NULL RETURN count(n) AS c"
).single()
print("  Norma com ementa_embedding: %s" % result["c"])

# Chunk com embedding
result = s.run(
    "MATCH (c:Chunk) WHERE c.embedding IS NOT NULL RETURN count(c) AS c"
).single()
print("  Chunk com embedding: %s" % result["c"])

s.close()
d.close()
