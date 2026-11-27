"""Contract tests using only imaginary, local materials."""

import json
import socket
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

import pytest

from src.evaluation import structural_retrieval
from src.evaluation.structural_inputs import Access, Manifest, ProtocolError, Snapshot, digest
from src.evaluation.structural_pilot_bundle import (
    CONTENT_PROFILE, RECEIPT_SCHEMA_V2, SCHEMA_V2, BundleError, describe_chunk_content,
    freeze_bundle, load_bundle,
)

FIXTURE = Path(__file__).parent / "fixtures" / "structural_pilot_bundle"
ORIGIN_PIN = "f996e124ef09461b9020189bdbb6229acdad97b0e2e8a952fcd6a701d2e7068e"
VECTOR = "q/5/vector"
MATCH = "q/5/r/1/match"
DIRECT = "q/5/r/1/regulamenta"
NORM_PATH = "q/5/r/1/norm-article"
CHUNK_PATH = "q/5/r/1/chunk-article"


def _digest(value):
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def _rows(package, key):
    return package["units"][key]["rows"]


def _reseal(package):
    manifest = package["manifest"]
    manifest["unit_sha256"] = {
        key: _digest(unit) for key, unit in package["units"].items()
    }
    package["manifest_sha256"] = _digest(manifest)


def _attest_rows(origin, package, key):
    """Model a different fictional origin observation, only for structural tests."""
    rows = _rows(package, key)
    origin["receipts"][key].update(count=len(rows), rows_sha256=_digest(rows))


@pytest.fixture
def material():
    return tuple(
        json.loads((FIXTURE / f"{name}.json").read_text())
        for name in ("bundle", "origin")
    )


@pytest.fixture
def validate(tmp_path):
    def run(package, origin, *, pin=ORIGIN_PIN):
        paths = [tmp_path / name for name in ("bundle.json", "origin.json")]
        for path, value in zip(paths, (package, origin), strict=True):
            path.write_text(json.dumps(value), encoding="utf-8")
        return load_bundle(
            paths[0], receipts_path=paths[1], trusted_receipts_sha256=pin
        )

    return run


def test_static_fixture_preserves_inputs_without_network_or_replay(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline import attempted network access")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    package = load_bundle(
        FIXTURE / "bundle.json",
        receipts_path=FIXTURE / "origin.json",
        trusted_receipts_sha256=ORIGIN_PIN,
    )
    # The API returns only what was frozen: not ranks per arm, scores after fusion,
    # a synthetic replay request, or an authorization token.
    assert package == json.loads((FIXTURE / "bundle.json").read_text())
    assert [row["score"] for row in _rows(package, VECTOR)] == [0.84, 0.48]
    assert _rows(package, MATCH) == ["t1", "t2"]
    assert [
        (_rows(package, key)[0]["norm"], _rows(package, key)[0]["theme"])
        for key in (DIRECT, NORM_PATH, CHUNK_PATH)
    ] == [("n1", "t1")] * 3
    assert _rows(package, "q/9/vector") == _rows(package, "chunks/n2") == []


def test_attested_empty_theme_path_and_pre_filter_vector_hit(material, validate):
    package, origin = material
    _rows(package, CHUNK_PATH).clear()
    _rows(package, "chunks/n1")[1].update(usable=False, content_sha256=None)
    for unit in (CHUNK_PATH, "chunks/n1"):
        _attest_rows(origin, package, unit)
    _reseal(package)

    result = validate(package, origin, pin=_digest(origin))
    assert _rows(result, CHUNK_PATH) == []
    assert _rows(result, VECTOR)[1]["chunk"] == "c2"
    assert _rows(result, VECTOR)[1]["score"] == 0.48


@pytest.mark.parametrize("proving_path", [CHUNK_PATH, NORM_PATH])
def test_indirect_path_missing_a_theme_proved_by_the_other_path(
    material, validate, proving_path
):
    package, origin = material
    proven = _rows(package, proving_path)
    proven.append(dict(proven[0], theme="t2"))
    _attest_rows(origin, package, proving_path)
    _reseal(package)
    with pytest.raises(BundleError, match="^incomplete_indirect_path: theme$"):
        validate(package, origin, pin=_digest(origin))


