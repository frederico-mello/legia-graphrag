"""
Geracao de Embeddings para Chunks e Temas via Ollama.
"""

import gc
import logging
import time
from typing import Optional

from neo4j import GraphDatabase

from src.embedder import (
    OllamaEmbedder,
    OLLAMA_EMBED_MODEL,
)

logger = logging.getLogger(__name__)

EMBED_BATCH_SIZE = 25  # Tamanho do batch para geracao de embeddings


def generate_chunk_embeddings(driver, embedder: Optional[OllamaEmbedder] = None):
    """
    Gera embeddings para todos os Chunks que ainda nao possuem embedding.

    Usa o OllamaEmbedder com modelo bge-m3:latest.
    Processa em batches para eficiencia.

    Args:
        driver: Conexao Neo4J.
        embedder: Instancia de OllamaEmbedder. Se None, cria uma nova.

    Returns:
        Numero de chunks processados.
    """
    print("\n🧬 Gerando embeddings para Chunks (Ollama bge-m3:latest)...")

    if embedder is None:
        embedder = OllamaEmbedder()

    # Conta chunks sem embedding
    with driver.session() as session:
        count_query = """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
          AND c.embedding IS NULL
        RETURN count(c) AS count
        """
        result = session.run(count_query)
        record = list(result)
        total_pending = record[0]['count'] if record else 0

        if total_pending == 0:
            print("  ✅ Todos os chunks ja possuem embedding. Nada a fazer.")
            return 0

        print(f"  📊 {total_pending} chunks sem embedding para processar")

    batch_size = EMBED_BATCH_SIZE
    offset = 0
    processed = 0
    errors = 0
    start_time = time.time()

    with driver.session() as session:
        while offset < total_pending:
            # Busca batch de chunks sem embedding
            query = """
            MATCH (c:Chunk)
            WHERE c.content IS NOT NULL AND c.content <> ''
              AND c.embedding IS NULL
            RETURN c.id AS chunk_id, c.content AS content
            SKIP $offset
            LIMIT $batch_size
            """

            result = session.run(query, offset=offset, batch_size=batch_size)
            records = list(result)

            if not records:
                break

            chunk_ids = [r['chunk_id'] for r in records]
            contents = [r['content'] for r in records]

            try:
                # Gera embeddings em batch via Ollama
                embeddings = embedder.embed_batch(contents)

                # Atualiza cada chunk com seu embedding
                for i, (chunk_id, embedding) in enumerate(zip(chunk_ids, embeddings)):
                    try:
                        session.run("""
                            MATCH (c:Chunk {id: $chunk_id})
                            SET c.embedding = $embedding,
                                c.embedding_model = $model
                        """, chunk_id=chunk_id, embedding=embedding,
                           model=OLLAMA_EMBED_MODEL)
                        processed += 1
                    except Exception as e:
                        logger.error("Erro ao atualizar embedding do chunk %s: %s",
                                     chunk_id, e)
                        errors += 1

            except Exception as e:
                logger.error("Erro ao gerar embeddings em batch: %s", e)
                errors += len(records)

            offset += batch_size

            # Reporta progresso
            elapsed = time.time() - start_time
            rate = processed / elapsed if elapsed > 0 else 0
            pct = (processed / total_pending) * 100 if total_pending > 0 else 0
            print(f"  🔍 Progresso: {processed}/{total_pending} ({pct:.1f}%) - "
                  f"{rate:.1f} chunks/s - {errors} erros")

            gc.collect()

    elapsed = time.time() - start_time
    print(f"\n  ✅ {processed} embeddings gerados em {elapsed:.1f}s "
          f"({processed / elapsed:.1f} chunks/s)")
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

        temas = [r['nome'] for r in records]
        print(f"  📊 {len(temas)} temas sem embedding para processar")

        processed = 0
        for tema_nome in temas:
            try:
                embedding = embedder.embed_single(tema_nome)
                session.run("""
                    MATCH (t:Tema {nome: $nome})
                    SET t.embedding = $embedding,
                        t.embedding_model = $model
                """, nome=tema_nome, embedding=embedding,
                   model=OLLAMA_EMBED_MODEL)
                processed += 1
            except Exception as e:
                logger.error("Erro ao gerar embedding do tema '%s': %s",
                             tema_nome, e)

        print(f"  ✅ {processed} embeddings de temas gerados")
        return processed
