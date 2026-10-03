"""
Verificacao dos relacionamentos semanticos criados.
"""

RELATIONSHIP_QUERIES = {
    "DISCUTE_SOBRE": "MATCH ()-[r:DISCUTE_SOBRE]->() RETURN count(r) AS count",
    "REGULAMENTA": "MATCH ()-[r:REGULAMENTA]->() RETURN count(r) AS count",
    "MENTIONS": "MATCH ()-[r:MENTIONS]->() RETURN count(r) AS count",
    "SIMILAR_TO": "MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS count",
}

RESTORE_COMMAND = "python main.py semantic"

ZERO_COUNT_WARNINGS = {
    "DISCUTE_SOBRE": (
        "zerado (0) — Artigos sem fio para Temas. "
        "Restaure com `{cmd}`"
    ),
    "REGULAMENTA": (
        "zerado (0) — Normas sem fio para Temas. "
        "Restaure com `{cmd}`"
    ),
}


def verify_relationships(driver) -> dict:
    """Verifica os relacionamentos semanticos e retorna a contagem por tipo.

    Contagem zero em DISCUTE_SOBRE/REGULAMENTA gera aviso explicito com o
    comando de restauracao, em vez de apenas imprimir ``0``.
    """
    print("\n📊 Verificando relacionamentos semanticos...")

    counts: dict = {}
    with driver.session() as session:
        for label, query in RELATIONSHIP_QUERIES.items():
            try:
                result = session.run(query)
                record = result.single()
                count = int(record["count"]) if record else 0
                counts[label] = count
                print(f"  📌 {label}: {count}")
                warning = ZERO_COUNT_WARNINGS.get(label)
                if warning and count == 0:
                    print(f"     ⚠️  AVISO: {label} {warning.format(cmd=RESTORE_COMMAND)}")
            except Exception as e:
                print(f"  📌 {label}: ERRO - {e}")

    return counts
