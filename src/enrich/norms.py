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


def _count_normas(session):
    """Conta o total de normas no grafo."""
    result = session.run(
        "MATCH (n:Norma) WHERE n.id_norma IS NOT NULL RETURN count(n) AS total"
    )
    return list(result)[0]["total"]


def _fetch_norma_texts(session, offset, batch_size):
    """Busca um batch de normas com ementa e full_text."""
    result = session.run(
        """
        MATCH (n:Norma)
        WHERE n.id_norma IS NOT NULL
        RETURN n.id_norma AS norma_id,
               n.ementa AS ementa,
               n.full_text AS full_text
        ORDER BY n.id_norma
        SKIP $offset
        LIMIT $batch_size
        """,
        offset=offset,
        batch_size=batch_size,
    )
    return list(result)


def _fetch_chunk_contents(session, batch_ids):
    """Busca conteudos dos chunks de um batch de normas."""
    result = session.run(
        """
        MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
        WHERE n.id_norma IN $batch_ids
        RETURN n.id_norma AS norma_id, collect(c.content) AS contents
        """,
        batch_ids=batch_ids,
    )
    return {row["norma_id"]: row["contents"] for row in result}


def _extract_refs_from_batch(records, chunks_map, stats):
    """Extrai referencias ALTERA, REVOGA, SUPERSEEDS de um batch de normas.

    Returns:
        Tuple de tres listas: (altera_pairs, revoga_pairs, superseeds_pairs).
    """
    altera_pairs = []
    revoga_pairs = []
    superseeds_pairs = []

    for record in records:
        norma_id = record["norma_id"]
        ementa = record.get("ementa", "") or ""
        full_text = record.get("full_text", "") or ""
        contents = chunks_map.get(norma_id, [])

        all_text = ementa + " " + full_text + " " + " ".join([t for t in contents if t])

        refs = extract_norma_references(all_text)

        stats["altera_refs_found"] += len(refs["altera"])
        stats["revoga_refs_found"] += len(refs["revoga"])
        stats["superseeds_refs_found"] += len(refs["superseeds"])

        for ref_id in refs["altera"]:
            altera_pairs.append((norma_id, ref_id))
        for ref_id in refs["revoga"]:
            revoga_pairs.append((norma_id, ref_id))
        for ref_id in refs["superseeds"]:
            superseeds_pairs.append((norma_id, ref_id))

    return altera_pairs, revoga_pairs, superseeds_pairs


def _create_batch_rels(session, stats):
    """Cria relacionamentos em sub-batches para um tipo.

    Args:
        session: Sessao Neo4j.
        pairs: Lista de tuplas (norma_id, ref_id).
        rel_type: Tipo do relacionamento.
        weight: Peso do relacionamento.
        stats: Dict de estatisticas.
        stats_key: Chave em stats para acumular criados.
    """

    def _do_create(pairs, rel_type, weight, stats_key):
        max_per_rel = 100
        for i in range(0, len(pairs), max_per_rel):
            stats[stats_key] += _batch_create_relationships(
                session,
                rel_type,
                pairs[i : i + max_per_rel],
                weight,
            )

    return _do_create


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

    batch_size = 10
    offset = 0

    with driver.session() as session:
        total_normas = _count_normas(session)

    pbar = ProgressBar(
        total=total_normas,
        description="Criando rels Norma-Norma",
        unit="norma",
    )

    with driver.session() as session:
        create_rels = _create_batch_rels(session, stats)

        while True:
            records = _fetch_norma_texts(session, offset, batch_size)
            if not records:
                break

            batch_ids = [r["norma_id"] for r in records]
            chunks_map = _fetch_chunk_contents(session, batch_ids)

            altera_pairs, revoga_pairs, superseeds_pairs = _extract_refs_from_batch(
                records, chunks_map, stats
            )

            create_rels(altera_pairs, "ALTERA", RELATION_WEIGHTS["ALTERA"], "altera")
            create_rels(revoga_pairs, "REVOGA", RELATION_WEIGHTS["REVOGA"], "revoga")
            create_rels(
                superseeds_pairs,
                "SUPERSEEDS",
                RELATION_WEIGHTS["SUPERSEEDS"],
                "superseeds",
            )

            offset += batch_size
            pbar.update(
                len(records),
                status=f"ALTERA:{stats['altera']} "
                f"REVOGA:{stats['revoga']} "
                f"SUP:{stats['superseeds']}",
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
