"""Stage 2 tasks 2.1–2.4: procedural control, primary report and the B-11 regime, in fixture."""

import copy
import json
import re
import socket
from dataclasses import replace
from fractions import Fraction

import pytest

from src.evaluation import structural_stage2
from src.evaluation.structural_inputs import (
    AUDITED_BASE, B11_PILOT_SLOTS, B11_THEMES, CatalogNorm, Manifest, ProtocolError, Snapshot,
    freeze_cohort, parse_dataset, require_supplementary_design,
)
from src.evaluation.structural_retrieval import (
    Candidate, Chunk, Entity, GraphFixture, QueryInput, Source, Theme, replay_pair,
)
from src.evaluation.structural_stage2 import (
    ALPHA_BONF, H0InvJudgment, procedural_control, sign_flip_enumeration, stage2_report,
)
from src.evaluation.structural_study import Study, describe, run_pilot, run_synthetic_complete
from tests.test_structural_noise_study import _fixture

HEADER = "Pergunta,Embasamento,categoria,tipo,in_scope,slot_id,tema_alvo,piloto_d4\n"
SIGNIFICANCE = re.compile(
    r"^p_|^T_obs$|p.?valu|valor.?p|bonf|signific|confidence|bootstrap|inferential_interval", re.I)
JUSTIFIED = H0InvJudgment(True, "fixture: disjoint pools and symmetric means", "fixture reviewer")


