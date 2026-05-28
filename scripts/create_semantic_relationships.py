"""
Script para criar relacionamentos semânticos entre Normas, Temas e Órgãos.

Este script:
1. Cria relacionamentos REGULAMENTA entre Norma e Tema
2. Cria relacionamentos APLICA_A entre Norma e Orgao

Os temas e órgãos são buscados dinamicamente do banco de dados.
"""

import logging
import os

from dotenv import load_dotenv
from neo4j import GraphDatabase

from src.constants import require_env

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Carrega variáveis de ambiente
load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")


def _get_norma_chunks_text(session, norma_id: str) -> str:
    """Busca e concatena os textos de todos os chunks de uma norma."""
    chunks_query = """
    MATCH (c:Chunk)-[:BELONGS_TO]-(n:Norma)
    WHERE n.id_norma = $norma_id
    RETURN collect(c.text) AS texts
    """
    chunks_result = session.run(chunks_query, norma_id=norma_id)
    chunks_texts: list[str] = []
    for r in chunks_result:
        texts = r["texts"]
        if texts:
            chunks_texts.extend([t for t in texts if t])
    return " ".join(t for t in chunks_texts if t)


def _find_matching_temas(session, combined_text_lower: str) -> set[str]:
    """Busca todos os temas e retorna aqueles cujo nome aparece no texto."""
    temas_result = session.run("MATCH (t:Tema) RETURN t.nome AS nome")
    temas = [r["nome"] for r in temas_result]
    return {tema for tema in temas if tema.lower() in combined_text_lower}


def _create_regulamenta_for_tema(
    session, norma_id: str, tema: str, total_created: int
) -> int:
    """Cria um relacionamento REGULAMENTA entre uma Norma e um Tema."""
    try:
        rel_query = """
        MATCH (n:Norma {id_norma: $norma_id})
        MERGE (t:Tema {nome: $tema})
        MERGE (n)-[:REGULAMENTA]->(t)
        """
        session.run(rel_query, norma_id=norma_id, tema=tema)
        return total_created + 1
    except Exception as e:
        logger.debug(
            f"Erro ao criar REGULAMENTA para norma {norma_id}, tema {tema}: {e}"
        )
        return total_created


def create_regulamenta_relationships(driver):
    """
    Cria relacionamentos REGULAMENTA entre Norma e Tema.

    Este script tenta criar relacionamentos entre Normas e Temas
    baseando-se em padrões de correspondência.
    """
    print("\n🔗 Criando relacionamentos REGULAMENTA...")

    total_created = 0

    with driver.session() as session:
        # Verifica relacionamentos existentes
        result = session.run("MATCH ()-[r:REGULAMENTA]->() RETURN count(r) AS count")
        existing = list(result)
        existing_count = existing[0]["count"] if existing else 0
        print(f"  [INFO]  Relacionamentos REGULAMENTA existentes: {existing_count}")

        # Busca todas as normas
        result = session.run(
            "MATCH (n:Norma) RETURN n.id_norma AS norma_id, n LIMIT 100"
        )
        normas = list(result)
        print(f"  🔍 Processando {len(normas)} normas...")

        for i, norma_record in enumerate(normas):
            norma_id = norma_record["norma_id"]

            try:
                combined_text = _get_norma_chunks_text(session, norma_id)
                temas_encontrados = _find_matching_temas(session, combined_text.lower())

                for tema in temas_encontrados:
                    total_created = _create_regulamenta_for_tema(
                        session, norma_id, tema, total_created
                    )

                if (i + 1) % 10 == 0:
                    print(
                        f"  🔗 Processadas {i + 1}/{len(normas)} normas, "
                        f"{total_created} relacionamentos"
                    )

            except Exception as e:
                logger.debug(f"Erro ao processar norma {norma_id}: {e}")

    print(f"  ✅ {total_created} relacionamentos REGULAMENTA criados")
    return total_created


def create_aplica_a_relationships(driver):
    """
    Cria relacionamentos APLICA_A entre Norma e Orgao.

    Cria relacionamento entre todas as Normas e o órgão UNESP.
    """
    print("\n🏛️  Criando relacionamentos APLICA_A...")

    total_created = 0

    with driver.session() as session:
        # Primeiro, verifica se existe algum relacionamento existente
        try:
            result = session.run("MATCH ()-[r:APLICA_A]->() RETURN count(r) AS count")
            existing = list(result)
            existing_count = existing[0]["count"] if existing else 0
            print(f"  [INFO]  Relacionamentos APLICA_A existentes: {existing_count}")
        except Exception:
            print("  [INFO]  Relacionamentos APLICA_A não existem ainda")
            existing_count = 0

        # Cria o relacionamento APLICA_A com UNESP para todas as normas
        # que ainda não têm esse relacionamento
        query = """
        MATCH (n:Norma)
        WHERE NOT (n)-[:APLICA_A]->(:Orgao)
        WITH n LIMIT 1000
        MERGE (o:Orgao {nome: "UNESP"})
        FOREACH (_ IN [1] AS dummy |
            CREATE (n)-[:APLICA_A]->(o)
        )
        """

        try:
            result = session.run(query)
            total_created = result._summary.counters.get("relationships_created", 0)
            print(f"  ✅ {total_created} relacionamentos APLICA_A criados")
        except Exception:
            logger.exception("Erro ao criar relacionamentos APLICA_A")

    return total_created


def verify_relationships(driver):
    """Verifica os relacionamentos criados."""
    print("\n📊 Verificando relacionamentos...")

    with driver.session() as session:
        # REGULAMENTA
        try:
            result = session.run(
                "MATCH ()-[r:REGULAMENTA]->() RETURN count(r) AS count"
            )
            for record in result:
                print(f"  📌 REGULAMENTA: {record['count']}")
        except Exception as e:
            print(f"  📌 REGULAMENTA: ERRO - {e}")

        # APLICA_A
        try:
            result = session.run("MATCH ()-[r:APLICA_A]->() RETURN count(r) AS count")
            for record in result:
                print(f"  📌 APLICA_A: {record['count']}")
        except Exception as e:
            print(f"  📌 APLICA_A: ERRO - {e}")

        # HAS_ARTIGO
        try:
            result = session.run("MATCH ()-[r:HAS_ARTIGO]->() RETURN count(r) AS count")
            for record in result:
                print(f"  📌 HAS_ARTIGO: {record['count']}")
        except Exception as e:
            print(f"  📌 HAS_ARTIGO: ERRO - {e}")


def main():
    """Função principal"""

    print("\n🚀 Iniciando criação de relacionamentos semânticos...")
    print(f"   URI: {NEO4J_URI}")

    driver = None
    try:
        # Conecta ao Neo4J
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")

        # Cria relacionamentos REGULAMENTA
        create_regulamenta_relationships(driver)

        # Cria relacionamentos APLICA_A
        create_aplica_a_relationships(driver)

        # Verifica resultados
        verify_relationships(driver)

        print("\n✅ Relacionamentos semânticos concluídos!")

    except Exception:
        logger.exception("Erro durante a criação de relacionamentos")
    finally:
        if driver is not None:
            driver.close()


if __name__ == "__main__":
    main()
