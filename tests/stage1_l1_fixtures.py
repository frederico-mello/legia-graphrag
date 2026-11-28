"""Fixtures normativas fictícias e emissor GPG descartável para o Estágio 1."""

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess

from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.identidade import CLASSE_NUMERICO, classificar_id
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico

INSTANTE = datetime(2026, 11, 27, tzinfo=timezone.utc)


def gpg(home: Path, *args: str) -> bytes:
    return subprocess.run(
        ["gpg", "--no-options", "--homedir", str(home), "--batch", "--no-tty", *args],
        capture_output=True, check=True, timeout=30,
    ).stdout


def criar_emissor(home: Path, publico: Path, *, nome="Fixture RQ1 <rq1@example.invalid>", subchave=False) -> str:
    gpg(home, "--pinentry-mode", "loopback", "--passphrase", "", "--quick-generate-key",
        nome, "ed25519", "cert" if subchave else "sign", "0")
    registros = gpg(home, "--with-colons", "--fingerprint", nome).decode().splitlines()
    fingerprint = next(r.split(":")[9] for r in registros if r.startswith("fpr:"))
    if subchave:
        gpg(home, "--pinentry-mode", "loopback", "--passphrase", "", "--quick-add-key",
            fingerprint, "ed25519", "sign", "0")
    publico.write_bytes(gpg(home, "--armor", "--export", fingerprint))
    return fingerprint


def assinar(pacote: Path, home: Path, fingerprint: str) -> None:
    manifesto = (pacote / "manifest.json").read_bytes()
    snapshot = json.loads(manifesto)["snapshot_id"]
    l0 = {"id": "l0-fixture-rq1", "sha256": sha256_bytes(b"dump L0 ficticio")}
    envelope = {
        "schema_version": "1", "perfil": "fixture", "l0": l0,
        "c2": {"id": "c2-fixture-rq1", "modo": "efemero_ro", "l0_sha256": l0["sha256"], "snapshot_id": snapshot},
        "manifesto_retrato": {"bytes": len(manifesto), "sha256": sha256_bytes(manifesto)},
    }
    (pacote / "l1.json").write_bytes(serializar_json(envelope))
    reassinar(pacote, home, fingerprint)


def reassinar(pacote: Path, home: Path, fingerprint: str) -> None:
    gpg(home, "--yes", "--local-user", fingerprint, "--detach-sign",
        "--output", str(pacote / "l1.json.sig"), str(pacote / "l1.json"))


def pacote_fixture(raiz: Path, home: Path, fingerprint: str, *, pares=15, inverter=False) -> tuple[Path, str]:
    base = gerar_grafo_sintetico()
    textos = {}
    relacoes = []

    def relacao(origem, destino, tipo="REVOGA", peso=10):
        relacoes.append({"id_origem": str(origem), "id_destino": str(destino),
                         "tipo": tipo, "propriedades": {"weight": peso}})

    for i in range(1, 31):
        vocabulario = ("biblioteca literatura poesia", "orçamento tesouraria finanças")[(i - 1) // 15]
        tipo = "Altera" if i == 1 else "Revoga"
        texto = vocabulario
        if i % 2 and i <= 2 * pares:
            texto += f". {tipo} a Lei {i + 1}/2000."
            origem, destino = (i + 1, i) if i == 3 else (i, i + 1)
            relacao(origem, destino, tipo.upper())
        textos[str(i)] = texto
    textos["40"] = "de a o as"
    textos["41"] = "Revoga a Lei 40/2000."
    textos["42"] = "Ementa sintética 42."
    textos["43"] = None
    textos["44"] = "Duplicata de identidade Alfa."
    textos["45"] = "Duplicata de identidade Beta."
    textos["46"] = "Revoga a Lei 42/2000."
    textos["47"] = "Revoga a Lei 48/2000."
    textos["48"] = "jabuticabaisolada"
    textos["49"] = "Revoga a Lei 49/2000."
    for prefixo in ("not", "pag", "grad"):
        textos[f"{prefixo}-fixture"] = "Entidade sintética de prefixo excluído."
    relacao(41, 40)
    relacao(46, 42)
    relacao(48, 49)
    relacao(49, 49)

    if pares:
        relacao(1, 2, "ALTERA", peso=1)
        relacao(2, 1)
    normas = [
        dict(base.normas[0], id_norma=i, full_text=t, ementa=f"Ementa sintética {i}.")
        for i, t in textos.items()
    ]
    chunks = [
        {"id_norma": i, "chunk_id": f"{i}-chunk-0000", "split": 0,
         "texto": f"LEI Nº {44 if i == '45' else i}/2000" if i != "43" else None}
        for i in textos
    ]
    if inverter:
        normas.reverse()
        chunks.reverse()
        relacoes.reverse()
    retrato = replace(base, normas=tuple(normas), chunks=tuple(chunks),
                      next_chunk=(), relacoes_normativas=tuple(relacoes))
    acesso = AcessoLeitura(FakeDriver(retrato), "sintetico", host="fixture.invalid", ambiente="sintetico")
    pacote = exportar_retrato(acesso, raiz, "entrada", versoes={}, agora=INSTANTE)
    assinar(pacote, home, fingerprint)
    ids = sorted(i for i in textos if classificar_id(i) == CLASSE_NUMERICO)
    return pacote, sha256_bytes(serializar_json(ids))
