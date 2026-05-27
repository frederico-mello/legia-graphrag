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

from src.constants import require_env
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
            help="Apenas exibir status do checkpoint e sair",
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

        # Passo 1: Criar constraints
        _run_step(driver, "constraints_created", create_constraints, driver)

        # Passo 2: Criar indices para Keyword
        _run_step(driver, "keyword_indexes_created", create_keyword_indexes, driver)

        # Passo 3: Criar indices vetoriais
        _run_step(driver, "vector_indexes_created", create_vector_indexes, driver)

        # Passo 4: Verificar normas existentes
        _run_step(driver, "normas_enriched", enrich_normas, driver)

        # Passo 5: Extrair artigos dos chunks (versao otimizada)
        if not args.skip_articles:
            _run_step(driver, "articles_extracted", extract_articles_batch, driver)
        elif not is_step_done(driver, "articles_extracted"):
            print("\n  ⏭️  Etapa 'articles_extracted' pulada (--skip-articles)")
            mark_step_done(driver, "articles_extracted")

        # Passo 6: Criar temas
        if not args.skip_themes:
            _run_step(driver, "themes_enriched", enrich_themes, driver)
        elif not is_step_done(driver, "themes_enriched"):
            print("\n  ⏭️  Etapa 'themes_enriched' pulada (--skip-themes)")
            mark_step_done(driver, "themes_enriched")

        # Passo 7: Criar orgaos
        if not args.skip_orgaos:
            _run_step(driver, "orgaos_enriched", enrich_orgaos, driver)
        elif not is_step_done(driver, "orgaos_enriched"):
            print("\n  ⏭️  Etapa 'orgaos_enriched' pulada (--skip-orgaos)")
            mark_step_done(driver, "orgaos_enriched")

        # Passo 8: Extrair keywords via TF-IDF
        if not args.skip_keywords:
            _run_step(driver, "keywords_enriched", enrich_keywords, driver)
        elif not is_step_done(driver, "keywords_enriched"):
            print("\n  ⏭️  Etapa 'keywords_enriched' pulada (--skip-keywords)")
            mark_step_done(driver, "keywords_enriched")

        # Passo 9: Criar relacionamentos Norma-Norma
        if not args.skip_norma_relationships:
            _run_step(
                driver,
                "norma_relationships_created",
                create_norma_norma_relationships,
                driver,
            )
        elif not is_step_done(driver, "norma_relationships_created"):
            print(
                "\n  ⏭️  Etapa 'norma_relationships_created' "
                "pulada (--skip-norma-relationships)"
            )
            mark_step_done(driver, "norma_relationships_created")

        # Passo 10: Gerar embeddings para Chunks
        if not args.skip_embeddings:
            _run_step(
                driver,
                "chunk_embeddings_generated",
                generate_chunk_embeddings,
                driver,
                embedder,
            )
        elif not is_step_done(driver, "chunk_embeddings_generated"):
            print(
                "\n  ⏭️  Etapa 'chunk_embeddings_generated' pulada (--skip-embeddings)"
            )
            mark_step_done(driver, "chunk_embeddings_generated")

        # Passo 11: Gerar embeddings para Temas
        if not args.skip_embeddings:
            _run_step(
                driver,
                "tema_embeddings_generated",
                generate_tema_embeddings,
                driver,
                embedder,
            )
        elif not is_step_done(driver, "tema_embeddings_generated"):
            print("\n  ⏭️  Etapa 'tema_embeddings_generated' pulada (--skip-embeddings)")
            mark_step_done(driver, "tema_embeddings_generated")

        # Marca pipeline como concluído
        mark_pipeline_completed(driver)

        # Verificar resultado final
        verify_enrichment(driver)

        print_checkpoint_status(driver)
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
