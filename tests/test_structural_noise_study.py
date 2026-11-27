import json
import socket
from dataclasses import replace
from hashlib import sha256
from math import isfinite

import pytest

from src.evaluation import structural_retrieval
from src.evaluation.structural_inputs import (
    AUDITED_BASE, Access, CatalogNorm, Manifest, MaterializedAdjudication, ProtocolError,
    Snapshot, freeze_cohort, parse_dataset,
)
from src.evaluation.structural_pilot_bundle import (
    CONTENT_PROFILE, RECEIPT_SCHEMA_V2, SCHEMA_V2, BundleError, freeze_bundle,
)
from src.evaluation.structural_retrieval import (
    Candidate, Chunk, Entity, GraphFixture, QueryInput, Source, Theme, prepare_materialized,
    replay_materialized_pair, replay_pair,
)
from src.evaluation.structural_study import Study, describe, run_pilot, run_synthetic_complete


def _fixture() -> Study:
    rows = (
        'qualifies,Res 1/24,legislacao,tema,true\n'
        'also qualifies,"Res 1/24, Res 3/24",legislacao,tema,true\n'
        'exclusive but no change,Res 1/24,legislacao,tema,true\n'
        'order only and shared,Res 1/24,legislacao,tema,true\n'
        'legitimate empty,Res 1/24,legislacao,tema,true\n'
        'failed,Res 1/24,legislacao,tema,true\n'
        'missing basis,,legislacao,artigo,true\n'
        'control,Res 1/24,legislacao,artigo,true\n'
        'nonlegislative,Res 1/24,site,tema,false\n'
    )
    dataset = parse_dataset(("Pergunta,Embasamento,categoria,tipo,in_scope\n" + rows).encode())
    catalog = tuple(CatalogNorm(norm, "resolucao", str(i), 2024)
                    for i, norm in enumerate(("N1", "N2", "N3", "N4", "N5", "Z"), 1))
    cohort = freeze_cohort(dataset, catalog)
    graph = GraphFixture(
        tuple(row.id for row in catalog),
        tuple(Theme(letter, letter) for letter in ("positive", "mixed", "saturated", "shared")),
        tuple(Chunk(f"c-{row.id}", row.id, row.id) for row in catalog),
        (("N1", "positive"), ("N1", "mixed"), ("N2", "mixed"),
         *((norm, "saturated") for norm in ("N1", "N2", "N3", "N4", "N5")),
         ("N1", "shared")),
        (("a2", "positive"), ("a3", "mixed"), ("az", "saturated"), ("a2", "shared")),
        (("N2", "a2"), ("N3", "a3"), ("Z", "az")),
    )
    # The shared query changes order without an exclusive norm: vector sees N2
    # in both arms, and only A also gives it a thematic score.
    shared_vector = Source((Candidate("N2", 0.95, "fixture", "c-N2"),
                            Candidate("N1", 0.91, "fixture", "c-N1")))
    queries = tuple(
        QueryInput(dataset.rows[i].id, dataset.rows[i].text,
                   (Entity("tema", name),) if name else (), vector=vector)
        for i, (name, vector) in zip(
            (0, 1, 2, 3, 4, 5, 7),
            (("positive", Source()), (
                "mixed", Source((Candidate("N4", 0.57, "fixture", "c-N4"),
                                  Candidate("N5", 0.56, "fixture", "c-N5")))
            ), ("saturated", Source()), ("shared", shared_vector), ("absent", Source()),
             ("positive", Source(error="mocked upstream failure")),
             ("", Source((Candidate("N1", 0.82, "fixture", "c-N1"),)))),
            strict=True,
        )
    )
    # Extra evidence for N1 through another common direct route changes N1's
    # graph average in A and B, making N2 move past it in A only.
    query = queries[3]
    query = replace(query, entities=(*query.entities, Entity("norma", "N1")),
                    direct=(Source((Candidate("N1", 0.2, "fixture"),)),))
    queries = (*queries[:3], query, *queries[4:])
    manifest = Manifest(Snapshot("synthetic rules", "test-v1", "test-index", "test-scores"), AUDITED_BASE)
    return Study(manifest, graph, cohort, queries)


def test_pilot_same_query_gate_and_disjoint_negative():
    study = _fixture()
    pilot = run_pilot(study)
    report = describe(study, pilot)
    gate = report["pilot_gate"]
    assert gate["passed"] and gate["qualifying_ids"] == study.cohort.pilot_ids[:2]
    details = list(gate["queries"].values())
    assert details[2]["exclusive"] == ("Z",)
    assert not details[2]["top5_change"]["changed"]
    assert details[3]["exclusive"] == ()
    assert details[3]["top5_change"]["changed"]
    assert not details[3]["top5_change"]["composition"]
    assert details[3]["top5_change"]["relative_order_of_shared_norms"]
    assert details[5]["status"] == "failed"
    assert any(e.norm == "Z" and e.reason == "top_k" for e in pilot[2].a.trace)

    # The two signals can both be present in the pilot, but on different IDs.
    disjoint = replace(study, queries=tuple(
        replace(q, entities=(Entity("tema", "absent"),), direct=())
        if i < 2 else q for i, q in enumerate(study.queries)
    ))
    results = run_pilot(disjoint)
    assert not describe(disjoint, results)["pilot_gate"]["passed"]
    with pytest.raises(ProtocolError, match="gate"):
        run_synthetic_complete(disjoint, results, authorize_simulation=True)

    one = replace(study, queries=(replace(study.queries[0], entities=()), *study.queries[1:]))
    assert len(describe(one, run_pilot(one))["pilot_gate"]["qualifying_ids"]) == 1
    with pytest.raises(ProtocolError, match="gate"):
        run_synthetic_complete(study, pilot)
    with pytest.raises(ProtocolError, match="gate"):
        run_synthetic_complete(study, pilot[:2], authorize_simulation=True)


