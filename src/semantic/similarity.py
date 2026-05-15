"""
Relacionamentos SIMILAR_TO (Chunk -> Chunk) via indice vetorial do Neo4j.

Usa o indice vetorial 'legia' (ja existente nos Chunks) via
db.index.vector.queryNodes() para encontrar vizinhos proximos,
evitando regenerar embeddings. Apenas relacionamentos com
similaridade >= threshold sao criados.
"""

import logging

from src.constants import RELATION_WEIGHTS

logger = logging.getLogger(__name__)

WEIGHT_SIMILAR_TO = RELATION_WEIGHTS.get("SIMILAR_TO", 0.6)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """
    Calcula similaridade de cosseno entre dois vetores.

    Mantida para compatibilidade com codigo existente.
    A nova implementacao de SIMILAR_TO usa o indice vetorial do Neo4j,
    mas esta funcao permanece disponivel para uso direto.

    Args:
        a: Vetor embedding
        b: Vetor embedding

    Returns:
        Similaridade de cosseno (0.0 a 1.0)
    """
    if not a or not b or len(a) != len(b):
        return 0.0

    dot_product = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot_product / (norm_a * norm_b)


# Configuracoes padrao para SIMILAR_TO
DEFAULT_SIMILARITY_THRESHOLD = 0.8
DEFAULT_MAX_SIMILAR_PAIRS = 10000
DEFAULT_NEIGHBORS_K = 10  # Quantos vizinhos buscar por chunk
DEFAULT_CHUNK_BATCH_SIZE = 100  # Quantos chunks processar por batch

# Alias para compatibilidade com codigo existente (semantic/cli.py)
DEFAULT_EMBEDDING_BATCH_SIZE = DEFAULT_CHUNK_BATCH_SIZE


