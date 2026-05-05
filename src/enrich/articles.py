"""
Enriquecimento: Artigos - Extracao de artigos dos chunks.
"""

import gc
from neo4j import GraphDatabase

from .patterns import extract_artigos_from_text
from .progress import ProgressBar


def extract_articles_batch(driver):
    """
    Extrai artigos de todos os chunks em batch (versao otimizada).

    Usa batch_size=50 para processamento eficiente.
    Corrigido para usar a propriedade 'c.content' (padrao do
    migrate_opensearch_to_neo4j.py).
    """
    print("\n📝 Extraindo artigos dos chunks (versao otimizada, batch_size=50)...")

    # Verifica se ha chunks primeiro
    with driver.session() as session:
        check_query = """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
        RETURN count(c) AS count
        """
        result = session.run(check_query)
        record = list(result)
        chunk_count = record[0]['count'] if record else 0

        if chunk_count == 0:
            print("  ⚠️  Nenhum chunk encontrado no banco. Pulando extracao de artigos.")
            print("  💡 Execute migrate_opensearch_to_neo4j.py primeiro para criar os chunks.")
            return 0

        print(f"  📊 Encontrados {chunk_count} chunks com conteudo.")

    batch_size = 50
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
            query = """
            MATCH (c:Chunk)
            WHERE c.content IS NOT NULL AND c.content <> ''
            RETURN c.id AS chunk_id, c.content AS content
            SKIP $offset
            LIMIT $batch_size
            """

            result = session.run(query, offset=offset, batch_size=batch_size)
            records = list(result)

            if not records:
                break

            for record in records:
                chunk_id = record['chunk_id']
                content = record['content']

                if content:
                    artigos = extract_artigos_from_text(content)
                    if artigos:
                        for art_num in artigos:
                            created_articles.add(art_num)

                            # Cria Artigo (MERGE evita duplicatas)
                            try:
                                session.run(
                                    'MERGE (a:Artigo {numero: $num})',
                                    num=art_num
                                )
                            except Exception:
                                pass

                            # Cria relacionamento HAS_ARTIGO
                            try:
                                session.run("""
                                    MATCH (a:Artigo {numero: $num})
                                    MATCH (c:Chunk {id: $chunk_id})
                                    MERGE (c)-[:HAS_ARTIGO]->(a)
                                """, num=art_num, chunk_id=chunk_id)
                                created_rels += 1
                            except Exception:
                                pass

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
