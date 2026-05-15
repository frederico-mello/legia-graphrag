"""
Relacionamentos DISCUTE_SOBRE (Artigo -> Tema).

Um Artigo "discute sobre" um Tema quando o texto do chunk relacionado
ao artigo menciona o nome do tema.
"""

import logging

from src.constants import RELATION_WEIGHTS

logger = logging.getLogger(__name__)

WEIGHT_DISCUTE_SOBRE = RELATION_WEIGHTS.get("DISCUTE_SOBRE", 0.7)


def create_discute_sobre_relationships(driver) -> int:
    """
    Cria relacionamentos DISCUTE_SOBRE entre Artigo e Tema.

    Args:
        driver: Driver do Neo4j.

    Returns:
        Numero de relacionamentos criados.
    """
    print("\n🔗 Criando relacionamentos DISCUTE_SOBRE (Artigo → Tema)...")

    total_created = 0

    with driver.session() as session:
        # Verifica relacionamentos existentes
        try:
            result = session.run(
                "MATCH ()-[r:DISCUTE_SOBRE]->() RETURN count(r) AS count"
            )
            existing = list(result)
            existing_count = existing[0]["count"] if existing else 0
            print(
                f"  [INFO]  Relacionamentos DISCUTE_SOBRE existentes: {existing_count}"
            )
        except Exception:
            existing_count = 0

        # Busca todos os artigos
        artigos_query = "MATCH (a:Artigo) RETURN a.numero AS artigo_numero"
        result = session.run(artigos_query)
        artigos = [r["artigo_numero"] for r in result]
        print(f"  🔍 Processando {len(artigos)} artigos...")

        # Busca todos os temas
        temas_result = session.run("MATCH (t:Tema) RETURN t.nome AS nome")
        temas = [r["nome"] for r in temas_result]
        print(f"  🔍 Encontrados {len(temas)} temas")

        for i, artigo_numero in enumerate(artigos):
            # Busca os chunks relacionados a este artigo
            chunks_query = """
            MATCH (c:Chunk)-[:HAS_ARTIGO]->(a:Artigo)
            WHERE a.numero = $artigo_numero
            RETURN collect(c.content) AS texts
            """

            try:
                chunks_result = session.run(chunks_query, artigo_numero=artigo_numero)
                chunks_texts = []
                for r in chunks_result:
                    texts = r["texts"]
                    if texts:
                        chunks_texts.extend([t for t in texts if t])

                # Combina todos os textos
                combined_text = " ".join([t for t in chunks_texts if t])
                combined_text_lower = combined_text.lower()

                # Verifica quais temas aparecem no texto
                temas_encontrados = set()
                for tema in temas:
                    if tema.lower() in combined_text_lower:
                        temas_encontrados.add(tema)

                # Cria os relacionamentos DISCUTE_SOBRE
                for tema in temas_encontrados:
                    try:
                        rel_query = """
                        MATCH (a:Artigo {numero: $artigo_numero})
                        MATCH (t:Tema {nome: $tema})
                        MERGE (a)-[r:DISCUTE_SOBRE]->(t)
                        SET r.weight = $weight
                        """
                        session.run(
                            rel_query,
                            artigo_numero=artigo_numero,
                            tema=tema,
                            weight=WEIGHT_DISCUTE_SOBRE,
                        )
                        total_created += 1
                    except Exception as e:
                        logger.debug(
                            "Erro ao criar DISCUTE_SOBRE para artigo %s, tema %s: %s",
                            artigo_numero,
                            tema,
                            e,
                        )

                if (i + 1) % 50 == 0:
                    print(
                        f"  ⏳ Processados {i + 1}/{len(artigos)} artigos, "
                        f"{total_created} relacionamentos"
                    )

            except Exception as e:
                logger.debug("Erro ao processar artigo %s: %s", artigo_numero, e)

    print(f"  ✅ {total_created} relacionamentos DISCUTE_SOBRE criados")
    return total_created
