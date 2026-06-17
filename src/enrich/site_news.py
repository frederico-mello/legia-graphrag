"""
Ingestao de conteudo externo (Noticias) no Neo4j.

Este modulo fornece funcoes para ingested chunks de noticias
no grafo Neo4j, criando nos NewsChunk com embeddings vetoriais
para busca semantica.

NOTE: Site desabilitado temporariamente (sem dados).
      Para reabilitar, remover comentario de SITE em SearchSource
      e adicionar "site" ao CHUNK_LABELS e VECTOR_INDEX_NAMES.

Arquitetura:
    Conteudo externo → ingest_news_chunks() → NewsChunk nodes + embeddings

Uso:
    from src.enrich.site_news import ingest_news_chunks

    chunks = [
        {"id": "news-1", "content": "Texto da noticia...", "url": "https://...", "noticia": "true"},
    ]
    count = ingest_news_chunks(driver, chunks)
"""

import logging
from typing import Dict, List, Optional

from src.embedder import (
    OLLAMA_EMBED_DIMENSIONS,
    OLLAMA_EMBED_MODEL,
    OllamaEmbedder,
)

logger = logging.getLogger(__name__)

# =============================================================================
# Constantes
# =============================================================================

# Labels Neo4j para cada tipo de chunk
# NOTE: SITE desabilitado temporariamente
CHUNK_LABELS = {
    # "site": "SiteChunk",
    "news": "NewsChunk",
}

# Indices vetoriais para cada tipo (devem coincidir com SearchSource.vector_index_name())
VECTOR_INDEX_NAMES = {
    # "site": "site_chunks",
    "news": "news_chunks",
}

# Dimensoes do embedding (usado pelo Ollama bge-m3)
EMBED_DIMENSIONS = OLLAMA_EMBED_DIMENSIONS  # 1024

# Tamanho do batch para geracao de embeddings
BATCH_SIZE = 100


# =============================================================================
# Validacao de conteudo
# =============================================================================


def validate_external_chunks(chunks: List[Dict]) -> List[Dict]:
    """
    Valida e normaliza uma lista de chunks para ingestao.

    Cada chunk deve ter pelo menos:
        - id (str): identificador unico
        - content (str): texto do chunk

    Pode opcionalmente ter:
        - url (str): URL de origem
        - title (str): titulo do documento
        - source (str): fonte original
        - date (str): data (para noticias)
        - metadata (dict): metadados adicionais

    Args:
        chunks: Lista de dicts com os dados dos chunks.

    Returns:
        Lista de chunks validados e normalizados.

    Raises:
        ValueError: Se algum chunk nao tiver os campos obrigatorios.
    """
    validated = []
    for i, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            raise ValueError(f"Chunk {i} nao e um dict: {type(chunk)}")

        chunk_id = chunk.get("id") or chunk.get("chunk_id")
        if not chunk_id:
            raise ValueError(f"Chunk {i} nao possui 'id' ou 'chunk_id'")

        content = chunk.get("content") or chunk.get("text") or chunk.get("texto")
        if not content:
            raise ValueError(f"Chunk '{chunk_id}' nao possui 'content'")

        validated.append(
            {
                "id": str(chunk_id),
                "content": str(content),
                "url": chunk.get("url", ""),
                "title": chunk.get("title", ""),
                "source": chunk.get("source", ""),
                "date": chunk.get("date", ""),
                "noticia": chunk.get("noticia", "false"),
                "metadata": chunk.get("metadata", {}),
            }
        )

    return validated


# =============================================================================
# Ingestao principal
# =============================================================================