def _keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _keys(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _keys(item)


def _strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def _primary():
    study = _fixture()
    pairs = run_synthetic_complete(study, run_pilot(study), authorize_simulation=True)
    return study, pairs


def _b11(patterns=None, *, themes=B11_THEMES, missing=(), failing=(), extra_entities=None,
         shared=(), control_theme=""):
    """Synthetic B-11-shaped cohort: two questions per Tema plus eight controls.

    Each Tema follows one retrieval pattern for its annotated norms g1/g2:
    gain (five indirect norms push both out of A's top-5), loss (both reachable only
    through the indirect path), tie (indirect path repeats a direct norm), artifact
    (one unannotated indirect norm) and half (as gain, but g2 is unreachable).
    """
    patterns = {theme: "gain" for theme in themes} | (patterns or {})
    extra_entities = extra_entities or {}
    lines, catalog, specs = [], [], []
    norms, regulates, discusses, norm_articles = [], [], [], []
    for index, theme in enumerate(themes):
        g1, g2 = f"{theme}-g1", f"{theme}-g2"
        norms += [g1, g2]
        for j, norm in enumerate((g1, g2), 1):
            slot, number = f"{theme[:3].upper()}-0{j}", 101 + 2 * index + j
            pilot = "sim" if slot in B11_PILOT_SLOTS else "nao"
            lines.append(f"about {theme} {j},Res {number}/2024,legislacao,tema,true,{slot},{theme},{pilot}")
            if slot not in missing:
                catalog.append(CatalogNorm(norm, "resolucao", str(number), 2024))
            specs.append((slot, theme, norm))
        pattern = patterns[theme]
        indirect = {"gain": [f"{theme}-a{k}" for k in range(1, 6)], "loss": [g1, g2],
                    "tie": [g1], "artifact": [f"{theme}-a1"],
                    "half": [f"{theme}-a{k}" for k in range(1, 6)]}[pattern]
        direct = {"loss": [f"{theme}-z"], "half": [g1]}.get(pattern, [g1, g2])
        norms += [norm for norm in (*indirect, *direct) if norm not in norms]
        regulates += [(norm, theme) for norm in direct]
        for norm in indirect:
            discusses.append((f"art:{norm}", theme))
            norm_articles.append((norm, f"art:{norm}"))
    if shared:
        norms.append("zz-shared")
        norm_articles.append(("zz-shared", "art:zz-shared"))
        discusses += [("art:zz-shared", theme) for theme in shared]
    for k in range(1, 9):
        norm = f"ctrl-{k}"
        norms.append(norm)
        lines.append(f"control {k},Res {900 + k}/2024,legislacao,outros,true,CTRL-0{k},nenhum_controle,nao")
        catalog.append(CatalogNorm(norm, "resolucao", str(900 + k), 2024))
        specs.append((f"CTRL-0{k}", "", norm))
    dataset = parse_dataset((HEADER + "\n".join(lines) + "\n").encode())
    cohort = freeze_cohort(dataset, tuple(catalog))
    graph = GraphFixture(
        tuple(norms), tuple(Theme(theme, theme) for theme in themes),
        tuple(Chunk(f"c-{norm}", norm, f"text of {norm}") for norm in norms),
        tuple(regulates), tuple(discusses), tuple(norm_articles),
    )
    queries, ids = [], {}
    for row, (slot, theme, norm) in zip(cohort.rows, specs, strict=True):
        ids[slot] = row.question.id
        if row.reason is not None:
            continue
        if theme:
            entities = (*(Entity("tema", name) for name in extra_entities.get(slot, ())),
                        Entity("tema", theme))
            vector = Source(error="mocked upstream failure") if slot in failing else Source()
        else:
            entities = (Entity("tema", control_theme),) if control_theme and slot == "CTRL-01" else ()
            vector = Source((Candidate(norm, 0.9, "fixture", f"c-{norm}"),))
        queries.append(QueryInput(row.question.id, row.question.text, entities, vector=vector))
    manifest = Manifest(Snapshot("synthetic b11", "b11-v1", "b11-index", "b11-scores"), AUDITED_BASE)
    study = Study(manifest, graph, cohort, tuple(queries))
    return study, tuple(replay_pair(manifest, graph, query) for query in queries), ids


def _brute_force(means, tail):
    """Independent enumeration by bit masks, for cross-checking the exact p-values."""
    n = 2 ** len(means)
    observed = sum(means)
    nulls = [sum(-m if mask >> i & 1 else m for i, m in enumerate(means)) for mask in range(n)]
    one = sum(t >= observed for t in nulls) if tail == "upper" else sum(t <= observed for t in nulls)
    return Fraction(sum(abs(t) >= abs(observed) for t in nulls), n), Fraction(one, n)


# --- 2.1 -------------------------------------------------------------------------------


def test_procedural_control_parity_on_unexposed_questions():
    study, pairs = _primary()
    report = stage2_report(study, pairs, complete=True)
    control = report["procedural_control"]
    unexposed = [row["id"] for row in report["paired_report"]["queries"]
                 if row["status"] == "valid" and row["exposed"] is False]
    assert control["status"] == "ok" and control["violations"] == []
    assert control["checked_ids"] == tuple(unexposed) and len(unexposed) == 2
    assert report["interpretation"] == "open_to_preregistered_reading"
    assert report["exposed_group"] is not None
    # A failed or excluded pair is never read as a zero delta.
    assert study.queries[5].id not in control["checked_ids"]


@pytest.mark.parametrize(("change", "precision", "recall"), [
    ({"matched": 0}, "-1/1", "-1/1"),
    ({"retrieved_denominator": 3}, "-2/3", "0/1"),  # exact thirds, not a rounded float
])
def test_procedural_control_marks_an_adulterated_round_as_protocol_error(
        monkeypatch, change, precision, recall):
    study, pairs = _primary()
    base = describe(study, pairs, complete=True)
    control_row = base["queries"][-1]
    assert control_row["exposed"] is False and control_row["A"] == control_row["B"]
    tampered = copy.deepcopy(base)
    tampered["queries"][-1]["B"].update(change)
    result = procedural_control(tampered)
    assert result["status"] == "protocol_error"
    assert [(v["id"], v["delta_precision"]["exact"], v["delta_recall"]["exact"])
            for v in result["violations"]] == [(control_row["id"], precision, recall)]
    assert procedural_control(base)["status"] == "ok"

    monkeypatch.setattr(structural_stage2, "describe", lambda *args, **kwargs: copy.deepcopy(tampered))
    report = stage2_report(study, pairs, complete=True)
    assert report["procedural_control"]["status"] == "protocol_error"
    assert report["interpretation"] == "blocked_protocol_error"
    assert report["exposed_group"] is None  # the round is not interpreted as an effect
    assert "preregistration section 7" in report["procedural_control"]["on_violation"]


def test_procedural_control_also_flags_inconsistent_sign_or_presented_delta():
    study, pairs = _primary()
    base = describe(study, pairs, complete=True)
    for key, value in (("sign", {"precision": "improved", "recall": "tied"}),
                       ("delta_B_minus_A", {"precision": 0.0, "recall": 1e-12})):
        tampered = copy.deepcopy(base)
        tampered["queries"][-1][key] = value
        assert procedural_control(tampered)["status"] == "protocol_error"
    no_control = copy.deepcopy(base)
    no_control["queries"] = [row for row in base["queries"] if row["exposed"] is not False]
    assert procedural_control(no_control)["status"] == "no_valid_unexposed_pair"


# --- 2.2 -------------------------------------------------------------------------------


def test_primary_report_is_descriptive_by_group_with_denominators_and_no_significance():
    study, pairs = _primary()
    report = stage2_report(study, pairs, complete=True)
    json.dumps(report, allow_nan=False)
    assert report["cohort_profile"] == "primary" and report["inferential_regime"] == "descriptive_only"
    assert "B-A in precision and in recall" in report["estimand"]["definition"]
    assert "only for this system and this protocol" in report["estimand"]["validity"]

    primary = report["paired_report"]["primary"]
    exposed, unexposed = primary["by_exposure"]["exposed"], primary["by_exposure"]["unexposed"]
    assert exposed["metrics"]["precision"] == {
        "A": 0.4, "B": 0.4875, "delta_B_minus_A": 0.0875,
        "counts": {"improved": 1, "tied": 2, "worse": 1}}
    assert exposed["metrics"]["recall"]["counts"] == {"improved": 0, "tied": 3, "worse": 1}
    assert exposed["metrics"]["recall"]["delta_B_minus_A"] == -0.125
    for metric in ("precision", "recall"):
        assert unexposed["metrics"][metric]["counts"] == {"improved": 0, "tied": 2, "worse": 0}
        assert unexposed["metrics"][metric]["delta_B_minus_A"] == 0.0
    # Denominators: frame, eligible, exclusions by reason, valid and failed pairs.
    assert (primary["total"]["frame"], primary["total"]["eligible"]) == (8, 7)
    assert primary["total"]["excluded_by_reason"] == {"missing_reference": 1}
    assert (primary["total"]["valid_pairs"], primary["total"]["failed_pairs"]) == (6, 1)
    assert (exposed["valid_pairs"], unexposed["valid_pairs"]) == (4, 2)
    # Pilot apart, and the cut without the pilot IDs.
    assert report["paired_report"]["pilot"]["total"]["valid_pairs"] == 5
    assert report["paired_report"]["primary_without_pilot"]["total"]["valid_pairs"] == 1
    assert report["paired_report"]["pilot_ids"] == study.cohort.pilot_ids

    # No significance statistic of any kind in the primary cohort.
    assert "supplementary_b11" not in report
    assert not [key for key in _keys(report) if SIGNIFICANCE.search(key)]
    assert not [text for text in _strings(report) if re.search(r"p.?valu|valor.?p|bonferroni", text, re.I)]
    with pytest.raises(ProtocolError, match="only to the supplementary B-11 cohort"):
        stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)


