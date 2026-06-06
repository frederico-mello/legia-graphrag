"""
Constantes compartilhadas do projeto Legia GraphRAG
Valores oficiais definidos no schema do grafo (docs/graph-schema.md)
"""

import os
import sys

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


def require_env(var_name: str) -> str:
    """Exige que uma variavel de ambiente esteja definida.

    Encerra o programa com sys.exit(1) se a variavel nao existir
    ou estiver vazia. Substitui o padrao inseguro os.getenv(X, '').

    Args:
        var_name: Nome da variavel de ambiente obrigatoria.

    Returns:
        O valor da variavel de ambiente.
    """
    value = os.getenv(var_name)
    if not value:
        print(f"\n❌ ERRO: Variavel de ambiente {var_name} nao configurada.")
        print("   Defina no arquivo .env ou no ambiente do sistema.\n")
        sys.exit(1)
    return value


# Whitelist de labels Neo4j para queries Cypher dinamicas
# Previne Cypher Injection quando labels sao interpoladas em queries
ALLOWED_NEO4J_LABELS = frozenset(
    {
        "Norma",
        "Artigo",
        "Tema",
        "Orgao",
        "Chunk",
        "SiteChunk",
        "NewsChunk",
        "Conceito",
        "Document",
        "Keyword",
        "Documento",
        "Checkpoint",
    }
)

# Whitelist de propriedades Neo4j para queries Cypher dinamicas
ALLOWED_NEO4J_PROPERTIES = frozenset(
    {
        "id_norma",
        "numero",
        "nome",
        "id",
        "content",
        "text",
        "embedding",
        "split",
        "norma_id",
        "chunk_id",
        "sigla",
        "categoria",
        "tipo",
        "data",
        "orgao",
        "ementa",
        "full_text",
        "definicao",
        "descricao",
        "termo",
        "titulo",
        "texto",
        "ano",
        "nivel",
        "created_at",
        "chunk_type",
    }
)


def validate_neo4j_label(label: str) -> str:
    """Valida que um label Neo4j esta na whitelist de labels permitidas.

    Usar antes de interpolar labels em queries Cypher via f-string.
    Previne Cypher Injection por interpolacao de labels maliciosas.

    Args:
        label: Nome do label Neo4j a validar.

    Returns:
        O label validado (igual ao input se estiver na whitelist).

    Raises:
        ValueError: Se o label nao estiver na whitelist.
    """
    if label not in ALLOWED_NEO4J_LABELS:
        raise ValueError(
            f"Label Neo4j invalida: '{label}'. "
            f"Labels permitidas: {sorted(ALLOWED_NEO4J_LABELS)}"
        )
    return label


def validate_neo4j_property(prop: str) -> str:
    """Valida que uma propriedade Neo4j esta na whitelist.

    Usar antes de interpolar nomes de propriedades em queries Cypher
    via f-string. Previne Cypher Injection.

    Args:
        prop: Nome da propriedade Neo4j a validar.

    Returns:
        A propriedade validada.

    Raises:
        ValueError: Se a propriedade nao estiver na whitelist.
    """
    if prop not in ALLOWED_NEO4J_PROPERTIES:
        raise ValueError(
            f"Propriedade Neo4j invalida: '{prop}'. "
            f"Propriedades permitidas: {sorted(ALLOWED_NEO4J_PROPERTIES)}"
        )
    return prop


# Texto de ajuda do argumento --force usado em múltiplos subcomandos da CLI
FORCAR_REEXECUCAO_HELP_TEXT = "Forçar re-execução de todas as etapas (ignora checkpoint)"

# Texto de ajuda do argumento --status usado em múltiplos subcomandos da CLI
CHECKPOINT_STATUS_HELP_TEXT = "Apenas exibir status do checkpoint e sair"