def ingest_external_chunks(
    driver,
    chunks: List[Dict],
    chunk_type: str = "news",
    embedder: Optional[OllamaEmbedder] = None,
    skip_embeddings: bool = False,
) -> int:
    """
    Ingestao generica de chunks externos no Neo4j.

    Cria nos com o label apropriado (NewsChunk), insere os
    chunks e gera embeddings vetoriais.

    Args:
        driver: Driver do Neo4j.
        chunks: Lista de dicts com id, content, url, title, noticia, etc.
        chunk_type: Tipo de chunk (apenas "news" por enquanto).
        embedder: Instancia de OllamaEmbedder. Se None, cria automaticamente.
        skip_embeddings: Se True, nao gera embeddings (apenas insere texto).

    Returns:
        Numero de chunks ingeridos com sucesso.
    """
    if chunk_type not in CHUNK_LABELS:
        raise ValueError(
            f"Tipo de chunk invalido: '{chunk_type}'. "
            f"Tipos validos: {list(CHUNK_LABELS.keys())}"
        )

    label = CHUNK_LABELS[chunk_type]
    index_name = VECTOR_INDEX_NAMES[chunk_type]

    # Valida chunks
    chunks = validate_external_chunks(chunks)
    total = len(chunks)

    if total == 0:
        print(f"  ⚠️  Nenhum chunk valido para ingestao ({chunk_type})")
        return 0

    print(f"\n📥 Ingerindo {total} chunks do tipo '{chunk_type}' (label: {label})...")

    if embedder is None and not skip_embeddings:
        embedder = OllamaEmbedder()

    # Garante que o indice vetorial existe
    _ensure_vector_index(driver, index_name, label)

    # Passo 1: Inserir nos (MERGE para evitar duplicatas)
    insert_query = f"""
    UNWIND $rows AS row
    MERGE (c:{label} {{id: row.id}})
    ON CREATE SET
        c.content = row.content,
        c.url = row.url,
        c.title = row.title,
        c.source = row.source,
        c.date = row.date,
        c.noticia = row.noticia,
        c.created_at = datetime()
    ON MATCH SET
        c.content = row.content,
        c.url = row.url,
        c.title = row.title,
        c.source = row.source,
        c.date = row.date,
        c.noticia = row.noticia,
        c.updated_at = datetime()
    RETURN count(c) AS created
    """

    with driver.session() as session:
        result = session.run(
            insert_query,
            {
                "rows": [
                    {
                        "id": c["id"],
                        "content": c["content"],
                        "url": c["url"],
                        "title": c["title"],
                        "source": c["source"],
                        "date": c["date"],
                        "noticia": c["noticia"],
                    }
                    for c in chunks
                ],
            },
        )
        record = result.single()
        created = record["created"] if record else 0
        print(f"  ✅ {created} nos {label} criados/atualizados")

    # Passo 2: Gerar embeddings (se nao pular)
    if skip_embeddings:
        print("  ⏭️  Geracao de embeddings pulada (--skip-embeddings)")
        return created

    # embedder foi garantido como nao-None acima (ou era passado ou foi criado)
    assert embedder is not None
    return _generate_embeddings_for_label(driver, label, embedder)


# =============================================================================
# Funcoes especificas por tipo
# =============================================================================


def ingest_site_chunks(
    driver,
    chunks: List[Dict],
    embedder: Optional[OllamaEmbedder] = None,
    skip_embeddings: bool = False,
) -> int:
    """
    Ingestao de chunks de site institucional.

    NOTE: Desabilitado temporariamente (sem dados de site).
          Para reabilitar, adicionar "site" no CHUNK_LABELS.

    Raises:
        NotImplementedError: Sempre, enquanto a fonte "site" estiver desabilitada.
    """
    raise NotImplementedError(
        "Ingestao de site desabilitada. "
        "Para reabilitar: adicione 'site' em CHUNK_LABELS e VECTOR_INDEX_NAMES."
    )


def ingest_news_chunks(
    driver,
    chunks: List[Dict],
    embedder: Optional[OllamaEmbedder] = None,
    skip_embeddings: bool = False,
) -> int:
    """
    Ingestao de chunks de noticias.

    Args:
        driver: Driver do Neo4j.
        chunks: Lista de dicts com id, content, url, title, date.
        embedder: Instancia de OllamaEmbedder.
        skip_embeddings: Se True, nao gera embeddings.

    Returns:
        Numero de chunks ingeridos.
    """
    return ingest_external_chunks(
        driver=driver,
        chunks=chunks,
        chunk_type="news",
        embedder=embedder,
        skip_embeddings=skip_embeddings,
    )


# =============================================================================
# Helpers
# =============================================================================


def _ensure_vector_index(driver, index_name: str, label: str) -> None:
    """
    Garante que o indice vetorial existe para o label.

    Args:
        driver: Driver do Neo4j.
        index_name: Nome do indice vetorial.
        label: Label Neo4j associado.
    """
    from src.constants import validate_neo4j_label, validate_neo4j_property

    safe_label = validate_neo4j_label(label)
    safe_prop = validate_neo4j_property("embedding")

    with driver.session() as session:
        # Verifica se o indice ja existe
        result = session.run(
            "SHOW VECTOR INDEXES YIELD name WHERE name = $index_name",
            index_name=index_name,
        )
        existing = list(result)

        if existing:
            logger.debug("Indice vetorial '%s' ja existe", index_name)
            return

        # Cria o indice
        query = f"""
        CREATE VECTOR INDEX {index_name} IF NOT EXISTS
        FOR (n:{safe_label})
        ON n.{safe_prop}
        OPTIONS {{
            indexProvider: 'vector-1.0',
            indexConfig: {{
                `vector.dimensions`: {EMBED_DIMENSIONS},
                `vector.similarity_function`: 'cosine'
            }}
        }}
        """
        session.run(query)
        print(f"  🧬 Indice vetorial '{index_name}' criado para {label}")


