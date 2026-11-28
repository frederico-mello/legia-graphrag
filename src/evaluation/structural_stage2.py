"""Stage 2 (RQ2/MOD-02) manifest: what is frozen before any execution.

The normative source is ``preregistration.md`` of the change
``stage2-controlled-retrieval-ablation``; no threshold is defined here.
"""

from __future__ import annotations

from .structural_inputs import (
    ARMS,
    B11_SHA256,
    CSV_SHA256,
    Cohort,
    Manifest,
    ProtocolError,
    load_supplementary_dataset,
    require_preregistration,
)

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