def test_known_links_cover_matched_themes_without_equalizing_paths(material, validate):
    package, origin = material
    norms = _rows(package, NORM_PATH)
    chunks = _rows(package, CHUNK_PATH)
    norms.append(dict(norms[0], theme="t2"))
    chunks.append(dict(chunks[0], theme="t2"))
    chunks.extend([dict(row, bridge="c2") for row in chunks])
    # A second article only has a chunk link; do not synthesize a norm link.
    chunks.append(dict(chunks[0], article="n1:a2"))
    _rows(package, "articles").append("n1:a2")
    for unit in (NORM_PATH, CHUNK_PATH, "articles"):
        _attest_rows(origin, package, unit)
    _reseal(package)

    result = validate(package, origin, pin=_digest(origin))
    assert _rows(result, NORM_PATH) == norms
    assert _rows(result, CHUNK_PATH) == chunks


def test_indirect_evidence_does_not_cross_invocations(material, validate):
    package, origin = material
    query = _rows(package, "queries")[0]
    query["entities"].append({"kind": "tema", "value": "outro-tema"})
    query["routes"].append({"kind": "tema", "parameter": "outro-tema"})
    parameters = {"id": query["id"], "route": 3, "parameter": "outro-tema"}
    for operation, rows in (
        ("match", ["t2", "t3"]),
        ("regulamenta", []),
        ("norm-article", []),
        (
            "chunk-article",
            [
                dict(_rows(package, CHUNK_PATH)[0], theme=theme)
                for theme in ("t2", "t3")
            ],
        ),
    ):
        unit = f"q/5/r/3/{operation}"
        package["units"][unit] = {"state": "complete", "rows": rows}
        origin["receipts"][unit] = {
            "operation": f"{operation}/v1",
            "parameters": parameters,
            "window": {"limit": None},
            "state": "complete",
        }
        _attest_rows(origin, package, unit)
    _attest_rows(origin, package, "queries")
    _reseal(package)

    # t2 is matched but not demonstrated for this article in invocation 1;
    # t3 is not matched there. Invocation 3 has no observed norm–article link.
    assert validate(package, origin, pin=_digest(origin)) == package


@pytest.mark.parametrize(
    ("field", "value", "diagnostic"),
    [
        ("protocol", "another/v1", "unsupported_identity"),
        ("code", "ffd3aefd9669be9d88dd198c9b2852a14c161b54", "unsupported_identity"),
        ("alpha", 0.7, "unsupported_identity"),
        ("top_k", 5.0, "unsupported_identity"),
        ("kind", "real", "unsupported_class"),
        ("origin", "other-origin", "class_mismatch"),
        ("snapshot", "fixture:another-snapshot", "capture_mismatch"),
        ("index", "fixture:another-index", "capture_mismatch"),
        ("model", "fixture:another-model", "capture_mismatch"),
    ],
)
def test_incompatible_manifest_identities(material, validate, field, value, diagnostic):
    package, origin = material
    package["manifest"]["identity"][field] = value
    _reseal(package)
    with pytest.raises(BundleError, match=diagnostic):
        validate(package, origin)


def test_receipt_class_cannot_be_substituted_by_manifest_label(material, validate):
    package, origin = material
    origin["identity"]["kind"] = "real"
    with pytest.raises(BundleError, match="unsupported_class"):
        validate(package, origin, pin=_digest(origin))


@pytest.mark.parametrize(
    ("case", "diagnostic"),
    [
        ("schema", "unsupported_schema"),
        ("manifest_hash", "manifest_integrity"),
        ("unit_hash", "unit_integrity"),
        ("unexpected_field", "structure"),
    ],
)
def test_schema_and_integrity(material, validate, case, diagnostic):
    package, origin = material
    if case == "schema":
        package["manifest"]["schema"] = "structural-pilot-bundle/v999"
        _reseal(package)
    elif case == "manifest_hash":
        package["manifest_sha256"] = "0" * 64
    elif case == "unit_hash":
        _rows(package, VECTOR).pop()
    else:
        package["authorization"] = "never-echo-this-value"
    with pytest.raises(BundleError, match=diagnostic) as error:
        validate(package, origin)
    assert "never-echo" not in str(error.value)