def _count_nodes_without_embedding(session, label):
    """Conta nos sem embedding para um label."""
    result = session.run(
        f"""
        MATCH (c:{label})
        WHERE c.content IS NOT NULL AND c.content <> ''
          AND c.embedding IS NULL
        RETURN count(c) AS count
        """
    )
    record = list(result)
    return record[0]["count"] if record else 0


def _fetch_unembedded_nodes(session, label, last_id, batch_size):
    """Busca batch de nos sem embedding via cursor-based pagination."""
    result = session.run(
        f"""
        MATCH (c:{label})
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


def _prepare_and_update_embeddings(session, label, embedder, chunk_ids, contents):
    """Gera embeddings e atualiza nos Neo4j via UNWIND.

    Returns:
        Tuple (updated_count, error_count).
    """
    embeddings = embedder.embed_batch(contents)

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

    if rows:
        result = session.run(
            f"""
            UNWIND $rows AS row
            MATCH (c:{label} {{id: row.chunk_id}})
            SET c.embedding = row.embedding,
                c.embedding_model = row.model
            RETURN count(c) AS updated
            """,
            {"rows": rows},
        )
        record = result.single()
        updated = record["updated"] if record else 0
    else:
        updated = 0

    return updated, errors


def _generate_embeddings_for_label(
    driver,
    label: str,
    embedder: OllamaEmbedder,
) -> int:
    """
    Gera embeddings para todos os nos com o label especificado
    que ainda nao possuem embedding.

    Args:
        driver: Driver do Neo4j.
        label: Label Neo4j (ex: "SiteChunk", "NewsChunk").
        embedder: Instancia de OllamaEmbedder.

    Returns:
        Numero de embeddings gerados.
    """
    print(f"\n🧬 Gerando embeddings para {label}...")

    with driver.session() as session:
        total_pending = _count_nodes_without_embedding(session, label)

    if total_pending == 0:
        print(f"  ✅ Todos os {label} ja possuem embedding")
        return 0

    print(f"  📊 {total_pending} nos {label} sem embedding")

    processed = 0
    errors = 0
    last_id = ""

    with driver.session() as session:
        while True:
            records = _fetch_unembedded_nodes(session, label, last_id, BATCH_SIZE)
            if not records:
                break

            chunk_ids = [r["chunk_id"] for r in records]
            contents = [r["content"] for r in records]

            try:
                updated, batch_errors = _prepare_and_update_embeddings(
                    session, label, embedder, chunk_ids, contents
                )
                processed += updated
                errors += batch_errors
            except Exception:
                logger.exception("Erro ao gerar embeddings para")
                errors += len(records)

            last_id = records[-1]["chunk_id"]

    print(f"  ✅ {processed} embeddings gerados para {label}")
    if errors > 0:
        print(f"  ⚠️  {errors} erros durante geracao de embeddings")

    return processed


# =============================================================================
# Funcoes de verificacao
# =============================================================================


def count_external_chunks(driver, chunk_type: str = "news") -> Dict[str, int]:
    """
    Retorna contagem de chunks externos no Neo4j.

    Args:
        driver: Driver do Neo4j.
        chunk_type: Tipo de chunk ("site" ou "news").

    Returns:
        Dict com contagens: total, com_embedding, sem_embedding.
    """
    if chunk_type not in CHUNK_LABELS:
        raise ValueError(f"Tipo invalido: '{chunk_type}'")

    label = CHUNK_LABELS[chunk_type]

    with driver.session() as session:
        # Total
        result = session.run(f"MATCH (c:{label}) RETURN count(c) AS count")
        total = list(result)[0]["count"]

        # Com embedding
        result = session.run(
            f"MATCH (c:{label}) WHERE c.embedding IS NOT NULL RETURN count(c) AS count"
        )
        with_embedding = list(result)[0]["count"]

    return {
        "total": total,
        "with_embedding": with_embedding,
        "without_embedding": total - with_embedding,
    }


__all__ = [
    "ingest_external_chunks",
    "ingest_site_chunks",
    "ingest_news_chunks",
    "validate_external_chunks",
    "count_external_chunks",
    "CHUNK_LABELS",
    "VECTOR_INDEX_NAMES",
]
