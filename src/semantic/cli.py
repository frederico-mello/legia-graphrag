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
from typing import Optional

from dotenv import load_dotenv
from neo4j import GraphDatabase

from src.checkpoint import CheckpointManager
from src.constants import CHECKPOINT_STATUS_HELP_TEXT, require_env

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


def _parse_args() -> argparse.Namespace:
    """Faz parse dos argumentos de linha de comando."""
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
        help=CHECKPOINT_STATUS_HELP_TEXT,
    )
    return parser.parse_args()


def _import_embedder() -> Optional[object]:
    """Tenta importar o embedder. Retorna None se nao disponivel."""
    try:
        from src.embedder import get_embedder

        api_key = os.getenv("OPENROUTER_API_KEY", "")
        if not api_key:
            return None
        print("  🧠 Usando embedder para SIMILAR_TO...")
        return get_embedder()
    except Exception as e:
        logger.debug("Embedder nao disponivel: %s", e)
        return None


def _init_checkpoint(driver, args: argparse.Namespace) -> CheckpointManager:
    """Inicializa e gerencia o checkpoint baseado nos argumentos."""
    checkpoint = CheckpointManager(driver, "semantic_v1", SEMANTIC_STEPS)
    checkpoint.init()

    if args.reset:
        print("\n🔄 Resetando checkpoint...")
        checkpoint.reset()
    elif args.force:
        print("\n⚡ Modo forçado: resetando checkpoint para reexecutar todas as etapas")
        checkpoint.reset()

    return checkpoint


def _run_step(
    driver,
    step_name: str,
    skip_flag: bool,
    checkpoint: CheckpointManager,
    step_func,
    **kwargs,
) -> int:
    """Executa um passo do pipeline se nao estiver pulado ou ja concluido.

    Returns:
        Numero de relacionamentos criados.
    """
    if skip_flag:
        print(f"\n  ⏭️  {step_name} - pulado via flag...")
        return 0
    if checkpoint.is_step_done(step_name):
        print(f"\n  ⏭️  {step_name} ja criado - pulando...")
        return 0

    count = step_func(driver, **kwargs)
    checkpoint.mark_step_done(step_name)
    return count


def main(_args: argparse.Namespace | None = None):
    """Funcao principal.

    Args:
        _args: Namespace opcional com argumentos já parseados.
               Se None, faz parse de sys.argv (modo CLI tradicional).
    """
    args = _args if _args is not None else _parse_args()

    print("\n🚀 Iniciando criacao de relacionamentos semanticos avancados...")
    print(f"   URI: {NEO4J_URI}")
    print(f"   Threshold SIMILAR_TO: {args.similarity_threshold}")

    embedder = _import_embedder()

    driver = None
    try:
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")

        checkpoint = _init_checkpoint(driver, args)

        if args.status:
            checkpoint.print_status("Semantic")
            return

        if checkpoint.is_pipeline_completed() and not args.force:
            print(
                "\n📦 Relacionamentos semânticos já concluídos! "
                "Use --force para reexecutar ou --reset para começar do zero."
            )
            checkpoint.print_status("Semantic")
            return

        stats = SemanticRelationshipsStats()

        stats.discute_sobre_created = _run_step(
            driver,
            "discute_sobre_created",
            args.skip_discute_sobre,
            checkpoint,
            create_discute_sobre_relationships,
        )

        stats.mentions_created = _run_step(
            driver,
            "mentions_created",
            args.skip_mentions,
            checkpoint,
            create_mentions_relationships,
        )

        stats.similar_to_created = _run_step(
            driver,
            "similar_to_created",
            args.skip_similar_to,
            checkpoint,
            create_similar_to_relationships,
            embedder=embedder,
            threshold=args.similarity_threshold,
            max_pairs=args.max_similar_pairs,
            batch_size=args.embedding_batch_size,
            last_processed_chunk_id=args.last_chunk_id,
        )

        checkpoint.mark_completed()

        verify_relationships(driver)

        print("\n✅ Relacionamentos semanticos avancados concluidos!")
        print(f"   📊 DISCUTE_SOBRE: {stats.discute_sobre_created}")
        print(f"   📊 MENTIONS: {stats.mentions_created}")
        print(f"   📊 SIMILAR_TO: {stats.similar_to_created}")

        checkpoint.print_status("Semantic")

    except Exception:
        logger.exception("Erro durante a criacao de relacionamentos")
        raise
    finally:
        if driver is not None:
            driver.close()


if __name__ == "__main__":
    main()
