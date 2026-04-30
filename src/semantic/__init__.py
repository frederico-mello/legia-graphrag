"""
Pacote semantic - Relacionamentos semanticos avancados para GraphRAG.

Fornece todas as funcoes publicas do modulo original
create_semantic_relationships_extended.py organizadas em submodulos
para melhor manutencao.
"""

from .discute import create_discute_sobre_relationships
from .mentions import create_mentions_relationships
from .similarity import create_similar_to_relationships, cosine_similarity
from .verify import verify_relationships
from .cli import main, SemanticRelationshipsStats

__all__ = [
    "SemanticRelationshipsStats",
    "create_discute_sobre_relationships",
    "create_mentions_relationships",
    "create_similar_to_relationships",
    "cosine_similarity",
    "verify_relationships",
    "main",
]
