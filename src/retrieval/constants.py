"""
Constantes de configuracao do retrieval hibrido.
"""

# Pesos para combinacao hibrida (padrao)
DEFAULT_ALPHA = 0.6  # Peso vetorial
DEFAULT_BETA = 0.4  # Peso grafo

# Numero padrao de resultados a recuperar
DEFAULT_TOP_K = 10

# Limiar minimo de similaridade para considerar um chunk relevante (0 a 1)
# Chunks com score abaixo disso sao filtrados para evitar respostas com contexto irrelevante
MIN_VECTOR_SIMILARITY = 0.55
