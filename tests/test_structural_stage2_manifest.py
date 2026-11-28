"""Stage 2 tasks 1.1–1.3: preregistration hash, frozen manifest and the B-11 cohort profile."""

import ast
import re
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

import pytest

from src.evaluation import structural_inputs
from src.evaluation.structural_inputs import (
    AUDITED_BASE, B11_CONTROL_SLOTS, B11_PATH, B11_PILOT_SLOTS, B11_SHA256, B11_THEMES,
    CSV_PATH, CSV_SHA256, PREREGISTRATION_SHA256, CatalogNorm, Manifest, ProtocolError, Snapshot,
    digest, freeze_cohort, load_supplementary_dataset, load_versioned_dataset, parse_dataset,
    preregistration_path, require_comparable, require_preregistration,
    require_supplementary_design,
)
from src.evaluation.structural_retrieval import INDIRECT, replay_pair
from src.evaluation.structural_stage2 import require_stage2_frozen, stage2_manifest
from src.evaluation.structural_study import describe, run_pilot
from tests.test_structural_noise_study import _fixture

PRIMARY_SHA = "30fb935760d703dc685ee130ed648f89ce365cc686ead0043bab86b289864019"
SUPPLEMENTARY_SHA = "b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223"
REPO = Path(__file__).resolve().parents[1]


def _manifest() -> Manifest:
    return Manifest(Snapshot("fixture", "v1", "index-v1", "model-v1"), AUDITED_BASE)


def _static_catalog(dataset, *, without=()) -> tuple[CatalogNorm, ...]:
    """Fictional catalogue made only of the references written in the CSV itself."""
    any_reference = re.compile(
        f"{structural_inputs._REF.pattern}|{structural_inputs._BARE_REF.pattern}")
    keys = set()
    for row in dataset.rows:
        kind = None
        for match in any_reference.finditer(structural_inputs._fold(row.basis)) if row.legislative else ():
            typed, number, year, bare_number, bare_year = match.groups()
            kind = typed or kind
            if kind:
                keys.add(structural_inputs._ref_key(kind, number or bare_number, int(year or bare_year)))
    return tuple(CatalogNorm(f"{kind}-{number}-{year}", kind, number, year)
                 for kind, number, year in sorted(keys) if (kind, number, year) not in without)


# --- 1.1 -------------------------------------------------------------------------------


def test_manifest_registers_preregistration_hash_and_refuses_absent_or_divergent_file(tmp_path):
    manifest = _manifest()
    frozen = preregistration_path().read_bytes()
    assert manifest.preregistration_sha256 == PREREGISTRATION_SHA256 == sha256(frozen).hexdigest()
    assert asdict(manifest)["preregistration_sha256"] == PREREGISTRATION_SHA256

    correct = tmp_path / "preregistration.md"
    correct.write_bytes(frozen)
    require_preregistration(manifest)
    require_preregistration(manifest, correct)

    with pytest.raises(ProtocolError, match="unavailable"):
        require_preregistration(manifest, tmp_path / "absent.md")
    divergent = tmp_path / "divergent.md"
    divergent.write_bytes(frozen + b"\n| 2026-12-01 | unregistered edit |\n")
    with pytest.raises(ProtocolError, match="diverges"):
        require_preregistration(manifest, divergent)

    # The hash is a frozen manifest setting: it can be neither dropped nor replaced.
    for value in ("", sha256(b"other").hexdigest()):
        with pytest.raises(ProtocolError, match="unfrozen protocol setting: preregistration_sha256"):
            replace(manifest, preregistration_sha256=value)


