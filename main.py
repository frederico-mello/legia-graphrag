#!/usr/bin/env python3
"""
=============================================================================
 Legia GraphRAG — Interface Unificada de Linha de Comando
=============================================================================

Entry point consolidado para TODAS as operações do repositório Legia GraphRAG.
Fornece subcomandos para migração, enriquecimento, relacionamentos semânticos,
consultas e interface Gradio, sem necessidade de conhecer detalhes internos.

-----------------------------------------------------------------------------
 INSTRUÇÕES DE CONFIGURAÇÃO
-----------------------------------------------------------------------------

1. Crie um arquivo `.env` na raiz do projeto baseado no `.env.example`:

   cp .env.example .env

2. Preencha as variáveis obrigatórias no `.env`:

   [Neo4j]
   NEO4J_URI=bolt://127.0.0.1:7687
   NEO4J_USER=neo4j
   NEO4J_PASSWORD=sua-senha-neo4j
   NEO4J_DATABASE=neo4j

   [OpenSearch - para migração]
   OPENSEARCH_URI=https://ia-opensearch.tools.unesp.br
   OPENSEARCH_USER=admin
   OPENSEARCH_PASSWORD=sua-senha-opensearch
   OPENSEARCH_INDEX=leg20

   [Ollama - para embeddings]
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_EMBED_MODEL=bge-m3:latest

   [OpenRouter - para LLM nas queries]
   OPENROUTER_API_KEY=sk-or-v1-sua-chave-openrouter

3. Instale as dependências:

   pip install -r requirements.txt

4. Certifique-se de que o Ollama está rodando com o modelo bge-m3:

   ollama pull bge-m3:latest
   ollama serve

-----------------------------------------------------------------------------
 COMO EXECUTAR
-----------------------------------------------------------------------------

 Fluxo completo de primeira execução:

   # 1. Migrar dados do OpenSearch para o Neo4j
   python main.py migrate

   # 2. Repopular ementas e textos completos (se necessário)
   python main.py repopulate

   # 3. Enriquecer o grafo (artigos, temas, keywords, embeddings)
   python main.py enrich

   # 4. Criar relacionamentos semânticos avançados
   python main.py semantic

   # 5. Verificar status do grafo
   python main.py status

   # 6. Fazer uma consulta
   python main.py query "Quais normas regulamentam estágio na UNESP?"

   # 7. Iniciar interface Gradio
   python main.py ui

 Comandos rápidos:

   python main.py --help              # Ajuda geral
   python main.py migrate --help      # Ajuda do subcomando migrate
   python main.py query --hybrid "Normas sobre pós-graduação"
   python main.py enrich --skip-embeddings

-----------------------------------------------------------------------------
 VARIÁVEIS DE AMBIENTE NECESSÁRIAS
-----------------------------------------------------------------------------

 Obrigatórias (o programa aborta se ausentes):
   NEO4J_PASSWORD      — Senha do banco Neo4j
   OPENSEARCH_PASSWORD — Senha do OpenSearch (apenas para migrate/repopulate)
   OPENROUTER_API_KEY  — Chave da API OpenRouter (apenas para query/ui)
   OLLAMA_BASE_URL     — URL do servidor Ollama (apenas para embeddings)

 Opcionais (têm defaults):
   NEO4J_URI           — URI do Neo4j (default: bolt://127.0.0.1:7687)
   NEO4J_USER          — Usuário Neo4j (default: neo4j)
   OPENSEARCH_URI      — URI do OpenSearch
   OPENSEARCH_INDEX    — Índice OpenSearch (default: leg20)
   OLLAMA_EMBED_MODEL  — Modelo Ollama (default: bge-m3:latest)
   EMBEDDING_MODEL     — Nome do modelo de embedding (default: BAAI/bge-m3)
   LLM_MODEL           — Modelo LLM OpenRouter (default: qwen/qwen3.6-plus)
   HYBRID_ALPHA        — Peso vetorial na busca híbrida (default: 0.6)
   HYBRID_BETA         — Peso do grafo na busca híbrida (default: 0.4)
-----------------------------------------------------------------------------
"""

import argparse
import logging
import os
import sys

# Carrega .env ANTES de qualquer outro import que dependa de variáveis
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    print("⚠️  python-dotenv não instalado — variáveis devem ser carregadas manualmente")

# Configura logging básico (módulos específicos podem sobrescrever)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("legia.main")

# Suprime warnings de notificações do Neo4j (ex.: propriedade inexistente)
# que já são tratados via coalesce() nas queries de checkpoint
logging.getLogger("neo4j").setLevel(logging.ERROR)


# =============================================================================
# Helpers
# =============================================================================


def _require_env(var_name: str) -> str:
    """Exige variável de ambiente, abortando se ausente/vazia."""
    from src.constants import require_env

    return require_env(var_name)


