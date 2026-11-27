from dataclasses import replace

import pytest

from src.evaluation.structural_inputs import (
    AUDITED_BASE,
    CSV_SHA256,
    Access,
    Adjudication,
    CatalogNorm,
    Manifest,
    ProtocolError,
    Snapshot,
    access_gate,
    freeze_cohort,
    load_versioned_dataset,
    parse_dataset,
    require_comparable,
    require_coverage,
)


def test_manifest_rejects_mismatched_snapshot_or_inputs():
    snapshot = Snapshot("fixture", "v1", "index-v1", "model-v1")
    a = Manifest(snapshot, AUDITED_BASE)
    require_comparable(a, a, "hash", "hash")
    with pytest.raises(ProtocolError, match="mismatch"):
        require_comparable(a, replace(a, snapshot=replace(snapshot, snapshot_id="v2")), "hash", "hash")
    with pytest.raises(ProtocolError, match="mismatch"):
        require_comparable(a, a, "hash", "other")
    with pytest.raises(ProtocolError, match="unfrozen"):
        replace(a, alpha=0.8)


def test_access_policy_is_fail_closed():
    synthetic = Snapshot("fixture", "v1", "index-v1", "model-v1")
    assert not access_gate(synthetic)
    real = replace(synthetic, kind="real")
    assert access_gate(real) == (
        "missing_authorization",
        "unverified_snapshot",
        "read_only_not_established",
        "local_inputs_unavailable",
        "offline_build_no_real_reader",
    )
    assert access_gate(real, Access("simulated approval", "v1", True, True)) == (
        "offline_build_no_real_reader",
    )


def test_versioned_csv_static_audit():
    dataset = load_versioned_dataset()
    assert dataset.sha256 == CSV_SHA256
    assert dataset.counts == (127, 54, 14, 5)
    assert [q.position for q in dataset.rows] == list(range(1, 128))
    assert all(q.id.startswith(CSV_SHA256 + ":") for q in dataset.rows)


def test_cohort_resolution_and_pilot_are_frozen_before_outputs():
    dataset = parse_dataset((
        "Pergunta,Embasamento,categoria,tipo,in_scope\n"
        '"same\nquestion","Res 09/24, art 11 e 12",legislacao,tema,true\n'
        '"same\nquestion",Res 09/24,legislacao,tema,true\n'
        "ambiguous,Por 1/24,legislacao,tema,true\n"
        '"not partial","Res 9/24, Portaria 1467",legislacao,tema,true\n'
        "no norm,art 5,legislacao,artigo,true\n"
        '"inherited","Res 9/24, 15/24",legislacao,tema,true\n'
        "title,Estatuto da UNESP,legislacao,tema,true\n"
        "not covered,Res 101/24,legislacao,tema,true\n"
        + "repeat,Res 9/24,legislacao,tema,true\n" * 4
        + "external,Res 9/24,site,outros,false\n"
    ).encode())
    catalog = (
        CatalogNorm("R9", "resolucao", "9", 2024),
        CatalogNorm("R15", "resolucao", "15", 2024),
        CatalogNorm("P1a", "portaria", "1", 2024),
        CatalogNorm("P1b", "portaria", "1", 2024),
        CatalogNorm("E", titles=("Estatuto da UNESP",)),
    )
    cohort = freeze_cohort(dataset, catalog)
    assert cohort.rows[0].expected == cohort.rows[1].expected == ("R9",)
    assert cohort.rows[0].question.id != cohort.rows[1].question.id
    assert [(row.expected, row.reason) for row in cohort.rows[2:5]] == [
        ((), "ambiguous_reference"),
        ((), "unrecognized_or_incomplete_reference"),
        ((), "missing_reference"),
    ]
    assert cohort.rows[5].expected == ("R15", "R9")
    assert cohort.rows[6].expected == ("E",)
    assert cohort.rows[7].reason == "reference_not_in_catalog"
    assert cohort.pilot_ids == tuple(dataset.rows[i].id for i in [0, 1, 5, 6, 8, 9])
    assert cohort.uncovered_ids(cohort.pilot_ids) == tuple(dataset.rows[i].id for i in [10, 11])
    require_coverage(cohort.pilot_ids, cohort.pilot_ids)
    p = cohort.pilot_ids
    for invalid in ((p[0], *p), p[1:], p[::-1], (*p, dataset.rows[10].id)):
        with pytest.raises(ProtocolError, match="coverage"):
            require_coverage(invalid, p)
    assert len(cohort.rows) == 12
    assert cohort.sha256 == freeze_cohort(dataset, catalog[::-1]).sha256


def test_adjudication_retains_evidence_and_requires_matching_original():
    dataset = parse_dataset(
        b"Pergunta,Embasamento,categoria,tipo,in_scope\nq,R 9/24,legislacao,tema,true\n"
    )
    q = dataset.rows[0]
    catalog = (CatalogNorm("R9", "resolucao", "9", 2024),)
    adj = Adjudication(q.basis, "Res 9/24", "Pre-result review of abbreviation")
    assert freeze_cohort(dataset, catalog, {q.id: adj}).rows[0].adjudication == adj
    with pytest.raises(ProtocolError, match="untraceable"):
        freeze_cohort(dataset, catalog, {q.id: replace(adj, original="wrong")})