@pytest.mark.parametrize("state", ["absent", "divergent"])
def test_comparison_is_refused_when_the_preregistration_file_diverges(tmp_path, monkeypatch, state):
    study = _fixture()
    pilot = run_pilot(study)
    assert describe(study, pilot)["manifest"]["preregistration_sha256"] == PREREGISTRATION_SHA256
    path = tmp_path / "preregistration.md"
    if state == "divergent":
        path.write_bytes(preregistration_path().read_bytes().replace(b"2026-11-27", b"2026-11-28", 1))
    monkeypatch.setattr(structural_inputs, "preregistration_path", lambda: path)
    refusal = "unavailable" if state == "absent" else "diverges"
    with pytest.raises(ProtocolError, match=refusal):
        require_comparable(study.manifest, study.manifest, "hash", "hash")
    with pytest.raises(ProtocolError, match=refusal):
        replay_pair(study.manifest, study.graph, study.queries[0])
    with pytest.raises(ProtocolError, match=refusal):
        run_pilot(study)
    with pytest.raises(ProtocolError, match=refusal):
        describe(study, pilot)


def test_preregistration_is_found_after_the_change_is_archived(tmp_path, monkeypatch):
    changes = tmp_path / "openspec/changes"
    archived = changes / "archive/2026-12-31-stage2-controlled-retrieval-ablation"
    archived.mkdir(parents=True)
    (archived / "preregistration.md").write_bytes(preregistration_path().read_bytes())
    fake_module = tmp_path / "src/evaluation/structural_inputs.py"
    monkeypatch.setattr(structural_inputs, "__file__", str(fake_module))
    assert preregistration_path() == archived / "preregistration.md"
    require_preregistration(_manifest())


# --- 1.2 -------------------------------------------------------------------------------


def test_stage2_manifest_fixes_arms_weights_cut_answer_key_frame_and_pilot():
    dataset = load_versioned_dataset()
    cohort = freeze_cohort(dataset, _static_catalog(dataset))
    record = require_stage2_frozen(_manifest(), cohort)
    assert (record["alpha"], record["beta"], record["top_k"], record["theme_limit"]) == (0.6, 0.4, 5, 50)
    assert record["theme_order"] == "canonical_norm_id,stable_theme_key;before_limit;no_origin_priority"
    assert "B=A minus indirect DISCUTE_SOBRE in the Tema branch only" in record["arms"]
    assert record["answer_key_sha256"] == PRIMARY_SHA == CSV_SHA256 == sha256(CSV_PATH.read_bytes()).hexdigest()
    assert record["legislative_frame"] == 54 and record["cohort_profile"] == "primary"
    assert record["preregistration_sha256"] == PREREGISTRATION_SHA256
    assert record["frozen_divergences"] == ()
    # Pilot: up to the first six eligible thematic questions, in CSV order.
    eligible_themes = [row.question.id for row in cohort.rows
                       if row.reason is None and row.question.kind == "tema"]
    assert record["pilot_ids"] == cohort.pilot_ids == tuple(eligible_themes[:6])
    assert len(record["pilot_ids"]) == 6


def test_arm_b_suppresses_only_the_indirect_theme_path():
    pair = run_pilot(_fixture())[0]
    raw = {label: [e for e in arm.trace if e.stage == "theme_raw"]
           for label, arm in (("A", pair.a), ("B", pair.b))}
    assert [(e.norm, e.theme, e.origins) for e in raw["A"]] == [
        (e.norm, e.theme, e.origins) for e in raw["B"]]
    assert not any(e.reason for e in raw["A"])
    ablated = [e for e in raw["B"] if e.reason == "ablated"]
    assert ablated and all(INDIRECT.intersection(e.origins) for e in ablated)
    assert all(e.reason == "ablated" for e in raw["B"] if INDIRECT.intersection(e.origins))
    assert any(not e.reason for e in raw["B"])  # REGULAMENTA is preserved


