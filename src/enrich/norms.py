"""
Enriquecimento: Normas e relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS).
"""

import logging

from src.constants import RELATION_WEIGHTS

from .patterns import extract_norma_references
from .progress import ProgressBar

logger = logging.getLogger(__name__)


def enrich_normas(driver):
    """
    Verifica e relata normas ja existentes no grafo.

    As normas ja foram criadas pelo migrate_opensearch_to_neo4j.py.
    """
    print("\n⚖️  Verificando nos Norma existentes no grafo...")

    with driver.session() as session:
        query = """
        MATCH (n:Norma)
        WHERE n.id_norma IS NOT NULL
        RETURN count(n) AS total
        """
        result = session.run(query)
        records = list(result)
        count = records[0]["total"] if records else 0

        print(f"  ✅ {count} normas encontradas no grafo")
        return count


def _batch_create_relationships(session, rel_type, pairs, weight):
    """
    Cria relacionamentos em batch usando UNWIND.

    Args:
        session: Sessao Neo4j ativa.
        rel_type: Tipo do relacionamento (ALTERA, REVOGA, SUPERSEEDS).
        pairs: Lista de tuplas (norma_id, ref_id).
        weight: Peso do relacionamento.

    Returns:
        Numero de relacionamentos criados.
    """
    if not pairs:
        return 0

    # Deduplica pares para evitar operacoes redundantes
    # dict.fromkeys() preserva ordem de insercao (Python 3.7+) e e mais rapido que list(set())
    unique_pairs = list(dict.fromkeys(pairs))

    try:
        result = session.run(
            f"""
            UNWIND $pairs AS pair
            MATCH (n1:Norma {{id_norma: pair.norma_id}})
            MERGE (n2:Norma {{id_norma: pair.ref_id}})
            MERGE (n1)-[r:{rel_type}]->(n2)
            SET r.weight = $weight
            RETURN count(r) AS created
        """,
            pairs=[{"norma_id": nid, "ref_id": rid} for nid, rid in unique_pairs],
            weight=weight,
        )

        record = list(result)
        return record[0]["created"] if record else len(unique_pairs)
    except Exception as e:
        logger.debug("Erro no batch UNWIND %s: %s", rel_type, e)
        return 0


def create_norma_norma_relationships(driver):
    """
    Cria relacionamentos ALTERA, REVOGA e SUPERSEEDS entre normas.

    Versao otimizada com UNWIND:
    - Busca textos e referencias no mesmo batch (sem N+1 interno).
    - Acumula todas as referencias do batch e cria relacionamentos
      com apenas 3 queries UNWIND por batch (uma por tipo).
    """
    print("\n🔗 Criando relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS)...")

    stats = {
        "altera": 0,
        "revoga": 0,
        "superseeds": 0,
        "altera_refs_found": 0,
        "revoga_refs_found": 0,
        "superseeds_refs_found": 0,
    }

    batch_size = 50
    offset = 0

    # Conta o total de normas para a barra de progresso
    with driver.session() as session:
        count_result = session.run(
            "MATCH (n:Norma) WHERE n.id_norma IS NOT NULL RETURN count(n) AS total"
        )
        total_normas = list(count_result)[0]["total"]

    pbar = ProgressBar(
        total=total_normas,
        description="Criando rels Norma-Norma",
        unit="norma",
    )

    with driver.session() as session:
        while True:
            # 1. Buscar normas COM textos em uma unica query (sem N+1 interno)
            query = """
            MATCH (n:Norma)
            WHERE n.id_norma IS NOT NULL
            OPTIONAL MATCH (c:Chunk)-[:BELONGS_TO]->(n)
            WITH n, collect(c.content) AS chunks_contents
            RETURN n.id_norma AS norma_id,
                   n.ementa AS ementa,
                   n.full_text AS full_text,
                   chunks_contents AS contents
            ORDER BY n.id_norma
            SKIP $offset
            LIMIT $batch_size
            """

            result = session.run(query, offset=offset, batch_size=batch_size)
            records = list(result)

            if not records:
                break

            # 2. Extrair referencias de todas as normas do batch
            altera_pairs: list = []
            revoga_pairs: list = []
            superseeds_pairs: list = []

            for record in records:
                norma_id = record["norma_id"]
                ementa = record.get("ementa", "") or ""
                full_text = record.get("full_text", "") or ""
                contents = record.get("contents", []) or []

                # Combina ementa + full_text + conteudos dos chunks
                all_text = (
                    ementa
                    + " "
                    + full_text
                    + " "
                    + " ".join([t for t in contents if t])
                )

                refs = extract_norma_references(all_text)

                stats["altera_refs_found"] += len(refs["altera"])
                stats["revoga_refs_found"] += len(refs["revoga"])
                stats["superseeds_refs_found"] += len(refs["superseeds"])

                # Acumula pares para batch insert
                for ref_id in refs["altera"]:
                    altera_pairs.append((norma_id, ref_id))
                for ref_id in refs["revoga"]:
                    revoga_pairs.append((norma_id, ref_id))
                for ref_id in refs["superseeds"]:
                    superseeds_pairs.append((norma_id, ref_id))

            # 3. Criar TODOS os relacionamentos do batch com 3 queries UNWIND
            stats["altera"] += _batch_create_relationships(
                session, "ALTERA", altera_pairs, RELATION_WEIGHTS["ALTERA"]
            )
            stats["revoga"] += _batch_create_relationships(
                session, "REVOGA", revoga_pairs, RELATION_WEIGHTS["REVOGA"]
            )
            stats["superseeds"] += _batch_create_relationships(
                session, "SUPERSEEDS", superseeds_pairs, RELATION_WEIGHTS["SUPERSEEDS"]
            )

            offset += batch_size

            # Atualiza barra de progresso
            pbar.update(
                len(records),
                status=f"ALTERA:{stats['altera']} REVOGA:{stats['revoga']} SUP:{stats['superseeds']}",
            )

    pbar.close()

    print("\n  📊 Estatisticas de referencias encontradas:")
    print(f"     - ALTERA: {stats['altera_refs_found']} referencias")
    print(f"     - REVOGA: {stats['revoga_refs_found']} referencias")
    print(f"     - SUPERSEEDS: {stats['superseeds_refs_found']} referencias")
    print("\n  ✅ Relacionamentos criados:")
    print(f"     - ALTERA: {stats['altera']}")
    print(f"     - REVOGA: {stats['revoga']}")
    print(f"     - SUPERSEEDS: {stats['superseeds']}")

    return stats
