"""
Execucao de queries Cypher baseadas em entidades extraidas.
"""

import logging
from typing import Any, Dict, List

from .entities import identify_entity_type

logger = logging.getLogger(__name__)


def execute_cypher_queries(driver, entities: List[str]) -> Dict[str, Any]:
    """
    Executa queries Cypher baseadas em entidades extraidas.

    Args:
        driver: Driver do Neo4J
        entities: Lista de entidades extraidas (normas, artigos, temas, orgaos)

    Returns:
        Dict com os resultados de cada query
    """
    results = {
        "article_connections": [],
        "theme_norms": [],
        "related_norms": [],
        "applying_organs": [],
        "full_paths": [],
        "expanded_graph": [],
        "entity_scores": {},
    }

    for entity in entities:
        entity_type = identify_entity_type(driver, entity)
        parts = entity.split(":", 1)
        value = parts[-1].strip() if len(parts) > 1 else parts[0].strip()

        if not value:
            continue

        if entity_type == "Artigo":
            results["article_connections"] = execute_cypher(
                driver,
                "MATCH (a:Artigo {numero: $artigo})-[:HAS_ARTIGO]-(c:Chunk)-[:BELONGS_TO]->(n:Norma) "
                "RETURN n, a, count(DISTINCT c) AS chunk_count",
                {"artigo": value},
            )
            results["entity_scores"][entity] = {
                "type": "Artigo",
                "score": len(results["article_connections"]),
            }

        elif entity_type == "Norma":
            results["related_norms"] = execute_cypher(
                driver,
                "MATCH (n:Norma {id_norma: $norma_id}) "
                "OPTIONAL MATCH (n)-[:ALTERA|REVOGA]-(other:Norma) "
                "WHERE other.tipo IS NOT NULL "
                "RETURN n, other, count(other) as related_count",
                {"norma_id": value},
            )
            results["applying_organs"] = execute_cypher(
                driver,
                "MATCH (n:Norma {id_norma: $norma_id})-[:APLICA_A]-(o:Orgao) RETURN n, o",
                {"norma_id": value},
            )
            results["entity_scores"][entity] = {
                "type": "Norma",
                "score": len(results["related_norms"])
                + len(results["applying_organs"]),
            }

        elif entity_type == "Tema":
            # Busca normas via dois caminhos:
            # 1. REGULAMENTA: Tema <-[:REGULAMENTA]-> Norma (direto)
            # 2. DISCUTE_SOBRE: Tema <-[:DISCUTE_SOBRE]-> Chunk -[:BELONGS_TO]-> Norma (indireto)
            results["theme_norms"] = execute_cypher(
                driver,
                """
                MATCH (t:Tema)
                WHERE toLower(t.nome) =~ $tema_pattern
                OPTIONAL MATCH (t)-[:REGULAMENTA]-(n1:Norma)
                OPTIONAL MATCH (t)-[:DISCUTE_SOBRE]-(c:Chunk)-[:BELONGS_TO]-(n2:Norma)
                WITH t, collect(DISTINCT n1) + collect(DISTINCT n2) AS normas
                UNWIND normas AS n
                WITH t, n
                WHERE n IS NOT NULL
                RETURN n, t
                LIMIT 50
                """,
                {"tema_pattern": f".*{value}.*"},
            )
            results["entity_scores"][entity] = {
                "type": "Tema",
                "score": len(results["theme_norms"]),
            }

        elif entity_type == "Orgao":
            results["expanded_graph"] = execute_cypher(
                driver,
                "MATCH (o:Orgao {nome: $orgao})-[:APLICA_A]-(n:Norma)-[*1..2]-(other) RETURN DISTINCT o, n, other",
                {"orgao": value},
            )
            results["entity_scores"][entity] = {
                "type": "Orgao",
                "score": len(results["expanded_graph"]),
            }

    return results


def execute_cypher(driver, query: str, params: Dict) -> List[Dict]:
    """
    Executa uma query Cypher generica e retorna resultados como lista de dicts.

    Args:
        driver: Driver do Neo4J
        query: Query Cypher
        params: Parametros para a query

    Returns:
        Lista de dicts com os resultados
    """
    try:
        with driver.session() as session:
            result = session.run(query, **params)
            records = []
            for record in result:
                # Converte cada record para dict
                record_dict = dict(record)
                records.append(record_dict)
            return records

    except Exception:
        logger.exception("Erro ao executar query Cypher")
        return []
