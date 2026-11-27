"""Cohort-bound synthetic replay and descriptive, paired reporting (D3–D5)."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from fractions import Fraction

from .structural_inputs import Cohort, Manifest, ProtocolError, access_gate, digest, require_comparable
from .structural_retrieval import GraphFixture, Pair, QueryInput, replay_pair


@dataclass(frozen=True)
class Study:
    manifest: Manifest
    graph: GraphFixture
    cohort: Cohort
    queries: tuple[QueryInput, ...]

    def __post_init__(self):
        denied = access_gate(self.manifest.snapshot)
        if denied:
            raise ProtocolError(", ".join(denied))
        self.cohort.validate()
        eligible = tuple(row.question.id for row in self.cohort.rows if row.reason is None)
        if len(set(eligible)) != len(eligible) or tuple(q.id for q in self.queries) != eligible:
            raise ProtocolError("freeze one input per eligible question in CSV order")

    @property
    def sha256(self) -> str:
        return digest({
            "manifest": asdict(self.manifest),
            "snapshot_sha256": self.graph.sha256,
            "cohort_sha256": self.cohort.sha256,
            "queries": [digest(asdict(q)) for q in self.queries],
        })


def run_pilot(study: Study) -> tuple[Pair, ...]:
    """Run exactly the prefixed IDs, never replace an unsuccessful pair."""
    inputs = {q.id: q for q in study.queries}
    return tuple(replay_pair(study.manifest, study.graph, inputs[id_])
                 for id_ in study.cohort.pilot_ids)


def _index(study: Study, pairs: tuple[Pair, ...]) -> dict[str, Pair]:
    inputs = {q.id: q for q in study.queries}
    snapshot_hash = study.graph.sha256
    indexed = {}
    for pair in pairs:
        query = pair.prepared.query
        frozen = inputs.get(query.id)
        if (query.id in indexed or frozen != query
                or pair.prepared.snapshot_sha256 != snapshot_hash
                or (pair.a.label, pair.b.label) != ("A", "B")):
            raise ProtocolError("duplicated, unexpected or changed frozen input")
        require_comparable(study.manifest, pair.manifest, pair.prepared.input_sha256, pair.a.input_sha256)
        require_comparable(study.manifest, pair.manifest, pair.prepared.input_sha256, pair.b.input_sha256)
        # Input hashes cannot attest to rankings, provenance, or failure status.
        # Recompute every supplied pair from the study, not its prepared payload.
        canonical = replay_pair(study.manifest, study.graph, frozen)
        if pair != canonical:
            raise ProtocolError(f"result differs from canonical offline replay: {query.id}")
        indexed[query.id] = canonical
    return indexed


def _valid(pair: Pair) -> bool:
    return all(arm.status in {"ok", "empty"} for arm in (pair.a, pair.b))


def _changes(a: tuple[str, ...], b: tuple[str, ...]) -> dict[str, bool]:
    shared = set(a) & set(b)
    return {
        "changed": a != b,
        "composition": set(a) != set(b),
        "relative_order_of_shared_norms": (
            tuple(x for x in a if x in shared) != tuple(x for x in b if x in shared)
        ),
    }


def _pilot_gate(study: Study, indexed: dict[str, Pair]) -> dict:
    details = {}
    qualifying = []
    for id_ in study.cohort.pilot_ids:
        pair = indexed.get(id_)
        valid = pair is not None and _valid(pair)
        change = _changes(pair.a.norms, pair.b.norms) if valid else None
        exclusive = pair.a.exclusive if valid else ()
        if exclusive and change["changed"]:
            qualifying.append(id_)
        details[id_] = {
            "status": "missing" if pair is None else "valid" if valid else "failed",
            "exclusive": exclusive,
            "top5_change": change,
        }
    return {
        "purpose": "synthetic_operational_feasibility_only",
        "threshold": 2,
        "passed": len(set(qualifying)) >= 2,
        "qualifying_ids": tuple(qualifying),
        "queries": details,
    }


def run_synthetic_complete(
    study: Study, pilot: tuple[Pair, ...], *, authorize_simulation: bool = False,
) -> tuple[Pair, ...]:
    """Simulate the workflow gate; this cannot authorize or run a real evaluation."""
    indexed = _index(study, pilot)
    if (not authorize_simulation or set(indexed) != set(study.cohort.pilot_ids)
            or not _pilot_gate(study, indexed)["passed"]):
        raise ProtocolError("synthetic complete replay gate not satisfied")
    return tuple(indexed[q.id] if q.id in indexed else replay_pair(study.manifest, study.graph, q)
                 for q in study.queries)


def _scores(arm, expected: set[str]) -> dict:
    retrieved = set(arm.norms)
    hits = len(retrieved & expected)
    return {
        "norms": arm.norms,
        "matched": hits,
        "retrieved_denominator": len(retrieved),
        "expected_denominator": len(expected),
        "unannotated": tuple(sorted(retrieved - expected)),
        "precision": Fraction(hits, len(retrieved) or 1),
        "recall": Fraction(hits, len(expected)),
    }


def _sign(delta: Fraction) -> str:
    return "improved" if delta > 0 else "worse" if delta < 0 else "tied"


def _annotated_trace(arm, expected):
    return [
        {**asdict(event), "answer_key": (
            "annotated" if event.norm in expected
            else "unannotated" if event.norm else None
        )}
        for event in arm.trace
    ]


def _query_report(row, indexed):
    id_ = row.question.id
    result = {
        "id": id_, "type": row.question.kind, "exclusion": row.reason,
        "expected": row.expected, "pilot_selected": False,
        "target_ran": None, "exposed": None, "exclusive_a": (),
        "status": "excluded" if row.reason is not None else "missing",
    }
    pair = indexed.get(id_)
    if pair is None:
        return result
    expected = set(row.expected)
    result.update({
        "status": "valid" if _valid(pair) else "failed",
        "target_ran": pair.prepared.target_ran,
        "exposed": pair.prepared.exposed,
        "exclusive_a": pair.a.exclusive,
        "input_sha256": pair.prepared.input_sha256,
        "inputs": asdict(pair.prepared.query),
        "routes": tuple(asdict(route) for route in pair.prepared.routes),
        "suppressed": ("cypher_agent", "empty_result_fallback", "remote_reranker", "generation"),
        "arms": {
            arm.label: {
                "status": arm.status, "errors": arm.errors, "weights": arm.weights,
                "weight_reason": arm.weight_reason, "top_chunks": tuple(asdict(c) for c in arm.top),
                "trace": _annotated_trace(arm, expected),
            }
            for arm in (pair.a, pair.b)
        },
    })
    if _valid(pair):
        a, b = _scores(pair.a, expected), _scores(pair.b, expected)
        delta = {m: b[m] - a[m] for m in ("precision", "recall")}
        signs = {m: _sign(value) for m, value in delta.items()}
        result.update({
            "A": a, "B": b, "delta_B_minus_A": delta, "sign": signs,
            "trade_off": set(signs.values()) == {"improved", "worse"},
            "top5_change": _changes(pair.a.norms, pair.b.norms),
        })
    return result


def _aggregate(rows: list[dict]) -> dict:
    statuses = Counter(row["status"] for row in rows)
    valid = [row for row in rows if row["status"] == "valid"]
    n = len(valid)
    metrics = {}
    for key in ("precision", "recall"):
        signs = Counter(row["sign"][key] for row in valid)
        metrics[key] = {
            label: float(sum(row[label][key] for row in valid) / n) if n else None
            for label in ("A", "B", "delta_B_minus_A")
        }
        metrics[key]["counts"] = {sign: signs[sign] for sign in ("improved", "tied", "worse")}
    return {
        "frame": len(rows), "eligible": len(rows) - statuses["excluded"],
        "excluded_by_reason": dict(Counter(row["exclusion"] for row in rows if row["exclusion"])),
        "valid_pairs": n, "failed_pairs": statuses["failed"], "missing_pairs": statuses["missing"],
        "trade_off_pairs": sum(row["trade_off"] for row in valid),
        "both_metrics_tied_pairs": sum(set(row["sign"].values()) == {"tied"} for row in valid),
        "metrics": metrics,
    }


def _groups(rows: list[dict]) -> dict:
    kinds = {"tema": [], "artigo": [], "demais": []}
    exposure = {"exposed": [], "unexposed": [], "unknown": []}
    for row in rows:
        kinds[row["type"] if row["type"] in ("tema", "artigo") else "demais"].append(row)
        exposure[{True: "exposed", False: "unexposed", None: "unknown"}[row["exposed"]]].append(row)
    return {
        "total": _aggregate(rows),
        "by_type": {key: _aggregate(items) for key, items in kinds.items()},
        "by_exposure": {key: _aggregate(items) for key, items in exposure.items()},
    }


def describe(study: Study, pairs: tuple[Pair, ...]) -> dict:
    """JSON-ready paired report, with no significance tests or imputation."""
    indexed = _index(study, pairs)
    rows = [_query_report(row, indexed) for row in study.cohort.rows]
    for row in rows:
        row["pilot_selected"] = row["id"] in study.cohort.pilot_ids
    pilot = [row for row in rows if row["pilot_selected"]]
    remainder = [row for row in rows if not row["pilot_selected"]]
    report = {
        "scope": "synthetic_offline_mechanism_only; no inference about UNESP",
        "manifest": asdict(study.manifest),
        "study_sha256": study.sha256,
        "snapshot_sha256": study.graph.sha256,
        "cohort_sha256": study.cohort.sha256,
        "dataset_sha256": study.cohort.dataset_sha256,
        "catalog_sha256": study.cohort.catalog_sha256,
        "cohort": asdict(study.cohort),
        "pilot_ids": study.cohort.pilot_ids,
        "observed_pilot_ids_in_primary": tuple(id_ for id_ in study.cohort.pilot_ids if id_ in indexed),
        "pilot_gate": _pilot_gate(study, indexed),
        "pilot": _groups(pilot),
        "primary": _groups(rows),
        "primary_without_pilot": _groups(remainder),
        "queries": rows,
    }
    # Signs and equality are computed on exact fractions; only presentation is floating point.
    for row in rows:
        if row["status"] == "valid":
            for key in ("A", "B", "delta_B_minus_A"):
                for metric in ("precision", "recall"):
                    row[key][metric] = float(row[key][metric])
    return report
