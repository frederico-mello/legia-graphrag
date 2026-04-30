#!/usr/bin/env python3
r"""
Script: Gerar embeddings de ementa para as Normas no Neo4j usando Ollama.

Contexto:
    - 26.485 Normas com `ementa` populada, mas sem `ementa_embedding`
    - Usa Ollama com bge-m3:latest (1024 dimensões)
    - Atualiza o índice vetorial `norma_ementa_embedding_index`

Uso:
    python generate_ementa_embeddings.py [--batch-size 50] [--limit 100]

Dependências:
    - neo4j, python-dotenv
    - Ollama com bge-m3:latest
"""

import os
import sys
import argparse
import logging
import time
from typing import List, Tuple, Optional

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from src.constants import require_env

# ============================================================================
# Configurações
# ============================================================================

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')

# ============================================================================
# Embedder
# ============================================================================

class OllamaEmbedderWrapper:
    """Wrapper leve para o OllamaEmbedder."""

    def __init__(self):
        from src.embedder import OllamaEmbedder
        self.embedder = OllamaEmbedder()
        self.dimension = self.embedder.dimension
        logger.info(f'Embedder Ollama: {self.embedder.model_name}, {self.dimension}d')

    def embed_batch(self, texts: List[str]) -> List[Optional[List[float]]]:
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
        except Exception as e:
            logger.error(f'Erro ao gerar embeddings: {e}')
            return [None] * len(texts)

        result: List[Optional[List[float]]] = [None] * len(texts)
        for idx, emb in zip(valid_indices, embeddings):
            result[idx] = emb

        return result


# ============================================================================
# Pipeline
# ============================================================================

def generate_embeddings(batch_size: int = 50, limit: Optional[int] = None):
    """
    Gera embeddings de ementa para todas as Normas que ainda não têm.

    Args:
        batch_size: Tamanho do lote para Ollama
        limit: Limite opcional de Normas a processar
    """
    from neo4j import GraphDatabase

    embedder = OllamaEmbedderWrapper()
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    # Conta quantas faltam
    with driver.session() as session:
        result = session.run('''
            MATCH (n:Norma)
            WHERE n.ementa IS NOT NULL AND n.ementa <> ""
              AND n.ementa_embedding IS NULL
            RETURN count(n) AS pending
        ''')
        record = result.single()
        pending = record['pending'] if record else 0
        logger.info(f'Normas pendentes de embedding: {pending}')

    if limit:
        logger.info(f'Limitado a {limit} Normas')

    stats = {'processed': 0, 'embedded': 0, 'errors': 0, 'skipped': 0}
    offset = 0
    fetch_size = batch_size

    while True:
        with driver.session() as session:
            result = session.run('''
                MATCH (n:Norma)
                WHERE n.ementa IS NOT NULL AND n.ementa <> ""
                  AND n.ementa_embedding IS NULL
                RETURN n.id_documento AS id_documento, n.ementa AS ementa
                ORDER BY n.id_documento
                SKIP $offset LIMIT $limit
            ''', offset=offset, limit=fetch_size)

            records = list(result)
            if not records:
                break

            doc_ids = [r['id_documento'] for r in records]
            ementas = [r['ementa'] for r in records]

            logger.info(f'Gerando embeddings para lote de {len(ementas)} ementas (offset={offset})...')
            t0 = time.time()

            embeddings = embedder.embed_batch(ementas)

            t1 = time.time()
            elapsed = max(t1 - t0, 0.001)  # evita divisão por zero
            logger.info(f'  Embeddings gerados em {elapsed:.1f}s ({len(ementas) / elapsed:.0f} ementas/s)')

            # Atualiza Neo4j
            updated = 0
            with driver.session() as write_session:
                for doc_id, embedding in zip(doc_ids, embeddings):
                    if embedding is None:
                        stats['skipped'] += 1
                        continue
                    try:
                        write_session.run('''
                            MATCH (n:Norma {id_documento: $id_documento})
                            SET n.ementa_embedding = $embedding
                        ''', {
                            'id_documento': doc_id,
                            'embedding': embedding
                        })
                        updated += 1
                    except Exception as e:
                        logger.error(f'Erro ao salvar embedding para {doc_id}: {e}')
                        stats['errors'] += 1

            stats['processed'] += len(records)
            stats['embedded'] += updated

            pct = 100 * stats['processed'] / pending if pending > 0 else 100
            logger.info(
                f'  Progresso: {stats["processed"]}/{pending} ({pct:.1f}%) | '
                f'Embedded: {stats["embedded"]} | Erros: {stats["errors"]}'
            )

            if limit and stats['processed'] >= limit:
                break

            offset += fetch_size

    driver.close()

    logger.info('=' * 60)
    logger.info('RESUMO DOS EMBEDDINGS')
    logger.info('=' * 60)
    logger.info(f'  Processadas: {stats["processed"]}')
    logger.info(f'  Embeddings gerados: {stats["embedded"]}')
    logger.info(f'  Pulados (ementa vazia): {stats["skipped"]}')
    logger.info(f'  Erros: {stats["errors"]}')
    logger.info('=' * 60)

    return stats


# ============================================================================
# Main
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Gera embeddings de ementa para Normas no Neo4j usando Ollama'
    )
    parser.add_argument(
        '--batch-size',
        type=int,
        default=50,
        help='Tamanho do lote para Ollama (padrão: 50)'
    )
    parser.add_argument(
        '--limit',
        type=int,
        default=None,
        help='Limitar número de Normas a processar (para teste)'
    )

    args = parser.parse_args()

    generate_embeddings(batch_size=args.batch_size, limit=args.limit)


if __name__ == '__main__':
    main()
