"""Fixture-only checks for the source-to-report rehearsal."""

from __future__ import annotations

import json
import socket
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest

from src.evaluation import structural_pilot_rehearsal as rehearsal
from src.evaluation import structural_retrieval, structural_study
from src.evaluation.structural_inputs import ProtocolError
from tests.fixtures.structural_pilot_rehearsal.scenarios import DATASET, PILOT_POSITIONS, request_for, scenario


def _forbidden(*args, **kwargs):
    pytest.fail("a forbidden stage was called")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(socket, "socket", _forbidden)
    monkeypatch.setattr(socket, "create_connection", _forbidden)
    monkeypatch.setattr(structural_retrieval, "_expand", _forbidden)


@pytest.fixture
def before_ranking(monkeypatch):
    for module, names in (
        (rehearsal, ("run_pilot", "describe")),
        (structural_study, ("replay_materialized_pair", "replay_pair")),
        (structural_retrieval, ("_compare", "_rank")),
    ):
        for name in names:
            monkeypatch.setattr(module, name, _forbidden)


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def _assert_refused(result, code, stage="capture"):
    assert result == {
        "admission": "refused", "pilot": "not_run",
        "diagnostic": {"stage": stage, "code": code, "section": result["diagnostic"]["section"]},
    }


@pytest.mark.parametrize(("case", "code"), [
    ("no_authorization", "missing_authorization"),
    ("wrong_scope", "authorization_scope"),
    ("no_proof", "missing_read_proof"),
    ("failed_probe", "missing_read_proof"),
    ("foreign_proof", "capture_mismatch"),
    ("real_source", "offline_build_no_real_reader"),
    ("real_manifest", "offline_build_no_real_reader"),
    ("wrong_vector_index", "vector_snapshot_mismatch"),
    ("wrong_vector_snapshot", "vector_snapshot_mismatch"),
    ("wrong_vector_model", "vector_snapshot_mismatch"),
])
def test_preflight_denies_before_any_source_page_or_ranking(case, code, monkeypatch, before_ranking):
    reader, anchor, manifest = scenario("meets")
    auth = anchor.scope
    other_capture = replace(reader.capture, capture="fixture:other")
    if case == "no_authorization":
        auth = None
    elif case == "wrong_scope":
        auth = replace(auth, operations=frozenset())
    elif case == "no_proof":
        reader = replace(reader, proof=None)
    elif case == "failed_probe":
        reader = replace(reader, proof=replace(reader.proof, successful=False))
    elif case == "foreign_proof":
        reader = replace(reader, proof=replace(reader.proof, scope=replace(auth, capture=other_capture)))
    elif case == "real_source":
        real = replace(reader.capture, snapshot=replace(manifest.snapshot, kind="real"))
        auth = replace(auth, capture=real)
        anchor = replace(anchor, scope=auth)
        reader = replace(reader, capture=real, vector_capture=real, proof=rehearsal.ReadProof(auth, True))
    elif case == "real_manifest":
        manifest = replace(manifest, snapshot=replace(manifest.snapshot, kind="real"))
    else:
        field = {"wrong_vector_index": "index_version", "wrong_vector_model": "model_version",
                 "wrong_vector_snapshot": "snapshot_id"}[case]
        reader = replace(reader, vector_capture=replace(reader.capture, snapshot=replace(
            reader.capture.snapshot, **{field: "fixture:other"},
        )))
    monkeypatch.setattr(rehearsal.FixtureReader, "graph", _forbidden)
    monkeypatch.setattr(rehearsal.FixtureReader, "vector", _forbidden)
    _assert_refused(rehearsal.rehearse(reader, anchor, manifest, authorization=auth), code)


@pytest.mark.parametrize("value", ["false", 1])
def test_non_boolean_read_proof_denied_before_pages(value, monkeypatch, before_ranking):
    reader, anchor, manifest = scenario("meets")
    reader = replace(reader, proof=rehearsal.ReadProof(anchor.scope, value))
    monkeypatch.setattr(rehearsal.FixtureReader, "graph", _forbidden)
    monkeypatch.setattr(rehearsal.FixtureReader, "vector", _forbidden)
    _assert_refused(
        rehearsal.rehearse(reader, anchor, manifest, authorization=anchor.scope), "missing_read_proof",
    )


