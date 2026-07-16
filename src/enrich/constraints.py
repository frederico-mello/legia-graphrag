"""
Criacao de constraints e indices no Neo4J.
"""

import logging

from src.constants import validate_neo4j_label, validate_neo4j_property
from src.embedder import OLLAMA_EMBED_DIMENSIONS

logger = logging.getLogger(__name__)


def create_constraints(driver):
    """Cria constraints de unicidade para os labels do grafo."""
    print("\n🔧 Criando constraints de unicidade...")

    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Norma) REQUIRE n.id_norma IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Artigo) REQUIRE (n.id_norma, n.numero) IS NODE KEY",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Tema) REQUIRE n.nome IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Orgao) REQUIRE n.nome IS UNIQUE",
    ]

    with driver.session() as session:
        for constraint in constraints:
            try:
                session.run(constraint)
                print("  ✅ Constraint criada")
            except Exception as e:
                logger.debug("Erro ao criar constraint: %s", e)

    print("  ✅ Constraints criadas")


def create_keyword_indexes(driver):
    """Cria indices B-tree e full-text para o label Keyword."""
    print("\n📇 Criando indices para Keyword...")

    indexes = [
        "CREATE INDEX keyword_termo IF NOT EXISTS FOR (k:Keyword) ON (k.termo)",
        "CREATE FULLTEXT INDEX keyword_fulltext IF NOT EXISTS FOR (k:Keyword) ON EACH [k.termo]",
    ]

    with driver.session() as session:
        for index_query in indexes:
            try:
                session.run(index_query)
                print("  ✅ Indice criado")
            except Exception as e:
                logger.debug("Erro ao criar indice: %s", e)

    print("  ✅ Indices para Keyword criados")


def create_vector_indexes(driver):
    """
    Cria indices vetoriais no Neo4J para busca semantica.

    Cria indices para:
    - Chunk.embedding (1024 dimensoes) — busca em legislação
    - NewsChunk.embedding (1024 dimensoes) — busca em notícias
    - Tema.embedding (1024 dimensoes)
    """
    print("\n🧬 Criando indices vetoriais...")

    # NOTE: SiteChunk desabilitado temporariamente (sem dados)
    vector_indexes = [
        {
            "name": "legia",
            "label": "Chunk",
            "property": "embedding",
            "dimensions": OLLAMA_EMBED_DIMENSIONS,
        },
        {
            "name": "news_chunks",
            "label": "NewsChunk",
            "property": "embedding",
            "dimensions": OLLAMA_EMBED_DIMENSIONS,
        },
        {
            "name": "tema_embedding_index",
            "label": "Tema",
            "property": "embedding",
            "dimensions": OLLAMA_EMBED_DIMENSIONS,
        },
    ]

    with driver.session() as session:
        for idx in vector_indexes:
            safe_label = validate_neo4j_label(idx["label"])
            safe_prop = validate_neo4j_property(idx["property"])
            query = f"""
            CREATE VECTOR INDEX {idx["name"]} IF NOT EXISTS
            FOR (n:{safe_label})
            ON n.{safe_prop}
            OPTIONS {{
                indexProvider: 'vector-1.0',
                indexConfig: {{
                    `vector.dimensions`: {idx["dimensions"]},
                    `vector.similarity_function`: 'cosine'
                }}
            }}
            """
            try:
                session.run(query)
                print(
                    f"  ✅ Indice vetorial '{idx['name']}' criado "
                    f"({idx['label']}.{idx['property']}, {idx['dimensions']}d)"
                )
            except Exception as e:
                logger.debug("Erro ao criar indice vetorial '%s': %s", idx["name"], e)

    print("  ✅ Indices vetoriais criados")
