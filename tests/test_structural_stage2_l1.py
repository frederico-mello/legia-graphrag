"""Only fictitious D3 snapshots and disposable keys."""

import json
import socket

import pytest

from src.evaluation import structural_stage2_l1 as reader
from src.evaluation.structural_inputs import PREREGISTRATION_SHA256
from src.evaluation.structural_pilot_bundle import BundleError, _digest
from src.normative_cluster.cadeia_d3.verificador import verificar_cadeia
from src.normative_cluster.diretorio import sha256_bytes
from tests.stage1_l1_fixtures import gpg
from tests.test_cadeia_d3_recibos import assinado, dois_pacotes  # noqa: F401

from tests.test_structural_pilot_bundle import material, material_v2, _attest_rows, _reseal


@pytest.fixture
def companion(assinado, tmp_path, material_v2):
    def make(*, edit_header=None, edit_identity=None, base=None):
        base = base or verificar_cadeia(assinado["pacote"], chave_publica=assinado["publico"],
                                       fontes_fingerprint=assinado["fontes"])
        package, ledger = material_v2
        identity = package["manifest"]["identity"]
        identity["snapshot"] = f"fixture:{base['snapshot_id']}"
        if edit_identity:
            edit_identity(identity)
        if base["perfil"] == "d3":
            pilot_ids = package["manifest"]["pilot_ids"]
            pilot_ids[:] = [value.removeprefix("fixture:") for value in pilot_ids]
            for row in package["units"]["queries"]["rows"]:
                row["id"] = row["id"].removeprefix("fixture:")
            for receipt in ledger["receipts"].values():
                params = receipt["parameters"]
                if "id" in params:
                    params["id"] = params["id"].removeprefix("fixture:")
            seal = _digest({"catalog": package["units"]["catalog"]["rows"],
                            "cohort": package["units"]["cohort"]["rows"], "pilot_ids": pilot_ids})
            package["manifest"]["cohort_sha256"] = ledger["cohort_sha256"] = seal
            _attest_rows(ledger, package, "queries")
            _reseal(package)
        ledger["identity"] = identity
        package["manifest_sha256"] = _digest(package["manifest"])
        files = {}
        for name, value in zip(reader.FILES, (package, ledger), strict=True):
            raw = json.dumps(value).encode()
            (tmp_path / name).write_bytes(raw)
            files[name] = {"bytes": len(raw), "sha256": sha256_bytes(raw)}
        header = {"schema": reader.SCHEMA_L1, "perfil": base["perfil"], "l0": base["l0"],
                  "c2_id": base["c2_id"], "snapshot_id": base["snapshot_id"],
                  "base_l1_sha256": base["hashes"]["l1.json"],
                  "preregistration_sha256": PREREGISTRATION_SHA256, "arquivos": files}
        if edit_header:
            edit_header(header)
        envelope = tmp_path / reader.ENVELOPE
        envelope.write_text(json.dumps(header))
        gpg(assinado["home"], "--local-user", assinado["fingerprint"], "--detach-sign",
            "--output", str(tmp_path / reader.SIGNATURE), str(envelope))
        return header
    return make


@pytest.fixture
def load(assinado, tmp_path):
    def read(perfil="fixture"):
        return reader.load_stage2_l1(
            tmp_path, base_l1=assinado["pacote"], chave_publica=assinado["publico"],
            fontes_fingerprint=assinado["fontes"], perfil=perfil,
        )
    return read


def test_signed_companion_matches_verified_fixture_without_network(companion, load, tmp_path, monkeypatch):
    header = companion()
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}

    def forbidden(*args, **kwargs):
        pytest.fail("network access")

    monkeypatch.setattr(socket, "socket", forbidden)
    result = load()
    assert result.provenance["l0"] == header["l0"]
    assert result.provenance["snapshot_id"] == header["snapshot_id"]
    assert result.provenance["base_l1_sha256"] == header["base_l1_sha256"]
    assert result.package["manifest"]["pilot_ids"]
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before
    assert load().provenance == result.provenance
    result.package["manifest"]["identity"]["snapshot"] = "modified"
    result.provenance["l0"]["id"] = "modified"
    assert result.package["manifest"]["identity"]["snapshot"] == f"fixture:{header['snapshot_id']}"
    assert result.provenance["l0"] == header["l0"]


@pytest.mark.parametrize(("field", "value", "code"), [
    ("schema", "unsupported", "unsupported_schema"),
    ("perfil", "d3", "profile_mismatch"),
    ("l0", {"id": "outro", "sha256": "a" * 64}, "l0_mismatch"),
    ("c2_id", "c2-divergente", "c2_mismatch"),
    ("snapshot_id", "snap-ffffffffffffffff", "snapshot_mismatch"),
    ("base_l1_sha256", "b" * 64, "base_l1_mismatch"),
    ("preregistration_sha256", "c" * 64, "preregistration_mismatch"),
])
def test_signed_but_incompatible_header(companion, load, field, value, code):
    companion(edit_header=lambda header: header.update({field: value}))
    with pytest.raises(BundleError, match=code):
        load()


def test_signed_payload_with_foreign_snapshot(companion, load):
    companion(edit_identity=lambda identity: identity.update(snapshot="fixture:outro"))
    with pytest.raises(BundleError, match="snapshot_mismatch"):
        load()


@pytest.mark.parametrize(("file", "code"), [
    (reader.ENVELOPE, "assinatura_invalida"), ("origin.json", "payload_integrity"),
    ("bundle.json", "payload_integrity"),
])
def test_tampered_files_are_rejected(companion, load, tmp_path, file, code):
    companion()
    with (tmp_path / file).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(BundleError, match=code):
        load()


def test_fixture_cannot_be_read_as_d3(companion, load):
    companion()
    with pytest.raises(BundleError, match="profile_mismatch"):
        load("d3")


def test_d3_identity_with_fictitious_blobs_and_simulated_base_profile(
    companion, load, assinado, monkeypatch,
):
    base = verificar_cadeia(assinado["pacote"], chave_publica=assinado["publico"],
                            fontes_fingerprint=assinado["fontes"])
    base["perfil"] = "d3"

    def real_identity(identity):
        for name in ("corpus", "capture", "origin", "index", "model", "dataset"):
            identity[name] = identity[name].removeprefix("fixture:")
        identity.update(kind="real", snapshot=base["snapshot_id"], code="build-v2",
                        extractor="offline-v1", normalization="whitespace-v1")

    companion(base=base, edit_identity=real_identity)
    monkeypatch.setattr(reader, "verificar_cadeia", lambda *args, **kwargs: base)
    assert load("d3").package["manifest"]["identity"]["kind"] == "real"
