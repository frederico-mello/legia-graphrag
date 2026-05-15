"""
Enriquecimento: Artigos - Extracao de artigos dos chunks.
"""

import gc
import logging

from .patterns import extract_artigos_from_text
from .progress import ProgressBar

logger = logging.getLogger(__name__)


def extract_articles_batch(driver):
    """
    Extrai artigos de todos os chunks em batch (versao otimizada com UNWIND).

    Usa batch_size=5000 para processamento eficiente e executa apenas
    UMA query Cypher por batch (MERGE de Artigos + MERGE de relacionamentos
    HAS_ARTIGO combinados em um unico UNWIND).
    """
    print("\n📝 Extraindo artigos dos chunks (versao otimizada, batch_size=5000)...")

    # Verifica se ha chunks primeiro
    with driver.session() as session:
        check_query = """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
        RETURN count(c) AS count
        """
        result = session.run(check_query)
        record = list(result)
        chunk_count = record[0]["count"] if record else 0

        if chunk_count == 0:
            print("  ⚠️  Nenhum chunk encontrado no banco. Pulando extracao de artigos.")
            print(
                "  💡 Execute migrate_opensearch_to_neo4j.py primeiro para criar "
                "os chunks."
            )
            return 0

        print(f"  📊 Encontrados {chunk_count} chunks com conteudo.")

    batch_size = 5000  # Aumentado para reduzir overhead de comunicação com Neo4j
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
            # 1. Buscar batch de chunks (sem ORDER BY - sem indice)
            query = """
            MATCH (c:Chunk)
            WHERE c.content IS NOT NULL AND c.content <> ''
            RETURN c.id AS chunk_id, c.content AS content
            SKIP $offset
            LIMIT $batch_size
            """

            result = session.run(query, offset=offset, batch_size=batch_size)
            records = []
            for record in result:
                records.append(record)

            if not records:
                break

            # 2. Coletar TODOS os artigos do batch (em memoria)
            #    Lista de tuplas: (chunk_id, art_num)
            chunk_ids = [r["chunk_id"] for r in records]
            contents = {r["chunk_id"]: r["content"] for r in records}

            batch_articles: list = []
            for chunk_id in chunk_ids:
                content = contents.get(chunk_id)
                if content:
                    artigos = extract_artigos_from_text(content)
                    if artigos:
                        for art_num in artigos:
                            created_articles.add(art_num)
                            batch_articles.append((chunk_id, art_num))

            # 3. Executar UMA unica query por batch com UNWIND
            #    MERGE de Artigos + MATCH indexado no Chunk + MERGE HAS_ARTIGO
            if batch_articles:
                try:
                    session.run(
                        """
                        UNWIND $pairs AS pair
                        MERGE (a:Artigo {numero: pair.art_num})
                        WITH a, pair
                        MATCH (c:Chunk {id: pair.chunk_id})
                        MERGE (c)-[:HAS_ARTIGO]->(a)
                    """,
                        pairs=[
                            {"chunk_id": chunk_id, "art_num": art_num}
                            for chunk_id, art_num in batch_articles
                        ],
                    )
                    created_rels += len(batch_articles)
                except Exception as e:
                    logger.debug("Erro no batch UNWIND de artigos: %s", e)

            offset += batch_size

            # Atualiza barra de progresso
            pbar.update(
                len(records),
                status=f"Artigos: {len(created_articles)} | Rels: {created_rels}",
            )

            gc.collect()

    pbar.close()

    print(f"  📊 Artigos unicos criados: {len(created_articles)}")
    print(f"  ✅ {created_rels} relacionamentos HAS_ARTIGO criados")

    return len(created_articles)
