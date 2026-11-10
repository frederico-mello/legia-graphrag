"""Fakes para os testes do fluxo normativo. O driver sintético vive em `src/normative_cluster/driver_sintetico.py`
e é reexportado aqui; este módulo acrescenta só os helpers de teste. Não abre rede nem conecta a nenhuma base.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from src.normative_cluster.driver_sintetico import FakeDriver, ServiceUnavailable, TransactionError
from src.normative_cluster.retrato_sintetico import GrafoSintetico

__all__ = ["FakeDriver", "ServiceUnavailable", "TransactionError", "grafo_com", "ambiente_leitura_de_teste"]


def grafo_com(grafo: GrafoSintetico, **campos: Any) -> GrafoSintetico:
    """Cópia do grafo sintético com campos alterados, para cenários de teste."""
    return replace(grafo, **campos)


def ambiente_leitura_de_teste() -> dict[str, str]:
    """Variáveis de leitura falsas, só para testes. A senha é sintética e não é credencial real."""
    return {
        "NEO4J_LEITURA_URI": "neo4j://sintetico.invalid:7687",
        "NEO4J_LEITURA_DATABASE": "estudo_sintetico",
        "NEO4J_LEITURA_USER": "legia_leitura",
        "NEO4J_LEITURA_PASSWORD": "senha-sintetica-de-teste-123",
    }