@pytest.mark.parametrize(("case", "divergence"), [
    ("other_answer_key", "answer_key_sha256"),
    ("frame", "legislative_frame"),
    ("pilot", "pilot_ids_or_cohort_rows"),
    ("alpha", "alpha"),
    ("top_k", "top_k"),
    ("theme_order", "theme_order"),
    ("arms", "arms"),
    ("preregistration", "preregistration_sha256"),
])
def test_any_divergence_from_the_frozen_stage2_manifest_blocks_execution(
        tmp_path, monkeypatch, case, divergence):
    dataset = load_versioned_dataset()
    cohort = freeze_cohort(dataset, _static_catalog(dataset))
    manifest = _manifest()
    if case == "other_answer_key":
        cohort = _fixture().cohort
    elif case == "frame":
        cohort = replace(cohort, rows=cohort.rows[:-1], pilot_ids=cohort.pilot_ids)
        assert len(cohort.rows) == 53
    elif case == "pilot":
        cohort = replace(cohort, pilot_ids=cohort.pilot_ids[1:])
    elif case == "preregistration":
        monkeypatch.setattr(structural_inputs, "preregistration_path", lambda: tmp_path / "absent.md")
    else:
        # The constructor already refuses an unfrozen value ...
        value = {"alpha": 0.8, "top_k": 10, "theme_order": "LIMIT 50 without ORDER BY",
                 "arms": "B=A"}[case]
        with pytest.raises(ProtocolError, match=f"unfrozen protocol setting: {case}"):
            replace(manifest, **{case: value})
        # ... and the Stage 2 gate still holds if a code default is edited.
        object.__setattr__(manifest, case, value)
    assert divergence in stage2_manifest(manifest, cohort)["frozen_divergences"]
    with pytest.raises(ProtocolError, match="deviation row is registered in preregistration section 7"):
        require_stage2_frozen(manifest, cohort)


# --- 1.3 -------------------------------------------------------------------------------


def test_supplementary_b11_profile_is_frozen_and_keeps_the_primary_answer_key_intact():
    dataset = load_supplementary_dataset()
    assert dataset.sha256 == SUPPLEMENTARY_SHA == B11_SHA256 == sha256(B11_PATH.read_bytes()).hexdigest()
    assert dataset.counts == (30, 30, 23, 1)
    exposed = [slot for slot in dataset.slots if not slot.control]
    controls = [slot for slot in dataset.slots if slot.control]
    assert len(exposed) == 22 and len({slot.theme for slot in exposed}) == 11
    assert all(sum(slot.theme == theme for slot in exposed) == 2 for theme in B11_THEMES)
    assert tuple(slot.name for slot in controls) == B11_CONTROL_SLOTS == tuple(
        f"CTRL-0{i}" for i in range(1, 9))
    assert tuple(slot.name for slot in dataset.slots if slot.pilot) == B11_PILOT_SLOTS == (
        "PES-01", "NOR-01", "FUN-01", "LIC-01", "REC-01", "ATE-01")

    cohort = freeze_cohort(dataset, _static_catalog(dataset))
    assert cohort.profile == "supplementary_b11" and len(cohort.eligible_ids) == 30
    # 22 distinct annotated norms, one per exposed question.
    expected = [row.expected for row in cohort.rows[:22]]
    assert all(len(norms) == 1 for norms in expected) and len(set(expected)) == 22
    by_position = {slot.position: slot.name for slot in dataset.slots}
    assert tuple(by_position[int(id_.rsplit(":", 1)[1])] for id_ in cohort.pilot_ids) == B11_PILOT_SLOTS
    record = require_stage2_frozen(_manifest(), cohort)
    assert record["cohort_profile"] == "supplementary_b11" and record["legislative_frame"] == 30
    assert record["answer_key_sha256"] == SUPPLEMENTARY_SHA

    # The primary answer key and its cohort hashing are untouched by the new profile.
    primary = load_versioned_dataset()
    assert primary.sha256 == PRIMARY_SHA and primary.counts == (127, 54, 14, 5) and not primary.slots
    primary_cohort = freeze_cohort(primary, _static_catalog(primary))
    assert primary_cohort.profile == "primary" and primary_cohort.slots == ()
    legacy = asdict(primary_cohort)
    del legacy["slots"]
    assert primary_cohort.sha256 == digest(legacy)


