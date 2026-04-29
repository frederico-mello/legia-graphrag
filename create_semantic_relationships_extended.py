#!/usr/bin/env python3
r"""
Script para criar relacionamentos semanticos avancados (wrapper).

Este modulo e um wrapper de compatibilidade que re-exporta todas as funcoes
do pacote `semantic/`. O codigo foi refatorado nos seguintes modulos:

- semantic/discute.py    -> DISCUTE_SOBRE (Artigo -> Tema)
- semantic/mentions.py   -> MENTIONS (Norma -> Conceito)
- semantic/similarity.py -> SIMILAR_TO (Chunk -> Chunk) + cosine_similarity
- semantic/verify.py     -> verify_relationships
- semantic/cli.py        -> main() + argparse + SemanticRelationshipsStats

Uso:
    python create_semantic_relationships_extended.py [--similarity-threshold 0.8]
"""

# Re-exporta tudo do pacote semantic para manter compatibilidade
from semantic import (  # noqa: F401, E402
    SemanticRelationshipsStats,
    cosine_similarity,
    create_discute_sobre_relationships,
    create_mentions_relationships,
    create_similar_to_relationships,
    main,
    verify_relationships,
)

if __name__ == "__main__":
    main()
