#!/usr/bin/env python3
r"""
Script: Gerar embeddings de ementa para as Normas no Neo4j usando Ollama.

Contexto:
    - 26.485 Normas com `ementa` populada, mas sem `ementa_embedding`
    - Usa Ollama com bge-m3:latest (1024 dimensões)
    - Atualiza o índice vetorial `norma_ementa_embedding_index`

Otimizações de performance:
    - Batch size padrão: 500 (era 50)
    - UNWIND para batch inserts no Neo4j (reduz overhead de transações)
    - Métricas de throughput: log a cada 1000 itens ou 30 segundos

Uso:
    python generate_ementa_embeddings.py [--batch-size 500] [--limit 100]

Dependências:
    - neo4j, python-dotenv
    - Ollama com bge-m3:latest
"""

import argparse
import logging
import os
import time

from src.constants import require_env

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# ============================================================================
# Configurações
# ============================================================================

NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

# Intervalos para métricas de throughput
THROUGHPUT_LOG_INTERVAL_ITEMS = 1000
THROUGHPUT_LOG_INTERVAL_SECONDS = 30


# ============================================================================
# Embedder
# ============================================================================


class OllamaEmbedderWrapper:
    """Wrapper leve para o OllamaEmbedder."""

    def __init__(self):
        from src.embedder import OllamaEmbedder

        self.embedder = OllamaEmbedder()
        self.dimension = self.embedder.dimension
        logger.info(f"Embedder Ollama: {self.embedder.model_name}, {self.dimension}d")

    def embed_batch(self, texts: list[str]) -> list[list[float] | None]:
        """Gera embeddings para uma lista de textos."""
        if not texts:
            return []

        valid_texts = []
        valid_indices = []
        for i, text in enumerate(texts):
            if text and text.strip():
                valid_texts.append(text)
                valid_indices.append(i)

        if not valid_texts:
            return [None] * len(texts)

        try:
            embeddings = self.embedder.embed_batch(valid_texts)
        except Exception:
            logger.exception("Erro ao gerar embeddings")
            raise

        result: list[list[float] | None] = [None] * len(texts)
        for idx, emb in zip(valid_indices, embeddings, strict=True):
            result[idx] = emb

        return result


# ============================================================================
# Métricas de Throughput
# ============================================================================


class ThroughputTracker:
    """Rastreia métricas de items/segundo e faz log periódico."""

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
                f"📊 Throughput: {self.total_processed} itens processados | "
                f"{rate_recent:.1f} itens/s (recente) | "
                f"{rate_overall:.1f} itens/s (média geral) | "
                f"{elapsed_total:.0f}s decorridos"
            )
            self.last_log_time = now
            self.last_log_count = self.total_processed

    def summary(self) -> str:
        """Retorna resumo final do throughput."""
        elapsed = time.time() - self.start_time
        rate = self.total_processed / elapsed if elapsed > 0 else 0
        return f"{self.total_processed} itens em {elapsed:.1f}s ({rate:.1f} itens/s)"


# ============================================================================
# Pipeline
# ============================================================================


def _fetch_pending_batch(session, offset: int, limit: int):
    """Busca um lote de normas pendentes de embedding."""
    result = session.run(
        """
        MATCH (n:Norma)
        WHERE n.ementa IS NOT NULL AND n.ementa <> ""
          AND n.ementa_embedding IS NULL
        RETURN n.id_documento AS id_documento, n.ementa AS ementa
        ORDER BY n.id_documento
        SKIP $offset LIMIT $limit
    """,
        offset=offset,
        limit=limit,
    )
    records = list(result)
    if not records:
        return [], []
    doc_ids = [r["id_documento"] for r in records]
    ementas = [r["ementa"] for r in records]
    return doc_ids, ementas


def _build_update_rows(
    doc_ids: list, embeddings: list, stats: dict
) -> tuple[list[dict], int]:
    """Constrói lista de rows para UNWIND e conta atualizações."""
    rows = []
    updated_count = 0
    for doc_id, embedding in zip(doc_ids, embeddings, strict=True):
        if embedding is None:
            stats["skipped"] += 1
            continue
        rows.append({"id_documento": doc_id, "embedding": embedding})
        updated_count += 1
    return rows, updated_count