def test_report_pairs_metrics_denominators_traces_and_no_double_count():
    study = _fixture()
    pilot = run_pilot(study)
    complete = run_synthetic_complete(study, pilot, authorize_simulation=True)
    report = describe(study, complete)
    assert len(complete) == 7 and complete[:6] == pilot
    assert report["observed_pilot_ids_in_primary"] == study.cohort.pilot_ids
    primary = report["primary"]
    assert primary["total"]["frame"] == 8
    assert primary["total"]["eligible"] == 7
    assert primary["total"]["valid_pairs"] == 6
    assert primary["total"]["failed_pairs"] == 1
    assert primary["total"]["excluded_by_reason"] == {"missing_reference": 1}
    assert primary["by_type"]["artigo"]["frame"] == 2
    assert primary["by_type"]["demais"]["metrics"]["recall"]["A"] is None
    assert primary["by_exposure"]["exposed"]["valid_pairs"] == 4
    assert primary["by_exposure"]["unexposed"]["valid_pairs"] == 2
    assert primary["by_exposure"]["unknown"]["frame"] == 1
    assert report["pilot"]["total"]["valid_pairs"] == 5
    assert report["primary_without_pilot"]["total"]["valid_pairs"] == 1
    first, mixed, _, _, empty, failed, excluded, control = report["queries"]
    assert first["A"]["precision"] == 0.5 and first["A"]["recall"] == 1.0
    assert first["A"]["unannotated"] == ("N2",)
    assert first["B"]["matched"] == first["B"]["retrieved_denominator"] == 1
    assert first["B"]["expected_denominator"] == 1
    assert first["delta_B_minus_A"] == {"precision": 0.5, "recall": 0.0}
    assert first["sign"] == {"precision": "improved", "recall": "tied"}
    assert any(e["answer_key"] == "unannotated" and e["norm"] == "N2"
               and e["origins"] and e["rank"] is not None for e in first["arms"]["A"]["trace"])
    assert mixed["delta_B_minus_A"]["recall"] == -0.5
    assert empty["A"]["retrieved_denominator"] == empty["B"]["retrieved_denominator"] == 0
    assert empty["A"]["precision"] == 0 and empty["arms"]["B"]["status"] == "empty"
    assert "A" not in failed and failed["arms"]["A"]["errors"]
    assert excluded["exclusion"] and control["sign"] == {"precision": "tied", "recall": "tied"}
    assert primary["total"]["both_metrics_tied_pairs"] >= 3
    json.dumps(report, allow_nan=False)


def test_paired_trade_off_and_failed_or_missing_are_not_imputed():
    study = _fixture()
    # A finds 2/5, B finds 1/2 by removing three exclusively indirect
    # norms (one annotated, two not annotated).
    graph = replace(study.graph,
                    discusses=(*study.graph.discusses, ("az", "mixed"), ("a5", "mixed")),
                    norm_articles=(*study.graph.norm_articles, ("N5", "a5")))
    queries = list(study.queries)
    queries[1] = replace(queries[1], vector=Source())
    study = replace(study, graph=graph, queries=tuple(queries))
    pilot = run_pilot(study)
    report = describe(study, pilot)
    mixed = report["queries"][1]
    assert mixed["trade_off"]
    assert mixed["A"]["matched"] == 2 and mixed["B"]["matched"] == 1
    assert mixed["sign"] == {"precision": "improved", "recall": "worse"}
    total = report["primary"]["total"]
    assert total["trade_off_pairs"] == total["failed_pairs"] == total["missing_pairs"] == 1
    assert total["valid_pairs"] == 5
    assert total["metrics"]["recall"]["counts"] == {"improved": 0, "tied": 4, "worse": 1}


def test_rejects_mixed_or_duplicate_pair_results():
    study = _fixture()
    pilot = run_pilot(study)
    with pytest.raises(ProtocolError, match="duplicated"):
        describe(study, (*pilot, pilot[0]))
    with pytest.raises(ProtocolError, match="mismatch"):
        describe(study, (replace(pilot[0], b=replace(pilot[0].b, input_sha256="tampered")),))
    with pytest.raises(ProtocolError, match="changed"):
        describe(replace(study, graph=replace(study.graph, discusses=())), pilot)


def test_canonical_replay_rejects_tampered_outputs_with_unchanged_input_hashes():
    study = _fixture()
    legitimate = run_pilot(study)
    assert describe(study, legitimate)["pilot_gate"]["passed"]
    assert run_synthetic_complete(study, legitimate, authorize_simulation=True)[:6] == legitimate

    control = replace(study, queries=tuple(
        replace(query, entities=()) if i < 2 else query
        for i, query in enumerate(study.queries)
    ))
    negative = run_pilot(control)
    assert not describe(control, negative)["pilot_gate"]["passed"]
    forged = tuple(
        replace(pair, a=replace(pair.a, status="ok", top=donor.a.top, exclusive=donor.a.exclusive))
        if i < 2 else pair
        for i, (pair, donor) in enumerate(zip(negative, legitimate, strict=True))
    )
    assert [(p.a.input_sha256, p.b.input_sha256) for p in forged] == [
        (p.a.input_sha256, p.b.input_sha256) for p in negative
    ]
    trace_only = (replace(legitimate[0], b=replace(legitimate[0].b, trace=())), *legitimate[1:])
    for candidate_study, pairs in ((control, forged), (study, trace_only)):
        with pytest.raises(ProtocolError, match="canonical offline replay"):
            describe(candidate_study, pairs)
        with pytest.raises(ProtocolError, match="canonical offline replay"):
            run_synthetic_complete(candidate_study, pairs, authorize_simulation=True)


