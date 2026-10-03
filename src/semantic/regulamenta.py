"""
Relacionamentos REGULAMENTA (Norma -> Tema).

Um Tema e regulamentado por uma Norma quando o texto dos chunks da Norma
menciona o nome do Tema (mesma regra de `scripts/create_semantic_relationships.py`,
mas processando todas as Normas e usando o campo real dos chunks: `content`).
"""

import logging

logger = logging.getLogger(__name__)

BATCH_SIZE = 200

CREATE_QUERY = """
UNWIND $norma_ids AS norma_id
MATCH (n:Norma {id_norma: norma_id})
OPTIONAL MATCH (n)<-[:BELONGS_TO]-(c:Chunk)
WITH n,
     toLower(reduce(txt = '', chunk IN collect(c.content) | txt + ' ' + chunk)) AS texto
WITH n,
     [tema IN $temas WHERE texto CONTAINS toLower(tema)] AS hits
UNWIND hits AS tema
MATCH (t:Tema {nome: tema})
MERGE (n)-[:REGULAMENTA]->(t)
RETURN count(*) AS merged
"""

COUNT_QUERY = "MATCH ()-[r:REGULAMENTA]->() RETURN count(r) AS count"

NORMAS_QUERY = "MATCH (n:Norma) RETURN n.id_norma AS id_norma"

TEMAS_QUERY = "MATCH (t:Tema) RETURN t.nome AS nome"


def count_regulamenta(driver) -> int:
    """Contagem atual de REGULAMENTA."""
    with driver.session() as session:
        record = session.run(COUNT_QUERY).single()
        return int(record["count"]) if record else 0


def create_regulamenta_relationships(driver) -> int:
    """
    Cria relacionamentos REGULAMENTA entre Norma e Tema.

    Idempotente (MERGE por par Norma/Tema): re-execucao nao duplica fios.

    Returns:
        Numero de fios REGULAMENTA criados nesta execucao.
    """
    print("\n🔗 Criando relacionamentos REGULAMENTA (Norma → Tema)...")

    existing_count = count_regulamenta(driver)
    print(f"  [INFO]  Relacionamentos REGULAMENTA existentes: {existing_count}")

    with driver.session() as session:
        temas = [r["nome"] for r in session.run(TEMAS_QUERY) if r["nome"]]
        print(f"  🔍 Encontrados {len(temas)} temas")

        if not temas:
            print("  ⚠️ Nenhum tema encontrado. Nada a criar.")
            return 0

        normas = [r["id_norma"] for r in session.run(NORMAS_QUERY) if r["id_norma"]]
        print(f"  🔍 Processando {len(normas)} normas...")

        merged = 0
        for start in range(0, len(normas), BATCH_SIZE):
            batch = normas[start : start + BATCH_SIZE]
            result = session.run(CREATE_QUERY, norma_ids=batch, temas=temas)
            record = result.single()
            merged += int(record["merged"]) if record else 0
            print(
                f"  ⏳ {min(start + BATCH_SIZE, len(normas))}/{len(normas)} normas, "
                f"{merged} pares casados\033[K",
                end="\r",
                flush=True,
            )

    total_count = count_regulamenta(driver)
    created = max(total_count - existing_count, 0)
    print(f"\n  ✅ {created} relacionamentos REGULAMENTA criados")
    print(f"  📊 Total REGULAMENTA após criação: {total_count}")
    return created
