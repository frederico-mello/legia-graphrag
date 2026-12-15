"""Admit a signed L1 companion for Stage 2 without running the study."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from src.evaluation.structural_inputs import PREREGISTRATION_SHA256, preregistration_path
from src.evaluation.structural_pilot_bundle import (
    SCHEMA_V2, BundleError, _canonical_json, _check, _object, _read_digest, _validate_package,
)
from src.normative_cluster.cadeia_d3.verificador import verificar_cadeia
from src.normative_cluster.diretorio import sha256_bytes
from src.normative_cluster.entrada_l1 import _verificar_assinatura
from src.normative_cluster.validacao_retrato import (
    LeituraLocalRecusada, _diretorio, _fechar, _json, _ler,
)

SCHEMA_L1 = "structural-stage2-l1/v1"
ENVELOPE = "l1-stage2.json"
SIGNATURE = "l1-stage2.json.sig"
FILES = ("bundle.json", "origin.json")
LIMIT_ENVELOPE = 64 * 1024
LIMIT_PAYLOAD = 64 * 1024 * 1024
_SECTION = "stage2_l1"


@dataclass(frozen=True)
class Stage2L1:
    _package: bytes = field(repr=False)
    _provenance: bytes = field(repr=False)

    @property
    def package(self) -> dict:
        return _json(self._package)

    @property
    def provenance(self) -> dict:
        return _json(self._provenance)


def _payload(fd: int, name: str, meta: dict) -> dict:
    _object(meta, "bytes sha256", _SECTION)
    size = meta["bytes"]
    _check(type(size) is int and 0 < size <= LIMIT_PAYLOAD, "payload_size", _SECTION)
    raw = _ler(fd, name, size)
    _check(len(raw) == size and sha256_bytes(raw) == meta["sha256"], "payload_integrity", _SECTION)
    return _json(raw)


def load_stage2_l1(
    companion: Path, *, base_l1: Path, chave_publica: Path,
    fontes_fingerprint: Sequence[Path], perfil: str,
) -> Stage2L1:
    """Validate the existing D3 chain and authenticate the companion against it.

    The selected profile is explicit. Admission supplies no authorization to
    execute the pilot or compare ranks.
    """
    _check(perfil in ("fixture", "d3"), "unsupported_profile", _SECTION)
    try:
        _check(sha256_bytes(preregistration_path().read_bytes()) == PREREGISTRATION_SHA256,
               "preregistration_mismatch", _SECTION)
        base = verificar_cadeia(base_l1, chave_publica=chave_publica,
                                fontes_fingerprint=fontes_fingerprint)
        _check(base["perfil"] == perfil, "profile_mismatch", _SECTION)
        fd = _diretorio(companion)
        try:
            envelope = _ler(fd, ENVELOPE, LIMIT_ENVELOPE)
            signature = _ler(fd, SIGNATURE, LIMIT_ENVELOPE)
            _check(all(0 < len(raw) <= LIMIT_ENVELOPE for raw in (envelope, signature)),
                   "envelope_size", _SECTION)
            signer = _verificar_assinatura(envelope, signature, chave_publica, base["fingerprint_primario"])
            header = _json(envelope)
            _object(header, "schema perfil l0 c2_id snapshot_id base_l1_sha256 preregistration_sha256 arquivos",
                    _SECTION)
            _check(header["schema"] == SCHEMA_L1, "unsupported_schema", _SECTION)
            _check(header["perfil"] == perfil, "profile_mismatch", _SECTION)
            _check(header["l0"] == base["l0"], "l0_mismatch", _SECTION)
            _check(header["c2_id"] == base["c2_id"], "c2_mismatch", _SECTION)
            _check(header["snapshot_id"] == base["snapshot_id"], "snapshot_mismatch", _SECTION)
            _check(header["base_l1_sha256"] == base["hashes"]["l1.json"], "base_l1_mismatch", _SECTION)
            _check(header["preregistration_sha256"] == PREREGISTRATION_SHA256,
                   "preregistration_mismatch", _SECTION)
            _object(header["arquivos"], " ".join(FILES), _SECTION)
            package, ledger = (_payload(fd, name, header["arquivos"][name]) for name in FILES)
        finally:
            _fechar(fd)
    except LeituraLocalRecusada as error:
        raise BundleError(error.verificacao, _SECTION) from None
    except (OSError, RecursionError, subprocess.TimeoutExpired):
        raise BundleError("local_read_failed", _SECTION) from None

    _check(isinstance(package, dict) and isinstance(package.get("manifest"), dict)
           and package["manifest"].get("schema") == SCHEMA_V2, "unsupported_schema", _SECTION)
    snapshot = base["snapshot_id"]
    _validate_package(package, lambda: ledger, _read_digest(ledger, _SECTION),
                      d3_snapshot=snapshot if perfil == "d3" else None)
    if perfil == "fixture":
        _check(package["manifest"]["identity"]["snapshot"] == f"fixture:{snapshot}",
               "snapshot_mismatch", _SECTION)
    provenance = {
        "perfil": perfil, "l0": base["l0"], "snapshot_id": snapshot, "c2_id": base["c2_id"],
        "base_l1_sha256": header["base_l1_sha256"], "preregistration_sha256": PREREGISTRATION_SHA256,
        "envelope_sha256": sha256_bytes(envelope), "assinatura_sha256": sha256_bytes(signature),
        "fingerprint_primario": base["fingerprint_primario"], "fingerprint_assinante": signer,
        "payload_sha256": {name: header["arquivos"][name]["sha256"] for name in FILES},
    }
    return Stage2L1(_canonical_json(package), _canonical_json(provenance))
