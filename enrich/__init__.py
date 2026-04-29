"""
Pacote enrich - Enriquecimento do grafo Neo4J com labels semanticos e embeddings.

Fornece todas as funcoes publicas do modulo original enrich_graph.py
organizadas em submodulos para melhor manutencao.
"""

from .patterns import (
    ALTERA_PATTERNS,
    REVOGA_PATTERNS,
    SUPERSEEDS_PATTERNS,
    extract_artigos_from_text,
    extract_norma_references,
)
from .constraints import (
    create_constraints,
    create_keyword_indexes,
    create_vector_indexes,
)
from .articles import extract_articles_batch
from .themes import enrich_themes, enrich_orgaos
from .keywords import extract_keywords_tfidf, enrich_keywords
from .norms import enrich_normas, create_norma_norma_relationships
from .embeddings import generate_chunk_embeddings, generate_tema_embeddings
from .cli import main, verify_enrichment

__all__ = [
    "ALTERA_PATTERNS",
    "REVOGA_PATTERNS",
    "SUPERSEEDS_PATTERNS",
    "create_constraints",
    "create_keyword_indexes",
    "create_norma_norma_relationships",
    "create_vector_indexes",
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
    "main",
    "verify_enrichment",
]