def test_exposed_group_decomposes_precision_and_aggregates_by_thematic_component():
    study, pairs = _primary()
    group = stage2_report(study, pairs, complete=True)["exposed_group"]
    first, mixed, saturated, shared = group["questions"]
    assert first["exposure_themes"] == ("positive",) and first["delta_precision"]["exact"] == "1/2"
    assert (first["delta_annotated_hits"], first["delta_unannotated"]) == (0, -1)
    assert mixed["delta_precision"]["exact"] == "-3/20" and mixed["delta_recall"]["exact"] == "-1/2"
    assert (mixed["delta_annotated_hits"], mixed["delta_unannotated"]) == (-1, 0)
    assert (group["valid_exposed_pairs"], group["component_count"], group["distinct_themes"]) == (4, 4, 4)
    assert group["multitheme_questions"] == 0
    assert "effective number of independent cases" in group["independence"]
    directions = {c["id"]: (c["metrics"]["precision"]["direction"], c["metrics"]["recall"]["direction"])
                  for c in group["components"]}
    assert directions == {"mixed": ("worse", "worse"), "positive": ("improved", "tied"),
                          "saturated": ("tied", "tied"), "shared": ("tied", "tied")}
    flags = group["indeterminacy_flags"]
    # The only precision gain comes from an unannotated norm leaving, with no annotated hit gained.
    assert flags["all_positive_delta_precision_from_zero_annotated_hit_delta"]
    assert flags["single_component_signal_recall"] and not flags["single_component_signal_precision"]
    assert not flags["fewer_than_two_valid_exposed_pairs"]
    assert group["by_theme"]["role"] == "descriptive only; no decision role"


# --- 2.3 -------------------------------------------------------------------------------


def test_unauthorized_report_scope_and_separate_exploratory_observations(monkeypatch):
    study, pairs = _primary()

    def forbidden(*args, **kwargs):
        pytest.fail("the Stage 2 report must not touch the network")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    report = stage2_report(study, pairs, complete=True)
    assert report["scope"].startswith("synthetic_offline_mechanism_only")
    assert "no inference about UNESP" in report["scope"]
    assert report["stage2_manifest"]["frame_status"] == "fixture_or_divergent"

    section = report.pop("exploratory_seen_observations")
    assert [row["id"] for row in section["rows"]] == ["O1", "O2", "O3", "O4"]
    assert "exploratory" in section["label"] and "never counted as confirmation" in section["label"]
    assert "8.764 normas" in section["rows"][0]["observation"]
    assert "66,9%" in section["rows"][1]["observation"]
    assert "42.720 arestas" in section["rows"][2]["observation"]
    assert "quarentena" in section["rows"][3]["source"]
    # Outside that section, no seen observation is repeated or used.
    rest = json.dumps(report, ensure_ascii=False)
    for row in section["rows"]:
        assert row["observation"] not in rest and f'"{row["id"]}"' not in rest
    for fragment in ("8.764", "66,9%", "42.720", "603 s"):
        assert fragment not in rest
    # The quarantined claim appears nowhere, including the exploratory section.
    everything = rest + json.dumps(section, ensure_ascii=False)
    assert not re.search(r"99[.,]5", everything) and "arestas inválidas" not in everything


def test_quarantined_claim_is_refused_if_it_reaches_the_report():
    study, pairs, _ = _b11()
    leaked = replace(study.queries[0], normalized_query="99,5% de arestas inválidas")
    study = replace(study, queries=(leaked, *study.queries[1:]))
    pairs = tuple(replay_pair(study.manifest, study.graph, query) for query in study.queries)
    with pytest.raises(ProtocolError, match="quarantined historical claim"):
        stage2_report(study, pairs, complete=True)