@pytest.mark.parametrize(
    "unit", ["cohort", "queries", VECTOR, MATCH, DIRECT, NORM_PATH, CHUNK_PATH]
)
def test_truncation_with_coherent_package_hashes(material, validate, unit):
    package, origin = material
    _rows(package, unit).pop()
    _reseal(package)
    with pytest.raises(BundleError, match="receipt_coverage"):
        validate(package, origin)


def test_rewriting_receipt_to_match_a_truncated_package_does_not_match_pin(
    material, validate
):
    package, origin = material
    _rows(package, VECTOR).pop()
    _attest_rows(origin, package, VECTOR)
    _reseal(package)
    with pytest.raises(BundleError, match="untrusted_receipts"):
        validate(package, origin)


@pytest.mark.parametrize(
    ("case", "diagnostic"),
    [
        ("missing_unit", "missing_unit"),
        ("missing_receipt", "missing_receipt"),
        ("failed", "source_failed"),
        ("partial", "incomplete_source"),
        ("unplanned", "unexpected_unit"),
        ("wrong_window", "receipt_scope"),
        ("wrong_parameter", "receipt_scope"),
        ("wrong_count", "receipt_coverage"),
        ("post_ranking", "cohort_phase"),
    ],
)
def test_positive_coverage_beyond_hash_integrity(material, validate, case, diagnostic):
    package, origin = material
    receipts = origin["receipts"]
    if case == "missing_unit":
        del package["units"][NORM_PATH]
    elif case == "missing_receipt":
        del receipts["q/9/vector"]
    elif case == "failed":
        package["units"]["q/9/vector"]["state"] = "failed"
    elif case == "partial":
        receipts[CHUNK_PATH]["state"] = "partial"
    elif case == "unplanned":
        package["units"]["q/9/r/2/common"] = package["units"]["q/9/vector"]
        receipts["q/9/r/2/common"] = receipts["q/9/vector"]
    elif case == "wrong_window":
        receipts[NORM_PATH]["window"]["limit"] = 50
    elif case == "wrong_parameter":
        receipts[MATCH]["parameters"]["parameter"] = "mundo ficticio errado"
    elif case == "wrong_count":
        receipts["q/9/vector"]["count"] = 1
    else:
        origin["cohort_phase"] = "post-ranking"
    _reseal(package)
    with pytest.raises(BundleError, match=diagnostic):
        validate(package, origin, pin=_digest(origin))


@pytest.mark.parametrize(
    ("case", "diagnostic"),
    [
        ("reordered", "candidate_order"),
        ("duplicate_chunk", "duplicate"),
        ("invalid_score", "invalid_score"),
        ("too_many_vector_hits", "source_limit"),
        ("orphan_norm", "orphan_norm"),
        ("orphan_chunk", "chunk_link"),
        ("different_norm_for_bridge", "chunk_link"),
        ("unmatched_theme", "unmatched_theme"),
        ("duplicate_path", "duplicate"),
        ("orphan_article", "article_coverage"),
        ("out_of_order_cohort", "cohort_order"),
        ("wrong_query_agenda", "route_agenda"),
        ("wrong_query_order", "query_order"),
        ("extra_queries", "query_coverage"),
    ],
)
def test_invalid_structure_with_coherent_simulated_receipts(
    material, validate, case, diagnostic
):
    package, origin = material
    unit = VECTOR
    vector = _rows(package, unit)
    if case == "reordered":
        vector.reverse()
    elif case == "duplicate_chunk":
        vector[1]["chunk"] = vector[0]["chunk"]
    elif case == "invalid_score":
        vector[0]["score"] = True
    elif case == "too_many_vector_hits":
        vector.extend(vector[0] for _ in range(9))
    elif case == "orphan_norm":
        vector[0]["norm"] = "does-not-exist"
    elif case == "orphan_chunk":
        vector[0]["chunk"] = "does-not-exist"
    elif case == "different_norm_for_bridge":
        unit = CHUNK_PATH
        _rows(package, unit)[0]["norm"] = "n2"
    elif case == "unmatched_theme":
        unit = DIRECT
        _rows(package, unit)[0]["theme"] = "does-not-exist"
    elif case == "duplicate_path":
        unit = NORM_PATH
        _rows(package, unit).append(_rows(package, unit)[0])
    elif case == "orphan_article":
        unit = "articles"
        _rows(package, unit).clear()
    elif case == "out_of_order_cohort":
        unit = "cohort"
        _rows(package, unit).reverse()
    else:
        unit = "queries"
        queries = _rows(package, unit)
        if case == "wrong_query_agenda":
            queries[0]["routes"].reverse()
        elif case == "wrong_query_order":
            queries.reverse()
        else:
            queries.append(queries[0])
    _attest_rows(origin, package, unit)
    _reseal(package)
    with pytest.raises(BundleError, match=diagnostic):
        validate(package, origin, pin=_digest(origin))


