"""
Wrapper de compatibilidade para o pacote enrich.

Este modulo existe para manter compatibilidade com imports existentes.
Todo o codigo foi movido para o pacote enrich/ com submodulos especializados.

Uso:
    python enrich_graph.py
    python -m enrich.cli
"""

# Re-exporta todas as funcoes publicas do pacote enrich
from enrich import (  # noqa: F401, E402
    ALTERA_PATTERNS,
    REVOGA_PATTERNS,
    SUPERSEEDS_PATTERNS,
    create_constraints,
    create_keyword_indexes,
    create_norma_norma_relationships,
    create_vector_indexes,
    enrich_keywords,
    enrich_normas,
    enrich_orgaos,
    enrich_themes,
    extract_articles_batch,
    extract_artigos_from_text,
    extract_keywords_tfidf,
    extract_norma_references,
    generate_chunk_embeddings,
    generate_tema_embeddings,
    main,
    verify_enrichment,
)

if __name__ == "__main__":
    from enrich.cli import main as _main
    _main()
