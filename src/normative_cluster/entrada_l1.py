"""Fronteira offline D3. O emissor de confiança atesta a cadeia L0/C2 no L1."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from src.normative_cluster import congelamento
from src.normative_cluster.contrato import ARQUIVOS_DADOS, SCHEMA_VERSION, RegistrosRetrato
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.identidade import CLASSE_NUMERICO, classificar_id
from src.normative_cluster.lexico import Lexico, ler_lexico
from src.normative_cluster.validacao_retrato import (
    LeituraLocalRecusada, _diretorio, _exigir, _fechar, _inteiro, _invariantes, _json, _ler, _schema_dados,
)

BASE_D11 = 8764
ENVELOPE = "l1.json"
ASSINATURA = "l1.json.sig"
MANIFESTO_RETRATO = "manifest.json"
_AMBIENTES = {"d3": "origem", "fixture": "sintetico"}
_SHA256 = re.compile(r"[0-9a-f]{64}")
_FINGERPRINT = re.compile(r"[0-9A-F]{40}|[0-9A-F]{64}")
_IDENTIFICADOR = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}")


@dataclass(frozen=True)
class EntradaL1:
    registros: RegistrosRetrato = field(repr=False)
    lexico: Lexico = field(repr=False)
    base_numerica: tuple[str, ...] = field(repr=False)
    proveniencia: dict
    congelados: dict


def _corresponde(padrao: re.Pattern, valor: object) -> bool:
    return isinstance(valor, str) and padrao.fullmatch(valor) is not None


def _verificar_assinatura(envelope: bytes, assinatura: bytes, chave: Path, fingerprint: str) -> str:
    _exigir(_corresponde(_FINGERPRINT, fingerprint), "fingerprint_configurado", "l1")
    with TemporaryDirectory(prefix="legia-l1-gpg-") as tmp:
        pasta = Path(tmp)
        (pasta / ENVELOPE).write_bytes(envelope)
        (pasta / ASSINATURA).write_bytes(assinatura)
        gpg = [
            "gpg", "--no-options", "--homedir", tmp, "--batch", "--no-tty",
            "--no-autostart", "--disable-dirmngr", "--no-auto-key-retrieve",
            "--no-auto-key-import", "--auto-key-locate", "clear",
        ]
        importacao = subprocess.run(
            [*gpg, "--import", str(chave.absolute())], stdin=subprocess.DEVNULL,
            capture_output=True, timeout=30, check=False,
        )
        _exigir(importacao.returncode == 0, "chave_publica", "l1")
        verificacao = subprocess.run(
            [*gpg, "--status-fd", "1", "--verify", str(pasta / ASSINATURA), str(pasta / ENVELOPE)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
    status = [linha.split() for linha in verificacao.stdout.decode("ascii", errors="replace").splitlines()
              if linha.startswith("[GNUPG:] ")]
    validas = [linha for linha in status if linha[1:2] == ["VALIDSIG"]]
    _exigir(verificacao.returncode == 0 and len(validas) == 1
            and sum(linha[1:2] == ["NEWSIG"] for linha in status) == 1
            and not any(linha[1:2] in (["EXPSIG"], ["EXPKEYSIG"], ["REVKEYSIG"]) for linha in status),
            "assinatura_invalida", "l1")
    # VALIDSIG inclui o fingerprint da subchave assinante e, no último campo, o da chave primária.
    campos = validas[0]
    _exigir(len(campos) == 12 and _corresponde(_FINGERPRINT, campos[2]), "status_gpg", "l1")
    # Classe 00 autentica bytes; classe 01 normaliza as quebras de linha antes de verificar.
    _exigir(campos[10] == "00", "assinatura_deve_ser_binaria", "l1")
    _exigir(campos[-1] == fingerprint, "emissor_nao_confiavel", "l1")
    return campos[2]


def _proveniencia_l0_c2(m: dict) -> None:
    l0, c2 = m.get("l0"), m.get("c2")
    _exigir(isinstance(l0, dict) and set(l0) == {"id", "sha256"}
            and _corresponde(_IDENTIFICADOR, l0["id"]) and _corresponde(_SHA256, l0["sha256"]),
            "proveniencia_l0", "l1")
    _exigir(isinstance(c2, dict) and set(c2) == {"id", "modo", "l0_sha256", "snapshot_id"}
            and _corresponde(_IDENTIFICADOR, c2["id"]) and c2["modo"] == "efemero_ro"
            and c2["l0_sha256"] == l0["sha256"] and _corresponde(re.compile(r"snap-[0-9a-f]{16}"), c2["snapshot_id"]),
            "proveniencia_c2", "l1")


def _bytes_conferidos(fd: int, nome: str, meta: object) -> bytes:
    _exigir(isinstance(meta, dict) and _inteiro(meta.get("bytes")) and _corresponde(_SHA256, meta.get("sha256")),
            "metadados_arquivo", "l1")
    dados = _ler(fd, nome, meta["bytes"])
    _exigir(len(dados) == meta["bytes"] and sha256_bytes(dados) == meta["sha256"], f"hash_{nome}", "l1")
    return dados


def _conferir_congelados() -> tuple[dict, Lexico]:
    historico = congelamento.validar_regras_v1(congelamento.ler_regras_v1())
    lexico_bytes = congelamento.ler_lexico()
    ativos = congelamento.bloco_congelamento(lexico_bytes=lexico_bytes)
    if ativos["regras"]["versao"] != "v2":
        raise congelamento.CongelamentoDivergente("v2 ativa obrigatória no Estágio 1")
    lexico = ler_lexico(lexico_bytes, sha256_esperado=ativos["lexico"]["sha256"])
    return {
        **ativos,
        "regras_historicas": {"versao": "v1", "sha256": historico,
                             "copia": congelamento.COPIA_REGRAS_V1_NO_REPOSITORIO,
                             "congelada_em_commit": congelamento.COMMIT_CONGELAMENTO_REGRAS},
    }, lexico


def _ler_retrato(fd: int, meta: object, *, ambiente: str, snapshot_id: str | None = None):
    retrato_bytes = _bytes_conferidos(fd, MANIFESTO_RETRATO, meta)
    retrato = _json(retrato_bytes)
    _exigir(isinstance(retrato, dict) and retrato.get("schema_version") == SCHEMA_VERSION
            and retrato.get("estado") == "concluido" and retrato.get("ambiente") == ambiente
            and _corresponde(re.compile(r"snap-[0-9a-f]{16}"), retrato.get("snapshot_id"))
            and (snapshot_id is None or retrato["snapshot_id"] == snapshot_id), "envelope_retrato", "l1")
    congelados, lexico = _conferir_congelados()
    ref = retrato.get("congelamento")
    _exigir(isinstance(ref, dict) and all(ref.get(k) == congelados[k]
            for k in ("regras", "stopwords_efetivas", "lexico")), "referencia_congelamento", "l1")
    arquivos = retrato.get("arquivos")
    _exigir(isinstance(arquivos, dict) and set(arquivos) == set(ARQUIVOS_DADOS), "inventario_l1", "l1")
    buffers = {nome: _bytes_conferidos(fd, nome, arquivos[nome]) for nome in ARQUIVOS_DADOS}
    dados = {}
    for nome, buffer in buffers.items():
        linhas = buffer.splitlines()
        total = arquivos[nome].get("registros")
        _exigir(_inteiro(total) and len(linhas) == total, "quantidade_jsonl", "l1")
        dados[nome] = [_json(linha) for linha in linhas]
    registros = _schema_dados(*(dados[nome] for nome in ARQUIVOS_DADOS))
    _invariantes(retrato, registros)
    registros.snapshot_id = retrato["snapshot_id"]
    ids = tuple(sorted(n["id_norma"] for n in registros.normas if classificar_id(n["id_norma"]) == CLASSE_NUMERICO))
    hashes = {
        "manifesto_retrato_sha256": sha256_bytes(retrato_bytes),
        "payload_sha256": {nome: sha256_bytes(buffer) for nome, buffer in buffers.items()},
    }
    return registros, ids, congelados, lexico, hashes, retrato


def ler_l1(pacote: Path, *, chave_publica: Path, fingerprint: str, base_sha256: str, perfil: str) -> EntradaL1:
    """Verifica os bytes assinados, o retrato e a referência D11 externa antes de retornar registros."""
    _exigir(perfil in _AMBIENTES and _corresponde(_SHA256, base_sha256), "configuracao_l1", "l1")
    fingerprint = fingerprint.upper()
    fd = _diretorio(Path(pacote))
    try:
        try:
            assinatura = _ler(fd, ASSINATURA, 64 * 1024)
        except FileNotFoundError:
            raise LeituraLocalRecusada("l1", "assinatura_ausente") from None
        envelope = _ler(fd, ENVELOPE, 64 * 1024)
        _exigir(0 < len(assinatura) <= 64 * 1024 and 0 < len(envelope) <= 64 * 1024, "tamanho_envelope", "l1")
        assinante = _verificar_assinatura(envelope, assinatura, Path(chave_publica), fingerprint)
        m = _json(envelope)
        _exigir(isinstance(m, dict) and m.get("schema_version") == "1" and m.get("perfil") == perfil,
                "envelope_l1", "l1")
        _proveniencia_l0_c2(m)
        registros, ids, congelados, lexico, hashes, _ = _ler_retrato(
            fd, m.get("manifesto_retrato"), ambiente=_AMBIENTES[perfil], snapshot_id=m["c2"]["snapshot_id"],
        )
    finally:
        _fechar(fd)

    _exigir((perfil == "fixture" or len(ids) == BASE_D11)
            and sha256_bytes(serializar_json(ids)) == base_sha256, "base_numerica_d11", "l1")
    return EntradaL1(registros, lexico, ids, {
        "perfil": perfil, "l0": m["l0"], "c2": m["c2"],
        "l1_sha256": sha256_bytes(envelope), "assinatura_sha256": sha256_bytes(assinatura),
        "fingerprint_primario": fingerprint, "fingerprint_assinante": assinante,
        "base_numerica_sha256": base_sha256,
        **hashes,
    }, congelados)
