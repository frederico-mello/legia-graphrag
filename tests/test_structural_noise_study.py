import json
from dataclasses import replace

import pytest

from src.evaluation.structural_inputs import (
    AUDITED_BASE, CatalogNorm, Manifest, ProtocolError, Snapshot, freeze_cohort, parse_dataset,
)
from src.evaluation.structural_retrieval import (
    Candidate, Chunk, Entity, GraphFixture, QueryInput, Source, Theme,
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