def _replace_attested_vector_score(reader, anchor, token):
    request = request_for(reader.vector_pages, "q/17/vector")
    first, *rest = reader.vector_pages[request]
    records = first.records.replace(b'"score":0.95', b'"score":' + token, 1)
    assert records != first.records
    reader = replace(reader, vector_pages={**reader.vector_pages, request: (replace(first, records=records), *rest)})
    anchor = replace(anchor, page_digests={
        **anchor.page_digests,
        request: (sha256(records).hexdigest(), *anchor.page_digests[request][1:]),
    })
    return reader, anchor


@pytest.mark.parametrize("token", [b"1e999", b"-1e999", b"NaN", b"Infinity", b"-Infinity"])
def test_nonfinite_attested_record_refused_before_materialization(token, monkeypatch, before_ranking):
    reader, anchor, manifest = scenario("meets")
    reader, anchor = _replace_attested_vector_score(reader, anchor, token)
    bundle_rows = rehearsal._bundle_rows

    def guarded_rows(operation, rows):
        if operation == "vector" and any(row.get("chunk") == "c-N2" for row in rows):
            pytest.fail("the invalid vector page reached comparable materialization")
        return bundle_rows(operation, rows)

    monkeypatch.setattr(rehearsal, "_bundle_rows", guarded_rows)
    monkeypatch.setattr(rehearsal, "freeze_bundle", _forbidden)
    assert rehearsal.rehearse(reader, anchor, manifest, authorization=anchor.scope) == {
        "admission": "refused", "pilot": "not_run",
        "diagnostic": {"stage": "capture", "code": "invalid_record_number", "section": "vector"},
    }


def test_finite_exponent_and_literal_true_pass_public_rehearsal():
    reader, anchor, manifest = scenario("meets")
    reader = replace(reader, proof=rehearsal.ReadProof(anchor.scope, True))
    reader, anchor = _replace_attested_vector_score(reader, anchor, b"9.5e-1")
    result = rehearsal.rehearse(reader, anchor, manifest, authorization=anchor.scope)
    assert result["admission"] == "accepted" and result["pilot"] == "threshold_met"
    row = next(row for row in result["report"]["queries"] if row["id"] == f"{DATASET}:17")
    assert row["inputs"]["vector"]["candidates"][0]["score"] == 0.95


def test_fixture_interface_only_reads_frozen_typed_records():
    reader, anchor, _ = scenario("meets")
    reader.preflight(anchor.scope, anchor.scope)
    graph = request_for(reader.graph_pages, "q/2/r/2/match")
    vector = request_for(reader.vector_pages, "q/17/vector")
    assert json.loads(reader.graph(graph)[0].records) == [
        {"theme": "t-orbits"}, {"theme": "t-orbits-without-pairs"},
    ]
    assert [page.ordinal for page in reader.vector(vector)] == [1, 2]
    with pytest.raises(rehearsal.CaptureError, match="wrong_source"):
        reader.graph(vector)
    with pytest.raises(rehearsal.CaptureError, match="wrong_source"):
        reader.vector(graph)
    with pytest.raises(TypeError):
        reader.graph_pages[graph] = ()


