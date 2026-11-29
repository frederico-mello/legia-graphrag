"""Etapa de assinatura, separada da coleta, e autoverificação (tarefas 2.4 e 2.5; decisão 6).

Ordem: fingerprint por duas fontes (P5 = c) -> reconferência dos elos do pacote -> comparação com
o reempacotamento -> chave local com o fingerprint primário registrado -> exibição do que será
atestado -> nova conferência -> uma assinatura binária destacada -> `entrada_l1.ler_l1`.
Sucesso só depois de o consumidor aceitar o pacote. Em qualquer falha a assinatura é descartada.

O chaveiro é sempre o `gnupg_home` passado explicitamente (`--homedir`, `--no-options`); este
módulo nunca usa o chaveiro padrão do usuário, não gera nem importa chaves e não usa rede.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Sequence

from src.normative_cluster.cadeia_d3 import pacote as _pacote
from src.normative_cluster.cadeia_d3.comparador import comparar_empacotamentos
from src.normative_cluster.cadeia_d3.recusa import RecusaD3
from src.normative_cluster.cadeia_d3.verificador import fingerprint_por_duas_fontes
from src.normative_cluster.diretorio import MODO_ARQUIVO, sha256_bytes
from src.normative_cluster.entrada_l1 import ASSINATURA, ENVELOPE, ler_l1
from src.normative_cluster.validacao_retrato import LeituraLocalRecusada

Assinador = Callable[[Path, str, Path, Path], None]


def _gpg(gnupg_home: Path) -> list[str]:
    return ["gpg", "--no-options", "--homedir", str(gnupg_home), "--batch",
            "--disable-dirmngr", "--no-auto-key-retrieve", "--no-auto-key-locate"]


def fingerprint_primario_local(gnupg_home: Path, chave_local: str) -> str:
    """Fingerprint da chave primária da chave secreta indicada (que pode ser uma subchave)."""
    try:
        listagem = subprocess.run(
            [*_gpg(gnupg_home), "--no-tty", "--with-colons", "--list-secret-keys", "--", chave_local],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise RecusaD3("assinatura", "chave_local_indisponivel") from None
    linhas = [linha.split(":") for linha in listagem.stdout.decode("ascii", errors="replace").splitlines()]
    primarias = [i for i, campos in enumerate(linhas) if campos[0] == "sec"]
    if listagem.returncode != 0 or len(primarias) != 1:
        raise RecusaD3("assinatura", "chave_local_indisponivel")
    for campos in linhas[primarias[0] + 1:]:
        if campos[0] == "fpr" and len(campos) > 9:
            return campos[9].upper()
        if campos[0] in ("ssb", "sub", "sec"):
            break
    raise RecusaD3("assinatura", "chave_local_indisponivel")


def assinar_destacado_binario(gnupg_home: Path, chave_local: str, envelope: Path, saida: Path) -> None:
    """Uma assinatura, binária (classe 00) e destacada: sem `--armor`, sem `--textmode`, um só signatário."""
    subprocess.run(
        [*_gpg(gnupg_home), "--local-user", chave_local, "--detach-sign", "--output", str(saida), str(envelope)],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=True,
    )


def _atestado(elos: _pacote.Elos) -> dict:
    return {
        "perfil": elos.perfil,
        "l0_id": elos.envelope["l0"]["id"],
        "l0_sha256": elos.envelope["l0"]["sha256"],
        "snapshot_id": elos.envelope["c2"]["snapshot_id"],
        "c2_id": elos.envelope["c2"]["id"],
        "recibo_l0_sha256": elos.recibo_c2["recibo_l0_sha256"],
        "instante_retrato_utc": elos.recibo_l0["instante_retrato_utc"]["valor"],
        "contagens": elos.manifesto.get("contagens"),
        "l1_sha256": elos.hashes[ENVELOPE],
    }


def assinar(
    pacote: Path,
    *,
    reempacotamento: Path,
    gnupg_home: Path,
    chave_local: str,
    chave_publica: Path,
    fontes_fingerprint: Sequence[Path],
    base_sha256: str,
    confirmar: Callable[[dict], bool],
    assinador: Assinador = assinar_destacado_binario,
) -> dict:
    """Assina `l1.json` uma única vez e só declara sucesso depois de `ler_l1` aceitar o pacote.

    `reempacotamento` é o segundo empacotamento independente do mesmo L0: divergência bloqueia a
    assinatura. `confirmar` recebe o que será atestado e precisa devolver exatamente `True`.
    `base_sha256` é a referência D11 externa ao pacote, a mesma que o operador dará ao consumidor.
    """
    pacote = Path(pacote)
    fingerprint = fingerprint_por_duas_fontes(fontes_fingerprint)
    destino = pacote / ASSINATURA
    if os.path.lexists(destino):
        raise RecusaD3("assinatura", "pacote_ja_assinado")  # uma assinatura por L1
    conferido = _pacote.conferir_elos(pacote)
    comparar_empacotamentos(pacote, reempacotamento)
    if fingerprint_primario_local(Path(gnupg_home), chave_local) != fingerprint:
        raise RecusaD3("assinatura", "chave_com_fingerprint_primario_nao_registrado")
    if confirmar(_atestado(conferido)) is not True:
        raise RecusaD3("assinatura", "atestado_nao_confirmado")
    try:
        final = _pacote.conferir_elos(pacote)
    except RecusaD3:
        raise RecusaD3("assinatura", "pacote_alterado_entre_conferencia_e_assinatura") from None
    if final.hashes != conferido.hashes or os.path.lexists(destino):
        raise RecusaD3("assinatura", "pacote_alterado_entre_conferencia_e_assinatura")

    try:
        # Assina uma cópia privada dos bytes conferidos; o consumidor depois confere contra o pacote.
        with tempfile.TemporaryDirectory(prefix="legia-d3-assinatura-") as tmp:
            copia, saida = Path(tmp) / ENVELOPE, Path(tmp) / ASSINATURA
            copia.write_bytes(final.envelope_bytes)
            try:
                assinador(Path(gnupg_home), chave_local, copia, saida)
                dados = saida.read_bytes()
            except (OSError, subprocess.SubprocessError):
                raise RecusaD3("assinatura", "falha_ao_assinar") from None
        fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, MODO_ARQUIVO)
        with os.fdopen(fd, "wb") as arquivo:
            arquivo.write(dados)
        try:
            entrada = ler_l1(pacote, chave_publica=Path(chave_publica), fingerprint=fingerprint,
                             base_sha256=base_sha256, perfil=final.perfil)
        except LeituraLocalRecusada as recusa:
            raise RecusaD3("autoverificacao", recusa.verificacao) from None
        except Exception as erro:  # noqa: BLE001 - falha fechada, sem mensagem de origem
            raise RecusaD3("autoverificacao", f"consumidor.{type(erro).__name__}") from None
        if entrada.proveniencia["l1_sha256"] != conferido.hashes[ENVELOPE]:
            raise RecusaD3("autoverificacao", "envelope_diferente_do_conferido")
    except BaseException:
        try:
            os.unlink(destino)  # assinatura não aceita é descartada: nenhum pacote assinado fica para trás
        except FileNotFoundError:
            pass
        raise
    return {
        **_atestado(final),
        "assinatura_sha256": sha256_bytes(dados),
        "fingerprint_primario": fingerprint,
        "fingerprint_assinante": entrada.proveniencia["fingerprint_assinante"],
    }
