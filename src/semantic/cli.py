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

from src.checkpoint import CheckpointManager
from src.constants import require_env

from .discute import create_discute_sobre_relationships
from .mentions import create_mentions_relationships
from .similarity import (
    DEFAULT_EMBEDDING_BATCH_SIZE,
    DEFAULT_MAX_SIMILAR_PAIRS,
    DEFAULT_PAIR_BATCH_SIZE,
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

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

SIMILARITY_THRESHOLD = float(
    os.getenv("SIMILARITY_THRESHOLD", str(DEFAULT_SIMILARITY_THRESHOLD))
)
MAX_SIMILAR_PAIRS = int(os.getenv("MAX_SIMILAR_PAIRS", str(DEFAULT_MAX_SIMILAR_PAIRS)))
EMBEDDING_BATCH_SIZE = int(
    os.getenv("EMBEDDING_BATCH_SIZE", str(DEFAULT_EMBEDDING_BATCH_SIZE))
)


SEMANTIC_STEPS = [
    "discute_sobre_created",
    "mentions_created",
    "similar_to_created",
]


@dataclass
class SemanticRelationshipsStats:
    """Estatisticas da criacao de relacionamentos semanticos."""

    discute_sobre_created: int = 0
    mentions_created: int = 0
    similar_to_created: int = 0
    errors: int = 0


def main(_args: argparse.Namespace | None = None):
    """Funcao principal.

    Args:
        _args: Namespace opcional com argumentos já parseados.
               Se None, faz parse de sys.argv (modo CLI tradicional).
    """
    if _args is not None:
        args = _args
    else:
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
            "--max-similar-pairs",
            type=int,
            default=MAX_SIMILAR_PAIRS,
            help=f"Maximo de pares SIMILAR_TO a criar (default: {MAX_SIMILAR_PAIRS})",
        )
        parser.add_argument(
            "--embedding-batch-size",
            type=int,
            default=EMBEDDING_BATCH_SIZE,
            help=f"Tamanho do batch de chunks (default: {EMBEDDING_BATCH_SIZE})",
        )
        parser.add_argument(
            "--pair-batch-size",
            type=int,
            default=DEFAULT_PAIR_BATCH_SIZE,
            help=f"Tamanho do batch de inserts UNWIND (default: {DEFAULT_PAIR_BATCH_SIZE})",
        )
        parser.add_argument(
            "--last-chunk-id",
            type=str,
            default=None,
            help="ID do ultimo chunk processado (para retomada)",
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
        parser.add_argument(
            "--force",
            action="store_true",
            help="Forçar re-execução de todas as etapas (ignora checkpoint)",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Resetar checkpoint e iniciar do zero",
        )
        parser.add_argument(
            "--status",
            action="store_true",
            help="Apenas exibir status do checkpoint e sair",
        )
        args = parser.parse_args()

    print("\n🚀 Iniciando criacao de relacionamentos semanticos avancados...")
    print(f"   URI: {NEO4J_URI}")
    print(f"   Threshold SIMILAR_TO: {args.similarity_threshold}")

    # Tenta importar embedder
    embedder = None
    try:
        from src.embedder import get_embedder  # type: ignore[import]

        api_key = os.getenv("OPENROUTER_API_KEY", "")
        if api_key:
            print("  🧠 Usando embedder (Ollama) para SIMILAR_TO...")
            embedder = get_embedder()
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

        # Inicializa checkpoint
        checkpoint = CheckpointManager(driver, "semantic_v1", SEMANTIC_STEPS)
        checkpoint.init()

        # Se --status, apenas mostra o status e sai
        if args.status:
            checkpoint.print_status("Semantic")
            return

        # Se --reset ou --force, limpa o checkpoint
        if args.reset:
            print("\n🔄 Resetando checkpoint...")
            checkpoint.reset()
        elif args.force:
            print(
                "\n⚡ Modo forçado: resetando checkpoint para reexecutar "
                "todas as etapas"
            )
            checkpoint.reset()

        # Verifica se o pipeline já foi concluído
        if checkpoint.is_pipeline_completed() and not args.force:
            print(
                "\n📦 Relacionamentos semânticos já concluídos! "
                "Use --force para reexecutar ou --reset para começar do zero."
            )
            checkpoint.print_status("Semantic")
            return

        stats = SemanticRelationshipsStats()

        # Cria DISCUTE_SOBRE
        if not args.skip_discute_sobre:
            if checkpoint.is_step_done("discute_sobre_created"):
                print("\n  ⏭️  DISCUTE_SOBRE já criado - pulando...")
            else:
                stats.discute_sobre_created = create_discute_sobre_relationships(driver)
                checkpoint.mark_step_done("discute_sobre_created")

        # Cria MENTIONS
        if not args.skip_mentions:
            if checkpoint.is_step_done("mentions_created"):
                print("\n  ⏭️  MENTIONS já criado - pulando...")
            else:
                stats.mentions_created = create_mentions_relationships(driver)
                checkpoint.mark_step_done("mentions_created")

        # Cria SIMILAR_TO
        if not args.skip_similar_to:
            if checkpoint.is_step_done("similar_to_created"):
                print("\n  ⏭️  SIMILAR_TO já criado - pulando...")
            else:
                stats.similar_to_created = create_similar_to_relationships(
                    driver,
                    embedder=embedder,
                    threshold=args.similarity_threshold,
                    max_pairs=args.max_similar_pairs,
                    batch_size=args.embedding_batch_size,
                    last_processed_chunk_id=args.last_chunk_id,
                )
                checkpoint.mark_step_done("similar_to_created")

        # Marca pipeline como concluído
        checkpoint.mark_completed()

        # Verifica resultados
        verify_relationships(driver)

        print("\n✅ Relacionamentos semanticos avancados concluidos!")
        print(f"   📊 DISCUTE_SOBRE: {stats.discute_sobre_created}")
        print(f"   📊 MENTIONS: {stats.mentions_created}")
        print(f"   📊 SIMILAR_TO: {stats.similar_to_created}")

        checkpoint.print_status("Semantic")

    except Exception as e:
        logger.error("Erro durante a criacao de relacionamentos: %s", e)
    finally:
        if driver is not None:
            driver.close()


if __name__ == "__main__":
    main()
