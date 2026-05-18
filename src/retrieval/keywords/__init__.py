"""
Keywords module - Geração de keywords via LLM.

Este módulo fornece uma camada de geração de keywords usando LLM
para enrichment da busca.

Uso:
    from src.retrieval.keywords import KeywordGenerator

    generator = KeywordGenerator()
    keywords = generator.generate("Quais são os requisitos para pós-graduação?")
"""

from .generator import KeywordGenerator

__all__ = ["KeywordGenerator"]
