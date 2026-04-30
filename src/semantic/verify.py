"""
Verificacao dos relacionamentos semanticos criados.
"""


def verify_relationships(driver):
    """Verifica os relacionamentos criados."""
    print("\n📊 Verificando relacionamentos semanticos...")

    queries = {
        "DISCUTE_SOBRE": "MATCH ()-[r:DISCUTE_SOBRE]->() RETURN count(r) AS count",
        "MENTIONS": "MATCH ()-[r:MENTIONS]->() RETURN count(r) AS count",
        "SIMILAR_TO": "MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS count",
    }

    with driver.session() as session:
        for label, query in queries.items():
            try:
                result = session.run(query)
                for record in result:
                    print(f"  📌 {label}: {record['count']}")
            except Exception as e:
                print(f"  📌 {label}: ERRO - {e}")