def test_b11_themes_are_reachable_without_touching_production_retrieval():
    tree = ast.parse((REPO / "src/retrieval/entities.py").read_text(encoding="utf-8"))
    common = next(ast.literal_eval(node.value) for node in ast.walk(tree)
                  if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", "") == "_COMMON_THEMES" for target in node.targets))
    assert set(B11_THEMES) <= set(common)
    assert "estudos" not in common and "estudos" not in B11_THEMES


def test_b11_pilot_is_never_replaced_and_2025_norms_follow_reference_not_in_catalog():
    dataset = load_supplementary_dataset()
    slots = {slot.name: slot.position for slot in dataset.slots}
    missing_2025 = (("portaria", "48", 2025), ("resolucao", "13", 2025))
    cohort = freeze_cohort(dataset, _static_catalog(dataset, without=missing_2025))
    reasons = {row.question.position: row.reason for row in cohort.rows}
    assert reasons[slots["CRE-02"]] == reasons[slots["DIR-02"]] == "reference_not_in_catalog"
    assert len(cohort.eligible_ids) == 28 and len(cohort.rows) == 30  # excluded, not substituted
    assert len(cohort.pilot_ids) == 6
    require_stage2_frozen(_manifest(), cohort)

    # A pilot question that leaves the frame is not replaced by its theme sibling.
    cohort = freeze_cohort(dataset, _static_catalog(dataset, without=(("resolucao", "52", 2024),)))
    assert reasons[slots["PES-01"]] is None
    pilot_positions = [int(id_.rsplit(":", 1)[1]) for id_ in cohort.pilot_ids]
    assert pilot_positions == [slots[name] for name in B11_PILOT_SLOTS[1:]]
    assert slots["PES-02"] not in pilot_positions
    for altered in ((*cohort.pilot_ids, f"{B11_SHA256}:{slots['PES-02']}"), cohort.pilot_ids[:-1]):
        with pytest.raises(ProtocolError, match="frozen selection"):
            replace(cohort, pilot_ids=altered).validate()
    with pytest.raises(ProtocolError, match="every cohort row exactly once"):
        replace(cohort, slots=cohort.slots[1:]).validate()


@pytest.mark.parametrize(("old", "new"), [
    (b",PES-01,pesquisa,alto (7589),sim,", b",PES-01,pesquisa,alto (7589),nao,"),       # pilot dropped
    (b",PES-02,pesquisa,alto (7589),nao,", b",PES-02,pesquisa,alto (7589),sim,"),       # extra pilot
    (b",ATE-02,atestado,", b",ATE-02,estudos,"),                                         # excluded Tema
    (b'"Res 35/2020, art 2"', b'"Res 52/2024, art 2"'),                                  # repeated norm
    (b",CTRL-08,nenhum_controle,", b",CTRL-09,nenhum_controle,"),                        # control set
    (b",CTRL-01,nenhum_controle,", b",CTRL-01,pesquisa,"),                               # exposed control
])
def test_altered_supplementary_csv_is_not_the_preregistered_design(old, new):
    data = B11_PATH.read_bytes()
    assert data.count(old) == 1
    altered = parse_dataset(data.replace(old, new))
    assert altered.sha256 != B11_SHA256
    with pytest.raises(ProtocolError, match="preregistered B-11 design"):
        require_supplementary_design(altered)
    # Same bytes are required too: a well-formed variant is still not the frozen cohort.
    cohort = freeze_cohort(altered, _static_catalog(altered))
    assert "answer_key_sha256" in stage2_manifest(_manifest(), cohort)["frozen_divergences"]


def test_partial_supplementary_header_is_rejected():
    with pytest.raises(ProtocolError, match="supplementary CSV header"):
        parse_dataset(b"Pergunta,Embasamento,categoria,tipo,in_scope,slot_id\nq,Res 1/24,legislacao,tema,true,S-01\n")
