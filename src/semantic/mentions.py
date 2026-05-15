"""
Relacionamentos MENTIONS (Norma -> Conceito).

Uma Norma "mentions" um Conceito quando o texto da norma menciona
o nome ou definicao do conceito.
"""

import logging

from src.constants import RELATION_WEIGHTS

logger = logging.getLogger(__name__)

WEIGHT_MENTIONS = RELATION_WEIGHTS.get("MENTIONS", 0.5)


def create_mentions_relationships(driver) -> int:
    """
    Cria relacionamentos MENTIONS entre Norma e Conceito.

    Args:
        driver: Driver do Neo4j.

    Returns:
        Numero de relacionamentos criados.
    """
    print("\n📝 Criando relacionamentos MENTIONS (Norma → Conceito)...")

    total_created = 0

    with driver.session() as session:
        # Verifica relacionamentos existentes
        try:
            result = session.run("MATCH ()-[r:MENTIONS]->() RETURN count(r) AS count")
            existing = list(result)
            existing_count = existing[0]["count"] if existing else 0
            print(f"  [INFO]  Relacionamentos MENTIONS existentes: {existing_count}")
        except Exception:
            existing_count = 0

        # Busca todos os conceitos
        conceitos_query = "MATCH (c:Conceito) RETURN c.nome AS nome"
        result = session.run(conceitos_query)
        conceitos = [r["nome"] for r in result]
        print(f"  🔍 Encontrados {len(conceitos)} conceitos")

        if not conceitos:
            print(
                "  ⚠️ Nenhum conceito encontrado. Execute create_conceitos.py primeiro."
            )
            return 0

        # Busca todas as normas
        normas_query = (
            "MATCH (n:Norma) RETURN n.id_norma AS norma_id, n.ementa AS ementa"
        )
        result = session.run(normas_query)
        normas = [(r["norma_id"], r["ementa"]) for r in result]
        print(f"  🔍 Processando {len(normas)} normas...")

        for i, (norma_id, ementa) in enumerate(normas):
            # Busca os chunks relacionados a esta norma
            chunks_query = """
            MATCH (n:Norma {id_norma: $norma_id})
            OPTIONAL MATCH (c:Chunk)-[:BELONGS_TO]->(n)
            WITH n, collect(c.content) AS texts
            RETURN texts
            """

            try:
                chunks_result = session.run(chunks_query, norma_id=norma_id)
                chunks_texts = []
                for r in chunks_result:
                    texts = r["texts"]
                    if texts:
                        chunks_texts.extend([t for t in texts if t])

                # Combina ementa + textos
                combined_text = (
                    (ementa or "") + " " + " ".join([t for t in chunks_texts if t])
                )
                combined_text_lower = combined_text.lower()

                # Verifica quais conceitos aparecem no texto
                conceitos_encontrados = set()
                for conceito in conceitos:
                    if conceito.lower() in combined_text_lower:
                        conceitos_encontrados.add(conceito)

                # Cria os relacionamentos MENTIONS
                for conceito in conceitos_encontrados:
                    try:
                        rel_query = """
                        MATCH (n:Norma {id_norma: $norma_id})
                        MATCH (c:Conceito {nome: $conceito})
                        MERGE (n)-[r:MENTIONS]->(c)
                        SET r.weight = $weight
                        """
                        session.run(
                            rel_query,
                            norma_id=norma_id,
                            conceito=conceito,
                            weight=WEIGHT_MENTIONS,
                        )
                        total_created += 1
                    except Exception as e:
                        logger.debug(
                            "Erro ao criar MENTIONS para norma %s, conceito %s: %s",
                            norma_id,
                            conceito,
                            e,
                        )

                if (i + 1) % 50 == 0:
                    print(
                        f"  ⏳ Processadas {i + 1}/{len(normas)} normas, "
                        f"{total_created} relacionamentos"
                    )

            except Exception as e:
                logger.debug("Erro ao processar norma %s: %s", norma_id, e)

    print(f"  ✅ {total_created} relacionamentos MENTIONS criados")
    return total_created