def _update_neo4j_batch(driver, rows: list[dict], expected: int, stats: dict) -> int:
    """Atualiza Neo4j via UNWIND e retorna número de registros atualizados."""
    update_query = """
        UNWIND $rows AS row
        MATCH (n:Norma {id_documento: row.id_documento})
        SET n.ementa_embedding = row.embedding
        RETURN count(n) AS updated
    """
    try:
        with driver.session() as write_session:
            result = write_session.run(update_query, {"rows": rows})
            record = result.single()
            actually_updated = record["updated"] if record else 0
            if actually_updated != expected:
                logger.warning(
                    f"  ⚠️  UNWIND: esperado {expected} updates, "
                    f"realizado {actually_updated}"
                )
            return actually_updated
    except Exception:
        logger.exception("Erro no UNWIND batch update")
        stats["errors"] += expected
        return 0


def generate_embeddings(batch_size: int = 500, limit: int | None = None):
    """
    Gera embeddings de ementa para todas as Normas que ainda não têm.

    Usa UNWIND para batch updates no Neo4j, reduzindo overhead de transações.

    Args:
        batch_size: Tamanho do lote para Ollama (padrão: 500)
        limit: Limite opcional de Normas a processar
    """
    from neo4j import GraphDatabase

    embedder = OllamaEmbedderWrapper()
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    # Conta quantas faltam
    with driver.session() as session:
        result = session.run("""
            MATCH (n:Norma)
            WHERE n.ementa IS NOT NULL AND n.ementa <> ""
              AND n.ementa_embedding IS NULL
            RETURN count(n) AS pending
        """)
        record = result.single()
        pending = record["pending"] if record else 0
        logger.info(f"Normas pendentes de embedding: {pending}")

    if limit:
        logger.info(f"Limitado a {limit} Normas")

    stats = {"processed": 0, "embedded": 0, "errors": 0, "skipped": 0}
    offset = 0
    fetch_size = batch_size
    throughput = ThroughputTracker()

    while True:
        with driver.session() as session:
            doc_ids, ementas = _fetch_pending_batch(session, offset, fetch_size)

        if not doc_ids:
            break

        logger.info(
            f"Gerando embeddings para lote de {len(ementas)} ementas "
            f"(offset={offset})..."
        )
        t0 = time.time()

        embeddings = embedder.embed_batch(ementas)

        t1 = time.time()
        elapsed = max(t1 - t0, 0.001)
        logger.info(
            f"  Embeddings gerados em {elapsed:.1f}s "
            f"({len(ementas) / elapsed:.0f} ementas/s)"
        )

        # Atualiza Neo4j via UNWIND (batch único em vez de N transações)
        rows, updated_count = _build_update_rows(doc_ids, embeddings, stats)

        if rows:
            _update_neo4j_batch(driver, rows, updated_count, stats)

        stats["processed"] += len(doc_ids)
        stats["embedded"] += updated_count

        # Métricas de throughput
        throughput.update(updated_count)

        pct = 100 * stats["processed"] / pending if pending > 0 else 100
        logger.info(
            f"  Progresso: {stats['processed']}/{pending} ({pct:.1f}%) | "
            f"Embedded: {stats['embedded']} | Erros: {stats['errors']}"
        )

        if limit and stats["processed"] >= limit:
            break

        offset += fetch_size

    driver.close()

    logger.info("=" * 60)
    logger.info("RESUMO DOS EMBEDDINGS")
    logger.info("=" * 60)
    logger.info(f"  Processadas: {stats['processed']}")
    logger.info(f"  Embeddings gerados: {stats['embedded']}")
    logger.info(f"  Pulados (ementa vazia): {stats['skipped']}")
    logger.info(f"  Erros: {stats['errors']}")
    logger.info(f"  Throughput: {throughput.summary()}")
    logger.info("=" * 60)

    return stats


# ============================================================================
# Main
# ============================================================================


def main():
    parser = argparse.ArgumentParser(
        description="Gera embeddings de ementa para Normas no Neo4j usando Ollama"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Tamanho do lote para Ollama (padrão: 500)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limitar número de Normas a processar (para teste)",
    )

    args = parser.parse_args()

    generate_embeddings(batch_size=args.batch_size, limit=args.limit)


if __name__ == "__main__":
    main()
