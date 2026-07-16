from src.legia_graphrag import get_neo4j_driver
d = get_neo4j_driver()
s = d.session()
print("=== Todos os indices ===")
for row in s.run("SHOW INDEXES"):
    name = row.get("name", "?")
    idx_type = row.get("type", "?")
    labels = row.get("entityType", "?")
    print("  %s | type=%s | entity=%s" % (name, idx_type, labels))
s.close()
d.close()
