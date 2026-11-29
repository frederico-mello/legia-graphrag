"""Verificador de cadeia para terceiros (tarefa 1.4; requisito "Proveniência encadeada").

De posse do pacote L1, dos recibos que o acompanham e da chave pública do emissor, recomputa
assinatura -> envelope -> recibo C2 -> recibo L0 -> SHA-256 de L0, sem precisar de L0.

P5 = (c), resposta do pesquisador em 29/11/2026: o fingerprint confiável é exigido por duas
fontes independentes que concordem (o registro versionado em `docs/ops/` e uma segunda fonte).
O código só consegue conferir que as duas fontes são arquivos distintos e dizem o mesmo; a
independência real entre elas é responsabilidade de quem as indica.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Sequence

from src.normative_cluster.cadeia_d3 import pacote as _pacote
from src.normative_cluster.cadeia_d3.recibos import conferir_l0
from src.normative_cluster.cadeia_d3.recusa import RecusaD3
from src.normative_cluster.entrada_l1 import ASSINATURA, ENVELOPE, _verificar_assinatura
from src.normative_cluster.validacao_retrato import LeituraLocalRecusada, _diretorio, _fechar, _ler

_FINGERPRINT = re.compile(r"[0-9A-F]{40}|[0-9A-F]{64}")
_LIMITE_FONTE = 4096


def _ler_fonte(caminho: Path) -> tuple[tuple[int, int], str]:
    try:
        with open(caminho, "rb") as arquivo:
            info = os.fstat(arquivo.fileno())
            dados = arquivo.read(_LIMITE_FONTE + 1)
    except OSError:
        raise RecusaD3("emissor", "fonte_do_fingerprint_ilegivel") from None
    try:
        texto = "".join(dados.decode("ascii").split()).upper()  # o gpg exibe em grupos de 4
    except UnicodeDecodeError:
        raise RecusaD3("emissor", "fingerprint_invalido") from None
    if len(dados) > _LIMITE_FONTE or not _FINGERPRINT.fullmatch(texto):
        raise RecusaD3("emissor", "fingerprint_invalido")
    return (info.st_dev, info.st_ino), texto


def fingerprint_por_duas_fontes(fontes: Sequence[Path]) -> str:
    """Devolve o fingerprint primário confiável só quando duas fontes distintas concordam."""
    if isinstance(fontes, (str, bytes, os.PathLike)) or len(fontes) != 2:
        raise RecusaD3("emissor", "fingerprint_exige_duas_fontes")
    (arquivo_a, valor_a), (arquivo_b, valor_b) = (_ler_fonte(Path(f)) for f in fontes)
    if arquivo_a == arquivo_b:  # mesmo arquivo, inclusive por link ou caminho alternativo
        raise RecusaD3("emissor", "fontes_do_fingerprint_nao_independentes")
    if valor_a != valor_b:
        raise RecusaD3("emissor", "fingerprint_divergente_entre_fontes")
    return valor_a


def verificar_cadeia(pacote: Path, *, chave_publica: Path, fontes_fingerprint: Sequence[Path],
                     l0: Path | None = None) -> dict:
    """Recusa com `RecusaD3` no primeiro elo que não fecha; devolve um relatório sem dados do corpus.

    `l0` é opcional: quem tem o artefato também confere os bytes; quem não tem verifica todo o resto.
    """
    fingerprint = fingerprint_por_duas_fontes(fontes_fingerprint)
    try:
        fd = _diretorio(Path(pacote))
    except (LeituraLocalRecusada, OSError):
        raise RecusaD3("pacote", "diretorio_inacessivel") from None
    try:
        try:
            assinatura = _ler(fd, ASSINATURA, _pacote.LIMITE_ENVELOPE)
            envelope = _ler(fd, ENVELOPE, _pacote.LIMITE_ENVELOPE)
        except FileNotFoundError:
            raise RecusaD3("assinatura", "assinatura_ou_envelope_ausente") from None
        except LeituraLocalRecusada as recusa:
            raise RecusaD3("pacote", recusa.verificacao) from None
    finally:
        _fechar(fd)
    if not (0 < len(assinatura) <= _pacote.LIMITE_ENVELOPE and 0 < len(envelope) <= _pacote.LIMITE_ENVELOPE):
        raise RecusaD3("assinatura", "tamanho")
    # Mesma verificação do consumidor: binária, destacada, única, com o fingerprint da chave primária.
    try:
        assinante = _verificar_assinatura(envelope, assinatura, Path(chave_publica), fingerprint)
    except LeituraLocalRecusada as recusa:
        raise RecusaD3("assinatura", recusa.verificacao) from None
    elos = _pacote.conferir_elos(pacote, envelope_esperado=envelope)
    if l0 is not None:
        conferir_l0(Path(l0), elos.recibo_l0)
    return {
        "perfil": elos.perfil,
        "l0": elos.envelope["l0"],
        "c2_id": elos.envelope["c2"]["id"],
        "snapshot_id": elos.envelope["c2"]["snapshot_id"],
        "instante_retrato_utc": elos.recibo_l0["instante_retrato_utc"]["valor"],
        "fingerprint_primario": fingerprint,
        "fingerprint_assinante": assinante,
        "hashes": dict(elos.hashes),
        "bytes_de_l0_conferidos": l0 is not None,
    }