# --- 2.4 -------------------------------------------------------------------------------


def test_sign_flip_enumeration_is_exact_and_bounded_to_the_preregistered_range():
    one = Fraction(1)
    assert sign_flip_enumeration([one] * 11, tail="upper") == {
        "T_obs": one, "assignments": 2048,
        "p_bilateral": Fraction(2, 2048), "p_directional": Fraction(1, 2048)}
    assert sign_flip_enumeration([one] * 7, tail="upper")["p_bilateral"] == Fraction(2, 128)
    # Hand count for (1,1,1,1,1,1,-1): |sum| >= 5 needs 0, 1, 6 or 7 flips -> 16 of 128.
    mixed = sign_flip_enumeration([one] * 6 + [-one], tail="upper")
    assert mixed["T_obs"] == Fraction(5, 7)
    assert (mixed["p_bilateral"], mixed["p_directional"]) == (Fraction(1, 8), Fraction(1, 16))
    lower = sign_flip_enumeration([-one] * 6 + [one], tail="lower")
    assert (lower["p_bilateral"], lower["p_directional"]) == (Fraction(1, 8), Fraction(1, 16))
    assert sign_flip_enumeration([Fraction(0)] * 9, tail="lower")["p_bilateral"] == 1
    uneven = [Fraction(n, d) for n, d in ((1, 2), (1, 3), (-1, 7), (2, 5), (0, 1), (1, 1), (-3, 4), (1, 9))]
    for tail in ("upper", "lower"):
        result = sign_flip_enumeration(uneven, tail=tail)
        assert (result["p_bilateral"], result["p_directional"]) == _brute_force(uneven, tail)
    # Floors of the preregistration: 2/2^C, above alpha_Bonf exactly when C < 7.
    assert ALPHA_BONF == Fraction(1, 40)
    assert Fraction(2, 2 ** 6) > ALPHA_BONF >= Fraction(2, 2 ** 7)
    for size in (0, 6, 12):
        with pytest.raises(ProtocolError, match="7 <= C_val <= 11"):
            sign_flip_enumeration([one] * size, tail="upper")
    with pytest.raises(ProtocolError, match="tail"):
        sign_flip_enumeration([one] * 7, tail="two-sided")


