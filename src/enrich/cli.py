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

from dotenv import load_dotenv
from neo4j import GraphDatabase

from src.constants import CHECKPOINT_STATUS_HELP_TEXT, require_env
from src.embedder import (
    OLLAMA_EMBED_MODEL,
    OllamaEmbedder,
)

from .articles import extract_articles_batch
from .constraints import (
    create_constraints,
    create_keyword_indexes,
    create_vector_indexes,
)
from .embeddings import generate_chunk_embeddings, generate_tema_embeddings
from .keywords import enrich_keywords
from .norms import create_norma_norma_relationships, enrich_normas
from .themes import enrich_orgaos, enrich_themes

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Carrega variaveis de ambiente
load_dotenv()

# =============================================================================
# Configuracoes
# =============================================================================

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

# =============================================================================
# Checkpoint - Estado do Pipeline de Enriquecimento
# =============================================================================

CHECKPOINT_NODE = "EnrichmentCheckpoint"
CHECKPOINT_ID = "pipeline_state"

# Etapas do pipeline e seus nomes no checkpoint
PIPELINE_STEPS = [
    "constraints_created",
    "keyword_indexes_created",
    "vector_indexes_created",
    "normas_enriched",
    "articles_extracted",
    "themes_enriched",
    "orgaos_enriched",
    "keywords_enriched",
    "norma_relationships_created",
    "chunk_embeddings_generated",
    "tema_embeddings_generated",
]


def init_checkpoint(driver):
    """Inicializa o nó de checkpoint se não existir."""
    with driver.session() as session:
        session.run(
            f"MERGE (n:{CHECKPOINT_NODE} {{id: $id}}) "
            "ON CREATE SET n.created_at = datetime()",
            id=CHECKPOINT_ID,
        )


def reset_checkpoint(driver):
    """Reseta todos os checkpoints para forçar re-execução completa."""
    with driver.session() as session:
        # Remove todas as propriedades de etapa do nó de checkpoint
        session.run(
            f"MERGE (n:{CHECKPOINT_NODE} {{id: $id}}) "
            "ON CREATE SET n.created_at = datetime() "
            "ON MATCH SET n.created_at = coalesce(n.created_at, datetime())",
            id=CHECKPOINT_ID,
        )
        for step in PIPELINE_STEPS:
            session.run(
                f"MATCH (n:{CHECKPOINT_NODE} {{id: $id}}) REMOVE n.{step}",
                id=CHECKPOINT_ID,
            )
        session.run(
            f"MATCH (n:{CHECKPOINT_NODE} {{id: $id}}) SET n.completed_at = null",
            id=CHECKPOINT_ID,
        )
    print("  🔄 Checkpoint resetado com sucesso!")


def is_step_done(driver, step_name):
    """Verifica se uma etapa já foi concluída."""
    with driver.session() as session:
        result = session.run(
            f"MATCH (n:{CHECKPOINT_NODE} {{id: $id}}) RETURN n.{step_name} AS done",
            id=CHECKPOINT_ID,
        )
        record = list(result)
        if not record:
            return False
        return record[0].get("done", False) is True


def mark_step_done(driver, step_name):
    """Marca uma etapa como concluída."""
    with driver.session() as session:
        session.run(
            f"MATCH (n:{CHECKPOINT_NODE} {{id: $id}}) "
            f"SET n.{step_name} = true, n.updated_at = datetime()",
            id=CHECKPOINT_ID,
        )


def mark_pipeline_completed(driver):
    """Marca o pipeline inteiro como concluído."""
    with driver.session() as session:
        session.run(
            f"MATCH (n:{CHECKPOINT_NODE} {{id: $id}}) SET n.completed_at = datetime()",
            id=CHECKPOINT_ID,
        )


def get_checkpoint_status(driver):
    """Retorna o status atual do checkpoint."""
    with driver.session() as session:
        result = session.run(
            f"MATCH (n:{CHECKPOINT_NODE} {{id: $id}}) RETURN n", id=CHECKPOINT_ID
        )
        record = list(result)
        if not record:
            return None
        node = record[0]["n"]
        status = {}
        for key, value in node.items():
            if key != "id":
                status[key] = value
        return status


