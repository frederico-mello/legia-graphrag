"""
CLI para enriquecimento do grafo Neo4J.

Uso:
    python enrich_graph.py
    python enrich_graph.py --help
    python -m enrich.cli
"""

import argparse
import logging
import os
import sys

from dotenv import load_dotenv
from neo4j import GraphDatabase

from constants import require_env
from embedder import (
    OllamaEmbedder,
    OLLAMA_BASE_URL,
    OLLAMA_EMBED_MODEL,
)
from .constraints import create_constraints, create_keyword_indexes, create_vector_indexes
from .articles import extract_articles_batch
from .themes import enrich_themes, enrich_orgaos
from .keywords import enrich_keywords
from .norms import enrich_normas, create_norma_norma_relationships
from .embeddings import generate_chunk_embeddings, generate_tema_embeddings

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Carrega variaveis de ambiente
load_dotenv()

# =============================================================================
# Configuracoes
# =============================================================================

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")


def verify_enrichment(driver):
    """Verifica o enriquecimento do grafo exibindo contagens."""
    print("\n🔍 Verificando enriquecimento do grafo...")

    queries = {
        "Chunks": "MATCH (c:Chunk) RETURN count(c) AS count",
        "Normas": "MATCH (n:Norma) RETURN count(n) AS count",
        "Artigos": "MATCH (a:Artigo) RETURN count(a) AS count",
        "Temas": "MATCH (t:Tema) RETURN count(t) AS count",
        "Orgaos": "MATCH (o:Orgao) RETURN count(o) AS count",
        "Keywords": "MATCH (k:Keyword) RETURN count(k) AS count",
        "HAS_ARTIGO": "MATCH (:Chunk)-[:HAS_ARTIGO]->(:Artigo) RETURN count(*) AS count",
        "REGULAMENTA": "MATCH (:Norma)-[:REGULAMENTA]->(:Tema) RETURN count(*) AS count",
        "APLICA_A": "MATCH (:Norma)-[:APLICA_A]->(:Orgao) RETURN count(*) AS count",
        "ALTERA": "MATCH (:Norma)-[:ALTERA]->(:Norma) RETURN count(*) AS count",
        "REVOGA": "MATCH (:Norma)-[:REVOGA]->(:Norma) RETURN count(*) AS count",
        "SUPERSEEDS": "MATCH (:Norma)-[:SUPERSEEDS]->(:Norma) RETURN count(*) AS count",
        "Chunks c/ embedding": (
            "MATCH (c:Chunk) WHERE c.embedding IS NOT NULL "
            "RETURN count(c) AS count"
        ),
        "Temas c/ embedding": (
            "MATCH (t:Tema) WHERE t.embedding IS NOT NULL "
            "RETURN count(t) AS count"
        ),
    }

    with driver.session() as session:
        for label, query in queries.items():
            result = session.run(query)
            record = list(result)
            count = record[0]['count'] if record else 0
            print(f"  📌 {label}: {count}")


def main():
    """Funcao principal - orquestra todo o processo de enriquecimento."""
    parser = argparse.ArgumentParser(
        description="Enriquece o grafo Neo4J com labels semanticos e embeddings"
    )
    parser.add_argument(
        "--skip-embeddings",
        action="store_true",
        help="Pular geracao de embeddings (Chunks e Temas)",
    )
    parser.add_argument(
        "--skip-articles",
        action="store_true",
        help="Pular extracao de artigos",
    )
    parser.add_argument(
        "--skip-keywords",
        action="store_true",
        help="Pular extracao de keywords via TF-IDF",
    )
    parser.add_argument(
        "--skip-norma-relationships",
        action="store_true",
        help="Pular criacao de relacionamentos Norma-Norma",
    )

    args = parser.parse_args()

    print(f"\n🚀 Iniciando enriquecimento do grafo Neo4J (versao unificada)...")
    print(f"   URI: {NEO4J_URI}")
    print(f"   Embedder: Ollama ({OLLAMA_EMBED_MODEL}) @ {OLLAMA_BASE_URL}")

    driver = None
    try:
        # Conecta ao Neo4J
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")

        # Inicializa o embedder Ollama
        embedder = OllamaEmbedder() if not args.skip_embeddings else None

        # Passo 1: Criar constraints
        create_constraints(driver)

        # Passo 2: Criar indices para Keyword
        create_keyword_indexes(driver)

        # Passo 3: Criar indices vetoriais
        create_vector_indexes(driver)

        # Passo 4: Verificar normas existentes
        enrich_normas(driver)

        # Passo 5: Extrair artigos dos chunks (versao otimizada)
        if not args.skip_articles:
            extract_articles_batch(driver)

        # Passo 6: Criar temas
        enrich_themes(driver)

        # Passo 7: Criar orgaos
        enrich_orgaos(driver)

        # Passo 8: Extrair keywords via TF-IDF
        if not args.skip_keywords:
            enrich_keywords(driver)

        # Passo 9: Criar relacionamentos Norma-Norma
        if not args.skip_norma_relationships:
            create_norma_norma_relationships(driver)

        # Passo 10: Gerar embeddings para Chunks
        if not args.skip_embeddings:
            generate_chunk_embeddings(driver, embedder)

        # Passo 11: Gerar embeddings para Temas
        if not args.skip_embeddings:
            generate_tema_embeddings(driver, embedder)

        # Passo 12: Verificar resultado final
        verify_enrichment(driver)

        print("\n✅ Enriquecimento concluido com sucesso!")

    except Exception as e:
        logger.error("Erro durante o enriquecimento: %s", e)
        raise
    finally:
        if driver is not None:
            driver.close()
            print("  🔌 Conexao com Neo4J fechada")


if __name__ == "__main__":
    main()