def _check_neo4j_connection(driver) -> bool:
    """Verifica conectividade com Neo4j."""
    from neo4j import Query

    try:
        with driver.session() as session:
            result = session.run(Query("RETURN 1 AS ok"))
            record = result.single()
            return record is not None and record["ok"] == 1
    except Exception as e:
        logger.error("Falha na conexão com Neo4j: %s", e)
        return False


def _create_neo4j_driver():
    """Cria e retorna um driver Neo4j usando variáveis de ambiente."""
    from urllib.parse import urlparse

    from neo4j import GraphDatabase

    uri = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = _require_env("NEO4J_PASSWORD")

    scheme = urlparse(uri).scheme if "://" in uri else "desconhecido"
    logger.info("Conectando ao Neo4j: %s (esquema: %s)", uri, scheme)

    if scheme.endswith("+s"):
        logger.warning(
            "⚠️  Esquema com SSL (+s) detectado. "
            "Se houver erro 'Unable to retrieve "
            "routing information', troque para "
            "bolt:// ou neo4j:// (sem +s)."
        )

    driver = GraphDatabase.driver(uri, auth=(user, password))
    logger.info("Driver Neo4j criado: %s (esquema: %s)", type(driver).__name__, scheme)

    if not _check_neo4j_connection(driver):
        driver.close()
        sys.exit(1)
    return driver


# =============================================================================
# Subcomando: migrate
# =============================================================================


def cmd_migrate(args):
    """
    Migra dados do OpenSearch (leg20) para o Neo4j.

    Cria nós Norma, Artigo, Chunk, Tema, Orgao e seus relacionamentos.
    Equivalente a: python migrate_opensearch_to_neo4j.py
    """
    print("\n" + "=" * 60)
    print("🚀 MIGRAÇÃO: OpenSearch → Neo4j")
    print("=" * 60)

    from scripts.migrate_opensearch_to_neo4j import (
        BATCH_SIZE,
        EMBEDDING_DIMENSION,
        NEO4J_PASSWORD,
        NEO4J_URI,
        NEO4J_USER,
        OPENSEARCH_INDEX,
        OPENSEARCH_PASSWORD,
        OPENSEARCH_URI,
        OPENSEARCH_USER,
        MigrationPipeline,
    )
    from src.checkpoint import CheckpointManager

    MIGRATION_STEPS = [
        "indexes_created",
        "normas_migrated",
        "chunks_migrated",
        "artigos_migrated",
        "temas_migrated",
        "relationships_created",
    ]

    driver = _create_neo4j_driver()
    try:
        checkpoint = CheckpointManager(driver, "migration_v1", MIGRATION_STEPS)
        checkpoint.init()

        # Se --status, apenas mostra o status e sai
        if args.status:
            checkpoint.print_status("Migração")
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
                "\n📦 Migração já concluída! Use --force para reexecutar "
                "ou --reset para começar do zero."
            )
            checkpoint.print_status("Migração")
            return

        pipeline = MigrationPipeline(
            os_uri=OPENSEARCH_URI,
            os_user=OPENSEARCH_USER,
            os_password=OPENSEARCH_PASSWORD,
            os_index=OPENSEARCH_INDEX,
            neo4j_uri=NEO4J_URI,
            neo4j_user=NEO4J_USER,
            neo4j_password=NEO4J_PASSWORD,
            batch_size=args.batch_size or BATCH_SIZE,
        )

        if args.create_indexes_only:
            print("Modo: Criar apenas índices")
            if checkpoint.is_step_done("indexes_created"):
                print("  ⏭️  Índices já criados - pulando...")
            else:
                pipeline.neo4j_writer.create_indexes(EMBEDDING_DIMENSION)
                checkpoint.mark_step_done("indexes_created")
                print("  ✅ Índices criados!")
            pipeline.neo4j_writer.close()
            print("\n✅ Índices criados com sucesso.")
        else:
            stats = pipeline.run(
                create_indexes=not args.skip_indexes,
                use_embeddings=args.with_embeddings,
                checkpoint=checkpoint,
            )

            pipeline.neo4j_writer.close()

            # Marcar todas as etapas como concluídas após migração bem-sucedida
            for step in MIGRATION_STEPS:
                if not checkpoint.is_step_done(step):
                    checkpoint.mark_step_done(step)
            checkpoint.mark_completed()

            # Só exibe mensagem de conclusão se a migração foi executada
            if stats and (stats.normas_created > 0 or stats.batches_processed > 0):
                print("\n✅ Migração concluída.")

        checkpoint.print_status("Migração")
    finally:
        driver.close()


# =============================================================================
# Subcomando: repopulate
# =============================================================================