def test_b11_nominal_cohort_controls_r2_b2_and_conditional_enumeration():
    study, pairs, ids = _b11()
    require_supplementary_design(parse_dataset(
        (HEADER + "\n".join(f"q,Res {n}/2024,legislacao,tema,true,{slot.name},"
                            f"{slot.theme or 'nenhum_controle'},{'sim' if slot.pilot else 'nao'}"
                            for n, slot in enumerate(study.cohort.slots, 1)) + "\n").encode()))
    # The stratified pilot (six Temas) feeds the unchanged gate and the complete replay.
    pilot = run_pilot(study)
    assert tuple(p.prepared.query.id for p in pilot) == tuple(ids[slot] for slot in B11_PILOT_SLOTS)
    assert describe(study, pilot)["pilot_gate"]["passed"]
    assert run_synthetic_complete(study, pilot, authorize_simulation=True) == pairs

    report = stage2_report(study, pairs, complete=True)
    json.dumps(report, allow_nan=False)
    section = report["supplementary_b11"]
    assert report["cohort_profile"] == "supplementary_b11"
    assert report["scope"].startswith("synthetic_offline_mechanism_only")

    # B-A = 0 exactly on the eight controls.
    controls = section["controls"]
    assert controls["checked"] == controls["slots"] == tuple(f"CTRL-0{i}" for i in range(1, 9))
    assert controls["violations"] == controls["unverifiable"] == ()
    assert report["procedural_control"]["status"] == "ok"
    assert section["frame_divergences"] == []

    components = section["components"]
    assert components["C_val"] == 11 and set(components["m_c"].values()) == {2}
    assert not components["partial_m_c_1"] and not components["discarded_empty"]
    assert not components["multitheme_fusions"]

    rule = section["r2_b2"]
    assert rule["satisfied"] and all(rule["conditions"].values())
    assert rule["h2a_reading"] == "prediction_satisfied"
    assert (rule["net_delta_annotated_hits"], rule["c_hit_pos"], rule["c_hit_neg"]) == (22, 11, 0)
    assert "not a significance test" in rule["role"]

    inference = section["inference"]
    assert inference["regime"] == "sign_flip_enumeration" and inference["assignments"] == 2048
    assert inference["p_floor"]["exact"] == "1/1024" and inference["alpha_bonf"]["exact"] == "1/40"
    assert inference["reference_null"].startswith("H0_inv")
    assert set(inference["contrasts"]) == {"H2a", "H2b"}
    h2a, h2b = inference["contrasts"]["H2a"], inference["contrasts"]["H2b"]
    assert "annotated hits" in h2a["statistic"] and "recall" in h2b["statistic"]
    assert h2a["p_bilateral"]["exact"] == "1/1024" and h2a["p_directional"]["exact"] == "1/2048"
    assert h2b["p_bilateral"]["exact"] == "1/1024" and h2b["p_directional"]["exact"] == "1/1"
    assert (h2a["p_directional"]["tail"], h2b["p_directional"]["tail"]) == ("upper", "lower")
    # Delta P stays descriptive: no p-value is attached to it anywhere.
    assert inference["delta_precision_role"].startswith("descriptive only")
    for component in report["exposed_group"]["components"]:
        assert set(component["metrics"]["precision"]) == {"counts", "direction", "mean_delta"}

    # Without a declared judgment the mandatory fallback applies to every p-value.
    assert inference["h0_inv"]["status"] == "fallback_descriptive_sensitivity"
    for contrast in (h2a, h2b):
        assert contrast["at_or_below_alpha_bonf"] is None
        for p in (contrast["p_bilateral"], contrast["p_directional"]):
            assert p["reference_null"] == "H0_inv"
            assert p["role"].startswith("descriptive sensitivity analysis only")
            assert "no formal statement of statistical significance" in p["role"]
    declarations = " ".join(section["declarations"])
    for required in ("neither symmetry nor joint invariance", "pools may overlap",
                     "unverified external estimates", "not an established calibration",
                     "restricted to its simulated synthetic generator"):
        assert required in declarations
    # No Monte Carlo figure of sections 8.1/8.3/8.4 is carried as calibration.
    text = json.dumps(section, ensure_ascii=False)
    assert not re.search(r"\d+[.,]\d+\s*%|Monte Carlo|20261128|5\.000", text)

    # A declared, justified judgment makes the reading explicitly conditional on H0_inv.
    declared = stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)["supplementary_b11"]["inference"]
    assert declared["h0_inv"]["status"] == "declared_justifiable"
    assert declared["h0_inv"]["judgment"]["responsible"] == "fixture reviewer"
    for contrast in declared["contrasts"].values():
        assert contrast["at_or_below_alpha_bonf"] is True
        assert contrast["p_bilateral"]["role"] == "conditional on H0_inv"
        assert contrast["p_directional"]["role"] == "conditional on H0_inv"
    # A judgment that H0_inv is not justifiable is the same fallback, with its rationale kept.
    refused = stage2_report(
        study, pairs, complete=True, h0_inv=H0InvJudgment(False, "shared displacing norms", "reviewer"),
    )["supplementary_b11"]["inference"]
    assert refused["h0_inv"]["status"] == "fallback_descriptive_sensitivity"
    assert refused["h0_inv"]["judgment"]["rationale"] == "shared displacing norms"
    assert refused["contrasts"]["H2a"]["at_or_below_alpha_bonf"] is None
    with pytest.raises(ProtocolError, match="rationale"):
        H0InvJudgment(True, " ", "reviewer")
    with pytest.raises(ProtocolError, match="H0InvJudgment required"):
        stage2_report(study, pairs, complete=True, h0_inv=True)


def test_b11_mixed_components_match_an_independent_enumeration():
    themes = dict(zip(B11_THEMES, ["gain"] * 6 + ["loss"] * 2 + ["tie"] * 2 + ["half"]))
    study, pairs, _ = _b11(themes)
    report = stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)
    section = report["supplementary_b11"]
    means = {"gain": Fraction(1), "loss": Fraction(-1), "tie": Fraction(0), "half": Fraction(1, 2)}
    expected = [means[themes[theme]] for theme in sorted(B11_THEMES)]
    by_component = {c["id"]: c for c in report["exposed_group"]["components"]}
    assert [Fraction(by_component[t]["mean_delta_annotated_hits"]["exact"]) for t in sorted(B11_THEMES)] == expected
    for name, tail in (("H2a", "upper"), ("H2b", "lower")):
        contrast = section["inference"]["contrasts"][name]
        two_sided, one_sided = _brute_force(expected, tail)
        assert Fraction(contrast["p_bilateral"]["exact"]) == two_sided
        assert Fraction(contrast["p_directional"]["exact"]) == one_sided
        assert Fraction(contrast["T_obs"]["exact"]) == sum(expected) / 11 == Fraction(9, 22)
        assert contrast["at_or_below_alpha_bonf"] is (two_sided <= Fraction(1, 40))
        asymmetry = contrast["asymmetry_of_component_means"]
        assert (asymmetry["positive"], asymmetry["negative"], asymmetry["zero"]) == (7, 2, 2)
        assert asymmetry["moment_skewness"] < 0
    rule = section["r2_b2"]
    assert (rule["net_delta_annotated_hits"], rule["c_hit_pos"], rule["c_hit_neg"]) == (9, 7, 2)
    assert rule["satisfied"]
    directions = {c["id"]: c["metrics"]["recall"]["direction"] for c in by_component.values()}
    assert directions["pesquisa"] == "improved" and directions["licenciatura"] == "worse"
    assert directions["diretrizes"] == "tied" and directions["atestado"] == "improved"


