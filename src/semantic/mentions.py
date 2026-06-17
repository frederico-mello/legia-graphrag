"""
Relacionamentos MENTIONS (Norma -> Conceito).

Uma Norma "mentions" um Conceito quando o texto da norma menciona
o nome ou definicao do conceito.
"""

import logging

from src.constants import RELATION_WEIGHTS

logger = logging.getLogger(__name__)

WEIGHT_MENTIONS = RELATION_WEIGHTS.get("MENTIONS", 0.5)


def _load_mentions_metadata(driver):
    """Carrega metadados iniciais: contagens e listas de conceitos e normas.

    Args:
        driver: Driver do Neo4j.

    Returns:
        (conceitos, normas) ou ([], []) se nao houver conceitos.
    """
    with driver.session() as session:
        try:
            result = session.run("MATCH ()-[r:MENTIONS]->() RETURN count(r) AS count")
            existing = list(result)
            existing_count = existing[0]["count"] if existing else 0
            print(f"  [INFO]  Relacionamentos MENTIONS existentes: {existing_count}")
        except Exception:
            pass

        result = session.run("MATCH (c:Conceito) RETURN c.nome AS nome")
        conceitos = [r["nome"] for r in result]
        print(f"  🔍 Encontrados {len(conceitos)} conceitos")

        if not conceitos:
            return [], []

        result = session.run(
            "MATCH (n:Norma) RETURN n.id_norma AS norma_id, n.ementa AS ementa"
        )
        normas = [(r["norma_id"], r["ementa"]) for r in result]
        print(f"  🔍 Processando {len(normas)} normas...")

    return conceitos, normas


def _detect_conceitos_in_norma(session, norma_id, conceitos):
    """Varre chunks de uma norma e detecta conceitos mencionados.

    Para no primeiro match de cada conceito (evita duplicatas).
    Limita a 500 chunks por norma para evitar explosao de memoria.

    Args:
        session: Sessao Neo4j.
        norma_id: ID da norma.
        conceitos: Lista de nomes de conceitos a buscar.

    Returns:
        Lista de tuplas (norma_id, conceito, weight).
    """
    rels = []
    try:
        chunks_result = session.run(
            """
            MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
            WHERE n.id_norma = $norma_id
            RETURN c.content AS content
            LIMIT 500
            """,
            norma_id=norma_id,
        )

        conceitos_pendentes = set(conceitos)
        for r in chunks_result:
            content = r["content"]
            if not content or not conceitos_pendentes:
                continue
            content_lower = content.lower()
            encontrados = [c for c in conceitos_pendentes if c.lower() in content_lower]
            for conceito in encontrados:
                conceitos_pendentes.discard(conceito)
                rels.append((norma_id, conceito, WEIGHT_MENTIONS))
    except Exception as e:
        logger.debug("Erro ao processar norma %s: %s", norma_id, e)

    return rels


def _insert_mentions_batch(session, batch_rels):
    """Insere relacionamentos MENTIONS em lote, com fallback um-a-um.

    Args:
        session: Sessao Neo4j.
        batch_rels: Lista de tuplas (norma_id, conceito, weight).

    Returns:
        Numero de relacionamentos criados.
    """
    if not batch_rels:
        return 0

    created = 0
    try:
        session.run(
            """
            UNWIND $pairs AS pair
            MATCH (n:Norma {id_norma: pair.norma})
            MATCH (c:Conceito {nome: pair.conceito})
            MERGE (n)-[r:MENTIONS]->(c)
            SET r.weight = pair.weight
            """,
            pairs=[{"norma": n, "conceito": c, "weight": w} for n, c, w in batch_rels],
        )
        created = len(batch_rels)
    except Exception as e:
        logger.exception("Erro ao inserir batch MENTIONS: %s", e)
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
                created += 1
            except Exception as e2:
                logger.debug(
                    "Fallback MENTIONS falhou norma %s, conceito %s: %s",
                    norma_id,
                    conceito,
                    e2,
                )

    return created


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

    conceitos, normas = _load_mentions_metadata(driver)

    if not conceitos:
        print("  ⚠️ Nenhum conceito encontrado. Execute create_conceitos.py primeiro.")
        return 0

    for batch_start in range(0, len(normas), BATCH_SIZE):
        batch_normas = normas[batch_start : batch_start + BATCH_SIZE]
        batch_rels = []

        with driver.session() as session:
            for norma_id, _ementa in batch_normas:
                found = _detect_conceitos_in_norma(session, norma_id, conceitos)
                batch_rels.extend(found)

            total_created += _insert_mentions_batch(session, batch_rels)

        print(
            f"  ⏳ Processadas {min(batch_start + BATCH_SIZE, len(normas))}/{len(normas)} normas, "
            f"{total_created} relacionamentos\033[K",
            end="\r",
            flush=True,
        )

    print(f"  ✅ {total_created} relacionamentos MENTIONS criados")
    return total_created
