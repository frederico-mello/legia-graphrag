"""Arquivos do pacote L1 da cadeia D3 e os elos entre eles (design.md, decisão 4).

Encadeamento, sem campo novo no envelope:

    l1.json -> c2.id -> recibo-c2.json -> recibo-l0.json -> l0.dump (por l0.sha256)
       `-> manifesto_retrato.sha256 -> manifest.json -> hashes dos 3 JSONL

O contrato do envelope é o de `entrada_l1`; aqui ele é apenas conferido de modo estrito
(inclusive nas chaves de topo, que o consumidor não fecha) antes de emitir ou assinar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.normative_cluster.cadeia_d3 import recibos
from src.normative_cluster.cadeia_d3.recusa import RecusaD3
from src.normative_cluster.contrato import ARQUIVOS_DADOS
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.entrada_l1 import _AMBIENTES, ASSINATURA, ENVELOPE, MANIFESTO_RETRATO
from src.normative_cluster.validacao_retrato import LeituraLocalRecusada, _diretorio, _fechar, _json, _ler

RECIBO_L0 = "recibo-l0.json"
RECIBO_C2 = "recibo-c2.json"
RECIBO_OPERACIONAL = "recibo-operacional.json"
LIMITE_ENVELOPE = 64 * 1024
MODO_C2 = "efemero_ro"
PERFIS = tuple(_AMBIENTES)
CHAVES_ENVELOPE = frozenset({"schema_version", "perfil", "l0", "c2", "manifesto_retrato"})
CHAVES_L0 = frozenset({"id", "sha256"})
CHAVES_C2 = frozenset({"id", "modo", "l0_sha256", "snapshot_id"})
CHAVES_MANIFESTO_RETRATO = frozenset({"bytes", "sha256"})
# Decisão 8: o que dois empacotamentos do mesmo L0 têm de reproduzir byte a byte.
ARQUIVOS_COMPARADOS = (ENVELOPE, MANIFESTO_RETRATO, *ARQUIVOS_DADOS, RECIBO_C2)
FORA_DA_COMPARACAO = (ASSINATURA, RECIBO_OPERACIONAL)

_ID_C2 = recibos.re.compile(r"c2-[0-9a-f]{64}")


def ambiente_do_perfil(perfil: str) -> str:
    if perfil not in _AMBIENTES:
        raise RecusaD3("l1", "perfil_invalido")
    return _AMBIENTES[perfil]


def validar_envelope(dados: bytes) -> dict:
    """Exatamente as chaves do contrato, até 64 KiB, na serialização canônica."""
    if not isinstance(dados, (bytes, bytearray)) or not 0 < len(dados) <= LIMITE_ENVELOPE:
        raise RecusaD3("l1", "envelope_tamanho")
    try:
        m = _json(bytes(dados))
    except LeituraLocalRecusada as recusa:
        raise RecusaD3("l1", f"envelope_{recusa.verificacao}") from None
    if not isinstance(m, dict) or set(m) != CHAVES_ENVELOPE:
        raise RecusaD3("l1", "envelope_chaves")
    if m["schema_version"] != "1" or m["perfil"] not in PERFIS:
        raise RecusaD3("l1", "envelope_versao_ou_perfil")
    l0, c2, retrato = m["l0"], m["c2"], m["manifesto_retrato"]
    if not (isinstance(l0, dict) and set(l0) == CHAVES_L0
            and recibos._padrao(recibos._IDENTIFICADOR)(l0["id"]) and recibos._padrao(recibos._SHA256)(l0["sha256"])):
        raise RecusaD3("l1", "envelope_l0")
    if not (isinstance(c2, dict) and set(c2) == CHAVES_C2 and recibos._padrao(_ID_C2)(c2["id"])
            and c2["modo"] == MODO_C2 and c2["l0_sha256"] == l0["sha256"]
            and recibos._padrao(recibos._SNAPSHOT)(c2["snapshot_id"])):
        raise RecusaD3("l1", "envelope_c2")
    if not (isinstance(retrato, dict) and set(retrato) == CHAVES_MANIFESTO_RETRATO
            and recibos._inteiro(retrato["bytes"]) and retrato["bytes"] > 0
            and recibos._padrao(recibos._SHA256)(retrato["sha256"])):
        raise RecusaD3("l1", "envelope_manifesto_retrato")
    if serializar_json(m) != bytes(dados):
        raise RecusaD3("l1", "envelope_nao_canonico")
    return m


def montar_envelope(*, perfil: str, l0: dict, recibo_c2: bytes, snapshot_id: str, manifesto: bytes) -> bytes:
    """Monta `l1.json` com as chaves do contrato; `c2.id` é derivado do recibo C2."""
    dados = serializar_json({
        "schema_version": "1",
        "perfil": perfil,
        "l0": {"id": l0["id"], "sha256": l0["sha256"]},
        "c2": {"id": recibos.id_c2(recibo_c2), "modo": MODO_C2, "l0_sha256": l0["sha256"],
               "snapshot_id": snapshot_id},
        "manifesto_retrato": {"bytes": len(manifesto), "sha256": sha256_bytes(manifesto)},
    })
    validar_envelope(dados)
    return dados


@dataclass(frozen=True)
class Elos:
    """Resultado da recomputação dos vínculos. Não carrega registros do corpus."""

    envelope: dict
    recibo_c2: dict
    recibo_l0: dict
    manifesto: dict = field(repr=False)
    envelope_bytes: bytes = field(repr=False)
    hashes: dict  # nome do arquivo -> SHA-256, para os arquivos comparados e para o recibo L0

    @property
    def perfil(self) -> str:
        return self.envelope["perfil"]


def _ler_arquivo(fd: int, nome: str, limite: int | None, elo: str) -> bytes:
    try:
        dados = _ler(fd, nome, limite)
    except FileNotFoundError:
        raise RecusaD3(elo, "arquivo_ausente", arquivos=(nome,)) from None
    if limite is not None and len(dados) > limite:
        raise RecusaD3(elo, "arquivo_maior_que_o_declarado", arquivos=(nome,))
    return dados


def conferir_elos(pacote: Path, *, envelope_esperado: bytes | None = None) -> Elos:
    """Recomputa envelope -> recibo C2 -> recibo L0 e envelope -> manifesto -> JSONL, sem acesso a L0."""
    try:
        fd = _diretorio(Path(pacote))
    except (LeituraLocalRecusada, OSError):
        raise RecusaD3("pacote", "diretorio_inacessivel") from None
    try:
        envelope_bytes = _ler_arquivo(fd, ENVELOPE, LIMITE_ENVELOPE, "l1")
        if envelope_esperado is not None and envelope_bytes != envelope_esperado:
            raise RecusaD3("l1", "envelope_alterado_durante_verificacao")
        m = validar_envelope(envelope_bytes)

        c2_bytes = _ler_arquivo(fd, RECIBO_C2, recibos.LIMITE_RECIBO, "c2")
        if recibos.id_c2(c2_bytes) != m["c2"]["id"]:
            raise RecusaD3("l1", "c2_id_divergente_do_recibo")
        c2 = recibos.validar_recibo_c2(c2_bytes)
        if c2["l0"] != m["l0"]:
            raise RecusaD3("c2", "l0_divergente_do_envelope")
        if c2["snapshot_id"] != m["c2"]["snapshot_id"]:
            raise RecusaD3("c2", "snapshot_divergente_do_envelope")
        if c2["manifesto_sha256"] != m["manifesto_retrato"]["sha256"]:
            raise RecusaD3("c2", "manifesto_divergente_do_envelope")

        l0_bytes = _ler_arquivo(fd, RECIBO_L0, recibos.LIMITE_RECIBO, "l0")
        if sha256_bytes(l0_bytes) != c2["recibo_l0_sha256"]:
            raise RecusaD3("c2", "recibo_l0_divergente")
        l0 = recibos.validar_recibo_l0(l0_bytes)
        if {"id": l0["l0"]["id"], "sha256": l0["l0"]["sha256"]} != m["l0"]:
            raise RecusaD3("l0", "recibo_divergente_do_envelope")
        if l0["classe_dado"] != ambiente_do_perfil(m["perfil"]):
            raise RecusaD3("l1", "perfil_incompativel_com_a_classe_do_dado")

        manifesto_bytes = _ler_arquivo(fd, MANIFESTO_RETRATO, m["manifesto_retrato"]["bytes"], "l1")
        if (len(manifesto_bytes) != m["manifesto_retrato"]["bytes"]
                or sha256_bytes(manifesto_bytes) != m["manifesto_retrato"]["sha256"]):
            raise RecusaD3("l1", "manifesto_divergente_do_envelope")
        manifesto = _json(manifesto_bytes)
        hashes = {ENVELOPE: sha256_bytes(envelope_bytes), RECIBO_C2: sha256_bytes(c2_bytes),
                  RECIBO_L0: sha256_bytes(l0_bytes), MANIFESTO_RETRATO: sha256_bytes(manifesto_bytes)}
        _conferir_manifesto(manifesto, m, c2, l0)
        for nome in ARQUIVOS_DADOS:
            meta = manifesto["arquivos"][nome]
            dados = _ler_arquivo(fd, nome, meta["bytes"], "l1")
            if len(dados) != meta["bytes"] or sha256_bytes(dados) != meta["sha256"]:
                raise RecusaD3("l1", "arquivo_divergente_do_manifesto", arquivos=(nome,))
            hashes[nome] = meta["sha256"]
    except LeituraLocalRecusada as recusa:
        raise RecusaD3("pacote", recusa.verificacao) from None
    finally:
        _fechar(fd)
    return Elos(m, c2, l0, manifesto, envelope_bytes, hashes)


def _conferir_manifesto(manifesto: Any, m: dict, c2: dict, l0: dict) -> None:
    if not isinstance(manifesto, dict) or manifesto.get("snapshot_id") != m["c2"]["snapshot_id"]:
        raise RecusaD3("l1", "snapshot_divergente_do_manifesto")
    if manifesto.get("estado") != "concluido" or manifesto.get("ambiente") != ambiente_do_perfil(m["perfil"]):
        raise RecusaD3("l1", "manifesto_estado_ou_ambiente")
    # Requisito "Conteúdo fixado pelo recibo C2": o instante é o do recibo L0, nunca o relógio da exportação.
    if manifesto.get("data_utc") != l0["instante_retrato_utc"]["valor"]:
        raise RecusaD3("l1", "instante_divergente_do_recibo_l0")
    origem = manifesto.get("origem")
    servidor = origem.get("versao_servidor") if isinstance(origem, dict) else None
    if not (isinstance(servidor, dict) and servidor.get("versoes") == c2["servidor"]["versoes"]
            and servidor.get("edicao") == c2["servidor"]["edicao"]):
        raise RecusaD3("c2", "servidor_divergente_do_manifesto")
    arquivos = manifesto.get("arquivos")
    if not (isinstance(arquivos, dict) and set(arquivos) == set(ARQUIVOS_DADOS) and all(
            isinstance(a, dict) and recibos._inteiro(a.get("bytes")) and recibos._padrao(recibos._SHA256)(a.get("sha256"))
            for a in arquivos.values())):
        raise RecusaD3("l1", "inventario_do_manifesto")
