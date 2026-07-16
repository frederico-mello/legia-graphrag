"""
Enriquecimento: Artigos - Extracao de artigos dos chunks.
"""

import gc
import logging

from .patterns import extract_artigos_from_text
from .progress import ProgressBar

logger = logging.getLogger(__name__)


def _check_and_count_chunks(driver):
    """Verifica se ha chunks e retorna a contagem.

    Retorna 0 e mostra mensagem se nao houver chunks.
    """
    with driver.session() as session:
        result = session.run(
            """
            MATCH (c:Chunk)
            WHERE c.content IS NOT NULL AND c.content <> ''
            RETURN count(c) AS count
            """
        )
        record = list(result)
        chunk_count = record[0]["count"] if record else 0

        if chunk_count == 0:
            print("  ⚠️  Nenhum chunk encontrado no banco. Pulando extracao de artigos.")
            print(
                "  💡 Execute migrate_opensearch_to_neo4j.py primeiro "
                "para criar os chunks."
            )
            return 0

        print(f"  📊 Encontrados {chunk_count} chunks com conteudo.")
        return chunk_count


def _fetch_chunk_batch(session, offset, batch_size):
    """Busca um batch de chunks com SKIP/LIMIT.

    Retorna lista de registros (cada um com chunk_id e content).
    """
    result = session.run(
        """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
        OPTIONAL MATCH (c)-[:BELONGS_TO]->(n:Norma)
        RETURN c.id AS chunk_id, c.content AS content, n.id_norma AS id_norma
        SKIP $offset
        LIMIT $batch_size
        """,
        offset=offset,
        batch_size=batch_size,
    )
    return [record for record in result]


def _extract_articles_from_batch(records, created_articles):
    """Extrai artigos de um batch de chunks.

    Args:
        records: Lista de registros com chunk_id e content.
        created_articles: Set acumulador de artigos unicos.

    Returns:
        Lista de tuplas (chunk_id, art_num) para criacao em batch.
    """
    batch_articles = []
    for r in records:
        chunk_id = r["chunk_id"]
        content = r["content"]
        id_norma = r.get("id_norma") or "unknown"
        if not content:
            continue
        artigos = extract_artigos_from_text(content)
        if not artigos:
            continue
        for art_num in artigos:
            created_articles.add((id_norma, art_num))
            batch_articles.append((chunk_id, id_norma, art_num))

    return batch_articles


def _create_articles_and_relationships(session, batch_articles):
    """Cria nos Artigo e relacionamentos HAS_ARTIGO via UNWIND.

    Args:
        session: Sessao Neo4j ativa.
        batch_articles: Lista de tuplas (chunk_id, art_num).

    Returns:
        Numero de relacionamentos criados (0 em caso de erro).
    """
    if not batch_articles:
        return 0

    try:
        pairs = [
            {"chunk_id": chunk_id, "id_norma": id_norma, "art_num": art_num}
            for chunk_id, id_norma, art_num in batch_articles
        ]
        session.run(
            """
            UNWIND $pairs AS pair
            MERGE (a:Artigo {id_norma: pair.id_norma, numero: pair.art_num})
            WITH a, pair
            MATCH (c:Chunk {id: pair.chunk_id})
            MERGE (c)-[:HAS_ARTIGO]->(a)
            """,
            pairs=pairs,
        )
        return len(batch_articles)
    except Exception as e:
        logger.debug("Erro no batch UNWIND de artigos: %s", e)
        return 0


def extract_articles_batch(driver):
    """
    Extrai artigos de todos os chunks em batch (versao otimizada com UNWIND).

    Usa batch_size=5000 para processamento eficiente e executa apenas
    UMA query Cypher por batch (MERGE de Artigos + MERGE de relacionamentos
    HAS_ARTIGO combinados em um unico UNWIND).
    """
    print("\n📝 Extraindo artigos dos chunks (versao otimizada, batch_size=5000)...")

    chunk_count = _check_and_count_chunks(driver)
    if chunk_count == 0:
        return 0

    batch_size = 5000
    offset = 0
    created_articles: set = set()
    created_rels = 0

    pbar = ProgressBar(
        total=chunk_count,
        description="Extraindo artigos dos chunks",
        unit="chunk",
    )

    with driver.session() as session:
        while True:
            records = _fetch_chunk_batch(session, offset, batch_size)
            if not records:
                break

            batch_articles = _extract_articles_from_batch(records, created_articles)
            created_rels += _create_articles_and_relationships(session, batch_articles)

            offset += batch_size
            pbar.update(
                len(records),
                status=f"Artigos: {len(created_articles)} | Rels: {created_rels}",
            )
            gc.collect()

    pbar.close()

    print(f"  📊 Artigos unicos criados: {len(created_articles)}")
    print(f"  ✅ {created_rels} relacionamentos HAS_ARTIGO criados")

    return len(created_articles)
