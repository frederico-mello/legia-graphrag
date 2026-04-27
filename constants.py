"""
Constantes compartilhadas do projeto Legia GraphRAG
Valores oficiais definidos no schema do grafo (docs/graph-schema.md)
"""

# Pesos para tipos de relação no grafo
# Usados na recuperação híbrida para ranquear resultados por tipo de relacionamento
RELATION_WEIGHTS = {
    # Estruturais
    "HAS_ARTIGO": 1.0,
    "BELONGS_TO": 1.0,
    "NEXT_CHUNK": 0.3,
    "GENERATES": 1.0,
    
    # Entre normas
    "ALTERA": 0.8,
    "REVOGA": 0.9,
    "SUPERSEEDS": 0.7,
    "RELATED_TO": 0.4,
    
    # Regulatórios
    "REGULAMENTA": 0.8,
    "APLICA_A": 0.6,
    
    # Semânticos
    "DISCUTE_SOBRE": 0.7,
    "MENTIONS": 0.5,
    "SIMILAR_TO": 0.6,
}
