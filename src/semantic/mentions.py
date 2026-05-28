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

    Processa normas em batches de BATCH_SIZE com nova sessao a cada batch
    para evitar timeout de conexao. Cada norma busca ate 500 chunks,
    detecta conceitos mencionados e insere em lote via UNWIND.

    Args:
        driver: Driver do Neo4j.

    Returns:
        Numero de operacoes MERGE executadas (inclui relacionamentos ja existentes).
    """
    print("\n📝 Criando relacionamentos MENTIONS (Norma → Conceito)...")

    total_created = 0
    BATCH_SIZE = 100

    # ---------------------------------------------------------------
    # 1. Obtem metadados — sessao rapida
    # ---------------------------------------------------------------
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
        result = session.run("MATCH (c:Conceito) RETURN c.nome AS nome")
        conceitos = [r["nome"] for r in result]
        print(f"  🔍 Encontrados {len(conceitos)} conceitos")

        if not conceitos:
            print(
                "  ⚠️ Nenhum conceito encontrado. Execute create_conceitos.py primeiro."
            )
            return 0

        # Busca todas as normas
        result = session.run(
            "MATCH (n:Norma) RETURN n.id_norma AS norma_id, n.ementa AS ementa"
        )
        normas = [(r["norma_id"], r["ementa"]) for r in result]
        print(f"  🔍 Processando {len(normas)} normas...")

    # ---------------------------------------------------------------
    # 2. Processa em batches — NOVA sessao por batch
    # ---------------------------------------------------------------
    for batch_start in range(0, len(normas), BATCH_SIZE):
        batch_normas = normas[batch_start : batch_start + BATCH_SIZE]
        batch_rels = []  # (norma_id, conceito, weight)

        with driver.session() as session:
            for norma_id, ementa in batch_normas:
                # Busca ate 500 chunks da norma (evita explosao de memoria)
                chunks_query = """
                MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
                WHERE n.id_norma = $norma_id
                RETURN c.content AS content
                LIMIT 500
                """
                try:
                    chunks_result = session.run(chunks_query, norma_id=norma_id)

                    # Detecta conceitos por chunk, parando no primeiro match
                    conceitos_pendentes = set(conceitos)
                    for r in chunks_result:
                        content = r["content"]
                        if not content or not conceitos_pendentes:
                            continue
                        content_lower = content.lower()
                        encontrados = []
                        for conceito in list(conceitos_pendentes):
                            if conceito.lower() in content_lower:
                                encontrados.append(conceito)
                        for conceito in encontrados:
                            conceitos_pendentes.discard(conceito)
                            batch_rels.append((norma_id, conceito, WEIGHT_MENTIONS))

                except Exception as e:
                    logger.debug("Erro ao processar norma %s: %s", norma_id, e)

            # Insere com UNWIND
            if batch_rels:
                try:
                    session.run(
                        """
                        UNWIND $pairs AS pair
                        MATCH (n:Norma {id_norma: pair.norma})
                        MATCH (c:Conceito {nome: pair.conceito})
                        MERGE (n)-[r:MENTIONS]->(c)
                        SET r.weight = pair.weight
                        """,
                        pairs=[
                            {"norma": n, "conceito": c, "weight": w}
                            for n, c, w in batch_rels
                        ],
                    )
                    total_created += len(batch_rels)
                except Exception as e:
                    logger.exception(
                        "Erro ao inserir batch MENTIONS (normas %d-%d): %s",
                        batch_start + 1,
                        min(batch_start + BATCH_SIZE, len(normas)),
                        e,
                    )
                    # Fallback um por um
                    for norma_id, conceito, weight in batch_rels:
                        try:
                            session.run(
                                """
                                MATCH (n:Norma {id_norma: $norma})
                                MATCH (c:Conceito {nome: $conceito})
                                MERGE (n)-[r:MENTIONS]->(c)
                                SET r.weight = $weight
                                """,
                                norma=norma_id,
                                conceito=conceito,
                                weight=weight,
                            )
                            total_created += 1
                        except Exception as e2:
                            logger.debug(
                                "Fallback MENTIONS falhou norma %s, conceito %s: %s",
                                norma_id,
                                conceito,
                                e2,
                            )

        print(
            f"  ⏳ Processadas {min(batch_start + BATCH_SIZE, len(normas))}/{len(normas)} normas, "
            f"{total_created} relacionamentos\033[K",
            end="\r",
            flush=True,
        )

    print(f"  ✅ {total_created} relacionamentos MENTIONS criados")
    return total_created
