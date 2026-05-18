"""
Pacote enrich - Enriquecimento do grafo Neo4J com labels semanticos e embeddings.

Fornece todas as funcoes publicas do modulo original enrich_graph.py
organizadas em submodulos para melhor manutencao.
"""

from .articles import extract_articles_batch
from .cli import main, verify_enrichment
from .constraints import (
    create_constraints,
    create_keyword_indexes,
    create_vector_indexes,
)
from .embeddings import generate_chunk_embeddings, generate_tema_embeddings
from .keywords import enrich_keywords, extract_keywords_tfidf
from .norms import create_norma_norma_relationships, enrich_normas
from .patterns import (
    ALTERA_PATTERNS,
    REVOGA_PATTERNS,
    SUPERSEEDS_PATTERNS,
    extract_artigos_from_text,
    extract_norma_references,
)
from .site_news import (
    CHUNK_LABELS,
    VECTOR_INDEX_NAMES,
    count_external_chunks,
    ingest_external_chunks,
    ingest_news_chunks,
    ingest_site_chunks,
    validate_external_chunks,
)
from .themes import enrich_orgaos, enrich_themes

__all__ = [
    "ALTERA_PATTERNS",
    "REVOGA_PATTERNS",
    "SUPERSEEDS_PATTERNS",
    "CHUNK_LABELS",
    "VECTOR_INDEX_NAMES",
    "create_constraints",
    "create_keyword_indexes",
    "create_norma_norma_relationships",
    "create_vector_indexes",
    "count_external_chunks",
    "enrich_keywords",
    "enrich_normas",
    "enrich_orgaos",
    "enrich_themes",
    "extract_articles_batch",
    "extract_artigos_from_text",
    "extract_keywords_tfidf",
    "extract_norma_references",
    "generate_chunk_embeddings",
    "generate_tema_embeddings",
    "ingest_external_chunks",
    "ingest_news_chunks",
    "ingest_site_chunks",
    "main",
    "validate_external_chunks",
    "verify_enrichment",
]