def test_producer_and_public_admission_preserve_capture_without_ranking(monkeypatch, before_ranking):
    reader, anchor, manifest = scenario("meets")
    graph_reads = Counter()
    graph = rehearsal.FixtureReader.graph

    def count(self, request):
        graph_reads[request.unit] += 1
        return graph(self, request)

    monkeypatch.setattr(rehearsal.FixtureReader, "graph", count)
    produced = rehearsal.produce(reader, anchor, manifest, authorization=anchor.scope)
    package, receipts = map(json.loads, (produced.package, produced.receipts))
    study = rehearsal.admit(produced, receipts_pin=anchor.receipts_pin, manifest=manifest)
    assert study.graph.receipts_sha256 == anchor.receipts_pin == sha256(produced.receipts).hexdigest()
    assert "receipts" not in package and "trusted_receipts_sha256" not in package["manifest"]
    assert receipts["cohort_phase"] == "pre-ranking"
    assert package["manifest"]["identity"]["code"] == "fixture:contract/v2"
    assert study.manifest.implementation_commit == manifest.implementation_commit
    assert study.coverage == tuple(f"{DATASET}:{pos}" for pos in PILOT_POSITIONS)
    assert study.cohort.uncovered_ids(study.coverage) == tuple(f"{DATASET}:{pos}" for pos in (1, 35, 40))
    excluded = next(row for row in study.cohort.rows if row.question.id == f"{DATASET}:5")
    assert excluded.reason == "fixture reference unresolved" and not excluded.expected
    assert all(row.expected == ("N1",) for row in study.cohort.rows if row != excluded)

    units = package["units"]
    assert len(units["q/2/r/1/regulamenta"]["rows"]) == 53
    assert receipts["receipts"]["q/2/r/1/regulamenta"]["window"] == {"limit": None}
    assert graph_reads["q/2/r/1/match"] == graph_reads["q/2/r/2/match"] == 1
    assert all(count == 1 for count in graph_reads.values())
    assert units["q/2/r/1/match"]["rows"] == ["t-swarm", "t-swarm-without-pairs"]
    assert units["q/2/r/2/match"]["rows"] == ["t-orbits", "t-orbits-without-pairs"]
    assert units["q/2/r/2/regulamenta"]["rows"] == [{"norm": "N1", "theme": "t-orbits"}]
    assert units["q/2/r/2/norm-article"]["rows"] == [
        {"norm": "N2", "theme": "t-orbits", "article": "a-orbits"},
    ]
    assert units["q/2/r/2/chunk-article"]["rows"] == [
        {"norm": "N2", "theme": "t-orbits", "article": "a-orbits", "bridge": "c-N2"},
    ]
    assert units["q/17/r/2/common"]["rows"][0]["score"] == 0.2
    assert receipts["receipts"]["q/29/r/1/common"]["parameters"]["parameter"] == ["aurora"]
    assert [row["score"] for row in units["q/17/vector"]["rows"]] == [0.95, 0.91, 0.41]
    assert receipts["receipts"]["q/17/vector"]["window"] == {"limit": 10}
    assert not any(key.startswith(("q/35/", "q/1/", "q/40/")) for key in units)

    expected = sha256(b"structural-chunk-content/v1\0Fictitious text N1").hexdigest()
    first, alias, blank = units["chunks/N1"]["rows"]
    assert first["usable"] and alias["usable"] and first["id"] != alias["id"]
    assert first["content_fingerprint"] == alias["content_fingerprint"] == expected
    assert not blank["usable"] and blank["content_fingerprint"] is None
    assert b"Fictitious text" not in produced.package and b"Fictitious text" not in produced.receipts
    assert units["q/21/r/1/norm-article"] == {"state": "complete", "rows": []}
    assert receipts["receipts"]["q/21/r/1/norm-article"]["count"] == 0


