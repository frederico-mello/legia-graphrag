"""
Enriquecimento: Normas e relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS).
"""

import logging
from neo4j import GraphDatabase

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
        count = records[0]['total'] if records else 0

        print(f"  ✅ {count} normas encontradas no grafo")
        return count


def create_norma_norma_relationships(driver):
    """
    Cria relacionamentos ALTERA, REVOGA e SUPERSEEDS entre normas.

    Percorre todos os nos Norma e extrai referencias a outras normas
    do texto completo (ementa + full_text + conteudo dos chunks) e cria
    os relacionamentos apropriados.
    """
    print("\n🔗 Criando relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS)...")

    stats = {
        'altera': 0,
        'revoga': 0,
        'superseeds': 0,
        'altera_refs_found': 0,
        'revoga_refs_found': 0,
        'superseeds_refs_found': 0,
    }

    batch_size = 50
    offset = 0

    # Conta o total de normas para a barra de progresso
    with driver.session() as session:
        count_result = session.run(
            "MATCH (n:Norma) WHERE n.id_norma IS NOT NULL RETURN count(n) AS total"
        )
        total_normas = list(count_result)[0]['total']

    pbar = ProgressBar(
        total=total_normas,
        description="Criando rels Norma-Norma",
        unit="norma",
    )

    with driver.session() as session:
        while True:
            query = """
            MATCH (n:Norma)
            WHERE n.id_norma IS NOT NULL
            RETURN n.id_norma AS norma_id
            SKIP $offset
            LIMIT $batch_size
            """

            result = session.run(query, offset=offset, batch_size=batch_size)
            records = list(result)

            if not records:
                break

            for record in records:
                norma_id = record['norma_id']

                # Busca o texto completo da norma para analise
                text_query = """
                MATCH (n:Norma {id_norma: $norma_id})
                OPTIONAL MATCH (c:Chunk)-[:BELONGS_TO]->(n)
                WITH n, collect(c.content) AS chunks_contents
                RETURN n.id_norma AS norma_id,
                       n.ementa AS ementa,
                       n.full_text AS full_text,
                       chunks_contents AS contents
                """

                text_result = session.run(text_query, norma_id=norma_id)
                text_record = list(text_result)

                if not text_record:
                    continue

                text_data = text_record[0]
                ementa = text_data.get('ementa', '') or ''
                full_text = text_data.get('full_text', '') or ''
                contents = text_data.get('contents', []) or []

                # Combina ementa + full_text + conteudos dos chunks para analise
                all_text = (
                    ementa + ' ' + full_text + ' ' +
                    ' '.join([t for t in contents if t])
                )

                refs = extract_norma_references(all_text)

                stats['altera_refs_found'] += len(refs['altera'])
                stats['revoga_refs_found'] += len(refs['revoga'])
                stats['superseeds_refs_found'] += len(refs['superseeds'])

                # Cria relacionamentos ALTERA
                for ref_id in refs['altera']:
                    try:
                        session.run("""
                            MATCH (n1:Norma {id_norma: $norma_id})
                            MERGE (n2:Norma {id_norma: $ref_id})
                            MERGE (n1)-[r:ALTERA]->(n2)
                            SET r.weight = $weight
                        """, norma_id=norma_id, ref_id=ref_id,
                           weight=RELATION_WEIGHTS['ALTERA'])
                        stats['altera'] += 1
                    except Exception as e:
                        logger.debug("Erro ao criar ALTERA: %s", e)

                # Cria relacionamentos REVOGA
                for ref_id in refs['revoga']:
                    try:
                        session.run("""
                            MATCH (n1:Norma {id_norma: $norma_id})
                            MERGE (n2:Norma {id_norma: $ref_id})
                            MERGE (n1)-[r:REVOGA]->(n2)
                            SET r.weight = $weight
                        """, norma_id=norma_id, ref_id=ref_id,
                           weight=RELATION_WEIGHTS['REVOGA'])
                        stats['revoga'] += 1
                    except Exception as e:
                        logger.debug("Erro ao criar REVOGA: %s", e)

                # Cria relacionamentos SUPERSEEDS
                for ref_id in refs['superseeds']:
                    try:
                        session.run("""
                            MATCH (n1:Norma {id_norma: $norma_id})
                            MERGE (n2:Norma {id_norma: $ref_id})
                            MERGE (n1)-[r:SUPERSEEDS]->(n2)
                            SET r.weight = $weight
                        """, norma_id=norma_id, ref_id=ref_id,
                           weight=RELATION_WEIGHTS['SUPERSEEDS'])
                        stats['superseeds'] += 1
                    except Exception as e:
                        logger.debug("Erro ao criar SUPERSEEDS: %s", e)

            offset += batch_size

            # Atualiza barra de progresso
            pbar.update(
                len(records),
                status=f"ALTERA:{stats['altera']} REVOGA:{stats['revoga']} SUP:{stats['superseeds']}",
            )

    pbar.close()

    print(f"\n  📊 Estatisticas de referencias encontradas:")
    print(f"     - ALTERA: {stats['altera_refs_found']} referencias")
    print(f"     - REVOGA: {stats['revoga_refs_found']} referencias")
    print(f"     - SUPERSEEDS: {stats['superseeds_refs_found']} referencias")
    print(f"\n  ✅ Relacionamentos criados:")
    print(f"     - ALTERA: {stats['altera']}")
    print(f"     - REVOGA: {stats['revoga']}")
    print(f"     - SUPERSEEDS: {stats['superseeds']}")

    return stats