def cmd_repopulate(args):
    """
    Repopula ementa e full_text nas Normas do Neo4j a partir do OpenSearch.

    Util quando as Normas foram migradas sem os campos de texto completo.
    Equivalente a: python repopulate_normas.py
    """
    print("\n" + "=" * 60)
    print("🔄 REPOPULAÇÃO: ementa + full_text (OpenSearch → Neo4j)")
    print("=" * 60)

    import logging

    from scripts.repopulate_normas import RepopulatePipeline
    from src.checkpoint import CheckpointManager

    REPOPULATE_STEPS = [
        "verification_done",
        "ementa_repopulated",
        "full_text_repopulated",
        "embeddings_generated",
    ]

    _log = logging.getLogger(__name__)

    driver = _create_neo4j_driver()
    try:
        checkpoint = CheckpointManager(driver, "repopulate_v1", REPOPULATE_STEPS)
        checkpoint.init()

        # Se --status, apenas mostra o status e sai
        if args.status:
            checkpoint.print_status("Repopulação")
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
                "\n📦 Repopulação já concluída! Use --force para reexecutar "
                "ou --reset para começar do zero."
            )
            checkpoint.print_status("Repopulação")
            return

        pipeline = RepopulatePipeline(batch_size=args.batch_size)

        # Verificacao previa (a menos que --skip-check)
        if not args.skip_check:
            if checkpoint.is_step_done("verification_done"):
                print("  ⏭️  Verificação já realizada - pulando...")
            else:
                check_result = pipeline.check(sample_size=args.sample_size)
                print("\n" + check_result.display())

                if args.check_only:
                    print("\n✅ Verificacao previa concluida (--check-only).")
                    return

                if check_result.synced:
                    _log.info(
                        "Verificacao indica que os nos estao sincronizados. "
                        "Use --skip-check para forcar repopulacao."
                    )
                    print(
                        "\nOs dados parecem estar sincronizados. "
                        "Deseja executar a repopulacao mesmo assim? [s/N] "
                    )
                    try:
                        resposta = input().strip().lower()
                    except (EOFError, KeyboardInterrupt):
                        resposta = "n"
                    if resposta not in ("s", "sim", "y", "yes"):
                        print("Repopulacao cancelada.")
                        return
                    _log.info("Forcando repopulacao apesar da verificacao...")
                checkpoint.mark_step_done("verification_done")
        elif not checkpoint.is_step_done("verification_done"):
            checkpoint.mark_step_done("verification_done")

        pipeline.run(
            dry_run=args.dry_run,
            with_embeddings=not args.no_embeddings,
            checkpoint=checkpoint,
        )

        # Marcar etapas como concluídas
        checkpoint.mark_step_done("ementa_repopulated")
        checkpoint.mark_step_done("full_text_repopulated")
        if not args.no_embeddings:
            checkpoint.mark_step_done("embeddings_generated")
        checkpoint.mark_completed()

        print("\n✅ Repopulação concluída.")
        checkpoint.print_status("Repopulação")
    finally:
        driver.close()


# =============================================================================
# Subcomando: enrich
# =============================================================================


def cmd_enrich(args):
    """
    Executa o pipeline de enriquecimento do grafo.

    Cria: artigos, temas, órgãos, keywords (TF-IDF), relacionamentos
    Norma-Norma, embeddings de Chunks e Temas.
    Equivalente a: python -m enrich.cli
    """
    print("\n" + "=" * 60)
    print("🧠 ENRIQUECIMENTO: Artigos, Temas, Keywords, Embeddings")
    print("=" * 60)

    # Simula os argumentos que enrich.cli.main() espera
    sys.argv = [
        "enrich.cli",
    ]
    if args.skip_embeddings:
        sys.argv.append("--skip-embeddings")
    if args.skip_articles:
        sys.argv.append("--skip-articles")
    if args.skip_themes:
        sys.argv.append("--skip-themes")
    if args.skip_orgaos:
        sys.argv.append("--skip-orgaos")
    if args.skip_keywords:
        sys.argv.append("--skip-keywords")
    if args.skip_norma_relationships:
        sys.argv.append("--skip-norma-relationships")
    if args.force:
        sys.argv.append("--force")
    if args.reset:
        sys.argv.append("--reset")
    if args.status:
        sys.argv.append("--status")

    from src.enrich.cli import main as enrich_main

    enrich_main()


# =============================================================================
# Subcomando: semantic
# =============================================================================


