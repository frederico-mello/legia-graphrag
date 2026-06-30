#!/usr/bin/env python3
"""
Script de ingestao de noticias no Neo4j.

Ingere chunks de noticias no grafo Neo4j,
criando nos NewsChunk com embeddings vetoriais.

Uso:
    # Ingestao via JSON
    python scripts/ingest_news.py \
        --input dados_noticias.json \
        --neo4j-password senha

    # Ingestao com dados de demonstracao
    python scripts/ingest_news.py \
        --demo \
        --neo4j-password senha

Formato do arquivo JSON de entrada:
    [
        {
            "id": "news-123",
            "content": "Texto completo da noticia...",
            "url": "https://www2.unesp.br/noticias/...",
            "title": "Titulo da Noticia",
            "noticia": "true",
            "date": "2024-01-15",
            "source": "portal-unesp"
        },
        ...
    ]
"""

import argparse
import json
import logging
import os
import sys

from dotenv import load_dotenv
from neo4j import GraphDatabase

# Adiciona o diretório raiz ao path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.enrich.site_news import (
    count_external_chunks,
    ingest_external_chunks,
    validate_external_chunks,
)
from src.utils import resolve_safe_path

load_dotenv()

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# =============================================================================
# Dados de demonstracao
# =============================================================================

DEMO_NEWS_CHUNKS = [
    {
        "id": "demo-news-1",
        "content": (
            "A UNESP publicou edital para 2.500 vagas em cursos de pos-graduacao "
            "stricto sensu para o segundo semestre de 2024. As inscricoes estao "
            "abertas ate o dia 30 de junho. Os candidatos devem apresentar "
            "projeto de pesquisa e realizar prova escrita."
        ),
        "url": "https://www2.unesp.br/noticias/2024/edital-pos-graduacao",
        "title": "Edital de Pos-Graduacao 2024",
        "source": "portal-unesp",
        "noticia": "true",
        "date": "2024-05-15",
    },
    {
        "id": "demo-news-2",
        "content": (
            "Novas regras para estagio obrigatorio foram aprovadas pelo Conselho "
            "Universitario. A Resolucao 45/2024 estabelece carga horaria minima "
            "de 300 horas e regulamenta a supervisao academica dos estagiarios."
        ),
        "url": "https://www2.unesp.br/noticias/2024/nova-resolucao-estagio",
        "title": "Novas Regras para Estagio Obrigatorio",
        "source": "portal-unesp",
        "noticia": "true",
        "date": "2024-03-20",
    },
    {
        "id": "demo-news-3",
        "content": (
            "Pesquisadores da UNESP desenvolveram metodologia inovadora para "
            "avaliacao de cursos de graduacao. O estudo foi publicado na revista "
            "Higher Education e propoe novos indicadores de qualidade academica."
        ),
        "url": "https://www2.unesp.br/noticias/2024/pesquisa-avaliacao-cursos",
        "title": "Pesquisa sobre Avaliacao de Cursos",
        "source": "portal-unesp",
        "noticia": "true",
        "date": "2024-04-10",
    },
]


# =============================================================================
# CLI
# =============================================================================


def main():
    parser = argparse.ArgumentParser(
        description="Ingere noticias no Neo4j com embeddings",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--input",
        type=str,
        help="Caminho para arquivo JSON com as noticias a ingerir",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Usar dados de demonstracao em vez de arquivo JSON",
    )
    parser.add_argument(
        "--neo4j-uri",
        default=os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"),
        help="URI do Neo4j",
    )
    parser.add_argument(
        "--neo4j-user",
        default=os.getenv("NEO4J_USER", "neo4j"),
        help="Usuario do Neo4j",
    )
    parser.add_argument(
        "--neo4j-password",
        default=os.getenv("NEO4J_PASSWORD", ""),
        help="Senha do Neo4j",
    )
    parser.add_argument(
        "--skip-embeddings",
        action="store_true",
        help="Pular geracao de embeddings (apenas inserir texto)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Apenas validar os dados, sem inserir",
    )

    args = parser.parse_args()

    if not args.neo4j_password:
        print("❌ ERRO: Senha do Neo4j nao configurada.")
        print("   Defina NEO4J_PASSWORD no .env ou use --neo4j-password")
        sys.exit(1)

    # Carrega dados
    if args.demo:
        print("📋 Usando dados de demonstracao")
        chunks = DEMO_NEWS_CHUNKS
    elif args.input:
        print(f"📂 Carregando dados de: {args.input}")
        with open(resolve_safe_path(args.input), encoding="utf-8") as f:
            chunks = json.load(f)
    else:
        print("❌ ERRO: Forneca --input <arquivo.json> ou --demo")
        sys.exit(1)

    # Valida dados
    try:
        chunks = validate_external_chunks(chunks)
    except ValueError as e:
        print(f"❌ Dados invalidos: {e}")
        sys.exit(1)

    print(f"📊 {len(chunks)} noticias validadas para ingestao")

    if args.dry_run:
        print("\n🔍 Dry-run: noticias validadas (sem insercao):")
        for i, chunk in enumerate(chunks[:5]):
            print(f"  {i + 1}. [{chunk['id']}] {chunk['content'][:80]}...")
        if len(chunks) > 5:
            print(f"  ... mais {len(chunks) - 5} noticias")
        return

    # Conecta ao Neo4j
    print(f"\n🔌 Conectando ao Neo4j ({args.neo4j_uri})...")
    driver = GraphDatabase.driver(
        args.neo4j_uri, auth=(args.neo4j_user, args.neo4j_password)
    )

    try:
        driver.verify_connectivity()
        print("  ✅ Conectado ao Neo4j")

        count = ingest_external_chunks(
            driver=driver,
            chunks=chunks,
            chunk_type="news",
            skip_embeddings=args.skip_embeddings,
        )

        stats = count_external_chunks(driver, "news")
        print("\n📊 Resumo final:")
        print(f"   Total: {stats['total']}")
        print(f"   Com embedding: {stats['with_embedding']}")
        print(f"   Sem embedding: {stats['without_embedding']}")

        print(f"\n✅ {count} noticias ingeridas com sucesso!")

    except Exception as e:
        logger.exception("Erro durante a ingestao")
        raise
    finally:
        driver.close()
        print("  🔌 Conexao com Neo4j fechada")


if __name__ == "__main__":
    main()
