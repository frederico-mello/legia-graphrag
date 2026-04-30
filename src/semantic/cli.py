"""
CLI para criacao de relacionamentos semanticos avancados.

Uso:
    python -m semantic.cli [--similarity-threshold 0.8]
    python semantic/cli.py [--similarity-threshold 0.8]
"""

import argparse
import logging
import os
from dataclasses import dataclass

from dotenv import load_dotenv
from neo4j import GraphDatabase

from src.constants import require_env

from .discute import create_discute_sobre_relationships
from .mentions import create_mentions_relationships
from .similarity import (
    DEFAULT_EMBEDDING_BATCH_SIZE,
    DEFAULT_MAX_SIMILAR_PAIRS,
    DEFAULT_SIMILARITY_THRESHOLD,
    create_similar_to_relationships,
)
from .verify import verify_relationships

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Carrega variaveis de ambiente
load_dotenv()

# ============================================================================
# Configuracoes
# ============================================================================

NEO4J_URI = os.getenv("NEO4J_URI", "neo4j+s://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

SIMILARITY_THRESHOLD = float(
    os.getenv("SIMILARITY_THRESHOLD", str(DEFAULT_SIMILARITY_THRESHOLD))
)
MAX_SIMILAR_PAIRS = int(
    os.getenv("MAX_SIMILAR_PAIRS", str(DEFAULT_MAX_SIMILAR_PAIRS))
)
EMBEDDING_BATCH_SIZE = int(
    os.getenv("EMBEDDING_BATCH_SIZE", str(DEFAULT_EMBEDDING_BATCH_SIZE))
)


@dataclass
class SemanticRelationshipsStats:
    """Estatisticas da criacao de relacionamentos semanticos."""

    discute_sobre_created: int = 0
    mentions_created: int = 0
    similar_to_created: int = 0
    errors: int = 0


def main():
    """Funcao principal."""
    parser = argparse.ArgumentParser(
        description="Cria relacionamentos semanticos avancados"
    )
    parser.add_argument(
        "--similarity-threshold",
        type=float,
        default=SIMILARITY_THRESHOLD,
        help=f"Threshold de similaridade para SIMILAR_TO "
        f"(default: {SIMILARITY_THRESHOLD})",
    )
    parser.add_argument(
        "--skip-discute-sobre",
        action="store_true",
        help="Pular criacao de DISCUTE_SOBRE",
    )
    parser.add_argument(
        "--skip-mentions",
        action="store_true",
        help="Pular criacao de MENTIONS",
    )
    parser.add_argument(
        "--skip-similar-to",
        action="store_true",
        help="Pular criacao de SIMILAR_TO",
    )

    args = parser.parse_args()

    print(f"\n🚀 Iniciando criacao de relacionamentos semanticos avancados...")
    print(f"   URI: {NEO4J_URI}")
    print(f"   Threshold SIMILAR_TO: {args.similarity_threshold}")

    # Tenta importar embedder
    embedder = None
    try:
        from src.embedder import OpenRouterEmbedder  # type: ignore[import]

        api_key = os.getenv("OPENROUTER_API_KEY", "")
        if api_key:
            print("  🧠 Usando embedder (Ollama) para SIMILAR_TO...")
            embedder = OpenRouterEmbedder(api_key=api_key)
    except ImportError:
        pass
    except Exception as e:
        logger.debug("Embedder nao disponivel: %s", e)

    driver = None
    try:
        # Conecta ao Neo4J
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")

        stats = SemanticRelationshipsStats()

        # Cria DISCUTE_SOBRE
        if not args.skip_discute_sobre:
            stats.discute_sobre_created = create_discute_sobre_relationships(driver)

        # Cria MENTIONS
        if not args.skip_mentions:
            stats.mentions_created = create_mentions_relationships(driver)

        # Cria SIMILAR_TO
        if not args.skip_similar_to:
            stats.similar_to_created = create_similar_to_relationships(
                driver,
                embedder=embedder,
                threshold=args.similarity_threshold,
                max_pairs=MAX_SIMILAR_PAIRS,
                batch_size=EMBEDDING_BATCH_SIZE,
            )

        # Verifica resultados
        verify_relationships(driver)

        print("\n✅ Relacionamentos semanticos avancados concluidos!")
        print(f"   📊 DISCUTE_SOBRE: {stats.discute_sobre_created}")
        print(f"   📊 MENTIONS: {stats.mentions_created}")
        print(f"   📊 SIMILAR_TO: {stats.similar_to_created}")

    except Exception as e:
        logger.error("Erro durante a criacao de relacionamentos: %s", e)
    finally:
        if driver is not None:
            driver.close()


if __name__ == "__main__":
    main()