def test_frozen_pilot_rejects_repetition_and_reordering_before_execution():
    study = _fixture()
    ids = study.cohort.pilot_ids
    assert tuple(p.prepared.query.id for p in run_pilot(study)) == ids
    one = replace(study, queries=(study.queries[0], replace(study.queries[1], entities=()),
                                  *study.queries[2:]))
    assert describe(one, run_pilot(one))["pilot_gate"]["qualifying_ids"] == (ids[0],)
    for altered_ids in ((ids[0], ids[0]), ids[::-1], ids[1:], (*ids[:5], study.queries[-1].id)):
        with pytest.raises(ProtocolError, match="frozen selection"):
            replace(one, cohort=replace(one.cohort, pilot_ids=altered_ids))
    with pytest.raises(ProtocolError, match="CSV order"):
        replace(study, cohort=replace(study.cohort, rows=study.cohort.rows[::-1]))


def test_invalid_theme_regex_is_audited_and_does_not_abort_remaining_pilot():
    study = _fixture()
    valid = run_pilot(study)
    study = replace(study, queries=(
        replace(study.queries[0], entities=(Entity("tema", "["),)),
        replace(study.queries[1], entities=(Entity("tema", "mixe[d]"),)),
        *study.queries[2:],
    ))
    pilot = run_pilot(study)
    assert tuple(p.prepared.query.id for p in pilot) == study.cohort.pilot_ids
    bad = pilot[0]
    assert bad.prepared.target_ran and bad.prepared.exposed is None
    for arm in (bad.a, bad.b):
        assert arm.status == "failed" and not arm.top and not arm.exclusive
        assert arm.errors == ("direct:tema[1]: invalid theme pattern",)
        assert any(e.stage == "source" and e.route == "direct:tema[1]" and e.reason == "failed"
                   for e in arm.trace)
    assert (pilot[1].a.norms, pilot[1].b.norms) == (valid[1].a.norms, valid[1].b.norms)
    report = describe(study, pilot)
    assert report["queries"][0]["status"] == "failed" and "A" not in report["queries"][0]
    assert report["queries"][4]["arms"]["A"]["status"] == "empty"
    assert report["queries"][4]["A"]["precision"] == 0
    assert report["pilot_gate"]["qualifying_ids"] == study.cohort.pilot_ids[1:2]
    with pytest.raises(ProtocolError, match="gate"):
        run_synthetic_complete(study, pilot, authorize_simulation=True)


def _parity_fixture(*, order_qualifies=True, outside=True):
    original = _fixture()
    dataset = "fixture:ordered-parity"
    manifest = Manifest(
        Snapshot("fixture:imaginary-rules", "fixture:parity-snapshot",
                 "fixture:parity-index", "fixture:parity-model"),
        "73dac2e79b54f0529482bb88338daac6a77db7d0",
    )
    overflow = tuple(Theme(f"overflow-{i:02}", "overflow") for i in range(52))
    graph = replace(
        original.graph,
        themes=(*original.graph.themes, *overflow, Theme("no-hits", "overflow but no pairs")),
        chunks=(*(
            replace(c, text=" \tN2\u3000") if c.norm == "Z" else
            replace(c, norm_type="Lei") if c.norm == "N3" else c
            for c in original.graph.chunks
        ), Chunk("c-0", "N1", "\u0085\u2003"), Chunk("c-low", "N4", "\u3000")),
        regulates=(*original.graph.regulates, *(("N4", t.id) for t in reversed(overflow))),
        discusses=(*original.graph.discusses, ("a2:homonym", "positive"),
                   *((("shared-bridge", "shared"),) if order_qualifies else ())),
        chunk_articles=(("c-low", "a2:homonym"),
                        *((("c-Z", "shared-bridge"),) if order_qualifies else ())),
    )
    rows = tuple(
        replace(row, question=replace(row.question, version=dataset),
                adjudication=MaterializedAdjudication("fixture:review-1", "fake review")
                if row.question.position == 1 else None)
        for row in original.cohort.rows if outside or row.question.kind != "artigo"
    )
    if outside:
        rows = (*rows, replace(rows[0], question=replace(rows[0].question, position=10)))
    queries = list(original.queries)
    queries[0] = replace(queries[0], entities=(Entity("tema", "overflow"), *queries[0].entities),
                         semantic_terms=("do not fallback",))
    queries[1] = replace(queries[1], vector=Source(
        (Candidate("N4", 0.41, "low", "c-low"), *queries[1].vector.candidates)
    ))
    queries[5] = replace(queries[5], entities=(), vector=Source(), semantic_terms=("common",),
                         semantic=Source((Candidate("N3", 0.34, "DISCUTE_SOBRE"),)))
    queries = [replace(q, id=f"{dataset}:{q.id.rsplit(':', 1)[1]}") for q in queries]
    if outside:
        queries.append(QueryInput(f"{dataset}:10", "eligible outside pilot"))
    else:
        queries = queries[:6]
    cohort = replace(original.cohort, dataset_sha256=dataset, rows=rows,
                     pilot_ids=tuple(q.id for q in queries[:6]))
    return Study(manifest, graph, cohort, tuple(queries))


