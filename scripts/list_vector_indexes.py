from src.legia_graphrag import get_neo4j_driver
d = get_neo4j_driver()
s = d.session()
print("Todos os indices:")
for row in s.run("SHOW INDEXES"):
    name = row.get("name", "?")
    idx_type = row.get("type", "?")
    if "VECTOR" in idx_type or "legia" in str(name).lower():
        print(name, "|", row.get("entityType"), "|", row.get("labelsOrTypes"), "|", row.get("state"), "|", row.get("populationPercent"))
s.close()
d.close()
