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

    batch_size = 10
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
            # 1. Buscar apenas IDs e textos leves das normas (sem chunks),
            #    usando ORDER BY + SKIP/LIMIT sobre dados leves.
            #    NOTA: Separar a busca de chunks evita que o Neo4j
            #    materialize TODOS os chunks de TODAS as normas em memoria
            #    antes de aplicar SKIP/LIMIT (causa do MemoryPoolOutOfMemory).
            query_normas = """
            MATCH (n:Norma)
            WHERE n.id_norma IS NOT NULL
            RETURN n.id_norma AS norma_id,
                   n.ementa AS ementa,
                   n.full_text AS full_text
            ORDER BY n.id_norma
            SKIP $offset
            LIMIT $batch_size
            """

            result = session.run(query_normas, offset=offset, batch_size=batch_size)
            records = list(result)

            if not records:
                break

            # Coleta IDs do batch para buscar chunks em uma unica query
            batch_ids = [r["norma_id"] for r in records]

            # 2. Buscar chunks APENAS das normas deste batch (evita memory blow-up)
            query_chunks = """
            MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
            WHERE n.id_norma IN $batch_ids
            RETURN n.id_norma AS norma_id, collect(c.content) AS contents
            """
            chunks_result = session.run(query_chunks, batch_ids=batch_ids)
            chunks_map = {row["norma_id"]: row["contents"] for row in chunks_result}

            # 3. Extrair referencias de todas as normas do batch
            altera_pairs: list = []
            revoga_pairs: list = []
            superseeds_pairs: list = []

            for record in records:
                norma_id = record["norma_id"]
                ementa = record.get("ementa", "") or ""
                full_text = record.get("full_text", "") or ""
                contents = chunks_map.get(norma_id, [])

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

            # 4. Criar relacionamentos do batch com queries UNWIND
            # Limita tamanho do batch para evitar estouro de memoria
            max_pairs_per_rel = 100
            for i in range(0, len(altera_pairs), max_pairs_per_rel):
                stats["altera"] += _batch_create_relationships(
                    session,
                    "ALTERA",
                    altera_pairs[i : i + max_pairs_per_rel],
                    RELATION_WEIGHTS["ALTERA"],
                )
            for i in range(0, len(revoga_pairs), max_pairs_per_rel):
                stats["revoga"] += _batch_create_relationships(
                    session,
                    "REVOGA",
                    revoga_pairs[i : i + max_pairs_per_rel],
                    RELATION_WEIGHTS["REVOGA"],
                )
            for i in range(0, len(superseeds_pairs), max_pairs_per_rel):
                stats["superseeds"] += _batch_create_relationships(
                    session,
                    "SUPERSEEDS",
                    superseeds_pairs[i : i + max_pairs_per_rel],
                    RELATION_WEIGHTS["SUPERSEEDS"],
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
