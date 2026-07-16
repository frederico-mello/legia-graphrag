"""Análise topológica do grafo Neo4j como rede complexa.

Estratégia (D6 do design): duas camadas
- Camada 1 (preferencial): Neo4j GDS
- Camada 2 (fallback): exportar subgrafos via Cypher → networkx

Detecção automática via `probe_gds.py`. A função `choose_backend()`
seleciona o backend apropriado em tempo de execução.
"""
from __future__ import annotations

import logging
from typing import Any, Literal

logger = logging.getLogger(__name__)

Backend = Literal["gds", "networkx"]


def choose_backend() -> Backend:
    """Decide qual backend usar para centralidade/comunidades.

    - Tenta conectar ao Neo4j e checar pelo procedimento GDS.
    - Se indisponível, retorna "networkx".
    """
    try:
        from scripts.utils.probe_gds import _check_gds_available  # type: ignore

        if _check_gds_available():
            return "gds"
    except Exception as e:
        logger.debug("Falha ao checar GDS: %s", e)
    return "networkx"


def _get_driver():
    from src.legia_graphrag import get_neo4j_driver

    return get_neo4j_driver()