def cmd_semantic(args):
    """
    Cria relacionamentos semânticos avançados no grafo.

    Cria: DISCUTE_SOBRE (Artigo→Tema), MENTIONS (Norma→Conceito),
    SIMILAR_TO (Chunk→Chunk) via índice vetorial.
    Equivalente a: python -m semantic.cli
    """
    print("\n" + "=" * 60)
    print("🔗 RELACIONAMENTOS SEMÂNTICOS: DISCUTE_SOBRE, MENTIONS, SIMILAR_TO")
    print("=" * 60)

    from src.semantic.cli import main as semantic_main

    # Simula os argumentos que semantic.cli.main() espera
    # O checkpoint é gerenciado internamente pelo semantic/cli.py
    sys.argv = ["semantic.cli"]
    if args.similarity_threshold is not None:
        sys.argv.extend(["--similarity-threshold", str(args.similarity_threshold)])
    if args.skip_discute_sobre:
        sys.argv.append("--skip-discute-sobre")
    if args.skip_mentions:
        sys.argv.append("--skip-mentions")
    if args.skip_similar_to:
        sys.argv.append("--skip-similar-to")
    if args.force:
        sys.argv.append("--force")
    if args.reset:
        sys.argv.append("--reset")
    if args.status:
        sys.argv.append("--status")

    semantic_main()


# =============================================================================
# Subcomando: embeddings
# =============================================================================


def cmd_embeddings(args):
    """
    Gera embeddings pendentes para Normas (ementa), Chunks ou Temas.

    Equivalente a:
      - python generate_ementa_embeddings.py  (--type ementa)
      - embedding via enrich (--type chunks|temas)
    """
    print("\n" + "=" * 60)
    print("🧬 GERAÇÃO DE EMBEDDINGS")
    print("=" * 60)

    from src.checkpoint import CheckpointManager

    EMBEDDINGS_STEPS = [
        "ementa_embeddings_generated",
        "chunk_embeddings_generated",
        "tema_embeddings_generated",
    ]

    embed_type = args.type

    driver = _create_neo4j_driver()
    try:
        checkpoint = CheckpointManager(driver, "embeddings_v1", EMBEDDINGS_STEPS)
        checkpoint.init()

        # Se --status, apenas mostra o status e sai
        if args.status:
            checkpoint.print_status("Embeddings")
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

        # Verifica se o pipeline já foi concluído (apenas para 'all')
        if (
            embed_type == "all"
            and checkpoint.is_pipeline_completed()
            and not args.force
        ):
            print(
                "\n📦 Embeddings já concluídos! Use --force para reexecutar "
                "ou --reset para começar do zero."
            )
            checkpoint.print_status("Embeddings")
            return

        if embed_type == "ementa":
            if checkpoint.is_step_done("ementa_embeddings_generated"):
                print("  ⏭️  Embeddings de ementa já gerados - pulando...")
            else:
                from scripts.generate_ementa_embeddings import generate_embeddings

                generate_embeddings(
                    batch_size=args.batch_size,
                    limit=args.limit,
                )
                checkpoint.mark_step_done("ementa_embeddings_generated")
        elif embed_type in ("chunks", "temas"):
            from src.embedder import OllamaEmbedder
            from src.enrich.embeddings import (
                generate_chunk_embeddings,
                generate_tema_embeddings,
            )

            embedder_obj = OllamaEmbedder()
            if embed_type == "chunks":
                if checkpoint.is_step_done("chunk_embeddings_generated"):
                    print("  ⏭️  Embeddings de chunks já gerados - pulando...")
                else:
                    generate_chunk_embeddings(driver, embedder_obj)
                    checkpoint.mark_step_done("chunk_embeddings_generated")
            else:
                if checkpoint.is_step_done("tema_embeddings_generated"):
                    print("  ⏭️  Embeddings de temas já gerados - pulando...")
                else:
                    generate_tema_embeddings(driver, embedder_obj)
                    checkpoint.mark_step_done("tema_embeddings_generated")
        elif embed_type == "all":
            # Ementa embeddings
            if checkpoint.is_step_done("ementa_embeddings_generated"):
                print("  ⏭️  Embeddings de ementa já gerados - pulando...")
            else:
                from scripts.generate_ementa_embeddings import generate_embeddings

                generate_embeddings(batch_size=args.batch_size, limit=args.limit)
                checkpoint.mark_step_done("ementa_embeddings_generated")

            # Chunk embeddings
            if checkpoint.is_step_done("chunk_embeddings_generated"):
                print("  ⏭️  Embeddings de chunks já gerados - pulando...")
            else:
                from src.embedder import OllamaEmbedder
                from src.enrich.embeddings import generate_chunk_embeddings

                embedder_obj = OllamaEmbedder()
                generate_chunk_embeddings(driver, embedder_obj)
                checkpoint.mark_step_done("chunk_embeddings_generated")

            # Tema embeddings
            if checkpoint.is_step_done("tema_embeddings_generated"):
                print("  ⏭️  Embeddings de temas já gerados - pulando...")
            else:
                from src.embedder import OllamaEmbedder
                from src.enrich.embeddings import generate_tema_embeddings

                embedder_obj = OllamaEmbedder()
                generate_tema_embeddings(driver, embedder_obj)
                checkpoint.mark_step_done("tema_embeddings_generated")

            checkpoint.mark_completed()

        print(f"\n✅ Geração de embeddings ({embed_type}) concluída.")
        checkpoint.print_status("Embeddings")
    finally:
        driver.close()


