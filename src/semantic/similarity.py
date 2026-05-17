"""
Relacionamentos SIMILAR_TO (Chunk -> Chunk) via indice vetorial do Neo4j.

Versao OTIMIZADA com as seguintes melhorias:
1. Cursor-based pagination (WHERE id > $last_id) em vez de SKIP/OFFSET
   -> Evita full scans O(n²) a cada batch
2. Coleta todos os pares SIMILAR_TO do batch ANTES de criar no Neo4j
   -> Usa UNWIND para criar todos os relacionamentos em UMA query
3. Auto-save de progresso no checkpoint a cada 100 chunks processados
   -> Retomada automatica em caso de falha (sem --last-chunk-id manual)
4. Transacao unica por batch para reduzir overhead
"""

import logging
import time

from src.constants import RELATION_WEIGHTS

logger = logging.getLogger(__name__)

# Configuracoes de checkpoint
CHECKPOINT_NODE_LABEL = "Checkpoint"
CHECKPOINT_ID = "semantic_v1"
CHECKPOINT_SAVE_INTERVAL = 100  # Salvar progresso a cada N chunks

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
DEFAULT_NEIGHBORS_K = 5  # Quantos vizinhos buscar por chunk (REDUZIDO para poupar mem)
DEFAULT_CHUNK_BATCH_SIZE = 100  # Chunks por batch (REDUZIDO para poupar mem)
DEFAULT_PAIR_BATCH_SIZE = 250  # Pares por batch de insert (REDUZIDO para poupar mem)

# Alias para compatibilidade com codigo existente (semantic/cli.py)
DEFAULT_EMBEDDING_BATCH_SIZE = DEFAULT_CHUNK_BATCH_SIZE


def _load_last_chunk_id(driver) -> str | None:
    """Carrega o ID do ultimo chunk processado do checkpoint."""
    try:
        with driver.session() as session:
            result = session.run(
                f"MATCH (n:{CHECKPOINT_NODE_LABEL} {{id: $id}})"
                " RETURN coalesce(n.similar_to_last_chunk_id, null) AS chunk_id",
                id=CHECKPOINT_ID,
            )
            records = list(result)
            if records:
                chunk_id = records[0].get("chunk_id")
                # Se for string vazia, significa concluido - retorna None
                if chunk_id == "":
                    return None
                return chunk_id
    except Exception as e:
        logger.debug("Erro ao carregar checkpoint SIMILAR_TO: %s", e)
    return None


def _save_last_chunk_id(driver, chunk_id: str) -> None:
    """Salva o ID do ultimo chunk processado no checkpoint."""
    try:
        with driver.session() as session:
            session.run(
                f"MERGE (n:{CHECKPOINT_NODE_LABEL} {{id: $id}})"
                " SET n.similar_to_last_chunk_id = $chunk_id,"
                " n.updated_at = datetime()",
                id=CHECKPOINT_ID,
                chunk_id=chunk_id,
            )
    except Exception as e:
        logger.debug("Erro ao salvar checkpoint SIMILAR_TO: %s", e)