def test_b11_partial_components_stay_without_imputation_and_failures_are_not_zero():
    # The two 2025 norms leave by reference_not_in_catalog; one pair fails upstream.
    study, pairs, ids = _b11(missing=("CRE-02", "DIR-02"), failing=("BOL-02",))
    report = stage2_report(study, pairs, complete=True)
    section = report["supplementary_b11"]
    components = section["components"]
    assert components["C_val"] == 11 and not components["discarded_empty"]
    assert components["partial_m_c_1"] == ("bolsa", "credenciamento", "diretrizes")
    assert {d["target_theme"]: d["lost"] for d in components["design_losses"]} == {
        "credenciamento": [{"slot": "CRE-02", "reason": "reference_not_in_catalog"}],
        "bolsa": [{"slot": "BOL-02", "reason": "failed"}],
        "diretrizes": [{"slot": "DIR-02", "reason": "reference_not_in_catalog"}],
    }
    by_component = {c["id"]: c for c in report["exposed_group"]["components"]}
    # The partial component keeps the delta of its remaining question, with weight 1/C_val.
    assert by_component["credenciamento"]["question_ids"] == (ids["CRE-01"],)
    assert by_component["credenciamento"]["mean_delta_annotated_hits"]["exact"] == "1/1"
    assert report["exposed_group"]["valid_exposed_pairs"] == 19
    assert report["paired_report"]["primary"]["by_exposure"]["unknown"]["failed_pairs"] == 0
    assert report["paired_report"]["primary"]["total"]["failed_pairs"] == 1
    inference = section["inference"]
    assert inference["regime"] == "sign_flip_enumeration" and inference["assignments"] == 2048
    assert inference["contrasts"]["H2a"]["T_obs"]["exact"] == "1/1"
    assert section["frame_divergences"] == []


def test_b11_empty_components_are_dropped_without_padding():
    study, pairs, _ = _b11(missing=("CRE-01", "CRE-02"))
    section = stage2_report(study, pairs, complete=True)["supplementary_b11"]
    components = section["components"]
    assert components["C_val"] == 10 and "credenciamento" not in components["m_c"]
    assert [d["target_theme"] for d in components["discarded_empty"]] == ["credenciamento"]
    assert components["discarded_empty"][0]["valid_exposed"] == 0
    inference = section["inference"]
    assert inference["assignments"] == 1024 and inference["p_floor"]["exact"] == "1/512"
    assert inference["contrasts"]["H2a"]["p_bilateral"]["exact"] == "1/512"


def test_b11_multitheme_question_merges_components_and_counts_once():
    # PES-01 also routes through "normas": E(q) = {normas, pesquisa}, over all direct:tema routes.
    themes = {"pesquisa": "gain", "normas": "loss"}
    study, pairs, ids = _b11(themes, extra_entities={"PES-01": ("normas",)})
    report = stage2_report(study, pairs, complete=True)
    group, section = report["exposed_group"], report["supplementary_b11"]
    question = next(q for q in group["questions"] if q["id"] == ids["PES-01"])
    assert question["exposure_themes"] == ("normas", "pesquisa") and question["multitheme"]
    assert question["component"] == "normas"  # smallest Tema ID of the merged component
    assert (group["component_count"], group["distinct_themes"], group["multitheme_questions"]) == (10, 11, 1)
    merged = next(c for c in group["components"] if c["id"] == "normas")
    assert merged["themes"] == ("normas", "pesquisa") and merged["m_c"] == 4
    assert merged["question_ids"].count(ids["PES-01"]) == 1
    assert sum(c["m_c"] for c in group["components"]) == group["valid_exposed_pairs"] == 22
    # Two questions improve and two get worse: the component is mixed, none is reclassified.
    assert merged["metrics"]["precision"]["counts"] == {"improved": 2, "tied": 0, "worse": 2}
    assert merged["metrics"]["precision"]["direction"] == "mixed"
    # The descriptive table repeats the multitheme question under each of its Temas.
    table = group["by_theme"]["themes"]
    assert {"id": ids["PES-01"], "multitheme": True} in table["normas"]
    assert {"id": ids["PES-01"], "multitheme": True} in table["pesquisa"]
    components = section["components"]
    assert components["C_val"] == 10 and components["m_c"]["normas"] == 4
    assert components["multitheme_fusions"] == [{"component": "normas", "themes": ("normas", "pesquisa")}]
    assert section["frame_divergences"] == [{"slot": "PES-01", "kind": "isolation_broken_multitheme"}]
    assert section["inference"]["assignments"] == 1024


@pytest.mark.parametrize(("kept", "regime"), [(7, "sign_flip_enumeration"),
                                              (6, "fail_closed_descriptive_only")])
