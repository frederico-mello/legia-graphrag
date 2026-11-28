"""Stage 2 (RQ2/MOD-02) reading of the paired report, as preregistered.

Everything here is layered on the JSON-ready output of ``structural_study.describe``:
ranking, cut-offs, scores and group aggregation stay in the existing harness. The
normative source is ``preregistration.md`` of the change
``stage2-controlled-retrieval-ablation`` (sections 4 to 7); no threshold is defined here.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
from statistics import median
from typing import Sequence

from .structural_inputs import (
    ARMS,
    B11_SHA256,
    CSV_SHA256,
    Cohort,
    Manifest,
    ProtocolError,
    load_supplementary_dataset,
    preregistration_path,
    require_preregistration,
)
from .structural_retrieval import INDIRECT, Pair
from .structural_study import Study, describe

SCOPE = "synthetic_offline_mechanism_only"
METRICS = ("precision", "recall")
ALPHA_BONF = Fraction(1, 40)  # 0.05 / 2 primary contrasts, two-sided
C_VAL_MIN, C_VAL_MAX = 7, 11
POOLS = ("top50_A", "top50_B", "top5_A", "top5_B")

# Literal protocol values of the archived D1–D5 design, independent of code defaults.
_FROZEN = {
    "alpha": 0.6, "beta": 0.4, "top_k": 5, "theme_limit": 50,
    "theme_order": "canonical_norm_id,stable_theme_key;before_limit;no_origin_priority",
    "arms": ARMS,
}
_FRAMES = {"primary": (CSV_SHA256, 54), "supplementary_b11": (B11_SHA256, 30)}
_PILOT_RULES = {
    "primary": "up to the first 6 eligible thematic questions in CSV order",
    "supplementary_b11": "preregistered stratified slots, one per Tema, never replaced",
}
_OBSERVATION = re.compile(r"^\| (O[1-4]) \| (.+) \| ([^|]+) \|$", re.MULTILINE)
_QUARANTINED = re.compile(r"99[.,]5\s*%")

_ESTIMAND = {
    "definition": ("mean over valid questions of B-A in precision and in recall of the "
                   "annotated canonical norms in the 5 final chunks, on the frozen snapshot"),
    "validity": ("holds only for this system and this protocol (experimental route, common "
                 "ordering before LIMIT 50, alpha=0.6/beta=0.4, k=5); reported per cohort"),
    "breakdowns": "total, exposed/unexposed, type (tema, artigo, demais), pilot apart, without pilot",
}
_INDEPENDENCE = (
    "questions of the same Tema share the same indirect tema-artigo pairs, so exposed questions "
    "are not independent cases; the number of thematic components is the declared estimate of "
    "the effective number of independent cases"
)
_H0_INV = ("H0_inv: joint invariance of the component mean deltas to independent sign flips, "
           "(d_1..d_C) =d (s_1 d_1..s_C d_C) for every s in {-1,+1}^C")
_DECLARATIONS = (
    "arms A and B are deterministic algorithms over a fixed corpus and the questions were chosen "
    "deliberately; no random assignment makes A<->B swaps equiprobable by design",
    "zero mean of a component delta implies neither symmetry nor joint invariance to sign flips",
    "candidate pools may overlap across components even when E(q) and the annotated norms are disjoint",
    "the enumeration is computationally exact under H0_inv only; it is not an unconditional "
    "level-controlled test of a zero mean effect nor population inference about UNESP",
    "the pre-data calibration of preregistration section 8.4 consists of unverified external "
    "estimates, is not an established calibration and is restricted to its simulated synthetic generator",
)


@dataclass(frozen=True)
class H0InvJudgment:
    """Declared reading of the coupling diagnostic; the preregistration fixes no numeric threshold."""

    justifiable: bool
    rationale: str
    responsible: str

    def __post_init__(self):
        if not self.rationale.strip() or not self.responsible.strip():
            raise ProtocolError("an H0_inv judgment needs a rationale and a responsible person")


def stage2_manifest(manifest: Manifest, cohort: Cohort) -> dict:
    """What the Stage 2 manifest fixes, with each divergence from the frozen protocol."""
    answer_key, frame = _FRAMES[cohort.profile]
    divergences = [name for name, value in _FROZEN.items() if getattr(manifest, name) != value]
    if cohort.dataset_sha256 != answer_key:
        divergences.append("answer_key_sha256")
    if len(cohort.rows) != frame:
        divergences.append("legislative_frame")
    if cohort.slots and cohort.slots != load_supplementary_dataset().slots:
        divergences.append("supplementary_slots")
    try:
        cohort.validate()
    except ProtocolError:
        divergences.append("pilot_ids_or_cohort_rows")
    try:
        require_preregistration(manifest)
    except ProtocolError:
        divergences.append("preregistration_sha256")
    return {
        "protocol": manifest.protocol, "arms": manifest.arms,
        "alpha": manifest.alpha, "beta": manifest.beta, "top_k": manifest.top_k,
        "theme_limit": manifest.theme_limit, "theme_order": manifest.theme_order,
        "preregistration_sha256": manifest.preregistration_sha256,
        "cohort_profile": cohort.profile,
        "answer_key_sha256": cohort.dataset_sha256,
        "legislative_frame": len(cohort.rows),
        "pilot_rule": _PILOT_RULES[cohort.profile],
        "pilot_ids": cohort.pilot_ids,
        "frame_status": "frozen_cohort" if not divergences else "fixture_or_divergent",
        "frozen_divergences": tuple(divergences),
    }


def require_stage2_frozen(manifest: Manifest, cohort: Cohort) -> dict:
    """Gate for any execution on the frozen cohorts; there is no in-code override."""
    record = stage2_manifest(manifest, cohort)
    if record["frozen_divergences"]:
        raise ProtocolError(
            "stage 2 manifest diverges from the frozen protocol ("
            + ", ".join(record["frozen_divergences"])
            + "); execution is blocked until a deviation row is registered in preregistration section 7"
        )
    return record


def seen_observations(manifest: Manifest, path: Path | None = None) -> tuple[dict, ...]:
    """O1–O4 exactly as frozen in section 2 of the hash-verified preregistration."""
    path = path or preregistration_path()
    require_preregistration(manifest, path)
    section = path.read_text(encoding="utf-8").split("\n## 2. ", 1)[-1].split("\n## ", 1)[0]
    rows = tuple({"id": id_, "observation": text, "source": source.strip()}
                 for id_, text, source in _OBSERVATION.findall(section))
    if tuple(row["id"] for row in rows) != ("O1", "O2", "O3", "O4"):
        raise ProtocolError("preregistration section 2 does not list O1-O4")
    return rows


def _q(value: Fraction) -> dict:
    return {"exact": f"{value.numerator}/{value.denominator}", "value": float(value)}


def _exact(row: dict) -> dict[str, Fraction]:
    """B-A in exact fractions, rebuilt from the integer counts that ``describe`` reports."""
    a, b = row["A"], row["B"]

    def ratio(side, denominator):
        return Fraction(side["matched"], side[denominator] or 1)

    return {
        "precision": ratio(b, "retrieved_denominator") - ratio(a, "retrieved_denominator"),
        "recall": ratio(b, "expected_denominator") - ratio(a, "expected_denominator"),
        "hits": Fraction(b["matched"] - a["matched"]),
        "unannotated": Fraction(len(b["unannotated"]) - len(a["unannotated"])),
    }


def procedural_control(report: dict, control_ids: tuple[str, ...] = ()) -> dict:
    """B-A must be exactly zero on every unexposed question and on every listed control."""
    checked, violations = [], []
    for row in report["queries"]:
        if row["status"] != "valid" or not (row["exposed"] is False or row["id"] in control_ids):
            continue
        delta = _exact(row)
        checked.append(row["id"])
        if (any(delta[metric] for metric in METRICS)
                or any(row["sign"][metric] != "tied" or row["delta_B_minus_A"][metric] != 0
                       for metric in METRICS)):
            violations.append({"id": row["id"], "exposed": row["exposed"],
                               **{f"delta_{metric}": _q(delta[metric]) for metric in METRICS}})
    statuses = {row["id"]: row["status"] for row in report["queries"]}
    return {
        "rule": "B-A == 0 exactly (exact fractions) in precision and recall on unexposed questions",
        "status": ("protocol_error" if violations else "ok" if checked
                   else "no_valid_unexposed_pair"),
        "checked_ids": tuple(checked),
        "violations": violations,
        "unverifiable_control_ids": tuple(id_ for id_ in control_ids if statuses.get(id_) != "valid"),
        "on_violation": ("protocol error: the round is not interpreted as an effect; register the "
                         "case in preregistration section 7 with date, reason and responsible"),
    }


def _exposure_themes(row: dict) -> tuple[str, ...]:
    """E(q): Temas with indirect pairs in arm A before LIMIT 50, over all direct:tema routes."""
    return tuple(sorted({
        event["theme"] for event in row["arms"]["A"]["trace"]
        if event["stage"] == "theme_raw" and INDIRECT.intersection(event["origins"])
    }))


def _pools(row: dict) -> dict[str, frozenset]:
    """Candidate pools of one question; uses retrieval outputs only, never the answer key."""
    pools = {}
    for arm in "AB":
        side = row["arms"][arm]
        pools[f"top50_{arm}"] = frozenset(
            event["norm"] for event in side["trace"]
            if event["stage"] == "theme_limit" and not event["reason"])
        pools[f"top5_{arm}"] = frozenset(item["chunk"]["norm"] for item in side["top_chunks"])
    return pools


def _direction(counts: dict) -> str:
    if counts["improved"] != counts["worse"]:
        return "improved" if counts["improved"] > counts["worse"] else "worse"
    return "mixed" if counts["improved"] else "tied"


def _components(questions: list[dict]) -> list[dict]:
    """Connected components of valid exposed questions linked by a shared exposure Tema."""
    groups: list[tuple[set, list]] = []
    for question in questions:
        themes, members, disjoint = set(question["themes"]), [question], []
        for other_themes, other_members in groups:
            if other_themes & themes:
                themes |= other_themes
                members = other_members + members
            else:
                disjoint.append((other_themes, other_members))
        groups = [*disjoint, (themes, members)]
    order = {question["id"]: i for i, question in enumerate(questions)}
    components = []
    for themes, members in sorted(groups, key=lambda group: min(group[0])):
        members = sorted(members, key=lambda question: order[question["id"]])
        for member in members:
            member["component"] = min(themes)
        components.append({"id": min(themes), "themes": tuple(sorted(themes)), "members": members})
    return components


def _component_report(component: dict) -> dict:
    members = component["members"]
    metrics = {}
    for metric in METRICS:
        signs = Counter(member["sign"][metric] for member in members)
        counts = {sign: signs[sign] for sign in ("improved", "tied", "worse")}
        metrics[metric] = {
            "counts": counts, "direction": _direction(counts),
            "mean_delta": _q(sum(member["delta"][metric] for member in members) / len(members)),
        }
    return {
        "id": component["id"], "themes": component["themes"],
        "question_ids": tuple(member["id"] for member in members),
        "m_c": len(members),
        "multitheme_fusion": len(component["themes"]) > 1,
        "metrics": metrics,
        "net_delta_annotated_hits": int(sum(member["delta"]["hits"] for member in members)),
        "mean_delta_annotated_hits": _q(
            sum(member["delta"]["hits"] for member in members) / len(members)),
    }


def _exposed(report: dict) -> tuple[list[dict], list[dict]]:
    questions = []
    for row in report["queries"]:
        if row["status"] != "valid" or row["exposed"] is not True:
            continue
        themes = _exposure_themes(row)
        if not themes:
            raise ProtocolError(f"exposed question without exposure Tema: {row['id']}")
        questions.append({"id": row["id"], "themes": themes, "delta": _exact(row),
                          "sign": row["sign"], "pools": _pools(row)})
    return questions, _components(questions)


def _exposed_group(questions: list[dict], components: list[dict]) -> dict:
    flags = {
        "fewer_than_two_valid_exposed_pairs": len(questions) < 2,
        # A precision gain made only of unannotated norms leaving may be an artefact
        # of the incomplete answer key ("unannotated" is not "irrelevant").
        "all_positive_delta_precision_from_zero_annotated_hit_delta": (
            any(q["delta"]["precision"] > 0 for q in questions)
            and all(not q["delta"]["hits"] for q in questions if q["delta"]["precision"] > 0)),
    }
    for metric in METRICS:
        moved = {q["component"] for q in questions if q["delta"][metric]}
        flags[f"all_pairs_tied_{metric}"] = bool(questions) and not moved
        flags[f"single_component_signal_{metric}"] = len(moved) == 1
    themes = sorted({theme for q in questions for theme in q["themes"]})
    return {
        "valid_exposed_pairs": len(questions),
        "questions": [{
            "id": q["id"], "exposure_themes": q["themes"], "multitheme": len(q["themes"]) > 1,
            "component": q["component"],
            "delta_precision": _q(q["delta"]["precision"]),
            "delta_recall": _q(q["delta"]["recall"]),
            "delta_annotated_hits": int(q["delta"]["hits"]),
            "delta_unannotated": int(q["delta"]["unannotated"]),
        } for q in questions],
        "components": [_component_report(component) for component in components],
        "component_count": len(components),
        "distinct_themes": len(themes),
        "multitheme_questions": sum(len(q["themes"]) > 1 for q in questions),
        "independence": _INDEPENDENCE,
        "by_theme": {
            "role": "descriptive only; no decision role",
            "themes": {theme: [{"id": q["id"], "multitheme": len(q["themes"]) > 1}
                               for q in questions if theme in q["themes"]] for theme in themes},
        },
        "indeterminacy_flags": flags,
    }


def coupling_diagnostic(components: list[dict]) -> dict:
    """Overlap of candidate pools between distinct components; consults no metric."""
    pools = {
        component["id"]: {kind: frozenset().union(*(m["pools"][kind] for m in component["members"]))
                          for kind in POOLS}
        for component in components
    }
    pairs = []
    for a, b in combinations(pools, 2):
        shared = {kind: pools[a][kind] & pools[b][kind] for kind in POOLS}
        pairs.append({
            "components": (a, b),
            "shared_norms": {kind: tuple(sorted(shared[kind])) for kind in POOLS},
            "jaccard": {kind: _q(Fraction(len(shared[kind]), len(pools[a][kind] | pools[b][kind])))
                        if pools[a][kind] | pools[b][kind] else None for kind in POOLS},
            "overlap_any_pool": any(shared.values()),
        })

    def fraction(count):
        return {"overlapping_pairs": count, "pairs": len(pairs),
                "fraction": _q(Fraction(count, len(pairs))) if pairs else None}

    return {
        "computed_without_metrics": True,
        "pools": "top-50 thematic candidates and top-5 final norms, arms A and B",
        "overlapping_pair_fraction": {
            **{kind: fraction(sum(bool(pair["shared_norms"][kind]) for pair in pairs))
               for kind in POOLS},
            "any_pool": fraction(sum(pair["overlap_any_pool"] for pair in pairs)),
        },
        "pairs": pairs,
    }


def _asymmetry(means: list[Fraction]) -> dict:
    """Descriptive look at the observed component means; no test and no threshold."""
    center = sum(means) / len(means)
    m2 = sum((mean - center) ** 2 for mean in means) / len(means)
    m3 = sum((mean - center) ** 3 for mean in means) / len(means)
    return {
        "component_means": [_q(mean) for mean in sorted(means)],
        "positive": sum(mean > 0 for mean in means), "negative": sum(mean < 0 for mean in means),
        "zero": sum(not mean for mean in means),
        "mean": _q(center), "median": _q(Fraction(median(means))),
        "moment_skewness": float(m3) / float(m2) ** 1.5 if m2 else None,
    }


def sign_flip_enumeration(means: Sequence[Fraction], *, tail: str) -> dict[str, Fraction | int]:
    """All 2^C sign assignments of the component means, in exact arithmetic and with no seed."""
    if tail not in ("upper", "lower"):
        raise ProtocolError("directional tail must be 'upper' (H2a) or 'lower' (H2b)")
    c = len(means)
    if not C_VAL_MIN <= c <= C_VAL_MAX:
        raise ProtocolError("sign enumeration is preregistered only for 7 <= C_val <= 11")
    observed = sum(means)  # C * T_obs; the common 1/C factor does not change any comparison
    two_sided = one_sided = 0
    for signs in product((1, -1), repeat=c):
        null = sum(sign * mean for sign, mean in zip(signs, means))
        two_sided += abs(null) >= abs(observed)
        one_sided += null >= observed if tail == "upper" else null <= observed
    return {"T_obs": Fraction(observed, c), "assignments": 2 ** c,
            "p_bilateral": Fraction(two_sided, 2 ** c), "p_directional": Fraction(one_sided, 2 ** c)}


def _inference(components: list[dict], blocked: list[str], judgment: H0InvJudgment | None) -> dict:
    c_val = len(components)
    result = {
        "cohort": "supplementary B-11 only; the primary cohort carries no p-value",
        "C_val": c_val, "alpha_bonf": _q(ALPHA_BONF),
        "primary_contrasts": {"H2a": "delta of annotated hits |R∩G| (B-A), component means",
                              "H2b": "delta of recall (B-A), component means"},
        "delta_precision_role": "descriptive only, per question and per component",
    }
    if c_val > C_VAL_MAX:
        blocked = [*blocked, "C_val > 11 is outside the audited frame of the 11 reachable Temas"]
    if blocked:
        return {**result, "regime": "blocked_pending_deviation", "reasons": tuple(blocked),
                "note": "no enumeration; register a deviation in preregistration section 7 first"}
    if c_val < C_VAL_MIN:
        return {**result, "regime": "fail_closed_descriptive_only",
                "outcome": "indeterminate: insufficient valid components (C_val < 7)",
                "note": "the two-sided floor 2 / 2^C_val is at least 2/64, above alpha_Bonf; "
                        "no enumeration is run and nothing beyond the descriptive report is emitted"}
    justified = judgment is not None and judgment.justifiable
    role = ("conditional on H0_inv" if justified
            else "descriptive sensitivity analysis only (enumerated under H0_inv, which is not "
                 "established as justifiable); no formal statement of statistical significance")
    contrasts = {}
    for name, key, tail in (("H2a", "hits", "upper"), ("H2b", "recall", "lower")):
        means = [sum(m["delta"][key] for m in c["members"]) / len(c["members"]) for c in components]
        test = sign_flip_enumeration(means, tail=tail)

        def labelled(value):
            return {**_q(value), "reference_null": "H0_inv", "role": role}

        contrasts[name] = {
            "statistic": result["primary_contrasts"][name],
            "T_obs": _q(test["T_obs"]),
            "p_bilateral": labelled(test["p_bilateral"]),
            "p_directional": {**labelled(test["p_directional"]), "tail": tail,
                              "status": "complementary, prespecified, unadjusted"},
            "at_or_below_alpha_bonf": test["p_bilateral"] <= ALPHA_BONF if justified else None,
            "asymmetry_of_component_means": _asymmetry(means),
        }
    return {
        **result, "regime": "sign_flip_enumeration", "assignments": 2 ** c_val,
        "p_floor": _q(Fraction(2, 2 ** c_val)), "reference_null": _H0_INV,
        "h0_inv": {
            "status": "declared_justifiable" if justified else "fallback_descriptive_sensitivity",
            "judgment": ({"justifiable": judgment.justifiable, "rationale": judgment.rationale,
                          "responsible": judgment.responsible} if judgment else None),
            "note": ("the preregistration fixes no numeric threshold for substantial pool overlap "
                     "or asymmetry; without a declared judgment the fallback applies"),
        },
        "contrasts": contrasts,
    }


def _supplementary(report: dict, cohort: Cohort, questions, components, control: dict,
                   judgment: H0InvJudgment | None) -> dict:
    rows = {row["id"]: row for row in report["queries"]}
    exposed = {q["id"]: q for q in questions}
    frame, divergences, losses = [], [], {}
    for slot in cohort.slots:
        id_ = f"{cohort.dataset_sha256}:{slot.position}"
        row = rows[id_]
        valid = row["status"] == "valid"
        frame.append({"slot": slot.name, "id": id_, "role": "control" if slot.control else "exposed",
                      "target_theme": slot.theme or None, "pilot": slot.pilot,
                      "status": row["status"], "exclusion": row["exclusion"],
                      "observed_exposed": row["exposed"],
                      "exposure_themes": exposed[id_]["themes"] if id_ in exposed else ()})
        if slot.control:
            if valid and row["exposed"] is not False:
                divergences.append({"slot": slot.name, "kind": "control_observed_exposed"})
            continue
        design = losses.setdefault(slot.theme, {"target_theme": slot.theme, "designed": 0,
                                                "valid_exposed": 0, "lost": []})
        design["designed"] += 1
        if id_ in exposed:
            design["valid_exposed"] += 1
            if len(exposed[id_]["themes"]) > 1:
                divergences.append({"slot": slot.name, "kind": "isolation_broken_multitheme"})
        else:
            reason = row["exclusion"] or ("observed_unexposed" if valid else row["status"])
            design["lost"].append({"slot": slot.name, "reason": reason})
            if valid:
                divergences.append({"slot": slot.name, "kind": "exposed_slot_observed_unexposed"})
    out = {
        "frame": frame,
        "frame_divergences": divergences,
        "controls": {
            "slots": tuple(slot.name for slot in cohort.slots if slot.control),
            "checked": tuple(row["slot"] for row in frame
                             if row["role"] == "control" and row["id"] in control["checked_ids"]),
            "unverifiable": tuple(row["slot"] for row in frame if row["role"] == "control"
                                  and row["id"] in control["unverifiable_control_ids"]),
            "violations": tuple(row["slot"] for row in frame if row["role"] == "control"
                                and any(v["id"] == row["id"] for v in control["violations"])),
        },
        "components": {
            "C_val": len(components),
            "m_c": {c["id"]: len(c["members"]) for c in components},
            "partial_m_c_1": tuple(c["id"] for c in components if len(c["members"]) == 1),
            "multitheme_fusions": [{"component": c["id"], "themes": c["themes"]}
                                   for c in components if len(c["themes"]) > 1],
            "discarded_empty": [d for d in losses.values() if not d["valid_exposed"]],
            "design_losses": [d for d in losses.values() if d["lost"]],
            "policy": ("partial components keep the delta of the remaining question with weight "
                       "1/C_val and no imputation; empty components are dropped with no padding; "
                       "a multitheme question merges its Temas into one component"),
        },
    }
    if control["status"] == "protocol_error":
        return {**out, "r2_b2": None, "coupling_diagnostic": None, "inference": {
            "regime": "not_interpreted_protocol_error"}}
    precision = report["primary"]["by_exposure"]["exposed"]["metrics"]["precision"]
    mean, counts = precision["delta_B_minus_A"], precision["counts"]
    net = sum(int(q["delta"]["hits"]) for q in questions)
    balance = [sum(m["delta"]["hits"] for m in c["members"]) for c in components]
    positive, negative = sum(b > 0 for b in balance), sum(b < 0 for b in balance)
    conditions = {
        "mean_delta_precision_ge_0": mean is not None and mean >= 0,
        "improved_ge_worse": counts["improved"] >= counts["worse"],
        "net_delta_annotated_hits_gt_0": net > 0,
        "c_hit_pos_ge_2": positive >= 2,
        "c_hit_pos_gt_c_hit_neg": positive > negative,
    }
    satisfied = bool(questions) and all(conditions.values())
    out["r2_b2"] = {
        "role": "descriptive operational rule for H2a; not a significance test",
        "mean_delta_precision": mean, "precision_counts": counts,
        "net_delta_annotated_hits": net, "c_hit_pos": positive, "c_hit_neg": negative,
        "conditions": conditions, "satisfied": satisfied,
        "h2a_reading": ("prediction_satisfied" if satisfied
                        else "indeterminate_mean_delta_precision_positive_without_r2_b2"
                        if mean is not None and mean > 0 else "prediction_not_satisfied"),
        "incompatible_conditions": {
            "mean_delta_precision_lt_0_and_worse_gt_improved": (
                mean is not None and mean < 0 and counts["worse"] > counts["improved"]),
            "net_delta_annotated_hits_lt_0_and_c_hit_neg_gt_c_hit_pos": net < 0 and negative > positive,
        },
    }
    out["coupling_diagnostic"] = coupling_diagnostic(components)
    out["declarations"] = _DECLARATIONS
    blocked = [f"{d['slot']}: control observed as exposed" for d in divergences
               if d["kind"] == "control_observed_exposed"]
    out["inference"] = _inference(components, blocked, judgment)
    return out


def stage2_report(
    study: Study, pairs: tuple[Pair, ...], *, complete: bool = False,
    h0_inv: H0InvJudgment | None = None,
) -> dict:
    """Stage 2 report over ``describe``: controls, exposed-group robustness and B-11 regime."""
    cohort = study.cohort
    if h0_inv is not None and not cohort.slots:
        raise ProtocolError("an H0_inv judgment applies only to the supplementary B-11 cohort")
    if h0_inv is not None and type(h0_inv) is not H0InvJudgment:
        raise ProtocolError("H0InvJudgment required")
    manifest = stage2_manifest(study.manifest, cohort)
    if study.manifest.snapshot.kind != "synthetic":
        require_stage2_frozen(study.manifest, cohort)
    observations = seen_observations(study.manifest)
    base = describe(study, pairs, complete=complete)
    if not base["scope"].startswith(SCOPE):
        raise ProtocolError("unauthorized report must carry the synthetic mechanism-only scope")
    controls = tuple(f"{cohort.dataset_sha256}:{slot.position}" for slot in cohort.slots if slot.control)
    control = procedural_control(base, controls)
    interpreted = control["status"] != "protocol_error"
    questions, components = _exposed(base)
    report = {
        "stage": "stage2-controlled-retrieval-ablation (RQ2, MOD-02)",
        "scope": base["scope"],
        "cohort_profile": cohort.profile,
        "stage2_manifest": manifest,
        "estimand": _ESTIMAND,
        "procedural_control": control,
        "interpretation": "open_to_preregistered_reading" if interpreted else "blocked_protocol_error",
        "inferential_regime": ("descriptive_only" if not cohort.slots
                               else "descriptive, plus the supplementary_b11 section"),
        "paired_report": base,
        "exposed_group": _exposed_group(questions, components) if interpreted else None,
        "exploratory_seen_observations": {
            "label": ("seen before the preregistration; exploratory motivation only, not a "
                      "prediction and never counted as confirmation of any hypothesis"),
            "rows": observations,
        },
    }
    if cohort.slots:
        report["supplementary_b11"] = _supplementary(
            base, cohort, questions, components, control, h0_inv)
    if _QUARANTINED.search(json.dumps(report, ensure_ascii=False, allow_nan=False)):
        raise ProtocolError("quarantined historical claim must not appear in a Stage 2 report")
    return report