# =============================================================================
# Subcomando: query
# =============================================================================


def cmd_query(args):
    """
    Executa uma consulta contra o grafo knowledge graph.

    Suporta modos:
      - vector: busca vetorial pura (VectorRetriever do neo4j_graphrag)
      - hybrid: busca híbrida (vetorial + grafo Cypher)
    """
    question = args.question

    if args.mode == "hybrid":
        print(f'\n🔍 Consulta HÍBRIDA: "{question}"')
        from legia_graphrag import query_hybrid_graphrag

        resposta = query_hybrid_graphrag(
            pergunta=question,
            top_k=args.top_k,
            alpha=args.alpha,
            beta=args.beta,
            include_graph_context=True,
        )
    else:
        print(f'\n🔍 Consulta VETORIAL: "{question}"')
        from legia_graphrag import query_neo4j_graphrag

        resposta = query_neo4j_graphrag(
            pergunta=question,
            top_k=args.top_k,
        )

    print("\n" + "=" * 60)
    print("💬 RESPOSTA:")
    print("=" * 60)
    print(resposta)
    print("=" * 60)


# =============================================================================
# Subcomando: ui
# =============================================================================


def cmd_ui(args):
    """
    Inicia a interface Gradio do Legia GraphRAG.

    Equivalente a: python legia_graphrag.py (modo interativo web)
    """
    print("\n" + "=" * 60)
    print("🖥️  INICIANDO INTERFACE GRADIO")
    print("=" * 60)

    import gradio as gr

    from legia_graphrag import (
        query_hybrid_graphrag,
        query_neo4j_graphrag,
        sanitize_query,
    )
    from src.rate_limiter import QUERY_LIMITER

    # Configuração de autenticação (opcional)
    gradio_user = os.getenv("GRADIO_USER")
    gradio_password = os.getenv("GRADIO_PASSWORD")
    auth = None
    if gradio_user and gradio_password:
        auth = (gradio_user, gradio_password)
        print(f"🔒 Autenticação Gradio: usuário '{gradio_user}'")

    def respond(message, _history, mode="vector"):
        """Função de callback para o chat Gradio."""
        try:
            # Rate limiting (usa IP como client_id, mas Gradio não expõe IP facilmente)
            client_id = "gradio-user"
            if not QUERY_LIMITER.is_allowed(client_id):
                remaining = QUERY_LIMITER.remaining(client_id)
                return (
                    f"⚠️ Rate limit excedido. Tente novamente em breve. "
                    f"({remaining} restantes)"
                )

            # Sanitiza input
            message = sanitize_query(message)

            # Escolhe modo de busca
            if mode == "hybrid":
                resposta = query_hybrid_graphrag(message, top_k=5)
            else:
                resposta = query_neo4j_graphrag(message, top_k=5)

            return resposta
        except ValueError as e:
            return f"❌ Entrada inválida: {e}"
        except Exception as e:
            return f"❌ Erro: {e}"

    # Cria interface Gradio com ChatInterface (formato moderno)
    demo = gr.ChatInterface(
        fn=respond,
        title="Legia GraphRAG",
        description=(
            "Assistente de consulta a normas e legislação da UNESP. "
            "Faça perguntas sobre resoluções, portarias, decretos e outras normas."
        ),
        examples=[
            "Quais normas regulamentam estágio na UNESP?",
            "Normas sobre pós-graduação",
            "O que diz a resolução sobre extensão universitária?",
        ],
    )

    print(f"\n🌐 Interface disponível em: http://localhost:{args.port}")
    demo.launch(
        server_port=args.port,
        share=args.share,
        auth=auth,
    )


# =============================================================================
# Subcomando: status
# =============================================================================