def test_first_six_are_fixed_not_substitutable(material, validate):
    package, origin = material
    cohort = _rows(package, "cohort")
    cohort.extend(dict(cohort[-1], position=position) for position in range(10, 15))
    # Omits position 13 in favor of the seventh eligible theme, position 14.
    package["manifest"]["pilot_ids"].extend(
        f"fixture:ordered-1:{p}" for p in (10, 11, 12, 14)
    )
    _attest_rows(origin, package, "cohort")
    _reseal(package)
    with pytest.raises(BundleError, match="pilot_selection"):
        validate(package, origin, pin=_digest(origin))


def test_theme_materialization_is_not_cut_at_fifty(material, validate):
    package, origin = material
    for number in range(3, 53):
        key = f"t{number}"
        _rows(package, MATCH).append(key)
        _rows(package, DIRECT).append({"norm": "n1", "theme": key})
    for unit in (MATCH, DIRECT):
        _attest_rows(origin, package, unit)
    _reseal(package)
    result = validate(package, origin, pin=_digest(origin))
    assert len(_rows(result, DIRECT)) == 51
    _rows(package, DIRECT).pop()
    _reseal(package)
    with pytest.raises(BundleError, match="receipt_coverage"):
        validate(package, origin, pin=_digest(origin))


@pytest.mark.parametrize(
    ("raw", "diagnostic"),
    [
        ('{"do-not-echo": 1, "do-not-echo": 2}', "duplicate_key"),
        ('{"do-not-echo": ', "invalid_json"),
    ],
)
def test_bad_json_has_no_input_details(tmp_path, raw, diagnostic):
    path = tmp_path / "private-name.json"
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(BundleError, match=diagnostic) as error:
        load_bundle(
            path,
            receipts_path=FIXTURE / "origin.json",
            trusted_receipts_sha256=ORIGIN_PIN,
        )
    assert "do-not-echo" not in str(error.value)
    assert "private-name" not in str(error.value)


@pytest.fixture
def material_v2(material):
    package, origin = material
    package["manifest"]["schema"] = SCHEMA_V2
    origin["schema"] = RECEIPT_SCHEMA_V2
    for identity in (package["manifest"]["identity"], origin["identity"]):
        identity.update(code="fixture:contract/v2", content_profile=CONTENT_PROFILE)
    for key, receipt in origin["receipts"].items():
        receipt["operation"] = receipt["operation"].replace("/v1", "/v2")
        if key.startswith("chunks/"):
            receipt["parameters"]["content_profile"] = CONTENT_PROFILE
    a, b = _rows(package, "chunks/n1")
    a.pop("content_sha256")
    b.pop("content_sha256")
    a["content_fingerprint"] = "a02a01c3542d0ff4a50c9cf80cc472d0aec1d0964d4cff3d8cd6a03c52e00fc7"
    b.update(usable=False, content_fingerprint=None)
    _attest_rows(origin, package, "chunks/n1")
    _reseal(package)
    return package, origin


def test_known_content_vectors():
    vectors = json.loads((FIXTURE / "content-vectors.json").read_text(encoding="utf-8"))
    for row in vectors:
        text = row["text"]
        assert describe_chunk_content(text) == (row["usable"], row["fingerprint"])
        assert bool(text.strip()) is row["usable"]
    with pytest.raises(BundleError, match="unrepresentable_content"):
        describe_chunk_content("A \ud800")


