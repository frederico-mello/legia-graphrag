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


def _get_initial_state(driver):
    """Obtem estado inicial: contagens de relacionamentos existentes e chunks.

    Returns:
        (existing_count, total_chunks) ou (0, 0) em caso de erro.
    """
    with driver.session() as session:
        try:
            result = session.run("MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS count")
            existing = list(result)
            existing_count = existing[0]["count"] if existing else 0
        except Exception:
            existing_count = 0

        count_query = """
        MATCH (c:Chunk)
        WHERE c.embedding IS NOT NULL
        RETURN count(c) AS total
        """
        result = session.run(count_query)
        total_chunks = result.single()["total"]

    print(f"  [INFO]  Relacionamentos SIMILAR_TO existentes: {existing_count}")
    print(f"  🔍 Chunks com embedding: {total_chunks}")
    return existing_count, total_chunks


def _fetch_chunk_batch(driver, last_chunk_id, batch_size):
    """Busca proximo batch de chunks usando cursor-based pagination.

    Args:
        driver: Driver do Neo4j.
        last_chunk_id: ID do ultimo chunk processado (None = inicio).
        batch_size: Limite de chunks a retornar.

    Returns:
        Lista de tuplas (chunk_id, embedding).
    """
    if last_chunk_id is None:
        query = """
        MATCH (c:Chunk)
        WHERE c.embedding IS NOT NULL
        RETURN c.id AS chunk_id, c.embedding AS embedding
        ORDER BY c.id
        LIMIT $limit
        """
        records, _, _ = driver.execute_query(query, limit=batch_size, database_="neo4j")
    else:
        query = """
        MATCH (c:Chunk)
        WHERE c.embedding IS NOT NULL AND c.id > $last_id
        RETURN c.id AS chunk_id, c.embedding AS embedding
        ORDER BY c.id
        LIMIT $limit
        """
        records, _, _ = driver.execute_query(
            query, last_id=last_chunk_id, limit=batch_size, database_="neo4j"
        )

    return [(r["chunk_id"], r["embedding"]) for r in records]


def _collect_neighbors_for_chunk(
    driver, chunk_id, embedding, threshold, neighbors_k, vector_index_name
):
    """Consulta o indice vetorial e coleta vizinhos similares para um chunk.

    Args:
        driver: Driver do Neo4j.
        chunk_id: ID do chunk de origem.
        embedding: Vetor de embedding do chunk.
        threshold: Limiar minimo de similaridade.
        neighbors_k: Quantos vizinhos buscar.
        vector_index_name: Nome do indice vetorial.

    Returns:
        Lista de dicts {id1, id2, weight, sim} para batch insert.
    """
    pairs = []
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
            pairs.append(
                {
                    "id1": chunk_id,
                    "id2": neighbor["neighbor_id"],
                    "weight": WEIGHT_SIMILAR_TO,
                    "sim": float(neighbor["score"]),
                }
            )
    except Exception as e:
        logger.debug("Erro ao consultar indice vetorial para chunk %s: %s", chunk_id, e)

    return pairs


def _flush_pairs_to_neo4j(driver, pair_batch, insert_batch_size):
    """Insere pares acumulados no Neo4j em lote.

    Args:
        driver: Driver do Neo4j.
        pair_batch: Lista de pares a inserir.
        insert_batch_size: Quantos pares inserir por vez.

    Returns:
        (pares_criados, pares_restantes)
    """
    if len(pair_batch) < insert_batch_size:
        return 0, pair_batch

    pairs_to_insert = pair_batch[:insert_batch_size]
    created = _batch_insert_similar_to(driver, pairs_to_insert)
    remaining = pair_batch[insert_batch_size:]
    return created, remaining


def _log_chunk_progress(processed, total, total_created, start_time, force=False):
    """Registra progresso do processamento de chunks.

    Args:
        processed: Numero de chunks processados.
        total: Total de chunks.
        total_created: Relacionamentos criados ate agora.
        start_time: Timestamp de inicio.
        force: Se True, imprime mesmo sem atingir intervalo.
    """
    if not force:
        return
    elapsed = time.time() - start_time
    rate = processed / elapsed if elapsed > 0 else 0
    eta = (total - processed) / rate if rate > 0 else 0
    print(
        f"  ⏳ Processados {processed}/{total} chunks, "
        f"{total_created} relacionamentos | "
        f"{rate:.0f} chunks/s | ETA: {eta / 60:.0f}min"
    )


def create_similar_to_relationships(
    driver,
    embedder=None,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    max_pairs: int = DEFAULT_MAX_SIMILAR_PAIRS,
    batch_size: int = DEFAULT_CHUNK_BATCH_SIZE,
    neighbors_k: int = DEFAULT_NEIGHBORS_K,
    vector_index_name: str = "chunk_embedding_index",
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
        threshold: Limiar minimo de similaridade (0.0 a 1.0)
        max_pairs: Numero maximo de pares SIMILAR_TO a criar
        batch_size: Quantos chunks processar por batch
        neighbors_k: Quantos vizinhos buscar por chunk (top_k)
        vector_index_name: Nome do indice vetorial (default: 'chunk_embedding_index')
        last_processed_chunk_id: ID do ultimo chunk processado (para retomada)

    Returns:
        Numero de relacionamentos criados
    """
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

    _, total_chunks = _get_initial_state(driver)

    if total_chunks < 2:
        print("  ⚠️ Necessario pelo menos 2 chunks com embedding")
        return 0

    total_created = 0
    processed_chunks = 0
    last_chunk_id = last_processed_chunk_id
    last_checkpoint_save = 0
    start_time = time.time()
    pair_batch = []
    insert_batch_size = DEFAULT_PAIR_BATCH_SIZE

    while total_created < max_pairs:
        batch = _fetch_chunk_batch(driver, last_chunk_id, batch_size)
        if not batch:
            break

        for chunk_id, embedding in batch:
            if total_created >= max_pairs:
                break

            if embedding is None:
                continue

            # Coleta vizinhos via indice vetorial
            neighbors = _collect_neighbors_for_chunk(
                driver,
                chunk_id,
                embedding,
                threshold,
                neighbors_k,
                vector_index_name,
            )
            pair_batch.extend(neighbors)

            processed_chunks += 1
            last_chunk_id = chunk_id

            # Auto-save periodico de progresso no checkpoint
            if (processed_chunks - last_checkpoint_save) >= CHECKPOINT_SAVE_INTERVAL:
                _save_last_chunk_id(driver, last_chunk_id)
                last_checkpoint_save = processed_chunks

            # Flush de pares quando o batch acumula suficiente
            created, pair_batch = _flush_pairs_to_neo4j(
                driver, pair_batch, insert_batch_size
            )
            if created > 0:
                total_created += created
                _log_chunk_progress(
                    processed_chunks,
                    total_chunks,
                    total_created,
                    start_time,
                    force=True,
                )

        # Apos processar todo batch, flush final de pares pendentes
        if pair_batch:
            created = _batch_insert_similar_to(driver, pair_batch)
            total_created += created
            pair_batch = []

    if total_created >= max_pairs:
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