def cmd_status(_args):
    """
    Exibe o status atual do grafo Neo4j: contagens de nós, relacionamentos,
    índices e embeddings.
    """
    print("\n" + "=" * 60)
    print("📊 STATUS DO GRAFO NEO4J")
    print("=" * 60)

    driver = _create_neo4j_driver()
    try:
        with driver.session() as session:
            from typing import cast

            from neo4j import Query

            # Contagem de nós
            node_queries = {
                "Norma": "MATCH (n:Norma) RETURN count(n) AS count",
                "Norma (com ementa)": (
                    "MATCH (n:Norma) WHERE n.ementa IS NOT NULL AND n.ementa <> '' "
                    "RETURN count(n) AS count"
                ),
                "Norma (com ementa_embedding)": (
                    "MATCH (n:Norma) WHERE n.ementa_embedding IS NOT NULL "
                    "RETURN count(n) AS count"
                ),
                "Chunk": "MATCH (c:Chunk) RETURN count(c) AS count",
                "Chunk (com embedding)": (
                    "MATCH (c:Chunk) WHERE c.embedding IS NOT NULL "
                    "RETURN count(c) AS count"
                ),
                "Artigo": "MATCH (a:Artigo) RETURN count(a) AS count",
                "Tema": "MATCH (t:Tema) RETURN count(t) AS count",
                "Tema (com embedding)": (
                    "MATCH (t:Tema) WHERE t.embedding IS NOT NULL "
                    "RETURN count(t) AS count"
                ),
                "Orgao": "MATCH (o:Orgao) RETURN count(o) AS count",
                "Keyword": "MATCH (k:Keyword) RETURN count(k) AS count",
                "Conceito": "MATCH (c:Conceito) RETURN count(c) AS count",
            }

            print("\n📌 NÓS:")
            for label, query in node_queries.items():
                result = session.run(cast(Query, query))
                record = result.single()
                count = record["count"] if record else 0
                print(f"  {label:<35} {count:>6}")

            # Contagem de relacionamentos
            rel_queries = {
                "HAS_ARTIGO": "MATCH ()-[r:HAS_ARTIGO]->() RETURN count(r) AS count",
                "BELONGS_TO": "MATCH ()-[r:BELONGS_TO]->() RETURN count(r) AS count",
                "NEXT_CHUNK": "MATCH ()-[r:NEXT_CHUNK]->() RETURN count(r) AS count",
                "REGULAMENTA": "MATCH ()-[r:REGULAMENTA]->() RETURN count(r) AS count",
                "APLICA_A": "MATCH ()-[r:APLICA_A]->() RETURN count(r) AS count",
                "ALTERA": "MATCH ()-[r:ALTERA]->() RETURN count(r) AS count",
                "REVOGA": "MATCH ()-[r:REVOGA]->() RETURN count(r) AS count",
                "SUPERSEEDS": "MATCH ()-[r:SUPERSEEDS]->() RETURN count(r) AS count",
                "DISCUTE_SOBRE": "MATCH ()-[r:DISCUTE_SOBRE]->() "
                "RETURN count(r) AS count",
                "MENTIONS": "MATCH ()-[r:MENTIONS]->() RETURN count(r) AS count",
                "SIMILAR_TO": "MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS count",
            }

            print("\n🔗 RELACIONAMENTOS:")
            for label, query in rel_queries.items():
                result = session.run(cast(Query, query))
                record = result.single()
                count = record["count"] if record else 0
                print(f"  {label:<35} {count:>6}")

            # Índices
            print("\n📇 ÍNDICES:")
            try:
                result = session.run(Query("SHOW INDEXES"))
                indexes = list(result)
                if indexes:
                    for idx in indexes:
                        name = idx.get("name", "?")
                        idx_type = idx.get("type", "?")
                        print(f"  {name:<45} [{idx_type}]")
                else:
                    print("  Nenhum índice encontrado")
            except Exception as e:
                print(f"  ⚠️ Não foi possível listar índices: {e}")

    finally:
        driver.close()

    print("\n" + "=" * 60)
    print("✅ Verificação de status concluída.")


# =============================================================================
# Subcomando: clear
# =============================================================================


def cmd_clear(args):
    """
    Remove todos os nós e relacionamentos do Neo4j.

    CUIDADO: Operação destrutiva e irreversível!
    """
    if not args.force:
        confirm = input(
            "\n⚠️  TEM CERTEZA que deseja LIMPAR TODO o banco Neo4j? "
            "Esta ação é IRREVERSÍVEL!\n"
            "Digite 'SIM' para confirmar: "
        )
        if confirm.strip().upper() != "SIM":
            print("Operação cancelada.")
            return

    print("\n🧹 LIMPANDO BANCO NEO4J...")
    driver = _create_neo4j_driver()
    try:
        with driver.session() as session:
            from neo4j import Query

            # Remove todos os relacionamentos primeiro, depois nós
            session.run(Query("MATCH ()-[r]->() DELETE r"))
            session.run(Query("MATCH (n) DELETE n"))
            print("✅ Banco Neo4j limpo com sucesso.")
    finally:
        driver.close()


# =============================================================================
# Parser Principal
# =============================================================================