def test_v2_import_and_evidence_without_text_ranking_or_network(material_v2, tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("import touched ranking, replay or network")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(structural_retrieval, "_rank", forbidden)
    monkeypatch.setattr(structural_retrieval, "replay_materialized_pair", forbidden)
    package, origin = material_v2
    paths = [tmp_path / name for name in ("bundle.json", "origin.json")]
    for path, payload in zip(paths, material_v2, strict=True):
        path.write_text(json.dumps(payload), encoding="utf-8")
    kwargs = {"receipts_path": paths[1], "trusted_receipts_sha256": _digest(origin)}
    loaded = load_bundle(paths[0], **kwargs)
    evidence = freeze_bundle(paths[0], **kwargs)
    assert loaded == evidence.validated_package() == package
    assert "text" not in _rows(loaded, "chunks/n1")[0]
    loaded["units"].clear()
    for path in paths:
        path.write_text("not the frozen capture", encoding="utf-8")
    assert evidence.validated_package() == package


def test_v2_bundle_maps_to_public_prepared_input_without_matching_or_ranking(
    material_v2, tmp_path, monkeypatch,
):
    def forbidden(*args, **kwargs):
        pytest.fail("pure mapping touched fixture matching, replay, ranking or network")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    for name in ("_expand", "_compare", "_rank", "replay_pair"):
        monkeypatch.setattr(structural_retrieval, name, forbidden)

    package, origin = material_v2
    query, semantic_query = _rows(package, "queries")
    # The third invocation has its own result and a parameter that is not
    # valid Python regex. A matched key alone must not create a hit.
    query["entities"].append({"kind": "tema", "value": "["})
    query["routes"].append({"kind": "tema", "parameter": "["})
    for operation, rows in (
        ("match", ["t3"]), ("regulamenta", []), ("norm-article", []), ("chunk-article", []),
    ):
        unit = f"q/5/r/3/{operation}"
        package["units"][unit] = {"state": "complete", "rows": rows}
        origin["receipts"][unit] = {
            "operation": f"{operation}/v2",
            "parameters": {"id": query["id"], "route": 3, "parameter": "["},
            "window": {"limit": None},
            "state": "complete",
        }
        _attest_rows(origin, package, unit)
    _attest_rows(origin, package, "queries")
    _reseal(package)

    bundle_path, receipts_path = (tmp_path / name for name in ("bundle.json", "origin.json"))
    for path, payload in zip((bundle_path, receipts_path), material_v2, strict=True):
        path.write_text(json.dumps(payload), encoding="utf-8")
    pin = _digest(origin)
    evidence = freeze_bundle(bundle_path, receipts_path=receipts_path, trusted_receipts_sha256=pin)
    identity = package["manifest"]["identity"]
    snapshot = Snapshot(*(identity[key] for key in ("corpus", "snapshot", "index", "model")))
    manifest = Manifest(snapshot, "f" * 40)  # fictitious revision, separate from the bundle profile

    prepare = structural_retrieval.prepare_materialized
    prepared = prepare(manifest, evidence, query["id"])
    assert evidence.receipts_sha256 == pin
    assert evidence.validated_package()["manifest"] == package["manifest"]
    assert prepared.snapshot_sha256 == evidence.sha256
    assert prepared.manifest_sha256 == digest(asdict(manifest))
    assert prepared.input_kind == "materialized_pilot"
    assert (prepared.query.id, prepared.query.normalized_query) == (query["id"], query["text"])
    assert tuple(map(asdict, prepared.query.entities)) == tuple(query["entities"])
    assert [(r.name, r.parameter) for r in prepared.routes] == [
        ("direct:tema", "cometas"), ("direct:norma", "azul"), ("direct:tema", "["),
    ]
    assert prepared.route_errors == (None, None, None)
    assert prepared.matches == (("t1", "t2"), (), ("t3",))
    assert prepared.profile[1:] == ((), ())
    assert {(h.norm, h.theme, h.origin, h.article, h.bridge_chunk) for h in prepared.profile[0]} == {
        ("n1", "t1", "REGULAMENTA", "", ""),
        ("n1", "t1", "DISCUTE_SOBRE:HAS_ARTIGO:Norma", "n1:a1", ""),
        ("n1", "t1", "DISCUTE_SOBRE:HAS_ARTIGO:Chunk:BELONGS_TO", "n1:a1", "c1"),
    }
    candidate = structural_retrieval.Candidate
    assert prepared.query.vector.candidates == (
        candidate("n1", 0.84, "vector", "c1"), candidate("n1", 0.48, "vector", "c2"),
    )
    assert (prepared.routes[1].common,) == prepared.query.direct
    assert prepared.query.direct[0].candidates == (candidate("n1", 0.8, "norma"),)
    assert prepared.routes[0].common is prepared.routes[2].common is prepared.query.semantic is None

    semantic = prepare(manifest, evidence, semantic_query["id"])
    assert semantic.query.semantic_terms == ("mares",) and semantic.query.vector.candidates == ()
    assert semantic.matches == semantic.profile == ((),)
    route, = semantic.routes
    assert (route.name, route.parameter, route.common) == ("semantic", ("mares",), semantic.query.semantic)
    assert semantic.query.semantic.candidates == (candidate("n2", 0.2, "semantic"),)

    other_snapshot = replace(manifest, snapshot=replace(snapshot, snapshot_id="fixture:other"))
    with pytest.raises(ProtocolError, match="snapshot identity mismatch"):
        prepare(other_snapshot, evidence, query["id"])
    real = replace(manifest, snapshot=replace(snapshot, kind="real"))
    simulated_access = Access("fake approval", snapshot.snapshot_id, True, True)
    for entry in (prepare, structural_retrieval.replay_materialized_pair):
        with pytest.raises(ProtocolError, match="^offline_build_no_real_reader$"):
            entry(real, evidence, query["id"], access=simulated_access)


@pytest.mark.parametrize(("case", "diagnostic"), [
    ("raw_digest", "receipt_coverage"),
    ("raw_digest_rewritten_origin", "untrusted_receipts"),
    ("missing_profile", "structure"),
    ("unknown_profile", "unsupported_identity"),
    ("missing_projection_binding", "receipt_scope"),
    ("legacy_receipt", "unsupported_schema"),
    ("digest_without_usable", "chunk_content_identity"),
    ("usable_without_digest", "chunk_content_identity"),
    ("invalid_explicit_chunk_no_replacement", "chunk_link"),
    ("declared_real_with_authorization", "unsupported_class"),
])
def test_v2_rejects_incompatible_evidence(material_v2, validate, case, diagnostic):
    package, origin = material_v2
    pin = _digest(origin)
    a, b = _rows(package, "chunks/n1")
    if case.startswith("raw_digest"):
        a["content_fingerprint"] = sha256("A é".encode()).hexdigest()
        if case.endswith("origin"):
            _attest_rows(origin, package, "chunks/n1")
    else:
        if case == "missing_profile":
            package["manifest"]["identity"].pop("content_profile")
        elif case == "unknown_profile":
            package["manifest"]["identity"]["content_profile"] = "unknown/v1"
        elif case == "missing_projection_binding":
            origin["receipts"]["chunks/n1"]["parameters"].pop("content_profile")
        elif case == "legacy_receipt":
            origin["schema"] = "structural-pilot-origin-receipts/v1"
        elif case == "digest_without_usable":
            b["content_fingerprint"] = a["content_fingerprint"]
        elif case == "usable_without_digest":
            b["usable"] = True
        elif case == "invalid_explicit_chunk_no_replacement":
            _rows(package, VECTOR)[1]["score"] = 0.56
            _attest_rows(origin, package, VECTOR)
        else:
            package["manifest"]["identity"].update(
                kind="real", authorization="synthetic negative case", read_only=True,
                verified_snapshot="fixture:immutable-1", local_inputs_available=True,
            )
        _attest_rows(origin, package, "chunks/n1")
        pin = _digest(origin)
    _reseal(package)
    with pytest.raises(BundleError, match=diagnostic):
        validate(package, origin, pin=pin)