@pytest.mark.parametrize(("case", "code"), [
    ("missing_last", "page_coverage"), ("missing_middle", "page_coverage"),
    ("truncated", "page_content"), ("all_prelcut", "unexpected_window"),
    ("same_window_prelcut", "page_coverage"), ("mixed_capture", "capture_mismatch"),
    ("misordered", "page_sequence"), ("no_terminal", "page_sequence"),
    ("wrong_invocation", "operation_mismatch"), ("failed_empty", "source_failed"),
    ("omitted_empty", "missing_unit"), ("no_attestation", "missing_coverage_proof"),
    ("partial_capture", "missing_unit"), ("unplanned_anchor", "coverage_scope"),
    ("vector_mixed", "capture_mismatch"), ("vector_truncated", "page_content"),
])
def test_rejects_bad_coverage_before_replay(case, code, before_ranking):
    reader, anchor, manifest = scenario("meets")
    graph, vector = dict(reader.graph_pages), dict(reader.vector_pages)
    saturation = request_for(graph, "q/2/r/1/regulamenta")
    empty = request_for(graph, "q/21/r/1/norm-article")
    pages = graph[saturation]
    if case == "missing_last":
        graph[saturation] = pages[:-1]
    elif case == "missing_middle":
        graph[saturation] = pages[::2]
    elif case == "truncated":
        graph[saturation] = (*pages[:-1], replace(pages[-1], records=b"[]"))
    elif case == "all_prelcut":
        graph[saturation] = (replace(pages[0], request=replace(saturation, limit=50)), *pages[1:])
    elif case == "same_window_prelcut":
        graph[saturation] = (pages[0], replace(pages[1], terminal=True))
    elif case == "mixed_capture":
        graph[saturation] = (replace(pages[0], capture=replace(reader.capture, capture="fixture:other")),
                             *pages[1:])
    elif case == "misordered":
        graph[saturation] = (pages[1], pages[0], pages[2])
    elif case == "no_terminal":
        graph[saturation] = (*pages[:-1], replace(pages[-1], terminal=False))
    elif case == "wrong_invocation":
        graph[saturation] = (replace(pages[0], request=replace(saturation, parameters=b"{}")), *pages[1:])
    elif case == "failed_empty":
        graph[empty] = (replace(graph[empty][0], state="failed"),)
    elif case == "omitted_empty":
        del graph[empty]
    elif case == "no_attestation":
        anchor = replace(anchor, page_digests={**anchor.page_digests, empty: ()})
    elif case == "partial_capture":
        graph = {req: ps for req, ps in graph.items() if not req.unit.startswith("q/8/")}
        vector = {req: ps for req, ps in vector.items() if not req.unit.startswith("q/8/")}
    elif case == "unplanned_anchor":
        unexpected = rehearsal.ReadRequest.for_unit("q/35/r/1/common", "common")
        scope = replace(anchor.scope, operations=anchor.scope.operations | {unexpected})
        anchor = replace(anchor, scope=scope, page_digests={**anchor.page_digests, unexpected: ("unused",)})
        reader = replace(reader, proof=rehearsal.ReadProof(scope, True))
    else:
        key = request_for(vector, "q/17/vector")
        first, second = vector[key]
        if case == "vector_mixed":
            second = replace(second, capture=replace(reader.capture, capture="fixture:other"))
        else:
            second = replace(second, records=b"[]")
        vector[key] = (first, second)
    reader = replace(reader, graph_pages=graph, vector_pages=vector)
    _assert_refused(rehearsal.rehearse(reader, anchor, manifest, authorization=anchor.scope), code)


@pytest.mark.parametrize(("case", "code"), [
    ("wrong_pin", "untrusted_receipts"), ("changed_receipt", "untrusted_receipts"),
    ("missing_receipt", "untrusted_receipts"), ("resealed_package", "receipt_coverage"),
    ("wrong_manifest", "study_protocol"), ("legacy", "study_protocol"),
])
def test_public_admission_rejects_before_replay(case, code, monkeypatch, before_ranking):
    reader, anchor, manifest = scenario("meets")
    if case == "wrong_pin":
        anchor = replace(anchor, receipts_pin="0" * 64)
    elif case == "wrong_manifest":
        manifest = replace(manifest, snapshot=replace(manifest.snapshot, index_version="fixture:other"))
    else:
        bundle = rehearsal.produce(reader, anchor, manifest, authorization=anchor.scope)
        if case == "legacy":
            path = Path(__file__).parent / "fixtures" / "structural_pilot_bundle"
            bundle = rehearsal.ProducedBundle((path / "bundle.json").read_bytes(), (path / "origin.json").read_bytes())
            anchor = replace(anchor, receipts_pin="f996e124ef09461b9020189bdbb6229acdad97b0e2e8a952fcd6a701d2e7068e")
        elif case == "resealed_package":
            key = "q/2/r/1/regulamenta"
            package = json.loads(bundle.package)
            package["units"][key]["rows"] = package["units"][key]["rows"][:50]
            package["manifest"]["unit_sha256"][key] = _digest(package["units"][key])
            package["manifest_sha256"] = _digest(package["manifest"])
            bundle = replace(bundle, package=_encode(package))
        else:
            ledger = json.loads(bundle.receipts)
            if case == "missing_receipt":
                del ledger["receipts"]["q/2/r/1/regulamenta"]
            else:
                ledger["receipts"]["q/2/r/1/regulamenta"]["window"] = {"limit": 50}
            bundle = replace(bundle, receipts=_encode(ledger))
        monkeypatch.setattr(rehearsal, "produce", lambda *args, **kwargs: bundle)
    _assert_refused(rehearsal.rehearse(reader, anchor, manifest, authorization=anchor.scope), code, "admission")


