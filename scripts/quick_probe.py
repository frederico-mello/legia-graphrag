from src.legia_graphrag import get_neo4j_driver
d = get_neo4j_driver()
s = d.session()
print("=== Rels por tipo ===")
for row in s.run("MATCH ()-[r]->() RETURN type(r) AS t, count(r) AS c ORDER BY c DESC"):
    print("  %s: %s" % (row["t"], row["c"]))
print("=== Nos por label ===")
for row in s.run("MATCH (n) RETURN labels(n)[0] AS l, count(n) AS c ORDER BY c DESC"):
    print("  %s: %s" % (row["l"], row["c"]))
s.close()
d.close()
