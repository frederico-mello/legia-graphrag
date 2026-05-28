"""
Geracao de Embeddings para Chunks e Temas via Ollama.

Otimizacoes de performance:
    - Batch size padrao: 500 (era 25)
    - UNWIND para batch inserts no Neo4j (reduz overhead de transacoes)
    - Metricas de throughput: log a cada 1000 itens ou 30 segundos
"""

import gc
import logging
import time
from typing import Optional

from src.embedder import (
    OLLAMA_EMBED_MODEL,
    OllamaEmbedder,
)

from .progress import ProgressBar

logger = logging.getLogger(__name__)

EMBED_BATCH_SIZE = 500  # Tamanho do batch para geracao de embeddings (otimizado)

# Intervalos para metricas de throughput
THROUGHPUT_LOG_INTERVAL_ITEMS = 1000
THROUGHPUT_LOG_INTERVAL_SECONDS = 30


class ThroughputTracker:
    """Rastreia metricas de items/segundo e faz log periodico."""

    def __init__(self):
        self.start_time = time.time()
        self.last_log_time = self.start_time
        self.last_log_count = 0
        self.total_processed = 0

    def update(self, count: int) -> None:
        """Registra mais 'count' itens processados."""
        self.total_processed += count
        now = time.time()
        elapsed_total = now - self.start_time
        elapsed_since_log = now - self.last_log_time
        items_since_log = self.total_processed - self.last_log_count

        should_log = (
            items_since_log >= THROUGHPUT_LOG_INTERVAL_ITEMS
            or elapsed_since_log >= THROUGHPUT_LOG_INTERVAL_SECONDS
        )

        if should_log and items_since_log > 0:
            rate_recent = (
                items_since_log / elapsed_since_log if elapsed_since_log > 0 else 0
            )
            rate_overall = (
                self.total_processed / elapsed_total if elapsed_total > 0 else 0
            )
            logger.info(
                "📊 Throughput: %d itens processados | "
                "%.1f itens/s (recente) | %.1f itens/s (media geral) | "
                "%.0fs decorridos",
                self.total_processed,
                rate_recent,
                rate_overall,
                elapsed_total,
            )
            self.last_log_time = now
            self.last_log_count = self.total_processed

    def summary(self) -> str:
        """Retorna resumo final do throughput."""
        elapsed = time.time() - self.start_time
        rate = self.total_processed / elapsed if elapsed > 0 else 0
        return f"{self.total_processed} itens em {elapsed:.1f}s ({rate:.1f} itens/s)"


def _count_pending_chunks(session):
    """Conta chunks sem embedding. Retorna total ou 0 se todos ja tiverem."""
    result = session.run(
        """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
          AND c.embedding IS NULL
        RETURN count(c) AS count
        """
    )
    record = list(result)
    return record[0]["count"] if record else 0


def _fetch_unembedded_chunks(session, last_id, batch_size):
    """Busca um batch de chunks sem embedding via cursor-based pagination."""
    result = session.run(
        """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
          AND c.embedding IS NULL
          AND c.id > $last_id
        RETURN c.id AS chunk_id, c.content AS content
        ORDER BY c.id
        LIMIT $batch_size
        """,
        last_id=last_id,
        batch_size=batch_size,
    )
    return list(result)


def _prepare_embedding_rows(chunk_ids, contents, embeddings):
    """Prepara rows para UNWIND a partir dos embeddings gerados.

    Returns:
        Tuple (rows, errors): rows validas e contagem de erros (None).
    """
    rows = []
    errors = 0
    for chunk_id, embedding in zip(chunk_ids, embeddings):
        if embedding is None:
            errors += 1
            continue
        rows.append(
            {
                "chunk_id": chunk_id,
                "embedding": embedding,
                "model": OLLAMA_EMBED_MODEL,
            }
        )
    return rows, errors


def _update_embeddings_via_unwind(session, rows):
    """Atualiza embeddings no Neo4j via UNWIND.

    Returns:
        Numero de nos atualizados.
    """
    if not rows:
        return 0

    result = session.run(
        """
        UNWIND $rows AS row
        MATCH (c:Chunk {id: row.chunk_id})
        SET c.embedding = row.embedding,
            c.embedding_model = row.model
        RETURN count(c) AS updated
        """,
        {"rows": rows},
    )
    record = result.single()
    updated = record["updated"] if record else 0
    if updated != len(rows):
        logger.warning(
            "  ⚠️  UNWIND: esperado %d updates, realizado %d",
            len(rows),
            updated,
        )
    return updated