def test_refused_scenario_has_no_report_or_ranking(before_ranking):
    reader, anchor, manifest = scenario("refused")
    _assert_refused(rehearsal.rehearse(reader, anchor, manifest, authorization=anchor.scope), "page_coverage")


@pytest.mark.parametrize(("name", "state", "qualifying"), [
    ("below", "below_threshold", ()),
    ("meets", "threshold_met", (2, 8)),
])
def test_rehearsal_classifies_pilot_using_canonical_paired_report(name, state, qualifying):
    reader, anchor, manifest = scenario(name)
    result = rehearsal.rehearse(reader, anchor, manifest, authorization=anchor.scope)
    assert result["admission"] == "accepted" and result["pilot"] == state
    report = result["report"]
    assert report["comparison_scope"] == "pilot_only"
    assert report["primary"]["total"]["valid_pairs"] == len(PILOT_POSITIONS)
    assert report["pilot_ids"] == tuple(f"{DATASET}:{pos}" for pos in PILOT_POSITIONS)
    gate = report["pilot_gate"]
    assert gate["passed"] is bool(qualifying)
    assert gate["qualifying_ids"] == tuple(f"{DATASET}:{pos}" for pos in qualifying)
    assert all(gate["queries"][id_]["exclusive"] and gate["queries"][id_]["top5_change"]["changed"]
               for id_ in gate["qualifying_ids"])
    exclusive_only, change_only = (gate["queries"][f"{DATASET}:{pos}"] for pos in (11, 17))
    assert exclusive_only["exclusive"] == ("Z",) and not exclusive_only["top5_change"]["changed"]
    assert not change_only["exclusive"] and change_only["top5_change"]["changed"]
    rows = {row["id"]: row for row in report["queries"]}
    assert rows[f"{DATASET}:21"]["arms"]["A"]["status"] == "empty"
    assert rows[f"{DATASET}:21"]["arms"]["B"]["status"] == "empty"
    assert rows[f"{DATASET}:35"]["status"] == "not_covered"
    assert "t-swarm-without-pairs" in rows[f"{DATASET}:2"]["matched_themes"][0]
    assert any(event["stage"] == "theme_limit" and event["rank"] == 51
               for event in rows[f"{DATASET}:2"]["arms"]["A"]["trace"])


def test_failed_pair_after_admission_is_not_below_threshold(monkeypatch):
    reader, anchor, manifest = scenario("below")

    def failure(*args, **kwargs):
        raise ArithmeticError("synthetic ranking failure")

    monkeypatch.setattr(structural_retrieval, "_rank", failure)
    result = rehearsal.rehearse(reader, anchor, manifest, authorization=anchor.scope)
    assert result["admission"] == "accepted" and result["pilot"] == "invalid"
    assert result["report"]["pilot"]["total"]["failed_pairs"] == len(PILOT_POSITIONS)
    assert not any("A" in row or "B" in row for row in result["report"]["queries"])


def test_full_synthetic_round_and_report_refuse_materialized_pilot_even_with_threshold():
    reader, anchor, manifest = scenario("meets")
    bundle = rehearsal.produce(reader, anchor, manifest, authorization=anchor.scope)
    study = rehearsal.admit(bundle, receipts_pin=anchor.receipts_pin, manifest=manifest)
    pairs = structural_study.run_pilot(study)
    assert structural_study.describe(study, pairs)["pilot_gate"]["passed"]
    with pytest.raises(ProtocolError, match="complete simulation is unavailable"):
        structural_study.run_synthetic_complete(study, pairs, authorize_simulation=True)
    with pytest.raises(ProtocolError, match="complete report is unavailable"):
        structural_study.describe(study, pairs, complete=True)