def _wire_hash(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def _parity_payload(study):
    """Test-only fictional producer; independent of the comparator's adapters."""
    graph = study.graph
    units, receipts = {}, {}

    def add(key, rows, params=None, limit=None):
        operation = "chunks" if key.startswith("chunks/") else key.rsplit("/", 1)[-1]
        units[key] = {"state": "complete", "rows": rows}
        receipts[key] = {
            "operation": f"{operation}/v2", "parameters": params or {},
            "window": {"limit": limit}, "state": "complete", "count": len(rows),
            "rows_sha256": _wire_hash(rows),
        }

    def candidates(source):
        assert source.error is None
        projected.update(c.norm for c in source.candidates)
        return [
            dict(rank=i, norm=c.norm, chunk=c.chunk_id, score=c.score, origin=c.origin)
            for i, c in enumerate(source.candidates, 1)
        ]

    catalog = [dict(id=norm, reference=f"Fictional {norm}") for norm in graph.norms]
    rows = [
        dict(position=r.question.position, type=r.question.kind, expected=list(r.expected),
             exclusion=r.reason, adjudication=(
                 dict(evidence=r.adjudication.evidence, rationale=r.adjudication.rationale)
                 if r.adjudication else None))
        for r in study.cohort.rows
    ]
    add("catalog", catalog)
    add("cohort", rows)
    recorded, projected, articles = [], set(), set()
    chunk_norms = {c.id: c.norm for c in graph.chunks}
    for query in study.queries[:len(study.cohort.pilot_ids)]:
        prefix = f"q/{query.id.rsplit(':', 1)[1]}"
        add(f"{prefix}/vector", candidates(query.vector),
            {"id": query.id, "text": query.normalized_query}, 10)
        agenda = [(e.kind, e.value) for e in query.entities]
        if not agenda and query.semantic_terms:
            agenda = [("semantic", list(query.semantic_terms))]
        recorded.append(dict(
            id=query.id, text=query.normalized_query,
            entities=[dict(kind=e.kind, value=e.value) for e in query.entities],
            terms=list(query.semantic_terms),
            routes=[dict(kind=kind, parameter=param) for kind, param in agenda],
        ))
        common = iter(query.direct)
        for i, (kind, parameter) in enumerate(agenda, 1):
            route = f"{prefix}/r/{i}"
            params = {"id": query.id, "route": i, "parameter": parameter}
            if kind != "tema":
                add(f"{route}/common", candidates(query.semantic if kind == "semantic" else next(common)), params)
                continue
            matches = [t.id for t in graph.themes if parameter in t.name.lower()]
            add(f"{route}/match", matches, params)
            direct = [dict(norm=n, theme=t) for n, t in graph.regulates if t in matches]
            norm_path, chunk_path = [], []
            for article, theme in graph.discusses:
                if theme not in matches:
                    continue
                norm_path.extend(dict(norm=n, theme=theme, article=article)
                                 for n, a in graph.norm_articles if a == article)
                chunk_path.extend(dict(norm=chunk_norms[c], theme=theme, article=article, bridge=c)
                                  for c, a in graph.chunk_articles if a == article)
            for operation, out in (("regulamenta", direct), ("norm-article", norm_path),
                                   ("chunk-article", chunk_path)):
                projected.update(hit["norm"] for hit in out)
                articles.update(hit["article"] for hit in out if "article" in hit)
                add(f"{route}/{operation}", out, params)
    add("queries", recorded)
    add("articles", sorted(articles))
    for norm in projected:
        descriptors = []
        for c in graph.chunks:
            if c.norm == norm:
                normalized = " ".join(c.text.split())
                fingerprint = sha256(b"structural-chunk-content/v1\0" + normalized.encode()).hexdigest()
                descriptors.append(dict(id=c.id, norm_type=c.norm_type, usable=bool(c.text.strip()),
                                        content_fingerprint=fingerprint if normalized else None))
        add(f"chunks/{norm}", descriptors, {"norm": norm, "content_profile": CONTENT_PROFILE})
    snapshot = study.manifest.snapshot
    identity = dict(
        kind="synthetic", corpus=snapshot.corpus, snapshot=snapshot.snapshot_id,
        capture="fixture:parity-capture", origin="fixture:parity-origin",
        dataset=study.cohort.dataset_sha256, index=snapshot.index_version, model=snapshot.model_version,
        code="fixture:contract/v2", protocol="structural-noise-offline/v1",
        extractor="fixture:annotations/v1", normalization="fixture:collapse-whitespace/v1",
        content_profile=CONTENT_PROFILE, backend="custom", alpha=0.6, beta=0.4, top_k=5,
        theme_limit=50, vector_limit=10, vector_min=0.55,
    )
    pilot_ids = list(study.cohort.pilot_ids)
    cohort_sha = _wire_hash(dict(catalog=catalog, cohort=rows, pilot_ids=pilot_ids))
    manifest = dict(schema=SCHEMA_V2, identity=dict(identity), pilot_ids=pilot_ids, cohort_sha256=cohort_sha,
                    unit_sha256={key: _wire_hash(unit) for key, unit in units.items()})
    return (
        dict(manifest=manifest, manifest_sha256=_wire_hash(manifest), units=units),
        dict(schema=RECEIPT_SCHEMA_V2, identity=dict(identity), cohort_sha256=cohort_sha,
             cohort_phase="pre-ranking", receipts=receipts),
    )


def _seal_package(package):
    package["manifest"]["unit_sha256"] = {
        key: _wire_hash(unit) for key, unit in package["units"].items()
    }
    package["manifest_sha256"] = _wire_hash(package["manifest"])


def _attest(package, origin, key):
    rows = package["units"][key]["rows"]
    origin["receipts"][key].update(count=len(rows), rows_sha256=_wire_hash(rows))


def _freeze_payload(tmp_path, package, origin, *, pin=None):
    package_path, receipt_path = tmp_path / "package.json", tmp_path / "receipts.json"
    package_path.write_text(json.dumps(package), encoding="utf-8")
    receipt_path.write_text(json.dumps(origin), encoding="utf-8")
    return freeze_bundle(package_path, receipts_path=receipt_path,
                         trusted_receipts_sha256=pin or _wire_hash(origin))


def _semantics(report):
    for row in report["queries"]:
        row.pop("input_sha256", None)
        for arm in row.get("arms", {}).values():
            for rank in arm["top_chunks"]:
                # Compare chunk identity and authority, not fixture-only text
                # or the descriptor envelope. Keep all provenance and scores.
                chunk = rank["chunk"]
                fingerprint = (sha256(b"structural-chunk-content/v1\0" +
                                      " ".join(chunk["text"].split()).encode()).hexdigest()
                               if "text" in chunk else chunk["content_fingerprint"])
                rank["chunk"] = {
                    **{key: chunk[key] for key in ("id", "norm", "norm_type")},
                    "content_fingerprint": fingerprint,
                }
    return report["pilot"], report["pilot_gate"], [
        row for row in report["queries"] if row["pilot_selected"]
    ]


@pytest.mark.parametrize("order_qualifies", [True, False])
def test_materialized_and_graph_arms_match_semantically(tmp_path, monkeypatch, order_qualifies):
    fixture = _parity_fixture(order_qualifies=order_qualifies)
    if not order_qualifies:
        # Signals isolated in different consultations: Z exclusive with no
        # top-5 change, and a shared-only order change with no exclusive norm.
        fixture = replace(fixture, queries=tuple(
            replace(q, entities=(), direct=(), semantic_terms=()) if i < 2 else q
            for i, q in enumerate(fixture.queries)
        ))
    graph_pairs = run_pilot(fixture)
    graph_report = describe(fixture, graph_pairs)
    evidence = _freeze_payload(tmp_path, *_parity_payload(fixture))
    pilot = Study.from_materialized(fixture.manifest, evidence)

    def forbidden(*args, **kwargs):
        pytest.fail("materialized input called fixture regex or network")

    monkeypatch.setattr(structural_retrieval, "_expand", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    pairs = run_pilot(pilot)
    report = describe(pilot, pairs)
    assert _semantics(graph_report) == _semantics(report)
    assert report["study_sha256"] == pilot.sha256 != graph_report["study_sha256"]
    assert report["snapshot_sha256"] == evidence.sha256 == pairs[0].prepared.snapshot_sha256
    assert graph_report["snapshot_sha256"] == fixture.graph.sha256 != evidence.sha256
    assert report["materialized_evidence"]["receipts_sha256"] == evidence.receipts_sha256
    assert all(p.prepared.input_sha256 == p.a.input_sha256 == p.b.input_sha256 for p in pairs)
    assert report["comparison_scope"] == "pilot_only"
    assert report["primary"]["total"]["frame"] == report["pilot"]["total"]["valid_pairs"] == 6
    assert report["primary"]["total"]["failed_pairs"] == report["primary"]["total"]["missing_pairs"] == 0
    assert report["uncovered_eligible_ids"] == ("fixture:ordered-parity:8", "fixture:ordered-parity:10")
    assert [r["status"] for r in report["queries"][-3:]] == ["excluded", "not_covered", "not_covered"]
    assert report["cohort"]["rows"][0]["adjudication"]["evidence"] == "fixture:review-1"
    assert pairs[4].a.status == pairs[4].b.status == "empty"  # attested no hits
    assert pairs[5].a == replace(pairs[5].b, label="A")      # common semantic route
    assert not pairs[5].prepared.target_ran
    gate = report["pilot_gate"]
    assert gate["passed"] is order_qualifies
    shared = gate["queries"][pilot.coverage[3]]
    assert shared["top5_change"] == {
        "changed": True, "composition": False, "relative_order_of_shared_norms": True,
    }
    assert gate["queries"][pilot.coverage[2]]["exclusive"] == ("Z",)
    assert not gate["queries"][pilot.coverage[2]]["top5_change"]["changed"]
    assert shared["exclusive"] == (("Z",) if order_qualifies else ())
    if order_qualifies:
        assert gate["qualifying_ids"] == tuple(pilot.coverage[i] for i in (0, 1, 3))
        a, b = pairs[0].a, pairs[0].b
        assert any(e.reason == "theme_limit" and e.rank == 51 for e in a.trace)
        assert any(e.reason == "overwritten_by_later_theme" for e in b.trace)
        assert "no-hits" in pairs[0].prepared.matches[0]
        assert not any(e.theme == "no-hits" for e in a.trace)
        assert {e.article for e in a.trace if e.stage == "theme_raw" and e.article} == {"a2", "a2:homonym"}
        assert any(e.chunk_id == "c-low" and e.article == "a2:homonym" for e in a.trace)
        assert not any("semantic" in e.route for arm in (a, b) for e in arm.trace)
        assert any(e.reason == "duplicate_content" for e in pairs[3].a.trace)
        assert [e.score for e in pairs[1].a.trace if e.stage == "source_input" and e.route == "vector"] == [
            0.41, 0.57, 0.56,
        ]
    with pytest.raises(ProtocolError, match="pilot-only"):
        run_synthetic_complete(pilot, pairs, authorize_simulation=True)
    with pytest.raises(ProtocolError, match="pilot-only"):
        describe(pilot, pairs, complete=True)


def test_pilot_only_refused_even_when_coverage_equals_entire_cohort(tmp_path):
    fixture = _parity_fixture(outside=False)
    evidence = _freeze_payload(tmp_path, *_parity_payload(fixture))
    pilot = Study.from_materialized(fixture.manifest, evidence)
    pairs = run_pilot(pilot)
    assert pilot.coverage == pilot.cohort.eligible_ids
    assert describe(pilot, pairs)["pilot_gate"]["passed"]
    with pytest.raises(ProtocolError, match="pilot-only"):
        run_synthetic_complete(pilot, pairs, authorize_simulation=True)
    with pytest.raises(ProtocolError, match="pilot-only"):
        describe(pilot, pairs, complete=True)


@pytest.mark.parametrize(("mode", "diagnostic"), [
    ("duplicate", "query_order"), ("omit", "query_coverage"), ("reorder", "query_order"),
    ("legitimate_extra", "query_coverage"), ("extra_unit", "unexpected_unit"),
])
def test_no_missing_duplicate_reordered_or_extra_executable_material(tmp_path, mode, diagnostic):
    package, origin = _parity_payload(_parity_fixture())
    queries = package["units"]["queries"]["rows"]
    if mode == "duplicate":
        queries[1] = queries[0]
    elif mode == "omit":
        queries.pop()
    elif mode == "reorder":
        queries.reverse()
    elif mode == "legitimate_extra":
        queries.append(dict(queries[0], id="fixture:ordered-parity:10"))
    else:
        package["units"]["q/10/vector"] = package["units"]["q/5/vector"]
        origin["receipts"]["q/10/vector"] = origin["receipts"]["q/5/vector"]
    _attest(package, origin, "queries")
    _seal_package(package)
    with pytest.raises(BundleError, match=diagnostic):
        _freeze_payload(tmp_path, package, origin)


def test_report_rejects_invalid_materialized_pair_coverage(tmp_path):
    fixture = _parity_fixture()
    pilot = Study.from_materialized(fixture.manifest, _freeze_payload(tmp_path, *_parity_payload(fixture)))
    pairs = run_pilot(pilot)
    legitimate_outside = replay_pair(fixture.manifest, fixture.graph, fixture.queries[-1])
    for invalid in ((*pairs, pairs[0]), pairs[1:], pairs[::-1], (*pairs, legitimate_outside)):
        with pytest.raises(ProtocolError, match="coverage"):
            describe(pilot, invalid)
    with pytest.raises(ProtocolError, match="outside materialized pilot coverage"):
        replay_materialized_pair(pilot.manifest, pilot.graph, legitimate_outside.prepared.query.id)


@pytest.mark.parametrize(("mode", "key", "diagnostic"), [
    ("failed", "q/5/vector", "source_failed"),
    ("omitted", "q/1/r/2/match", "missing_unit"),
    ("receipt_omitted", "q/1/r/2/match", "missing_receipt"),
    ("partial", "q/1/r/2/regulamenta", "incomplete_source"),
    ("truncated", "q/1/r/1/regulamenta", "receipt_coverage"),
])
def test_materialized_failure_boundaries_do_not_emit_pairs(tmp_path, monkeypatch, mode, key, diagnostic):
    package, origin = _parity_payload(_parity_fixture())
    units = package["units"]
    if mode == "failed":
        units[key]["state"] = "failed"  # The vector for query 5 was a valid empty.
    elif mode == "omitted":
        del units[key]
    elif mode == "receipt_omitted":
        del origin["receipts"][key]
    elif mode == "partial":
        units[key]["state"] = "partial"
    else:
        units[key]["rows"].pop()
    _seal_package(package)

    def forbidden(*args, **kwargs):
        pytest.fail("refused evidence must not rank")

    monkeypatch.setattr(structural_retrieval, "_rank", forbidden)
    with pytest.raises(BundleError, match=diagnostic):
        _freeze_payload(tmp_path, package, origin)


@pytest.mark.parametrize("mode", ["agenda", "matched", "provenance", "common"])
def test_mutated_material_cannot_replace_attested_unit(tmp_path, mode):
    package, origin = _parity_payload(_parity_fixture())
    pin = _wire_hash(origin)
    units = package["units"]
    if mode == "agenda":
        key = "queries"
        query = units[key]["rows"][0]
        query["entities"].reverse()
        query["routes"].reverse()
    elif mode == "matched":
        key = "q/1/r/1/match"
        units[key]["rows"].remove("no-hits")
    elif mode == "provenance":
        key = "q/1/r/2/chunk-article"
        units[key]["rows"][0]["article"] = "fake-article"
    else:
        key = "q/4/r/2/common"
        units[key]["rows"][0]["score"] = 0.91
    _seal_package(package)
    with pytest.raises(BundleError, match="receipt_coverage"):
        _freeze_payload(tmp_path, package, origin, pin=pin)
    _attest(package, origin, key)
    with pytest.raises(BundleError, match="untrusted_receipts"):
        _freeze_payload(tmp_path, package, origin, pin=pin)


def test_materialized_parameter_is_receipt_identity_not_regex(tmp_path):
    fixture = _parity_fixture()
    package, origin = _parity_payload(fixture)
    query = package["units"]["queries"]["rows"][0]
    query["entities"][1]["value"] = "["
    query["routes"][1]["parameter"] = "["
    _attest(package, origin, "queries")
    _seal_package(package)
    with pytest.raises(BundleError, match="receipt_scope"):
        _freeze_payload(tmp_path, package, origin)
    for key, receipt in origin["receipts"].items():
        if key.startswith("q/1/r/2/"):
            receipt["parameters"]["parameter"] = "["
    evidence = _freeze_payload(tmp_path, package, origin)
    prepared = prepare_materialized(fixture.manifest, evidence, query["id"])
    assert prepared.routes[1].parameter == "["
    assert prepared.matches[1] == ("positive",)
    assert any(hit.norm == "N4" and hit.bridge_chunk == "c-low" for hit in prepared.profile[1])
    pair = replay_materialized_pair(fixture.manifest, evidence, query["id"])
    assert pair.prepared == prepared and pair.a.exclusive == ("N2",)
    assert pair.a.status == pair.b.status == "ok"


def test_study_is_detached_and_rejects_capture_anchor_or_prepared_substitution(tmp_path):
    fixture = _parity_fixture()
    package, origin = _parity_payload(fixture)
    evidence = _freeze_payload(tmp_path, package, origin)
    study = Study.from_materialized(fixture.manifest, evidence)
    pairs = run_pilot(study)
    loaded = evidence.validated_package()
    loaded["units"]["q/1/r/2/match"]["rows"].clear()
    package["units"]["q/1/r/2/match"]["rows"].clear()
    (tmp_path / "package.json").write_text("discarded", encoding="utf-8")
    (tmp_path / "receipts.json").write_text("discarded", encoding="utf-8")
    assert run_pilot(study) == pairs
    assert describe(study, pairs)["pilot_gate"]["passed"]

    package, origin = _parity_payload(fixture)
    origin["identity"]["capture"] = "fixture:other-capture"
    with pytest.raises(BundleError, match="capture_mismatch"):
        _freeze_payload(tmp_path, package, origin)
    package["manifest"]["identity"]["capture"] = "fixture:other-capture"
    _seal_package(package)
    other_capture = _freeze_payload(tmp_path, package, origin)
    other = Study.from_materialized(fixture.manifest, other_capture)
    assert other.sha256 != study.sha256
    with pytest.raises(ProtocolError, match="changed frozen input"):
        describe(study, run_pilot(other))
    object.__setattr__(study, "graph", other_capture)
    with pytest.raises(ProtocolError, match="study seal"):
        run_pilot(study)
    object.__setattr__(other_capture, "receipts_sha256", evidence.receipts_sha256)
    with pytest.raises(BundleError, match="evidence_seal"):
        run_pilot(other)

    prepared = pairs[0].prepared
    with pytest.raises(ProtocolError, match="raw QueryInput"):
        replay_pair(fixture.manifest, fixture.graph, prepared)
    with pytest.raises(ProtocolError, match="validated bundle evidence"):
        replay_materialized_pair(fixture.manifest, prepared, prepared.query.id)
    with pytest.raises(ProtocolError, match="validated bundle evidence"):
        prepare_materialized(fixture.manifest, evidence.validated_package(), prepared.query.id)
    with pytest.raises(ProtocolError, match="materialized query ID required"):
        replay_materialized_pair(fixture.manifest, evidence, prepared)


def test_fixture_study_detaches_lists_before_replay():
    original = _parity_fixture()
    caller_candidates = list(original.queries[1].vector.candidates)
    caller_chunks = list(original.graph.chunks)
    queries = list(original.queries)
    queries[1] = replace(queries[1], vector=Source(caller_candidates))
    study = Study(original.manifest, replace(original.graph, chunks=caller_chunks), original.cohort, queries)
    caller_chunks.clear()
    caller_candidates.clear()
    queries.reverse()
    assert study.sha256 == original.sha256
    assert run_pilot(study) == run_pilot(original)


@pytest.mark.parametrize("mode", ["state", "score", "trace", "order", "autocoherent_input"])
def test_canonical_report_and_gate_refuse_forged_materialized_pair(tmp_path, mode):
    fixture = _parity_fixture()
    study = Study.from_materialized(fixture.manifest, _freeze_payload(tmp_path, *_parity_payload(fixture)))
    original = run_pilot(study)
    p = original[0]
    if mode == "state":
        forged = replace(p, a=replace(p.a, status="failed"))
    elif mode == "score":
        forged = replace(p, a=replace(p.a, top=(replace(p.a.top[0], score=0.01), *p.a.top[1:])))
    elif mode == "trace":
        forged = replace(p, a=replace(p.a, trace=()))
    elif mode == "order":
        assert len(p.a.top) > 1
        forged = replace(p, a=replace(p.a, top=p.a.top[::-1]))
    else:
        change = replace(p.prepared, matches=((), *p.prepared.matches[1:]), profile=((), *p.prepared.profile[1:]))
        forged = replace(p, prepared=change, a=replace(p.a, input_sha256=change.input_sha256),
                         b=replace(p.b, input_sha256=change.input_sha256))
    tampered = (forged, *original[1:])
    with pytest.raises(ProtocolError, match="canonical offline replay"):
        describe(study, tampered)
    with pytest.raises(ProtocolError, match="canonical offline replay"):
        run_synthetic_complete(study, tampered, authorize_simulation=True)


def test_real_label_is_refused_at_public_boundaries_before_ranking(tmp_path, monkeypatch):
    fixture = _parity_fixture()
    evidence = _freeze_payload(tmp_path, *_parity_payload(fixture))
    original = Study.from_materialized(fixture.manifest, evidence)
    pairs = run_pilot(original)
    real = replace(fixture.manifest, snapshot=replace(fixture.manifest.snapshot, kind="real"))
    label_only = Access("fake approval", real.snapshot.snapshot_id, True, True)

    def forbidden(*args, **kwargs):
        pytest.fail("real-class denial touched ranking, fixture expansion or network")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(structural_retrieval, "_rank", forbidden)
    monkeypatch.setattr(structural_retrieval, "_expand", forbidden)
    real_pair = (*pairs[:-1], replace(pairs[-1], manifest=real))
    with pytest.raises(ProtocolError, match="offline_build_no_real_reader"):
        describe(original, real_pair)
    for entry in (
        lambda: Study.from_materialized(real, evidence, access=label_only),
        lambda: prepare_materialized(real, evidence, original.coverage[0], access=label_only),
        lambda: replay_materialized_pair(real, evidence, original.coverage[0], access=label_only),
        lambda: replay_pair(real, fixture.graph, fixture.queries[0], access=label_only),
    ):
        with pytest.raises(ProtocolError, match="offline_build_no_real_reader"):
            entry()
    object.__setattr__(original, "manifest", real)
    for entry in (
        lambda: run_pilot(original),
        lambda: describe(original, pairs),
        lambda: run_synthetic_complete(original, pairs, authorize_simulation=True),
    ):
        with pytest.raises(ProtocolError, match="offline_build_no_real_reader"):
            entry()


@pytest.mark.parametrize(("mode", "contributions", "normalized"), [
    ("regular", (("N1", 0.5), ("N1", 0.7)), {"N1": (0.5 + 0.7 + 0.8) / 3, "N2": 0.8}),
    ("mean_overflow", (("N1", 1e308), ("N1", 1e308)), {"N1": 1.0}),
    ("range_overflow", (("N1", 1.7e308), ("N1", 1.7e308),
                        ("N5", -1.7e308), ("N5", -1.7e308)),
     {"N1": 1.0, "N2": 0.6, "N5": 0.0}),
    ("cancellation", (("N1", 1e308), ("N1", 1e308), ("N1", -1e308), ("N1", -1e308)),
     {"N1": 0.16, "N2": 0.8}),
])
def test_common_score_extremes_replay_report_and_gate(tmp_path, mode, contributions, normalized):
    fixture = _parity_fixture()
    first = fixture.queries[0]
    first = replace(first, entities=(*first.entities, *(
        Entity("norma", f"common-{i}") for i in range(len(contributions))
    )), direct=tuple(Source((Candidate(norm, score, "fixture"),))
                     for norm, score in contributions))
    fixture = replace(fixture, queries=(first, *fixture.queries[1:]))
    evidence = _freeze_payload(tmp_path, *_parity_payload(fixture))
    material = Study.from_materialized(fixture.manifest, evidence)
    graph_pairs, material_pairs = run_pilot(fixture), run_pilot(material)
    pair = material_pairs[0]
    assert pair == replay_materialized_pair(material.manifest, evidence, first.id)
    for arm in (pair.a, pair.b):
        assert arm.status == "ok" and arm.weights == (0.0, 1.0)
        assert all(e.score is None or isfinite(e.score) for e in arm.trace)
        assert all(isfinite(score) for item in arm.top
                   for score in (item.score, item.vector_score, item.graph_score))
        assert [e.score for e in arm.trace if e.stage == "source_input"] == [
            score for _, score in contributions
        ]
    scores = {item.chunk.norm: item.graph_score for item in pair.a.top}
    for norm, expected in normalized.items():
        assert scores[norm] == pytest.approx(expected)
    if mode == "mean_overflow":
        assert 0.0 < scores["N2"] < 1e-307  # A finite subnormal, not a clamped zero.
    elif mode == "range_overflow":
        assert pair.a.norms[0] == "N1" and pair.a.norms[-1] == "N5"
    if mode == "regular":
        assert scores["N1"] == normalized["N1"]

    report = describe(material, material_pairs)
    assert _semantics(report) == _semantics(describe(fixture, graph_pairs))
    assert report["pilot_gate"]["passed"]
    assert first.id in report["pilot_gate"]["qualifying_ids"]
    json.dumps(report, allow_nan=False)


def test_unrepresentable_fusion_is_audited_as_failure_not_empty(monkeypatch):
    study = _parity_fixture()
    normalize = structural_retrieval._normalize

    def fail_nonempty(scores, min_ref):
        return dict.fromkeys(scores, float("inf")) if scores else normalize(scores, min_ref)

    monkeypatch.setattr(structural_retrieval, "_normalize", fail_nonempty)
    pairs = run_pilot(study)
    arm = pairs[0].a
    assert arm.status == "failed" and not arm.top and arm.weights is None
    assert arm.errors == ("hybrid: unrepresentable score",)
    assert arm.trace[-1].reason == "unrepresentable_score" and arm.trace[-1].score is None
    report = describe(study, pairs)
    assert report["queries"][0]["status"] == "failed" and "A" not in report["queries"][0]
    assert not report["pilot_gate"]["passed"]
    json.dumps(report, allow_nan=False)