def print_checkpoint_status(driver):
    """Exibe o status atual do checkpoint."""
    status = get_checkpoint_status(driver)
    if not status:
        print("  📌 Checkpoint: Não inicializado")
        return

    print("  📌 Status do Checkpoint:")
    completed = []
    pending = []
    for step in PIPELINE_STEPS:
        if status.get(step, False):
            completed.append(step)
        else:
            pending.append(step)

    if completed:
        print(f"     ✅ Concluídas ({len(completed)}/{len(PIPELINE_STEPS)}):")
        for step in completed:
            print(f"        - {step}")

    if pending:
        print(f"     ⏳ Pendentes ({len(pending)}/{len(PIPELINE_STEPS)}):")
        for step in pending:
            print(f"        - {step}")

    if status.get("completed_at"):
        print(f"     🏁 Pipeline concluído em: {status['completed_at']}")


def verify_enrichment(driver):
    """Verifica o enriquecimento do grafo exibindo contagens."""
    print("\n🔍 Verificando enriquecimento do grafo...")

    queries = {
        "Chunks (legislacao)": "MATCH (c:Chunk) RETURN count(c) AS count",
        "NewsChunks (noticias)": "MATCH (c:NewsChunk) RETURN count(c) AS count",
        "Normas": "MATCH (n:Norma) RETURN count(n) AS count",
        "Artigos": "MATCH (a:Artigo) RETURN count(a) AS count",
        "Temas": "MATCH (t:Tema) RETURN count(t) AS count",
        "Orgaos": "MATCH (o:Orgao) RETURN count(o) AS count",
        "Keywords": "MATCH (k:Keyword) RETURN count(k) AS count",
        "HAS_ARTIGO": (
            "MATCH (:Chunk)-[:HAS_ARTIGO]->(:Artigo) RETURN count(*) AS count"
        ),
        "REGULAMENTA": (
            "MATCH (:Norma)-[:REGULAMENTA]->(:Tema) RETURN count(*) AS count"
        ),
        "APLICA_A": "MATCH (:Norma)-[:APLICA_A]->(:Orgao) RETURN count(*) AS count",
        "ALTERA": "MATCH (:Norma)-[:ALTERA]->(:Norma) RETURN count(*) AS count",
        "REVOGA": "MATCH (:Norma)-[:REVOGA]->(:Norma) RETURN count(*) AS count",
        "SUPERSEEDS": "MATCH (:Norma)-[:SUPERSEEDS]->(:Norma) RETURN count(*) AS count",
        "Chunks c/ embedding": (
            "MATCH (c:Chunk) WHERE c.embedding IS NOT NULL RETURN count(c) AS count"
        ),
        "NewsChunks c/ embedding": (
            "MATCH (c:NewsChunk) WHERE c.embedding IS NOT NULL RETURN count(c) AS count"
        ),
        "Temas c/ embedding": (
            "MATCH (t:Tema) WHERE t.embedding IS NOT NULL RETURN count(t) AS count"
        ),
    }

    with driver.session() as session:
        for label, query in queries.items():
            result = session.run(query)
            record = list(result)
            count = record[0]["count"] if record else 0
            print(f"  📌 {label}: {count}")


def _run_step(driver, step_name, step_func, *args, **kwargs):
    """Executa uma etapa verificando o checkpoint.
    Retorna True se executou, False se pulou."""
    if is_step_done(driver, step_name):
        print(f"\n  ⏭️  Etapa '{step_name}' já concluída - pulando...")
        return False

    print(f"\n  ▶️  Executando etapa '{step_name}'...")
    step_func(*args, **kwargs)
    mark_step_done(driver, step_name)
    print(f"  ✅ Etapa '{step_name}' concluída!")
    return True


def _execute_step(driver, step_name, step_func, skip_flag, skip_reason, *args):
    """Executa uma etapa ou pula com base no flag de skip.

    Se skip_flag for True e a etapa ainda nao foi concluida,
    marca-a como concluida no checkpoint.

    Args:
        driver: Conexao Neo4j.
        step_name: Nome da etapa (para checkpoint).
        step_func: Funcao a executar.
        skip_flag: Se True, pula a execucao.
        skip_reason: Mensagem para o log de skip (ex: "--skip-articles").
        *args: Argumentos posicionais extras para step_func.

    Returns:
        True se executou, False se pulou.
    """
    if skip_flag:
        if not is_step_done(driver, step_name):
            print(f"\n  ⏭️  Etapa '{step_name}' pulada ({skip_reason})")
            mark_step_done(driver, step_name)
        return False
    return _run_step(driver, step_name, step_func, *args)


