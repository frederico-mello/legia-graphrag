"""Comparador de dois empacotamentos do mesmo L0 (tarefa 2.7; design.md, decisão 8).

A comparação é exata, sem tolerância, sobre `l1.json`, `manifest.json`, os três JSONL e
`recibo-c2.json`. A assinatura e o recibo operacional ficam fora, por contrato.
"""

from __future__ import annotations

import os
from pathlib import Path

from src.normative_cluster.cadeia_d3.pacote import ARQUIVOS_COMPARADOS
from src.normative_cluster.cadeia_d3.recusa import RecusaD3
from src.normative_cluster.diretorio import sha256_bytes
from src.normative_cluster.validacao_retrato import LeituraLocalRecusada, _diretorio, _fechar, _ler


def hashes_comparados(pacote: Path) -> dict[str, str]:
    try:
        fd = _diretorio(Path(pacote))
    except (LeituraLocalRecusada, OSError):
        raise RecusaD3("reprodutibilidade", "diretorio_inacessivel") from None
    try:
        resultado = {}
        for nome in ARQUIVOS_COMPARADOS:
            try:
                resultado[nome] = sha256_bytes(_ler(fd, nome))
            except FileNotFoundError:
                raise RecusaD3("reprodutibilidade", "arquivo_ausente", arquivos=(nome,)) from None
            except LeituraLocalRecusada as recusa:
                raise RecusaD3("reprodutibilidade", recusa.verificacao, arquivos=(nome,)) from None
        return resultado
    finally:
        _fechar(fd)


def comparar_empacotamentos(primeiro: Path, segundo: Path) -> dict[str, str]:
    """Devolve os hashes comuns; qualquer diferença é falha de aceite (`RecusaD3`), sem tolerância."""
    if os.path.realpath(primeiro) == os.path.realpath(segundo):
        raise RecusaD3("reprodutibilidade", "empacotamentos_no_mesmo_diretorio")
    a, b = hashes_comparados(primeiro), hashes_comparados(segundo)
    diferentes = tuple(nome for nome in ARQUIVOS_COMPARADOS if a[nome] != b[nome])
    if diferentes:
        raise RecusaD3("reprodutibilidade", "divergencia_entre_empacotamentos", arquivos=diferentes)
    return a