def test_b11_fails_closed_without_p_values_below_seven_components(kept, regime):
    dropped = tuple(f"{theme[:3].upper()}-0{j}" for theme in B11_THEMES[kept:] for j in (1, 2))
    study, pairs, _ = _b11(missing=dropped)
    section = stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)["supplementary_b11"]
    inference = section["inference"]
    assert (section["components"]["C_val"], inference["regime"]) == (kept, regime)
    assert len(section["components"]["discarded_empty"]) == 11 - kept
    if kept == 7:
        assert inference["assignments"] == 128 and inference["p_floor"]["exact"] == "1/64"
        assert inference["contrasts"]["H2a"]["at_or_below_alpha_bonf"] is True
        return
    assert "insufficient valid components (C_val < 7)" in inference["outcome"]
    assert "contrasts" not in inference and "assignments" not in inference
    assert not [key for key in _keys(inference) if re.search(r"^p_|^T_obs$", key)]
    # The cohort falls back to the descriptive report, keeping R2_B2 and component counts.
    assert section["r2_b2"]["satisfied"] and section["r2_b2"]["c_hit_pos"] == 6
    assert section["coupling_diagnostic"]["overlapping_pair_fraction"]["any_pool"]["pairs"] == 15


def test_b11_more_than_eleven_components_blocks_until_a_deviation_is_registered():
    study, pairs, _ = _b11(themes=(*B11_THEMES, "extra"))
    section = stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)["supplementary_b11"]
    inference = section["inference"]
    assert section["components"]["C_val"] == 12
    assert inference["regime"] == "blocked_pending_deviation"
    assert "C_val > 11" in inference["reasons"][0] and "section 7" in inference["note"]
    assert not [key for key in _keys(inference) if re.search(r"^p_|^T_obs$|^contrasts$", key)]
    # The descriptive rule and the coupling diagnostic are still reported.
    assert section["r2_b2"]["c_hit_pos"] == 12
    assert section["coupling_diagnostic"]["overlapping_pair_fraction"]["any_pool"]["pairs"] == 66


def test_b11_control_observed_as_exposed_blocks_the_inferential_reading():
    study, pairs, ids = _b11(control_theme="pesquisa")
    report = stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)
    section = report["supplementary_b11"]
    assert {"slot": "CTRL-01", "kind": "control_observed_exposed"} in section["frame_divergences"]
    # B-A = 0 is still required from the control, whatever its observed exposure.
    assert ids["CTRL-01"] in report["procedural_control"]["checked_ids"]
    assert report["procedural_control"]["status"] == "protocol_error"
    assert section["controls"]["violations"] == ("CTRL-01",)
    assert section["inference"] == {"regime": "not_interpreted_protocol_error"}
    assert section["r2_b2"] is None and report["exposed_group"] is None


def test_b11_exposed_control_with_zero_delta_still_blocks_until_a_deviation():
    # The control reaches a Tema whose indirect path changes nothing: B-A = 0 holds, yet the
    # frame no longer matches the preregistered "eight unexposed controls".
    study, pairs, ids = _b11({"pesquisa": "tie"}, control_theme="pesquisa")
    report = stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)
    section = report["supplementary_b11"]
    assert report["procedural_control"]["status"] == "ok"
    assert ids["CTRL-01"] in report["procedural_control"]["checked_ids"]
    assert section["frame_divergences"] == [{"slot": "CTRL-01", "kind": "control_observed_exposed"}]
    inference = section["inference"]
    assert inference["regime"] == "blocked_pending_deviation"
    assert inference["reasons"] == ("CTRL-01: control observed as exposed",)
    assert not [key for key in _keys(inference) if re.search(r"^p_|^T_obs$|^contrasts$", key)]


def test_b11_adulterated_control_is_a_protocol_error_and_nothing_is_interpreted(monkeypatch):
    study, pairs, ids = _b11()
    tampered = describe(study, pairs, complete=True)
    row = next(row for row in tampered["queries"] if row["id"] == ids["CTRL-03"])
    row["B"]["matched"] = 0
    monkeypatch.setattr(structural_stage2, "describe", lambda *args, **kwargs: copy.deepcopy(tampered))
    report = stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)
    section = report["supplementary_b11"]
    assert report["interpretation"] == "blocked_protocol_error"
    assert section["controls"]["violations"] == ("CTRL-03",)
    assert section["inference"] == {"regime": "not_interpreted_protocol_error"}
    assert section["r2_b2"] is None and section["coupling_diagnostic"] is None


def test_b11_excluded_control_is_unverifiable_not_a_pass():
    study, pairs, ids = _b11()
    base = describe(study, pairs, complete=True)
    for row in base["queries"]:
        if row["id"] == ids["CTRL-02"]:
            row["status"] = "failed"
    control = procedural_control(base, (ids["CTRL-01"], ids["CTRL-02"]))
    assert control["unverifiable_control_ids"] == (ids["CTRL-02"],)
    assert ids["CTRL-02"] not in control["checked_ids"] and control["status"] == "ok"