def create_similar_to_relationships(
    driver,
    embedder=None,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    max_pairs: int = DEFAULT_MAX_SIMILAR_PAIRS,
    batch_size: int = DEFAULT_CHUNK_BATCH_SIZE,
    neighbors_k: int = DEFAULT_NEIGHBORS_K,
    vector_index_name: str = "legia",
) -> int:
    """
    Cria relacionamentos SIMILAR_TO entre chunks usando indice vetorial.

    Diferentemente da versao anterior (que carregava todos os chunks,
    regenerava embeddings e calculava similaridade O(n^2)), esta versao:
    1. Consulta o indice vetorial 'legia' (db.index.vector.queryNodes)
       usando o proprio embedding de cada chunk como query vector
    2. Cria SIMILAR_TO apenas entre vizinhos com score >= threshold
    3. Eficiencia: O(n * k) em vez de O(n^2)

    Args:
        driver: Driver do Neo4j
        embedder: NAO USADO (mantido para compatibilidade).
                  Embeddings sao lidos diretamente do indice vetorial.
        threshold: Limiar minimo de similaridade (0.0 a 1.0)
        max_pairs: Numero maximo de pares SIMILAR_TO a criar
        batch_size: Quantos chunks processar por batch
        neighbors_k: Quantos vizinhos buscar por chunk (top_k)
        vector_index_name: Nome do indice vetorial (default: 'legia')

    Returns:
        Numero de relacionamentos criados
    """
    # Ignora embedder passado - usamos o indice vetorial do Neo4j
    _ = embedder

    print(
        "\n🔄 Criando relacionamentos SIMILAR_TO (Chunk → Chunk) via indice vetorial..."
    )
    print(f"  📊 Threshold de similaridade: {threshold}")
    print(f"  🔍 Vizinhos por chunk: {neighbors_k}")
    print(f"  📦 Batch size: {batch_size}")
    print(f"  🏷️  Indice vetorial: {vector_index_name}")

    total_created = 0
    processed_chunks = 0

    with driver.session() as session:
        # Verifica relacionamentos existentes
        try:
            result = session.run("MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS count")
            existing = list(result)
            existing_count = existing[0]["count"] if existing else 0
            print(f"  [INFO]  Relacionamentos SIMILAR_TO existentes: {existing_count}")
        except Exception:
            existing_count = 0

        # Conta total de chunks com embedding
        count_query = """
        MATCH (c:Chunk)
        WHERE c.embedding IS NOT NULL
        RETURN count(c) AS total
        """
        result = session.run(count_query)
        total_chunks = result.single()["total"]
        print(f"  🔍 Chunks com embedding: {total_chunks}")

        if total_chunks < 2:
            print("  ⚠️ Necessario pelo menos 2 chunks com embedding")
            return 0

        # Processa chunks em batches
        offset = 0
        exceeded_limit = False

        while offset < total_chunks and not exceeded_limit:
            # Busca batch de chunks com seus embeddings
            chunks_query = """
            MATCH (c:Chunk)
            WHERE c.embedding IS NOT NULL
            RETURN c.id AS chunk_id, c.embedding AS embedding
            ORDER BY c.id
            SKIP $offset
            LIMIT $limit
            """
            result = session.run(chunks_query, offset=offset, limit=batch_size)
            batch = [(r["chunk_id"], r["embedding"]) for r in result]

            if not batch:
                break

            for chunk_id, embedding in batch:
                if exceeded_limit:
                    break

                if embedding is None:
                    continue

                # Usa db.index.vector.queryNodes para encontrar vizinhos.
                # IMPORTANTE: Usamos driver.execute_query() em vez de
                # session.run() porque o driver Python do Neo4j requer
                # a interface execute_query para passar corretamente
                # o parametro query_vector (lista de floats) para o
                # procedimento db.index.vector.queryNodes.
                # Ref: neo4j_graphrag.retrievers.vector.VectorRetriever
                try:
                    neighbors_result, _, _ = driver.execute_query(
                        """
                        CALL db.index.vector.queryNodes(
                            $vector_index_name, $top_k, $query_vector
                        )
                        YIELD node, score
                        WHERE node.id <> $chunk_id AND score >= $threshold
                        RETURN node.id AS neighbor_id, score
                        ORDER BY score DESC
                        """,
                        vector_index_name=vector_index_name,
                        top_k=neighbors_k,
                        query_vector=embedding,
                        chunk_id=chunk_id,
                        threshold=threshold,
                        database_="neo4j",
                    )

                    for neighbor in neighbors_result:
                        neighbor_id = neighbor["neighbor_id"]
                        score = neighbor["score"]

                        # Cria SIMILAR_TO bidirecional (apenas uma direcao)
                        try:
                            session.run(
                                """
                                MATCH (c1:Chunk {id: $id1})
                                MATCH (c2:Chunk {id: $id2})
                                MERGE (c1)-[r:SIMILAR_TO]->(c2)
                                SET r.weight = $weight
                                SET r.similarity = $sim
                                """,
                                id1=chunk_id,
                                id2=neighbor_id,
                                weight=WEIGHT_SIMILAR_TO,
                                sim=float(score),
                            )
                            total_created += 1

                            if total_created >= max_pairs:
                                exceeded_limit = True
                                break
                        except Exception as e:
                            logger.debug(
                                "Erro ao criar SIMILAR_TO entre %s e %s: %s",
                                chunk_id,
                                neighbor_id,
                                e,
                            )

                except Exception as e:
                    logger.debug(
                        "Erro ao consultar indice vetorial para chunk %s: %s",
                        chunk_id,
                        e,
                    )

                processed_chunks += 1

            offset += batch_size

            if processed_chunks % 500 == 0 or offset >= total_chunks:
                print(
                    f"  ⏳ Processados {processed_chunks}/{total_chunks} chunks, "
                    f"{total_created} relacionamentos"
                )

        if exceeded_limit:
            print(f"  ⚠️ Limite de {max_pairs} relacionamentos atingido")

    print(f"  ✅ {total_created} relacionamentos SIMILAR_TO criados")
    return total_created