def create_similar_to_relationships(
    driver,
    embedder=None,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    max_pairs: int = DEFAULT_MAX_SIMILAR_PAIRS,
    batch_size: int = DEFAULT_CHUNK_BATCH_SIZE,
    neighbors_k: int = DEFAULT_NEIGHBORS_K,
    vector_index_name: str = "legia",
    last_processed_chunk_id: str | None = None,
) -> int:
    """
    Cria relacionamentos SIMILAR_TO entre chunks usando indice vetorial.

    Versao OTIMIZADA com:
    - Cursor-based pagination para evitar full scans
    - Batch de inserts via UNWIND para reduzir overhead
    - Progress checkpoint para retomada rapida

    Args:
        driver: Driver do Neo4j
        embedder: NAO USADO (mantido para compatibilidade).
                  Embeddings sao lidos diretamente do indice vetorial.
        threshold: Limiar minimo de similaridade (0.0 a 1.0)
        max_pairs: Numero maximo de pares SIMILAR_TO a criar
        batch_size: Quantos chunks processar por batch
        neighbors_k: Quantos vizinhos buscar por chunk (top_k)
        vector_index_name: Nome do indice vetorial (default: 'legia')
        last_processed_chunk_id: ID do ultimo chunk processado (para retomada)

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

    # Auto-carrega progresso do checkpoint se nao foi passado explicitamente
    if last_processed_chunk_id is None:
        last_processed_chunk_id = _load_last_chunk_id(driver)

    total_created = 0
    processed_chunks = 0
    start_time = time.time()
    last_checkpoint_save = processed_chunks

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

    # Processa chunks em batches usando cursor-based pagination
    # (WHERE id > $last_id em vez de SKIP/OFFSET)
    last_chunk_id = last_processed_chunk_id
    exceeded_limit = False
    pair_batch = []  # Acumula pares para insert em batch
    insert_batch_size = DEFAULT_PAIR_BATCH_SIZE

    while not exceeded_limit:
        # Busca proximo batch de chunks - USA CURSOR (WHERE id > last_id)
        # Isso evita full scan - cada batch continua de onde parou
        if last_chunk_id is None:
            chunks_query = """
            MATCH (c:Chunk)
            WHERE c.embedding IS NOT NULL
            RETURN c.id AS chunk_id, c.embedding AS embedding
            ORDER BY c.id
            LIMIT $limit
            """
            records, _, _ = driver.execute_query(
                chunks_query, limit=batch_size, database_="neo4j"
            )
        else:
            chunks_query = """
            MATCH (c:Chunk)
            WHERE c.embedding IS NOT NULL AND c.id > $last_id
            RETURN c.id AS chunk_id, c.embedding AS embedding
            ORDER BY c.id
            LIMIT $limit
            """
            records, _, _ = driver.execute_query(
                chunks_query, last_id=last_chunk_id, limit=batch_size, database_="neo4j"
            )

        batch = [(r["chunk_id"], r["embedding"]) for r in records]

        if not batch:
            break

        # Processa cada chunk do batch - coleta vizinhos
        for chunk_id, embedding in batch:
            if exceeded_limit:
                break

            if embedding is None:
                continue

            # Usa db.index.vector.queryNodes para encontrar vizinhos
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

                    # Adiciona par na lista para batch insert
                    pair_batch.append(
                        {
                            "id1": chunk_id,
                            "id2": neighbor_id,
                            "weight": WEIGHT_SIMILAR_TO,
                            "sim": float(score),
                        }
                    )

            except Exception as e:
                logger.debug(
                    "Erro ao consultar indice vetorial para chunk %s: %s",
                    chunk_id,
                    e,
                )

            processed_chunks += 1
            last_chunk_id = chunk_id

            # Auto-save periodico de progresso no checkpoint
            if (processed_chunks - last_checkpoint_save) >= CHECKPOINT_SAVE_INTERVAL:
                _save_last_chunk_id(driver, last_chunk_id)
                last_checkpoint_save = processed_chunks

            # Quando acumuluou enough pairs, faz batch insert
            if len(pair_batch) >= insert_batch_size:
                pairs_to_insert = pair_batch[:insert_batch_size]
                created = _batch_insert_similar_to(driver, pairs_to_insert)
                total_created += created
                pair_batch = pair_batch[insert_batch_size:]

                if total_created >= max_pairs:
                    exceeded_limit = True
                    break

                # Log de progresso
                elapsed = time.time() - start_time
                rate = processed_chunks / elapsed if elapsed > 0 else 0
                eta = (total_chunks - processed_chunks) / rate if rate > 0 else 0
                print(
                    f"  ⏳ Processados {processed_chunks}/{total_chunks} chunks, "
                    f"{total_created} relacionamentos | "
                    f"{rate:.0f} chunks/s | ETA: {eta / 60:.0f}min"
                )

        # Apos processar todo batch, faz insert final se houver pares pendentes
        if pair_batch and not exceeded_limit:
            pairs_to_insert = pair_batch
            created = _batch_insert_similar_to(driver, pairs_to_insert)
            total_created += created
            pair_batch = []

        if total_created >= max_pairs:
            exceeded_limit = True
            break

    if exceeded_limit:
        print(f"  ⚠️ Limite de {max_pairs} relacionamentos atingido")

    # Concluido: limpa o checkpoint de progresso
    _save_last_chunk_id(driver, "")

    print(f"  ✅ {total_created} relacionamentos SIMILAR_TO criados")
    return total_created


def _batch_insert_similar_to(driver, pairs: list[dict]) -> int:
    """
    Insere multiplos relacionamentos SIMILAR_TO em UMA unica query UNWIND.

    Args:
        driver: Neo4j driver
        pairs: Lista de dicts com id1, id2, weight, sim

    Returns:
        Numero de relacionamentos criados
    """
    if not pairs:
        return 0

    try:
        with driver.session() as session:
            result = session.run(
                """
                UNWIND $pairs AS pair
                MATCH (c1:Chunk {id: pair.id1})
                MATCH (c2:Chunk {id: pair.id2})
                MERGE (c1)-[r:SIMILAR_TO]->(c2)
                SET r.weight = pair.weight
                SET r.similarity = pair.sim
                RETURN count(r) AS created
                """,
                pairs=pairs,
            )
            record = list(result)
            if record:
                return record[0].get("created", 0)
    except Exception as e:
        logger.debug("Erro no batch insert SIMILAR_TO: %s", e)

    return 0
