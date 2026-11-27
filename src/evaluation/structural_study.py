"""Cohort-bound synthetic replay and descriptive, paired reporting (D3–D5)."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from fractions import Fraction

from .structural_inputs import (
    Access,
    Cohort,
    Eligibility,
    Manifest,
    MaterializedAdjudication,
    ProtocolError,
    Question,
    access_gate,
    digest,
    freeze_values,
    require_comparable,
    require_coverage,
)
from .structural_pilot_bundle import BundleEvidence, CONTENT_PROFILE
from .structural_retrieval import (
    GraphFixture,
    Pair,
    QueryInput,
    _admit_materialized,
    _materialized_query,
    replay_materialized_pair,
    replay_pair,
)


def _package_frame(package: dict) -> tuple[Cohort, tuple[QueryInput, ...]]:
    header, units = package["manifest"], package["units"]
    version = header["identity"]["dataset"]
    queries = tuple(_materialized_query(row, units) for row in units["queries"]["rows"])
    texts = {query.id: query.normalized_query for query in queries}
    rows = tuple(
        Eligibility(
            Question(row["position"], version, texts.get(f"{version}:{row['position']}", ""),
                     "", "legislacao", row["type"], True),
            tuple(row["expected"]), row["exclusion"],
            MaterializedAdjudication(**row["adjudication"]) if row["adjudication"] else None,
        )
        for row in units["cohort"]["rows"]
    )
    cohort = Cohort(version, digest(units["catalog"]["rows"]), rows, tuple(header["pilot_ids"]))
    return cohort, queries


@dataclass(frozen=True)
class Study:
    manifest: Manifest
    graph: GraphFixture | BundleEvidence
    cohort: Cohort
    queries: tuple[QueryInput, ...]
    _seal: str = field(init=False, repr=False)

    def __post_init__(self):
        denied = access_gate(self.manifest.snapshot)
        if denied:
            raise ProtocolError(", ".join(denied))
        object.__setattr__(self, "manifest", freeze_values(self.manifest))
        object.__setattr__(self, "cohort", freeze_values(self.cohort))
        object.__setattr__(self, "queries", freeze_values(self.queries))
        if any(type(query) is not QueryInput for query in self.queries):
            raise ProtocolError("raw QueryInput required")
        self.cohort.validate()
        require_coverage(self.coverage, self.cohort.pilot_ids if self.pilot_only
                         else self.cohort.eligible_ids)
        if self.pilot_only:
            package = _admit_materialized(self.manifest, self.graph, Access())
            if (self.cohort, self.queries) != _package_frame(package):
                raise ProtocolError("study inputs differ from validated materialized capture")
        elif type(self.graph) is GraphFixture:
            object.__setattr__(self, "graph", freeze_values(self.graph))
        else:
            raise ProtocolError("graph fixture or validated bundle evidence required")
        object.__setattr__(self, "_seal", self._current_seal())

    @classmethod
    def from_materialized(
        cls, manifest: Manifest, evidence: BundleEvidence, *, access: Access = Access(),
    ) -> Study:
        cohort, queries = _package_frame(_admit_materialized(manifest, evidence, access))
        return cls(manifest, evidence, cohort, queries)

    @property
    def pilot_only(self) -> bool:
        return type(self.graph) is BundleEvidence

    @property
    def coverage(self) -> tuple[str, ...]:
        return tuple(q.id for q in self.queries)

    @property
    def sha256(self) -> str:
        return self._seal

    def _current_seal(self) -> str:
        return digest({
            "domain": "structural-study-input/v2",
            "content_profile": CONTENT_PROFILE,
            "coverage_kind": "materialized_pilot" if self.pilot_only else "graph_fixture",
            "coverage": self.coverage,
            "manifest": asdict(self.manifest),
            "snapshot_sha256": self.graph.sha256,
            "cohort_sha256": self.cohort.sha256,
            "queries": [digest(asdict(q)) for q in self.queries],
        })

    def _verify(self) -> None:
        denied = access_gate(self.manifest.snapshot)
        if denied:
            raise ProtocolError(", ".join(denied))
        if self._current_seal() != self._seal:
            raise ProtocolError("changed frozen study seal")
        if self.pilot_only:
            _admit_materialized(self.manifest, self.graph, Access())

    def _replay(self, query: QueryInput) -> Pair:
        if self.pilot_only:
            return replay_materialized_pair(self.manifest, self.graph, query.id)
        return replay_pair(self.manifest, self.graph, query)


def run_pilot(study: Study) -> tuple[Pair, ...]:
    """Run exactly the prefixed IDs, never replace an unsuccessful pair."""
    study._verify()
    inputs = {q.id: q for q in study.queries}
    return tuple(study._replay(inputs[id_]) for id_ in study.cohort.pilot_ids)


def _index(study: Study, pairs: tuple[Pair, ...]) -> dict[str, Pair]:
    study._verify()
    for pair in pairs:
        if type(pair) is not Pair:
            raise ProtocolError("paired replay result required")
        denied = access_gate(pair.manifest.snapshot)
        if denied:
            raise ProtocolError(", ".join(denied))
    if study.pilot_only:
        require_coverage(tuple(pair.prepared.query.id for pair in pairs), study.coverage)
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
        canonical = study._replay(frozen)
        if pair != canonical or digest(asdict(pair)) != digest(asdict(canonical)):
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
    if study.pilot_only:
        raise ProtocolError("complete simulation is unavailable for materialized pilot-only coverage")
    if (not authorize_simulation or set(indexed) != set(study.cohort.pilot_ids)
            or not _pilot_gate(study, indexed)["passed"]):
        raise ProtocolError("synthetic complete replay gate not satisfied")
    return tuple(indexed[q.id] if q.id in indexed else study._replay(q)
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
        "matched_themes": pair.prepared.matches,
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


def describe(study: Study, pairs: tuple[Pair, ...], *, complete: bool = False) -> dict:
    """JSON-ready paired report, with no significance tests or imputation."""
    indexed = _index(study, pairs)
    if complete:
        if study.pilot_only:
            raise ProtocolError("complete report is unavailable for materialized pilot-only coverage")
        require_coverage(tuple(indexed), study.coverage)
    rows = [_query_report(row, indexed) for row in study.cohort.rows]
    uncovered = study.cohort.uncovered_ids(study.coverage)
    for row in rows:
        row["pilot_selected"] = row["id"] in study.cohort.pilot_ids
        if row["id"] in uncovered:
            row["status"] = "not_covered"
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
        "comparison_scope": "pilot_only" if study.pilot_only else "fixture_cohort",
        "executable_ids": study.coverage,
        "uncovered_eligible_ids": uncovered,
        "pilot_ids": study.cohort.pilot_ids,
        "observed_pilot_ids_in_primary": tuple(id_ for id_ in study.cohort.pilot_ids if id_ in indexed),
        "pilot_gate": _pilot_gate(study, indexed),
        "pilot": _groups(pilot),
        "primary": _groups(pilot if study.pilot_only else rows),
        "primary_without_pilot": _groups([] if study.pilot_only else remainder),
        "queries": rows,
    }
    if study.pilot_only:
        package = study.graph.validated_package()
        report["materialized_evidence"] = {
            "manifest": package["manifest"],
            "manifest_sha256": package["manifest_sha256"],
            "receipts_sha256": study.graph.receipts_sha256,
            "catalog": package["units"]["catalog"]["rows"],
        }
    # Signs and equality are computed on exact fractions; only presentation is floating point.
    for row in rows:
        if row["status"] == "valid":
            for key in ("A", "B", "delta_B_minus_A"):
                for metric in ("precision", "recall"):
                    row[key][metric] = float(row[key][metric])
    return report
