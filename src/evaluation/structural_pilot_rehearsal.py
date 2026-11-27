"""Offline, fixture-only producer and entry point for the structural pilot."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType
from typing import Literal, Mapping

from .structural_inputs import Manifest, ProtocolError, Snapshot, access_gate
from .structural_pilot_bundle import (
    CONTENT_PROFILE,
    RECEIPT_SCHEMA_V2,
    SCHEMA_V2,
    VECTOR_LIMIT,
    BundleError,
    describe_chunk_content,
    freeze_bundle,
)
from .structural_study import Study, describe, run_pilot


def _encode(value) -> bytes:
    # The bundle v2 digest uses ASCII canonical JSON (not the study digest).
    return json.dumps(
        value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False,
    ).encode("ascii")


def _digest(value) -> str:
    return sha256(_encode(value)).hexdigest()


@dataclass(frozen=True)
class Capture:
    snapshot: Snapshot
    capture: str
    origin: str
    dataset: str

    def bundle_identity(self, manifest: Manifest) -> dict:
        return {
            "kind": self.snapshot.kind, "corpus": self.snapshot.corpus,
            "snapshot": self.snapshot.snapshot_id, "index": self.snapshot.index_version,
            "model": self.snapshot.model_version, "capture": self.capture,
            "origin": self.origin, "dataset": self.dataset,
            "code": "fixture:contract/v2", "content_profile": CONTENT_PROFILE,
            "extractor": "fixture:annotations/v1", "normalization": "fixture:collapse-whitespace/v1",
            "protocol": manifest.protocol, "backend": manifest.backend,
            "alpha": manifest.alpha, "beta": manifest.beta, "top_k": manifest.top_k,
            "theme_limit": manifest.theme_limit, "vector_limit": manifest.vector_limit,
            "vector_min": manifest.vector_min,
        }


Operation = Literal[
    "catalog", "cohort", "queries", "match", "regulamenta", "norm-article",
    "chunk-article", "common", "vector", "articles", "chunks",
]


@dataclass(frozen=True)
class ReadRequest:
    unit: str
    operation: Operation
    parameters: bytes
    limit: int | None

    @classmethod
    def for_unit(cls, unit: str, operation: Operation, **parameters) -> ReadRequest:
        return cls(unit, operation, _encode(parameters), VECTOR_LIMIT if operation == "vector" else None)


@dataclass(frozen=True)
class Page:
    capture: Capture
    request: ReadRequest
    ordinal: int
    terminal: bool
    records: bytes
    state: Literal["complete", "failed"] = "complete"

    @classmethod
    def of(cls, capture: Capture, request: ReadRequest, ordinal: int, terminal: bool,
           records: list[dict]) -> Page:
        return cls(capture, request, ordinal, terminal, _encode(records))


@dataclass(frozen=True)
class ReadScope:
    capture: Capture
    operations: frozenset[ReadRequest]


@dataclass(frozen=True)
class ReadProof:
    scope: ReadScope
    successful: bool


@dataclass(frozen=True)
class TrustedCapture:
    """Expected pages from the full fixture, not from the delivery under test."""

    scope: ReadScope
    page_digests: Mapping[ReadRequest, tuple[str, ...]]
    receipts_pin: str

    def __post_init__(self):
        object.__setattr__(self, "page_digests", MappingProxyType({
            request: tuple(digests) for request, digests in self.page_digests.items()
        }))
        if self.scope.operations != self.page_digests.keys():
            raise ValueError("fixture anchor and read scope must cover the same operations")


@dataclass(frozen=True)
class FixtureReader:
    """Closed, read-only transport: named fixture records, never Cypher or a driver."""

    capture: Capture
    vector_capture: Capture
    graph_pages: Mapping[ReadRequest, tuple[Page, ...]]
    vector_pages: Mapping[ReadRequest, tuple[Page, ...]]
    proof: ReadProof | None

    def __post_init__(self):
        for name in ("graph_pages", "vector_pages"):
            object.__setattr__(self, name, MappingProxyType({
                request: tuple(pages) for request, pages in getattr(self, name).items()
            }))

    def preflight(self, scope: ReadScope, authorization: ReadScope | None) -> None:
        if self.capture.snapshot.kind != "synthetic" or self.vector_capture.snapshot.kind != "synthetic":
            raise CaptureError("offline_build_no_real_reader", "preflight")
        if authorization != scope:
            raise CaptureError("missing_authorization" if authorization is None
                               else "authorization_scope", "preflight")
        if self.proof is None or self.proof.successful is not True:
            raise CaptureError("missing_read_proof", "preflight")
        if self.proof.scope != scope or self.capture != scope.capture:
            raise CaptureError("capture_mismatch", "preflight")
        if self.vector_capture != self.capture:
            raise CaptureError("vector_snapshot_mismatch", "preflight")

    def graph(self, request: ReadRequest) -> tuple[Page, ...]:
        if request.operation == "vector":
            raise CaptureError("wrong_source", "vector")
        return self.graph_pages.get(request, ())

    def vector(self, request: ReadRequest) -> tuple[Page, ...]:
        if request.operation != "vector":
            raise CaptureError("wrong_source", "vector")
        return self.vector_pages.get(request, ())


class CaptureError(ValueError):
    def __init__(self, code: str, section: str):
        super().__init__(f"{code}: {section}")
        self.code = code
        self.section = section


@dataclass(frozen=True)
class ProducedBundle:
    package: bytes
    receipts: bytes


class _NonFiniteRecordNumber(ValueError):
    """A JSON number cannot be represented as a finite float."""


def _finite_record_float(token: str) -> float:
    value = float(token)
    if not isfinite(value):
        raise _NonFiniteRecordNumber
    return value


def _records(reader: FixtureReader, anchor: TrustedCapture, request: ReadRequest) -> list[dict]:
    section = request.operation
    if request not in anchor.scope.operations:
        raise CaptureError("unplanned_operation", section)
    pages = reader.vector(request) if section == "vector" else reader.graph(request)
    expected = anchor.page_digests[request]
    if not expected:
        raise CaptureError("missing_coverage_proof", section)
    if not pages:
        raise CaptureError("missing_unit", section)
    if len(pages) != len(expected):
        raise CaptureError("page_coverage", section)
    records = []
    for ordinal, (page, expected_digest) in enumerate(zip(pages, expected, strict=True), 1):
        if page.capture != anchor.scope.capture:
            raise CaptureError("capture_mismatch", section)
        if page.request != request:
            code = "unexpected_window" if page.request.limit != request.limit else "operation_mismatch"
            raise CaptureError(code, section)
        if page.state == "failed":
            raise CaptureError("source_failed", section)
        if (page.state != "complete" or page.ordinal != ordinal
                or page.terminal is not (ordinal == len(expected))):
            raise CaptureError("page_sequence", section)
        if sha256(page.records).hexdigest() != expected_digest:
            raise CaptureError("page_content", section)
        try:
            rows = json.loads(
                page.records, parse_float=_finite_record_float, parse_constant=_finite_record_float,
            )
        except _NonFiniteRecordNumber:
            raise CaptureError("invalid_record_number", section) from None
        except ValueError:  # Invalid JSON/encoding or the decoder's integer digit limit.
            raise CaptureError("record_shape", section) from None
        if type(rows) is not list or any(type(row) is not dict for row in rows):
            raise CaptureError("record_shape", section)
        records.extend(rows)
    return records


def _bundle_rows(operation: Operation, records: list[dict]) -> list:
    if operation == "match":
        return [row["theme"] for row in records]
    if operation == "articles":
        return [row["article"] for row in records]
    if operation == "chunks":
        def descriptor(row):
            usable, fingerprint = describe_chunk_content(row["text"])
            return {"id": row["id"], "norm_type": row["norm_type"],
                    "usable": usable, "content_fingerprint": fingerprint}

        return [descriptor(row) for row in records]
    return records


def produce(reader: FixtureReader, anchor: TrustedCapture, manifest: Manifest, *,
            authorization: ReadScope | None) -> ProducedBundle:
    """Capture and seal v2 without invoking the comparator or trusting delivered totals."""
    if access_gate(manifest.snapshot):
        raise CaptureError("offline_build_no_real_reader", "preflight")
    reader.preflight(anchor.scope, authorization)
    capture = anchor.scope.capture
    identity = capture.bundle_identity(manifest)
    units, receipts = {}, {}
    seen: set[ReadRequest] = set()

    def read(unit: str, op: Operation, **params) -> list:
        request = ReadRequest.for_unit(unit, op, **params)
        if unit in units:
            raise CaptureError("duplicate_operation", op)
        records = _records(reader, anchor, request)
        try:
            rows = _bundle_rows(op, records)
        except (KeyError, TypeError, AttributeError):
            raise CaptureError("record_shape", op) from None
        seen.add(request)
        units[unit] = {"state": "complete", "rows": rows}
        receipts[unit] = {
            "operation": f"{op}/v2", "parameters": params, "window": {"limit": request.limit},
            "state": "complete", "count": len(rows), "rows_sha256": _digest(rows),
        }
        return rows

    catalog = read("catalog", "catalog")
    cohort = read("cohort", "cohort")
    try:
        positions = [row["position"] for row in cohort if row["type"] == "tema"
                     and row["expected"] and row["exclusion"] is None][:6]
        pilot_ids = [f"{capture.dataset}:{position}" for position in positions]
    except (KeyError, TypeError):
        raise CaptureError("record_shape", "cohort") from None
    queries = read("queries", "queries")
    if [row.get("id") for row in queries] != pilot_ids:
        raise CaptureError("query_coverage", "queries")

    norms = set()
    try:
        for position, query in zip(positions, queries, strict=True):
            stem = f"q/{position}"
            norms.update(row["norm"] for row in read(
                f"{stem}/vector", "vector", id=query["id"], text=query["text"],
            ))
            for ordinal, route in enumerate(query["routes"], 1):
                prefix = f"{stem}/r/{ordinal}"
                params = {"id": query["id"], "route": ordinal, "parameter": route["parameter"]}
                if route["kind"] == "tema":
                    read(f"{prefix}/match", "match", **params)
                    for op in ("regulamenta", "norm-article", "chunk-article"):
                        norms.update(row["norm"] for row in read(f"{prefix}/{op}", op, **params))
                else:
                    norms.update(row["norm"] for row in read(f"{prefix}/common", "common", **params))
        read("articles", "articles")
        for norm in sorted(norms):
            read(f"chunks/{norm}", "chunks", norm=norm, content_profile=CONTENT_PROFILE)
    except (KeyError, TypeError):
        raise CaptureError("record_shape", "agenda") from None
    if seen != anchor.scope.operations:
        raise CaptureError("coverage_scope", "capture")

    cohort_sha256 = _digest({"catalog": catalog, "cohort": cohort, "pilot_ids": pilot_ids})
    header = {
        "schema": SCHEMA_V2, "identity": identity, "pilot_ids": pilot_ids,
        "cohort_sha256": cohort_sha256, "unit_sha256": {key: _digest(unit) for key, unit in units.items()},
    }
    return ProducedBundle(
        _encode({"manifest": header, "manifest_sha256": _digest(header), "units": units}),
        _encode({"schema": RECEIPT_SCHEMA_V2, "identity": identity, "cohort_sha256": cohort_sha256,
                 "cohort_phase": "pre-ranking", "receipts": receipts}),
    )


def admit(bundle: ProducedBundle, *, receipts_pin: str, manifest: Manifest) -> Study:
    """Admit bytes through the public importer and study, never via a prepared input."""
    with TemporaryDirectory(prefix="structural-pilot-rehearsal-") as directory:
        package = Path(directory) / "bundle.json"
        receipts = Path(directory) / "receipts.json"
        package.write_bytes(bundle.package)
        receipts.write_bytes(bundle.receipts)
        evidence = freeze_bundle(package, receipts_path=receipts, trusted_receipts_sha256=receipts_pin)
    return Study.from_materialized(manifest, evidence)


def rehearse(reader: FixtureReader, anchor: TrustedCapture, manifest: Manifest, *,
             authorization: ReadScope | None) -> dict:
    try:
        bundle = produce(reader, anchor, manifest, authorization=authorization)
    except (CaptureError, BundleError) as error:
        return _refusal("capture", error.code, error.section)
    try:
        study = admit(bundle, receipts_pin=anchor.receipts_pin, manifest=manifest)
    except BundleError as error:
        return _refusal("admission", error.code, error.section)
    except ProtocolError:
        return _refusal("admission", "study_protocol", "study")
    except OSError:
        return _refusal("admission", "local_io", "study")

    try:
        report = describe(study, run_pilot(study))
    except ProtocolError:
        return {"admission": "accepted", "pilot": "invalid", "diagnostic": {"code": "study_protocol"}}
    gate = report["pilot_gate"]
    if any(row["status"] != "valid" for row in gate["queries"].values()):
        status = "invalid"
    else:
        status = "threshold_met" if gate["passed"] else "below_threshold"
    return {"admission": "accepted", "pilot": status, "report": report}


def _refusal(stage: str, code: str, section: str) -> dict:
    return {"admission": "refused", "pilot": "not_run",
            "diagnostic": {"stage": stage, "code": code, "section": section}}