def build_parser() -> argparse.ArgumentParser:
    """Constrói o parser de argumentos com todos os subcomandos."""

    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Legia GraphRAG — Interface unificada de linha de comando",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python main.py migrate                     # Migrar OpenSearch → Neo4j
  python main.py enrich                      # Enriquecer grafo (artigos, temas, etc.)
  python main.py semantic                    # Criar relacionamentos semânticos
  python main.py query "Normas sobre estágio" # Consulta vetorial
  python main.py query --hybrid "estágio"     # Consulta híbrida
  python main.py status                      # Verificar status do grafo
  python main.py ui                          # Iniciar interface Gradio
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Comando a executar")

    # ---- migrate ----
    migrate_parser = subparsers.add_parser(
        "migrate",
        help="Migrar dados do OpenSearch para o Neo4j",
        description="Migra documentos do índice leg20 do OpenSearch para o grafo Neo4j",
    )
    migrate_parser.add_argument(
        "--create-indexes-only",
        action="store_true",
        help="Apenas criar índices, sem migrar dados",
    )
    migrate_parser.add_argument(
        "--skip-indexes",
        action="store_true",
        help="Pular criação de índices (já existentes)",
    )
    migrate_parser.add_argument(
        "--with-embeddings",
        action="store_true",
        help="Incluir geração de embeddings durante a migração",
    )
    migrate_parser.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="Tamanho do lote de migração (default: 50)",
    )
    migrate_parser.add_argument(
        "--force",
        action="store_true",
        help="Forçar re-execução de todas as etapas (ignora checkpoint)",
    )
    migrate_parser.add_argument(
        "--reset",
        action="store_true",
        help="Resetar checkpoint e iniciar migração do zero",
    )
    migrate_parser.add_argument(
        "--status",
        action="store_true",
        help="Apenas exibir status do checkpoint e sair",
    )
    migrate_parser.set_defaults(func=cmd_migrate)

    # ---- repopulate ----
    repopulate_parser = subparsers.add_parser(
        "repopulate",
        help="Repopular ementa e full_text nas Normas a partir do OpenSearch",
        description="Reextrai ementas e textos completos dos chunks do OpenSearch "
        "e atualiza os nós Norma no Neo4j",
    )
    repopulate_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Apenas simular, sem escrever no Neo4j",
    )
    repopulate_parser.add_argument(
        "--no-embeddings",
        action="store_true",
        help="Não gerar embeddings de ementa",
    )
    repopulate_parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Tamanho do lote de processamento (default: 100)",
    )
    repopulate_parser.add_argument(
        "--check-only",
        action="store_true",
        help="Executa apenas a verificacao previa, sem repopular",
    )
    repopulate_parser.add_argument(
        "--sample-size",
        type=int,
        default=100,
        help="Tamanho da amostra para verificacao por amostragem (default: 100)",
    )
    repopulate_parser.add_argument(
        "--skip-check",
        action="store_true",
        help="Pula a verificação prévia e executa a repopulação diretamente",
    )
    repopulate_parser.add_argument(
        "--force",
        action="store_true",
        help="Forçar re-execução de todas as etapas (ignora checkpoint)",
    )
    repopulate_parser.add_argument(
        "--reset",
        action="store_true",
        help="Resetar checkpoint e iniciar repopulação do zero",
    )
    repopulate_parser.add_argument(
        "--status",
        action="store_true",
        help="Apenas exibir status do checkpoint e sair",
    )
    repopulate_parser.set_defaults(func=cmd_repopulate)

    # ---- enrich ----
    enrich_parser = subparsers.add_parser(
        "enrich",
        help="Executar pipeline de enriquecimento do grafo",
        description="Cria artigos, temas, órgãos, keywords, relacionamentos "
        "Norma-Norma e embeddings de Chunks/Temas",
    )
    enrich_parser.add_argument(
        "--skip-embeddings",
        action="store_true",
        help="Pular geração de embeddings (Chunks e Temas)",
    )
    enrich_parser.add_argument(
        "--skip-articles",
        action="store_true",
        help="Pular extração de artigos",
    )
    enrich_parser.add_argument(
        "--skip-themes",
        action="store_true",
        help="Pular criação de temas",
    )
    enrich_parser.add_argument(
        "--skip-orgaos",
        action="store_true",
        help="Pular criação de órgãos",
    )
    enrich_parser.add_argument(
        "--skip-keywords",
        action="store_true",
        help="Pular extração de keywords via TF-IDF",
    )
    enrich_parser.add_argument(
        "--skip-norma-relationships",
        action="store_true",
        help="Pular criação de relacionamentos Norma-Norma",
    )
    enrich_parser.add_argument(
        "--force",
        action="store_true",
        help="Forçar re-execução de todas as etapas (ignora checkpoint)",
    )
    enrich_parser.add_argument(
        "--reset",
        action="store_true",
        help="Resetar checkpoint e iniciar pipeline do zero",
    )
    enrich_parser.add_argument(
        "--status",
        action="store_true",
        help="Apenas exibir status do checkpoint e sair",
    )
    enrich_parser.set_defaults(func=cmd_enrich)

    # ---- semantic ----
    semantic_parser = subparsers.add_parser(
        "semantic",
        help="Criar relacionamentos semânticos (DISCUTE_SOBRE, MENTIONS, SIMILAR_TO)",
        description=(
            "Cria relacionamentos semânticos avançados entre entidades do grafo"
        ),
    )
    semantic_parser.add_argument(
        "--similarity-threshold",
        type=float,
        default=None,
        help="Threshold de similaridade para SIMILAR_TO (default: 0.8)",
    )
    semantic_parser.add_argument(
        "--skip-discute-sobre",
        action="store_true",
        help="Pular criação de DISCUTE_SOBRE",
    )
    semantic_parser.add_argument(
        "--skip-mentions",
        action="store_true",
        help="Pular criação de MENTIONS",
    )
    semantic_parser.add_argument(
        "--skip-similar-to",
        action="store_true",
        help="Pular criação de SIMILAR_TO",
    )
    semantic_parser.add_argument(
        "--force",
        action="store_true",
        help="Forçar re-execução de todas as etapas (ignora checkpoint)",
    )
    semantic_parser.add_argument(
        "--reset",
        action="store_true",
        help="Resetar checkpoint e iniciar do zero",
    )
    semantic_parser.add_argument(
        "--status",
        action="store_true",
        help="Apenas exibir status do checkpoint e sair",
    )
    semantic_parser.set_defaults(func=cmd_semantic)

    # ---- embeddings ----
    embeddings_parser = subparsers.add_parser(
        "embeddings",
        help="Gerar embeddings (ementa, chunks, temas ou todos)",
        description="Gera embeddings pendentes para entidades do grafo via Ollama",
    )
    embeddings_parser.add_argument(
        "--type",
        choices=["ementa", "chunks", "temas", "all"],
        default="all",
        help="Tipo de embedding a gerar (default: all)",
    )
    embeddings_parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Tamanho do lote (default: 500)",
    )
    embeddings_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limitar número de itens (para teste)",
    )
    embeddings_parser.add_argument(
        "--force",
        action="store_true",
        help="Forçar re-execução de todas as etapas (ignora checkpoint)",
    )
    embeddings_parser.add_argument(
        "--reset",
        action="store_true",
        help="Resetar checkpoint e iniciar do zero",
    )
    embeddings_parser.add_argument(
        "--status",
        action="store_true",
        help="Apenas exibir status do checkpoint e sair",
    )
    embeddings_parser.set_defaults(func=cmd_embeddings)

    # ---- query ----
    query_parser = subparsers.add_parser(
        "query",
        help="Consultar o grafo knowledge graph",
        description="Executa uma consulta contra o grafo (vetorial ou híbrida)",
    )
    query_parser.add_argument(
        "question",
        help="Pergunta a ser respondida",
    )
    query_parser.add_argument(
        "--hybrid",
        dest="mode",
        action="store_const",
        const="hybrid",
        default="vector",
        help="Usar busca híbrida (vetorial + grafo) em vez de apenas vetorial",
    )
    query_parser.add_argument(
        "--vector",
        dest="mode",
        action="store_const",
        const="vector",
        help="Usar busca vetorial pura (padrão)",
    )
    query_parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Número de resultados a retornar (default: 5)",
    )
    query_parser.add_argument(
        "--alpha",
        type=float,
        default=float(os.getenv("HYBRID_ALPHA", "0.6")),
        help="Peso vetorial na busca híbrida (default: 0.6)",
    )
    query_parser.add_argument(
        "--beta",
        type=float,
        default=float(os.getenv("HYBRID_BETA", "0.4")),
        help="Peso do grafo na busca híbrida (default: 0.4)",
    )
    query_parser.set_defaults(func=cmd_query)

    # ---- ui ----
    ui_parser = subparsers.add_parser(
        "ui",
        help="Iniciar interface Gradio",
        description="Inicia a interface web Gradio para consultas interativas",
    )
    ui_parser.add_argument(
        "--port",
        type=int,
        default=7860,
        help="Porta do servidor Gradio (default: 7860)",
    )
    ui_parser.add_argument(
        "--share",
        action="store_true",
        help="Criar link público compartilhável (via Gradio)",
    )
    ui_parser.set_defaults(func=cmd_ui)

    # ---- status ----
    status_parser = subparsers.add_parser(
        "status",
        help="Exibir status do grafo Neo4j",
        description="Mostra contagens de nós, relacionamentos e índices do grafo",
    )
    status_parser.set_defaults(func=cmd_status)

    # ---- clear ----
    clear_parser = subparsers.add_parser(
        "clear",
        help="LIMPAR todo o banco Neo4j (CUIDADO!)",
        description="Remove todos os nós e relacionamentos do Neo4j. IRREVERSÍVEL!",
    )
    clear_parser.add_argument(
        "--force",
        action="store_true",
        help="Pular confirmação interativa",
    )
    clear_parser.set_defaults(func=cmd_clear)

    return parser


# =============================================================================
# Main
# =============================================================================


def main():
    """Entry point principal — dispatcher para subcomandos."""
    parser = build_parser()
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    # Executa a função associada ao subcomando
    args.func(args)


if __name__ == "__main__":
    main()
