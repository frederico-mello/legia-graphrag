"""Envelope local do retrato RQ1 ancorado na cópia seletiva do backup."""

import os
from pathlib import Path

from src.normative_cluster.acesso import AMBIENTE_COPIA_OFFLINE, HOST_COPIA_OFFLINE
from src.normative_cluster.backup_rq1 import BACKUP_SHA256, PERFIL
from src.normative_cluster.contrato import ARQUIVOS_DADOS
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.entrada_l1 import EntradaL1, _SHA256, _ler_retrato
from src.normative_cluster.validacao_retrato import _diretorio, _exigir, _fechar, _json, _ler

ENVELOPE = "exploratorio-rq1-entrada.json"
BASE_DERIVADA = "ids_numericos_derivados_da_copia"


def _base(ids: tuple[str, ...]) -> dict:
    return {"tipo": BASE_DERIVADA, "n": len(ids), "sha256": sha256_bytes(serializar_json(ids))}


def _conferir_exportacao(manifesto: dict) -> None:
    origem = manifesto.get("origem")
    checks = manifesto.get("verificacoes")
    _exigir(isinstance(origem, dict) and origem.get("host") == HOST_COPIA_OFFLINE
            and isinstance(checks, list) and len(checks) == 12 and all(isinstance(c, dict) for c in checks)
            and sorted(str(c.get("id")) for c in checks if c.get("resultado") == "ok")
            == sorted(f"C{i}" for i in range(1, 13)),
            "checks_exportacao_local", PERFIL)


def selar_retrato(pacote: Path, store_sha256: str) -> str:
    """Fixa o retrato local já exportado. O operador guarda o hash fora do pacote."""
    _exigir(bool(_SHA256.fullmatch(store_sha256)), "recibo_store", PERFIL)
    fd = _diretorio(pacote)
    try:
        _exigir(set(os.listdir(fd)) == {*ARQUIVOS_DADOS, "manifest.json"}, "inventario_entrada", PERFIL)
        dados = _ler(fd, "manifest.json")
        meta = {"bytes": len(dados), "sha256": sha256_bytes(dados)}
        registros, ids, _, _, _, retrato = _ler_retrato(fd, meta, ambiente=AMBIENTE_COPIA_OFFLINE)
        _conferir_exportacao(retrato)
        _exigir(bool(ids), "base_numerica_vazia", PERFIL)
        envelope = serializar_json({
            "schema_version": "1", "perfil": PERFIL, "backup_sha256": BACKUP_SHA256,
            "copia_store_sha256": store_sha256, "manifesto_retrato": meta,
            "snapshot_id": registros.snapshot_id, "base_d11": _base(ids),
        })
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(ENVELOPE, flags, 0o600, dir_fd=fd), "wb") as saida:
            saida.write(envelope)
    finally:
        _fechar(fd)
    return sha256_bytes(envelope)


def ler_exploratorio(pacote: Path, envelope_sha256: str) -> EntradaL1:
    fd = _diretorio(pacote)
    try:
        _exigir(set(os.listdir(fd)) == {*ARQUIVOS_DADOS, "manifest.json", ENVELOPE}, "inventario_entrada", PERFIL)
        dados = _ler(fd, ENVELOPE, 64 * 1024)
        _exigir(len(dados) <= 64 * 1024 and sha256_bytes(dados) == envelope_sha256, "hash_envelope", PERFIL)
        m = _json(dados)
        _exigir(isinstance(m, dict) and m.keys() == {
            "schema_version", "perfil", "backup_sha256", "copia_store_sha256", "manifesto_retrato", "snapshot_id", "base_d11",
        } and m["schema_version"] == "1" and m["perfil"] == PERFIL
            and m["backup_sha256"] == BACKUP_SHA256 and isinstance(m["copia_store_sha256"], str)
            and bool(_SHA256.fullmatch(m["copia_store_sha256"])) and isinstance(m["snapshot_id"], str),
            "proveniencia_backup", PERFIL)
        registros, ids, congelados, lexico, hashes, retrato = _ler_retrato(
            fd, m["manifesto_retrato"], ambiente=AMBIENTE_COPIA_OFFLINE, snapshot_id=m["snapshot_id"],
        )
        _conferir_exportacao(retrato)
    finally:
        _fechar(fd)
    _exigir(bool(ids) and _base(ids) == m["base_d11"], "base_d11_derivada", PERFIL)
    return EntradaL1(registros, lexico, ids, {
        "perfil": PERFIL, "natureza": "ensaio_exploratorio_de_conveniencia", "atestacao_d3": False,
        "fonte": "backup_fornecido_pelo_pesquisador", "data_backup_declarada": "2026-11-18",
        "backup_sha256": BACKUP_SHA256, "copia_store_sha256": m["copia_store_sha256"],
        "envelope_sha256": envelope_sha256, "snapshot_id": registros.snapshot_id,
        "base_d11": m["base_d11"], **hashes,
    }, congelados)