def _execute_pipeline_steps(args, driver, embedder):
    """Executa todas as etapas do pipeline de enriquecimento."""
    # Passos 1-4: etapas obrigatorias (sem skip)
    _execute_step(driver, "constraints_created", create_constraints, False, "", driver)
    _execute_step(
        driver, "keyword_indexes_created", create_keyword_indexes, False, "", driver
    )
    _execute_step(
        driver, "vector_indexes_created", create_vector_indexes, False, "", driver
    )
    _execute_step(driver, "normas_enriched", enrich_normas, False, "", driver)

    # Passo 5: Extrair artigos
    _execute_step(
        driver,
        "articles_extracted",
        extract_articles_batch,
        args.skip_articles,
        "--skip-articles",
        driver,
    )

    # Passo 6: Criar temas
    _execute_step(
        driver,
        "themes_enriched",
        enrich_themes,
        args.skip_themes,
        "--skip-themes",
        driver,
    )

    # Passo 7: Criar orgaos
    _execute_step(
        driver,
        "orgaos_enriched",
        enrich_orgaos,
        args.skip_orgaos,
        "--skip-orgaos",
        driver,
    )

    # Passo 8: Extrair keywords
    _execute_step(
        driver,
        "keywords_enriched",
        enrich_keywords,
        args.skip_keywords,
        "--skip-keywords",
        driver,
    )

    # Passo 9: Relacionamentos Norma-Norma
    _execute_step(
        driver,
        "norma_relationships_created",
        create_norma_norma_relationships,
        args.skip_norma_relationships,
        "--skip-norma-relationships",
        driver,
    )

    # Passo 10: Embeddings de Chunks
    _execute_step(
        driver,
        "chunk_embeddings_generated",
        generate_chunk_embeddings,
        args.skip_embeddings,
        "--skip-embeddings",
        driver,
        embedder,
    )

    # Passo 11: Embeddings de Temas
    _execute_step(
        driver,
        "tema_embeddings_generated",
        generate_tema_embeddings,
        args.skip_embeddings,
        "--skip-embeddings",
        driver,
        embedder,
    )


def main(_args: argparse.Namespace | None = None):
    """Funcao principal - orquestra todo o processo de enriquecimento.

    Args:
        _args: Namespace opcional com argumentos já parseados.
               Se None, faz parse de sys.argv (modo CLI tradicional).
    """
    if _args is not None:
        args = _args
    else:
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
            "--skip-themes",
            action="store_true",
            help="Pular criacao de temas",
        )
        parser.add_argument(
            "--skip-orgaos",
            action="store_true",
            help="Pular criacao de orgaos",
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
        parser.add_argument(
            "--force",
            action="store_true",
            help="Forçar re-execução de todas as etapas (ignora checkpoint)",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Resetar checkpoint e iniciar pipeline do zero",
        )
        parser.add_argument(
            "--status",
            action="store_true",
            help=CHECKPOINT_STATUS_HELP_TEXT,
        )
        args = parser.parse_args()

    print("\n🚀 Iniciando enriquecimento do grafo Neo4J (versao unificada)...")
    print(f"   Embedder: Ollama ({OLLAMA_EMBED_MODEL})")

    driver = None
    try:
        # Conecta ao Neo4J
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")

        # Inicializa/checkpoint
        init_checkpoint(driver)

        # Se --status, apenas mostra o status e sai
        if args.status:
            print_checkpoint_status(driver)
            return

        # Se --reset ou --force, limpa o checkpoint
        if args.reset:
            print("\n🔄 Resetando checkpoint...")
            reset_checkpoint(driver)
        elif args.force:
            print(
                "\n⚡ Modo forçado: resetando checkpoint para reexecutar "
                "todas as etapas"
            )
            reset_checkpoint(driver)

        # Inicializa o embedder Ollama
        embedder = OllamaEmbedder() if not args.skip_embeddings else None

        # Verifica se o pipeline já foi concluído (via completed_at)
        status = get_checkpoint_status(driver)
        if status and status.get("completed_at") and not args.force:
            print(
                "\n📦 Pipeline já concluído! Use --force para reexecutar "
                "ou --reset para começar do zero."
            )
            print_checkpoint_status(driver)
            return

        _execute_pipeline_steps(args, driver, embedder)

        # Marca pipeline como concluído
        mark_pipeline_completed(driver)

        # Verificar resultado final
        verify_enrichment(driver)

        print_checkpoint_status(driver)
        print("\n✅ Enriquecimento concluido com sucesso!")

    except Exception:
        logger.exception("Erro durante o enriquecimento")
        raise
    finally:
        if driver is not None:
            driver.close()
            print("  🔌 Conexao com Neo4J fechada")


if __name__ == "__main__":
    main()