def test_b11_r2_b2_keeps_h2a_indeterminate_under_the_incomplete_answer_key_artifact():
    # Every precision gain comes from an unannotated norm leaving: no annotated hit is gained.
    study, pairs, _ = _b11({theme: "artifact" for theme in B11_THEMES})
    report = stage2_report(study, pairs, complete=True, h0_inv=JUSTIFIED)
    rule = report["supplementary_b11"]["r2_b2"]
    assert rule["mean_delta_precision"] > 0 and rule["precision_counts"]["improved"] == 22
    assert rule["conditions"] == {
        "mean_delta_precision_ge_0": True, "improved_ge_worse": True,
        "net_delta_annotated_hits_gt_0": False, "c_hit_pos_ge_2": False,
        "c_hit_pos_gt_c_hit_neg": False,
    }
    assert not rule["satisfied"]
    assert rule["h2a_reading"] == "indeterminate_mean_delta_precision_positive_without_r2_b2"
    assert report["exposed_group"]["indeterminacy_flags"][
        "all_positive_delta_precision_from_zero_annotated_hit_delta"]
    # The H2a contrast uses annotated hits, so the artefact does not move it at all.
    h2a = report["supplementary_b11"]["inference"]["contrasts"]["H2a"]
    assert h2a["T_obs"]["exact"] == "0/1" and h2a["p_bilateral"]["exact"] == "1/1"
    assert h2a["at_or_below_alpha_bonf"] is False


def test_b11_single_component_signal_and_incompatible_outcome():
    single = {theme: "tie" for theme in B11_THEMES} | {"pesquisa": "gain"}
    study, pairs, _ = _b11(single)
    report = stage2_report(study, pairs, complete=True)
    rule = report["supplementary_b11"]["r2_b2"]
    assert rule["conditions"]["net_delta_annotated_hits_gt_0"] and not rule["conditions"]["c_hit_pos_ge_2"]
    assert rule["h2a_reading"] == "indeterminate_mean_delta_precision_positive_without_r2_b2"
    flags = report["exposed_group"]["indeterminacy_flags"]
    assert flags["single_component_signal_precision"] and flags["single_component_signal_recall"]

    study, pairs, _ = _b11({theme: "loss" for theme in B11_THEMES})
    rule = stage2_report(study, pairs, complete=True)["supplementary_b11"]["r2_b2"]
    assert rule["h2a_reading"] == "prediction_not_satisfied" and not rule["satisfied"]
    assert rule["incompatible_conditions"] == {
        "mean_delta_precision_lt_0_and_worse_gt_improved": True,
        "net_delta_annotated_hits_lt_0_and_c_hit_neg_gt_c_hit_pos": True,
    }

    study, pairs, _ = _b11({theme: "tie" for theme in B11_THEMES})
    flags = stage2_report(study, pairs, complete=True)["exposed_group"]["indeterminacy_flags"]
    assert flags["all_pairs_tied_precision"] and flags["all_pairs_tied_recall"]
    assert not flags["single_component_signal_precision"]


def test_b11_coupling_diagnostic_reports_pool_overlap_without_consulting_metrics():
    study, pairs, _ = _b11(shared=("pesquisa", "normas"))
    report = stage2_report(study, pairs, complete=True)
    diagnostic = report["supplementary_b11"]["coupling_diagnostic"]
    assert diagnostic["computed_without_metrics"]
    fractions = diagnostic["overlapping_pair_fraction"]
    assert fractions["top50_A"] == {"overlapping_pairs": 1, "pairs": 55,
                                   "fraction": {"exact": "1/55", "value": 1 / 55}}
    # The shared norm is indirect only: it never enters B, and falls outside A's top-5.
    assert fractions["top50_B"]["overlapping_pairs"] == fractions["top5_A"]["overlapping_pairs"] == 0
    assert fractions["any_pool"]["fraction"]["exact"] == "1/55"
    pair = next(p for p in diagnostic["pairs"] if p["components"] == ("normas", "pesquisa"))
    assert pair["shared_norms"]["top50_A"] == ("zz-shared",) and pair["overlap_any_pool"]
    # |A∩B| / |A∪B|: one shared norm over 7 + 7 + 1 distinct top-50 norms.
    assert pair["jaccard"]["top50_A"]["exact"] == "1/15" and pair["jaccard"]["top5_B"]["exact"] == "0/1"
    assert sum(p["overlap_any_pool"] for p in diagnostic["pairs"]) == 1

    # The diagnostic depends on retrieval outputs only: another answer key leaves it unchanged.
    swapped = _b11(shared=("pesquisa", "normas"), missing=("ATE-02",))
    other = stage2_report(swapped[0], swapped[1], complete=True)["supplementary_b11"]["coupling_diagnostic"]
    assert other["overlapping_pair_fraction"] == fractions
    # The code does not decide H0_inv from the overlap: the fallback holds until a judgment is declared.
    assert report["supplementary_b11"]["inference"]["h0_inv"]["status"] == "fallback_descriptive_sensitivity"
    assert "no numeric threshold" in report["supplementary_b11"]["inference"]["h0_inv"]["note"]
