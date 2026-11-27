"""Validate a frozen structural pilot bundle, solely under the fixture profile."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Any

SCHEMA = "structural-pilot-bundle/v1"
RECEIPT_SCHEMA = "structural-pilot-origin-receipts/v1"
VECTOR_LIMIT = 10
_FIXED = {
    "code": "fixture:contract/v1",
    "protocol": "structural-noise-offline/v1",
    "extractor": "fixture:annotations/v1",
    "normalization": "fixture:collapse-whitespace/v1",
    "backend": "custom",
    "alpha": 0.6,
    "beta": 0.4,
    "top_k": 5,
    "theme_limit": 50,
    "vector_limit": VECTOR_LIMIT,
    "vector_min": 0.55,
}
_IDENTITY = ("corpus", "snapshot", "capture", "origin", "dataset", "index", "model")
_DIRECT = {"tema", "norma", "artigo", "orgao"}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_SHA256 = re.compile(r"[a-f0-9]{64}")


class BundleError(ValueError):
    """A diagnostic with a fixed code and structural location, never input values."""

    def __init__(self, code: str, section: str) -> None:
        self.code = code
        self.section = section
        super().__init__(f"{code}: {section}")


def _check(condition: bool, code: str, section: str) -> None:
    if not condition:
        raise BundleError(code, section)


def _object(value: Any, keys: str, section: str) -> None:
    _check(
        type(value) is dict and value.keys() == set(keys.split()), "structure", section
    )


def _list(value: Any, section: str) -> None:
    _check(type(value) is list, "structure", section)


def _key(value: Any, section: str) -> None:
    _check(type(value) is str and bool(_ID.fullmatch(value)), "invalid_id", section)


def _text(value: Any, section: str, *, allow_empty: bool = False) -> None:
    _check(
        type(value) is str
        and (allow_empty or bool(value.strip()))
        and value.isprintable(),
        "structure",
        section,
    )


def _number(value: Any, section: str) -> None:
    try:
        finite = type(value) in (float, int) and isfinite(value)
    except OverflowError:
        finite = False
    _check(finite, "invalid_score", section)


def _hash(value: Any) -> bool:
    return type(value) is str and bool(_SHA256.fullmatch(value))


def _digest(value: Any) -> str:
    return sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("ascii"),
    ).hexdigest()


def _unique(seen: set, value: Any, section: str) -> None:
    _check(value not in seen, "duplicate", section)
    seen.add(value)


def _read_json(path: Path) -> Any:
    def pairs(items: list[tuple]) -> dict:
        result = {}
        for key, value in items:
            _check(key not in result, "duplicate_key", "json")
            result[key] = value
        return result

    try:
        _check(path.is_file(), "local_file_required", "json")
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs)
    except BundleError:
        raise
    except (OSError, ValueError, RecursionError):
        raise BundleError("invalid_json", "json") from None


def _read_digest(value: Any, section: str) -> str:
    try:
        return _digest(value)
    except (ValueError, RecursionError):
        raise BundleError("invalid_json", section) from None


def _validate_identity(value: dict) -> None:
    section = "identity"
    _object(value, " ".join(("kind", *_IDENTITY, *_FIXED)), section)
    _check(value["kind"] == "synthetic", "unsupported_class", section)
    for name in _IDENTITY:
        identity = value[name]
        _key(identity, section)
        _check(
            identity.startswith("fixture:") and len(identity) > len("fixture:"),
            "class_mismatch",
            section,
        )
    for name, expected in _FIXED.items():
        actual = value[name]
        _check(
            type(actual) is type(expected) and actual == expected,
            "unsupported_identity",
            section,
        )


class _Coverage:
    def __init__(self, units: dict, checksums: dict, receipts: dict) -> None:
        _check(
            all(type(value) is dict for value in (units, checksums, receipts)),
            "structure",
            "units",
        )
        self.units = units
        self.checksums = checksums
        self.receipts = receipts
        self.used: set[str] = set()

    def rows(
        self,
        key: str,
        section: str,
        parameters: dict | None = None,
        *,
        limit: int | None = None,
    ) -> list:
        self.used.add(key)
        _check(key in self.units and key in self.checksums, "missing_unit", section)
        _check(key in self.receipts, "missing_receipt", section)
        unit, receipt = self.units[key], self.receipts[key]
        _object(unit, "state rows", section)
        _object(receipt, "operation parameters window state count rows_sha256", section)
        _check(
            unit["state"] != "failed" and receipt["state"] != "failed",
            "source_failed",
            section,
        )
        _check(
            unit["state"] == receipt["state"] == "complete",
            "incomplete_source",
            section,
        )
        _check(
            _read_digest(unit, section) == self.checksums[key],
            "unit_integrity",
            section,
        )
        operation = "chunks" if section == "chunks" else key.rsplit("/", 1)[-1]
        # Compare canonical forms so that true, 1 and 1.0 cannot alias each other.
        _check(
            receipt["operation"] == f"{operation}/v1"
            and _read_digest(receipt["parameters"], section)
            == _digest(parameters or {})
            and _read_digest(receipt["window"], section) == _digest({"limit": limit}),
            "receipt_scope",
            section,
        )
        rows = unit["rows"]
        _list(rows, section)
        _check(limit is None or len(rows) <= limit, "source_limit", section)
        _check(
            type(receipt["count"]) is int
            and receipt["count"] == len(rows)
            and receipt["rows_sha256"] == _digest(rows),
            "receipt_coverage",
            section,
        )
        return rows

    def finish(self) -> None:
        _check(
            self.used
            == self.units.keys()
            == self.checksums.keys()
            == self.receipts.keys(),
            "unexpected_unit",
            "units",
        )


def _cohort(
    coverage: _Coverage, manifest: dict, ledger: dict
) -> tuple[set[str], dict[str, int]]:
    catalog = coverage.rows("catalog", "catalog")
    norms: set[str] = set()
    for row in catalog:
        _object(row, "id reference", "catalog")
        _key(row["id"], "catalog")
        _unique(norms, row["id"], "catalog")
        _text(row["reference"], "catalog")

    cohort = coverage.rows("cohort", "cohort")
    previous = 0
    pilot: dict[str, int] = {}
    for row in cohort:
        section = "cohort"
        _object(row, "position type expected exclusion adjudication", section)
        position = row["position"]
        _check(type(position) is int and position > previous, "cohort_order", section)
        previous = position
        _check(row["type"] in ("tema", "artigo", "demais"), "structure", section)
        expected = row["expected"]
        _list(expected, section)
        seen: set[str] = set()
        for norm in expected:
            _key(norm, section)
            _unique(seen, norm, section)
            _check(norm in norms, "orphan_norm", section)
        if row["exclusion"] is not None:
            _text(row["exclusion"], section)
        _check(bool(expected) == (row["exclusion"] is None), "eligibility", section)
        adjudication = row["adjudication"]
        if adjudication is not None:
            _object(adjudication, "evidence rationale", section)
            _key(adjudication["evidence"], section)
            _text(adjudication["rationale"], section)
        if len(pilot) < 6 and row["type"] == "tema" and expected:
            pilot[f"{manifest['identity']['dataset']}:{position}"] = position

    pilot_ids = manifest["pilot_ids"]
    _check(pilot_ids == list(pilot), "pilot_selection", "cohort")
    seal = _digest({"catalog": catalog, "cohort": cohort, "pilot_ids": pilot_ids})
    _check(
        seal == manifest["cohort_sha256"] == ledger["cohort_sha256"],
        "cohort_seal",
        "cohort",
    )
    return norms, pilot


def _agenda(query: dict) -> list:
    section = "queries"
    _list(query["entities"], section)
    _list(query["terms"], section)
    routes = []
    for entity in query["entities"]:
        _object(entity, "kind value", section)
        _key(entity["kind"], section)
        _text(entity["value"], section, allow_empty=True)
        parameter = entity["value"].strip()
        if entity["kind"] in _DIRECT and parameter:
            routes.append({"kind": entity["kind"], "parameter": parameter})
    for term in query["terms"]:
        _text(term, section)
    if not routes and query["terms"]:
        routes.append({"kind": "semantic", "parameter": query["terms"]})
    _check(query["routes"] == routes, "route_agenda", section)
    return routes


class _Links:
    """Accumulate typed references; verify the co-snapshot inventories last."""

    def __init__(self, norms: set[str]) -> None:
        self.norms = norms
        self.project: set[str] = set()
        self.articles: set[str] = set()
        self.chunk_refs: set[tuple[str, str, bool]] = set()

    def norm(self, value: Any, section: str) -> None:
        _key(value, section)
        _check(value in self.norms, "orphan_norm", section)
        self.project.add(value)

    def candidates(self, rows: list, *, vector: bool) -> None:
        section = "vector" if vector else "common"
        seen: set = set()
        for rank, row in enumerate(rows, 1):
            _object(row, "rank norm chunk score origin", section)
            _check(
                type(row["rank"]) is int and row["rank"] == rank,
                "candidate_order",
                section,
            )
            self.norm(row["norm"], section)
            _number(row["score"], section)
            _key(row["origin"], section)
            chunk = row["chunk"]
            if vector or chunk is not None:
                _key(chunk, section)
                # Keep pre-filter rows and verify their links. Only rows that
                # can reach projection need usable content.
                needs_content = not vector or row["score"] >= _FIXED["vector_min"]
                self.chunk_refs.add((chunk, row["norm"], needs_content))
            identity = chunk if vector else (row["norm"], chunk, row["origin"])
            _unique(seen, identity, section)

    def thematic(self, coverage: _Coverage, prefix: str, parameters: dict) -> None:
        section = "theme"
        matches: set[str] = set()
        themes_by_article: dict[str, set[str]] = defaultdict(set)
        themes_by_link: dict[tuple[str, str, str | None], set[str]] = defaultdict(set)
        for theme in coverage.rows(f"{prefix}/match", section, parameters):
            _key(theme, section)
            _unique(matches, theme, section)
        for operation, fields in (
            ("regulamenta", "norm theme"),
            ("norm-article", "norm theme article"),
            ("chunk-article", "norm theme article bridge"),
        ):
            seen: set[tuple] = set()
            for row in coverage.rows(f"{prefix}/{operation}", section, parameters):
                _object(row, fields, section)
                self.norm(row["norm"], section)
                _key(row["theme"], section)
                _check(row["theme"] in matches, "unmatched_theme", section)
                if "article" in row:
                    article = row["article"]
                    _key(article, section)
                    self.articles.add(article)
                if "bridge" in row:
                    _key(row["bridge"], section)
                    self.chunk_refs.add((row["bridge"], row["norm"], False))
                _unique(seen, tuple(row[field] for field in fields.split()), section)
                if "article" in row:
                    themes_by_article[article].add(row["theme"])
                    link = (article, row["norm"], row.get("bridge"))
                    themes_by_link[link].add(row["theme"])

        # Within this invocation, either indirect path proves DISCUTE_SOBRE
        # for the same stable article. Each observed upstream link must
        # therefore reach all its demonstrated, matched themes.
        _check(
            all(
                themes == themes_by_article[article]
                for (article, _, _), themes in themes_by_link.items()
            ),
            "incomplete_indirect_path",
            section,
        )

    def inventories(self, coverage: _Coverage) -> None:
        articles: set[str] = set()
        for article in coverage.rows("articles", "articles"):
            _key(article, "articles")
            _unique(articles, article, "articles")
        _check(articles == self.articles, "article_coverage", "articles")

        section = "chunks"
        chunks: dict[str, tuple[str, bool]] = {}
        for norm in sorted(self.project):
            for row in coverage.rows(f"chunks/{norm}", section, {"norm": norm}):
                _object(row, "id norm_type usable content_sha256", section)
                key = row["id"]
                _key(key, section)
                _check(key not in chunks, "duplicate", section)
                _text(row["norm_type"], section, allow_empty=True)
                usable = row["usable"]
                fingerprint = row["content_sha256"]
                _check(
                    type(usable) is bool
                    and (_hash(fingerprint) if usable else fingerprint is None),
                    "chunk_content_identity",
                    section,
                )
                chunks[key] = (norm, usable)
        for key, norm, needs_content in self.chunk_refs:
            _check(
                key in chunks
                and chunks[key][0] == norm
                and (not needs_content or chunks[key][1]),
                "chunk_link",
                section,
            )


def load_bundle(
    bundle_path: str | Path,
    *,
    receipts_path: str | Path,
    trusted_receipts_sha256: str,
) -> dict:
    """Return validated fixture data, or raise BundleError without echoing input.

    The caller must obtain the receipt digest independently of the package.
    No class conversion, remote lookup, authorization, ranking or replay occurs.
    """
    package = _read_json(Path(bundle_path))
    _object(package, "manifest manifest_sha256 units", "bundle")
    manifest = package["manifest"]
    _object(manifest, "schema identity pilot_ids cohort_sha256 unit_sha256", "manifest")
    _check(manifest["schema"] == SCHEMA, "unsupported_schema", "manifest")
    _validate_identity(manifest["identity"])
    _check(
        _read_digest(manifest, "manifest") == package["manifest_sha256"],
        "manifest_integrity",
        "manifest",
    )

    ledger = _read_json(Path(receipts_path))
    _object(ledger, "schema identity cohort_sha256 cohort_phase receipts", "receipts")
    _check(ledger["schema"] == RECEIPT_SCHEMA, "unsupported_schema", "receipts")
    _validate_identity(ledger["identity"])
    _check(
        _hash(trusted_receipts_sha256)
        and _read_digest(ledger, "receipts") == trusted_receipts_sha256,
        "untrusted_receipts",
        "receipts",
    )
    _check(ledger["identity"] == manifest["identity"], "capture_mismatch", "receipts")
    _check(ledger["cohort_phase"] == "pre-ranking", "cohort_phase", "receipts")

    coverage = _Coverage(package["units"], manifest["unit_sha256"], ledger["receipts"])
    norms, pilot = _cohort(coverage, manifest, ledger)
    links = _Links(norms)
    queries = coverage.rows("queries", "queries")
    _check(len(queries) == len(pilot), "query_coverage", "queries")
    for (query_id, position), query in zip(pilot.items(), queries, strict=True):
        _object(query, "id text entities terms routes", "queries")
        _check(query["id"] == query_id, "query_order", "queries")
        _text(query["text"], "queries")
        _check(
            query["text"] == " ".join(query["text"].split()),
            "query_normalization",
            "queries",
        )
        routes = _agenda(query)
        links.candidates(
            coverage.rows(
                f"q/{position}/vector",
                "vector",
                {"id": query_id, "text": query["text"]},
                limit=VECTOR_LIMIT,
            ),
            vector=True,
        )
        for ordinal, route in enumerate(routes, 1):
            prefix = f"q/{position}/r/{ordinal}"
            parameters = {
                "id": query_id,
                "route": ordinal,
                "parameter": route["parameter"],
            }
            if route["kind"] == "tema":
                links.thematic(coverage, prefix, parameters)
            else:
                links.candidates(
                    coverage.rows(f"{prefix}/common", "common", parameters),
                    vector=False,
                )
    links.inventories(coverage)
    coverage.finish()
    return package