def generate_chunk_embeddings(driver, embedder: Optional[OllamaEmbedder] = None):
    """
    Gera embeddings para todos os Chunks que ainda nao possuem embedding.

    Usa o OllamaEmbedder com modelo bge-m3:latest.
    Processa em batches de 500 para eficiencia.
    Usa UNWIND para batch updates no Neo4j.

    Args:
        driver: Conexao Neo4J.
        embedder: Instancia de OllamaEmbedder. Se None, cria uma nova.

    Returns:
        Numero de chunks processados.
    """
    print("\n🧬 Gerando embeddings para Chunks (Ollama bge-m3:latest)...")

    if embedder is None:
        embedder = OllamaEmbedder()

    with driver.session() as session:
        total_pending = _count_pending_chunks(session)

    if total_pending == 0:
        print("  ✅ Todos os chunks ja possuem embedding. Nada a fazer.")
        return 0

    print(f"  📊 {total_pending} chunks sem embedding para processar")

    batch_size = EMBED_BATCH_SIZE
    last_id = ""
    processed = 0
    errors = 0
    throughput = ThroughputTracker()

    pbar = ProgressBar(
        total=total_pending,
        description="Gerando embeddings de Chunks",
        unit="chunk",
    )

    with driver.session() as session:
        while True:
            records = _fetch_unembedded_chunks(session, last_id, batch_size)
            if not records:
                break

            chunk_ids = [r["chunk_id"] for r in records]
            contents = [r["content"] for r in records]

            try:
                embeddings = embedder.embed_batch(contents)
                rows, batch_errors = _prepare_embedding_rows(
                    chunk_ids, contents, embeddings
                )
                errors += batch_errors

                updated = _update_embeddings_via_unwind(session, rows)
                processed += updated
            except Exception:
                logger.exception("Erro ao gerar embeddings em batch")
                errors += len(records)

            last_id = records[-1]["chunk_id"]
            throughput.update(processed)
            pbar.update(processed - pbar.processed)
            if errors > 0:
                pbar.add_errors(errors - pbar.errors)

            gc.collect()

    pbar.close()

    print(f"  📊 Throughput final: {throughput.summary()}")
    if errors > 0:
        print(f"  ⚠️  {errors} erros encontrados durante o processo")

    return processed


def generate_tema_embeddings(driver, embedder: Optional[OllamaEmbedder] = None):
    """
    Gera embeddings para todos os Temas que ainda nao possuem embedding.

    Args:
        driver: Conexao Neo4J.
        embedder: Instancia de OllamaEmbedder. Se None, cria uma nova.

    Returns:
        Numero de temas processados.
    """
    print("\n🧬 Gerando embeddings para Temas (Ollama bge-m3:latest)...")

    if embedder is None:
        embedder = OllamaEmbedder()

    with driver.session() as session:
        # Busca temas sem embedding
        query = """
        MATCH (t:Tema)
        WHERE t.embedding IS NULL
        RETURN t.nome AS nome
        """
        result = session.run(query)
        records = list(result)

        if not records:
            print("  ✅ Todos os Temas ja possuem embedding. Nada a fazer.")
            return 0

        temas = [r["nome"] for r in records]
        total_temas = len(temas)
        print(f"  📊 {total_temas} temas sem embedding para processar")

        pbar = ProgressBar(
            total=total_temas,
            description="Gerando embeddings de Temas",
            unit="tema",
        )

        # Gera embeddings em batch (via OllamaEmbedder.embed_batch que usa cache + paralelismo)
        processed = 0
        errors = 0

        try:
            pbar.set_status("Chamando Ollama embed_batch...")
            embeddings = embedder.embed_batch(temas)
        except Exception:
            logger.exception("Erro ao gerar embeddings dos temas")
            pbar.close()
            return 0

        # Prepara rows para UNWIND
        rows = []
        for tema_nome, embedding in zip(temas, embeddings):
            if embedding is None:
                errors += 1
                continue
            rows.append(
                {
                    "nome": tema_nome,
                    "embedding": embedding,
                    "model": OLLAMA_EMBED_MODEL,
                }
            )

        pbar.set_status("Atualizando Neo4j (UNWIND)...")

        # Atualiza via UNWIND
        if rows:
            try:
                UNWIND_UPDATE = """
                    UNWIND $rows AS row
                    MATCH (t:Tema {nome: row.nome})
                    SET t.embedding = row.embedding,
                        t.embedding_model = row.model
                    RETURN count(t) AS updated
                """
                result = session.run(UNWIND_UPDATE, {"rows": rows})
                record = result.single()
                processed = record["updated"] if record else 0
            except Exception:
                logger.exception("Erro no UNWIND batch update de temas")
                errors += len(rows)

        pbar.update(processed)
        pbar.close()

        if errors > 0:
            print(f"  ⚠️  {errors} erros encontrados durante o processo")
        return processed
