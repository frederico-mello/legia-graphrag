"""Frozen inputs for the offline structural-noise evaluation (OpenSpec D2–D4)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, fields, is_dataclass, replace
from pathlib import Path
from typing import Mapping

CSV_SHA256 = "30fb935760d703dc685ee130ed648f89ce365cc686ead0043bab86b289864019"
CSV_PATH = Path(__file__).resolve().parents[2] / "data/raw/testes-rag-annotated.csv"
CSV_COUNTS = (127, 54, 14, 5)
PROTOCOL = "structural-noise-offline/v1"
AUDITED_BASE = "ffd3aefd9669be9d88dd198c9b2852a14c161b54"
ALPHA, BETA, TOP_K = 0.6, 0.4, 5
THEME_LIMIT, VECTOR_LIMIT, VECTOR_MIN = 50, 2 * TOP_K, 0.55
ARMS = ("A=REGULAMENTA+indirect DISCUTE_SOBRE (norm and chunk return paths); "
        "B=A minus indirect DISCUTE_SOBRE in the Tema branch only, before dedup and limit")

# Stage 2 (RQ2/MOD-02) preregistration, frozen on 2026-11-27. Any edit to the
# file (including a deviation row in its section 7) must update this hash.
STAGE2_CHANGE = "stage2-controlled-retrieval-ablation"
PREREGISTRATION_SHA256 = "3f46f4e1442fb2f73b0a29875802171f7c3b5f426cea1704e0dab59941fa2358"

# Supplementary cohort of the preregistered Variant B-11; the primary answer
# key above stays untouched.
B11_SHA256 = "b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223"
B11_PATH = Path(__file__).resolve().parents[2] / "data/raw/testes-rag-tema-11.csv"
B11_COUNTS = (30, 30, 23, 1)
B11_THEMES = ("pesquisa", "normas", "ensino", "documentos", "funcionamento", "credenciamento",
              "licenciatura", "bolsa", "diretrizes", "reconhecimento", "atestado")
B11_PILOT_SLOTS = ("PES-01", "NOR-01", "FUN-01", "LIC-01", "REC-01", "ATE-01")
B11_CONTROL_SLOTS = tuple(f"CTRL-{i:02}" for i in range(1, 9))
B11_CONTROL_THEME = "nenhum_controle"


def digest(obj) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


class ProtocolError(ValueError):
    """An input cannot be compared under the frozen protocol."""


@dataclass(frozen=True)
class Snapshot:
    corpus: str
    snapshot_id: str
    index_version: str
    model_version: str
    kind: str = "synthetic"


@dataclass(frozen=True)
class Access:
    authorization: str = ""
    verified_snapshot: str = ""
    read_only: bool = False
    local_inputs_available: bool = False


def access_gate(snapshot: Snapshot, access: Access = Access()) -> tuple[str, ...]:
    """Return why execution is denied. This build deliberately has no real reader."""
    if snapshot.kind == "synthetic":
        return ()
    return tuple(
        reason
        for missing, reason in (
            (not access.authorization.strip(), "missing_authorization"),
            (not snapshot.snapshot_id or access.verified_snapshot != snapshot.snapshot_id,
             "unverified_snapshot"),
            (not access.read_only, "read_only_not_established"),
            (not access.local_inputs_available, "local_inputs_unavailable"),
            (True, "offline_build_no_real_reader"),
        )
        if missing
    )


def preregistration_path() -> Path:
    """The live change file or, once the change is archived, its single archived copy."""
    changes = Path(__file__).resolve().parents[2] / "openspec/changes"
    live = changes / STAGE2_CHANGE / "preregistration.md"
    archived = sorted((changes / "archive").glob(f"*-{STAGE2_CHANGE}/preregistration.md"))
    return archived[0] if not live.is_file() and len(archived) == 1 else live


@dataclass(frozen=True)
class Manifest:
    snapshot: Snapshot
    implementation_commit: str
    protocol: str = PROTOCOL
    audited_base: str = AUDITED_BASE
    backend: str = "custom"
    alpha: float = ALPHA
    beta: float = BETA
    top_k: int = TOP_K
    theme_limit: int = THEME_LIMIT
    vector_limit: int = VECTOR_LIMIT
    vector_min: float = VECTOR_MIN
    entity_extractor: str = "offline fixture annotations/v1"
    theme_order: str = "canonical_norm_id,stable_theme_key;before_limit;no_origin_priority"
    legacy_theme_order: str = "LIMIT 50 without ORDER BY"
    other_routes: str = "frozen materialized graph candidates; no extra cap"
    arms: str = ARMS
    preregistration_sha256: str = PREREGISTRATION_SHA256

    def __post_init__(self):
        if not re.fullmatch(r"[0-9a-f]{40}", self.implementation_commit):
            raise ProtocolError("full implementation commit required")
        if not all(
            value.strip()
            for value in (self.snapshot.corpus, self.snapshot.snapshot_id,
                          self.snapshot.index_version, self.snapshot.model_version)
        ):
            raise ProtocolError("incomplete snapshot identity")
        for name, field in self.__dataclass_fields__.items():
            if name not in {"snapshot", "implementation_commit"} and getattr(self, name) != field.default:
                raise ProtocolError(f"unfrozen protocol setting: {name}")


def require_preregistration(manifest: Manifest, path: Path | None = None) -> None:
    """Refuse when the preregistration file is absent or differs from the manifest hash."""
    try:
        data = (path or preregistration_path()).read_bytes()
    except OSError as error:
        raise ProtocolError("preregistration file unavailable; comparison refused") from error
    if (not manifest.preregistration_sha256
            or hashlib.sha256(data).hexdigest() != manifest.preregistration_sha256):
        raise ProtocolError("preregistration file diverges from the manifest hash; comparison refused")


def require_comparable(a: Manifest, b: Manifest, inputs_a: str, inputs_b: str) -> None:
    if a != b or not inputs_a or inputs_a != inputs_b:
        raise ProtocolError("manifest or frozen input hash mismatch")
    require_preregistration(a)


@dataclass(frozen=True)
class Question:
    position: int
    version: str
    text: str
    basis: str
    category: str
    kind: str
    in_scope: bool

    @property
    def id(self) -> str:
        return f"{self.version}:{self.position}"

    @property
    def legislative(self) -> bool:
        return self.category == "legislacao" and self.in_scope


@dataclass(frozen=True)
class Slot:
    """Preregistered design role of one supplementary (B-11) question."""

    position: int
    name: str
    theme: str  # target Tema; empty for an unexposed control
    pilot: bool

    @property
    def control(self) -> bool:
        return not self.theme


@dataclass(frozen=True)
class Dataset:
    sha256: str
    rows: tuple[Question, ...]
    slots: tuple[Slot, ...] = ()  # only the supplementary profile declares slots

    @property
    def counts(self) -> tuple[int, int, int, int]:
        legislative = [row for row in self.rows if row.legislative]
        types = Counter(row.kind for row in legislative)
        return len(self.rows), len(legislative), types["tema"], types["artigo"]


_SLOT_COLUMNS = frozenset(("slot_id", "tema_alvo", "piloto_d4"))


def parse_dataset(data: bytes) -> Dataset:
    """Read logical CSV records, including quoted newlines; never rewrite bytes."""
    version = hashlib.sha256(data).hexdigest()
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    required = {"Pergunta", "Embasamento", "categoria", "tipo", "in_scope"}
    if not required.issubset(reader.fieldnames or ()):
        raise ProtocolError("invalid CSV header")
    design = _SLOT_COLUMNS & set(reader.fieldnames)
    if design and design != _SLOT_COLUMNS:
        raise ProtocolError("invalid supplementary CSV header")
    rows, slots = [], []
    for position, row in enumerate(reader, 1):
        if None in row or any(row[name] is None for name in required | design):
            raise ProtocolError(f"invalid CSV record {position}")
        scope = row["in_scope"].strip().lower()
        if scope not in {"true", "false"}:
            raise ProtocolError(f"invalid in_scope at record {position}")
        rows.append(Question(
            position, version, row["Pergunta"], row["Embasamento"],
            row["categoria"].strip(), row["tipo"].strip(), scope == "true",
        ))
        if design:
            name, theme, pilot = (row[key].strip() for key in ("slot_id", "tema_alvo", "piloto_d4"))
            if not name or not theme or pilot not in {"sim", "nao"}:
                raise ProtocolError(f"invalid supplementary slot at record {position}")
            slots.append(Slot(position, name, "" if theme == B11_CONTROL_THEME else theme,
                              pilot == "sim"))
    return Dataset(version, tuple(rows), tuple(slots))


def load_versioned_dataset() -> Dataset:
    dataset = parse_dataset(CSV_PATH.read_bytes())
    if dataset.sha256 != CSV_SHA256 or dataset.counts != CSV_COUNTS:
        raise ProtocolError("versioned CSV hash or counts do not match the audited base")
    return dataset


def require_supplementary_design(dataset: Dataset) -> None:
    """Static B-11 frame: 22 exposed (2 per reachable Tema, 22 distinct norms) + 8 controls."""
    slots = dataset.slots
    exposed = [slot for slot in slots if not slot.control]
    themes = Counter(slot.theme for slot in exposed)
    basis = {row.position: row.basis for row in dataset.rows}
    norms = [frozenset(_ref_key(kind, number, int(year))
                       for kind, number, year in _REF.findall(_fold(basis[slot.position])))
             for slot in exposed]
    if not (
        len(slots) == len(dataset.rows) and all(row.legislative for row in dataset.rows)
        and len({slot.name for slot in slots}) == len(slots)
        and tuple(slot.name for slot in slots if slot.control) == B11_CONTROL_SLOTS
        and themes == dict.fromkeys(B11_THEMES, 2)
        and tuple(slot.name for slot in slots if slot.pilot) == B11_PILOT_SLOTS
        and len({slot.theme for slot in slots if slot.pilot}) == len(B11_PILOT_SLOTS)
        and all(len(keys) == 1 for keys in norms) and len(set(norms)) == len(exposed)
    ):
        raise ProtocolError("supplementary CSV does not match the preregistered B-11 design")


def load_supplementary_dataset() -> Dataset:
    dataset = parse_dataset(B11_PATH.read_bytes())
    if dataset.sha256 != B11_SHA256 or dataset.counts != B11_COUNTS:
        raise ProtocolError("supplementary CSV hash or counts do not match the preregistered B-11 cohort")
    require_supplementary_design(dataset)
    return dataset


def _fold(text: str) -> str:
    no_accents = "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                         if not unicodedata.combining(c))
    return " ".join(no_accents.split())


_ALIASES = {
    "res": "resolucao", "resolucao": "resolucao",
    "por": "portaria", "portaria": "portaria",
    "delib": "deliberacao", "deliberacao": "deliberacao",
    "decreto lei": "decreto lei", "decreto": "decreto",
    "lei complementar": "lei complementar", "lei": "lei",
}
_TYPES = "|".join(_ALIASES)
_NUMBER = r"(\d+(?:\.\d{3})*)\s*/\s*(\d{4}|\d{2})(?![\d/])"
_REF = re.compile(rf"({_TYPES})\.?\s*(?:unesp\s+)?(?:n[ºo.]?\s*)?{_NUMBER}")
_BARE_REF = re.compile(_NUMBER)
_ARTICLE = re.compile(r"\bart(?:igo)?s?\.?\s*\d+[ºo]?(?:(?:\s*,\s*|\s+e\s+)\d+[ºo]?(?![\d/]))*")
_SEP = re.compile(r"(?:\s|[,;.]|\be\b)+")


def _ref_key(kind: str, number: str, year: int) -> tuple[str, str, int]:
    if year < 100:
        year += 1900 if year >= 90 else 2000
    return _ALIASES.get(kind, kind), str(int(number.replace(".", ""))), year


@dataclass(frozen=True)
class CatalogNorm:
    id: str
    kind: str = ""
    number: str = ""
    year: int = 0
    titles: tuple[str, ...] = ()


@dataclass(frozen=True)
class Adjudication:
    """Pre-result rewrite of a fully reviewed basis, retaining source text and rationale."""

    original: str
    normalized: str
    rationale: str


@dataclass(frozen=True)
class MaterializedAdjudication:
    """The receipt-backed reference, not an invented copy of the source text."""

    evidence: str
    rationale: str


@dataclass(frozen=True)
class Eligibility:
    question: Question
    expected: tuple[str, ...]
    reason: str | None
    adjudication: Adjudication | MaterializedAdjudication | None = None


def _pilot_selection(rows: tuple[Eligibility, ...], slots: tuple[Slot, ...] = ()) -> tuple[str, ...]:
    if slots:
        # Supplementary profile: the preregistered stratified slots, never replaced.
        pilot = {slot.position for slot in slots if slot.pilot}
        return tuple(row.question.id for row in rows
                     if row.reason is None and row.question.position in pilot)
    return tuple(row.question.id for row in rows
                 if row.reason is None and row.question.kind == "tema")[:6]


@dataclass(frozen=True)
class Cohort:
    dataset_sha256: str
    catalog_sha256: str
    rows: tuple[Eligibility, ...]
    pilot_ids: tuple[str, ...]
    slots: tuple[Slot, ...] = ()  # non-empty only for the supplementary (B-11) profile

    @property
    def profile(self) -> str:
        return "supplementary_b11" if self.slots else "primary"

    def validate(self) -> None:
        positions = tuple(row.question.position for row in self.rows)
        if self.slots and (tuple(slot.position for slot in self.slots) != positions
                           or len({slot.name for slot in self.slots}) != len(self.slots)
                           or any(not slot.name.strip() for slot in self.slots)):
            raise ProtocolError("supplementary slots must name every cohort row exactly once")
        if (positions != tuple(sorted(set(positions))) or any(
                row.question.position < 1
                or row.question.version != self.dataset_sha256
                or not row.question.legislative
                or (row.reason is None) != bool(row.expected)
                for row in self.rows)):
            raise ProtocolError("inconsistent frozen cohort rows or CSV order")
        if (len(set(self.pilot_ids)) != len(self.pilot_ids)
                or self.pilot_ids != _pilot_selection(self.rows, self.slots)):
            raise ProtocolError("pilot IDs must match the frozen selection of distinct eligible themes")

    @property
    def sha256(self) -> str:
        payload = asdict(self)
        if not self.slots:
            del payload["slots"]  # keeps every primary-profile cohort hash unchanged
        return digest(payload)

    @property
    def eligible_ids(self) -> tuple[str, ...]:
        return tuple(row.question.id for row in self.rows if row.reason is None)

    def uncovered_ids(self, coverage: tuple[str, ...]) -> tuple[str, ...]:
        covered = set(coverage)
        return tuple(id_ for id_ in self.eligible_ids if id_ not in covered)


def require_coverage(actual: tuple[str, ...], expected: tuple[str, ...]) -> None:
    if actual != expected or len(set(actual)) != len(actual):
        raise ProtocolError("coverage must match one input per selected question in frozen order")


def freeze_values(value):
    """Detach fixture records from mutable sequences retained by a caller."""
    if isinstance(value, (tuple, list)):
        return tuple(freeze_values(item) for item in value)
    if is_dataclass(value) and not isinstance(value, type):
        return replace(value, **{
            field.name: freeze_values(getattr(value, field.name)) for field in fields(value)
        })
    if type(value) not in (str, bool, int, float, type(None)):
        raise ProtocolError("unsupported mutable or opaque fixture value")
    return value


def _references(text: str, numbered, titles) -> tuple[tuple[str, ...], str | None]:
    remainder = _fold(text)
    if remainder in {"", "-", "n/a"}:
        return (), "missing_reference"
    ids: set[str] = set()
    kind: str | None = None
    while remainder:
        sep = _SEP.match(remainder)
        if sep:
            remainder = remainder[sep.end():]
            continue
        article = _ARTICLE.match(remainder)
        if article:
            remainder = remainder[article.end():]
            continue
        explicit = _REF.match(remainder)
        inherited = _BARE_REF.match(remainder) if not explicit and kind else None
        if explicit:
            kind, number, year = explicit.groups()
            choices = numbered[_ref_key(kind, number, int(year))]
            end = explicit.end()
        elif inherited:
            number, year = inherited.groups()
            choices = numbered[_ref_key(kind, number, int(year))]
            end = inherited.end()
        else:
            title = next(
                (title for title in titles if remainder.startswith(title)
                 and (len(remainder) == len(title) or _SEP.match(remainder[len(title):]))),
                None,
            )
            if title is None:
                return (), "unrecognized_or_incomplete_reference"
            choices, end, kind = titles[title], len(title), None
        if len(choices) != 1:
            return (), "ambiguous_reference" if choices else "reference_not_in_catalog"
        ids.update(choices)
        remainder = remainder[end:]
    return (tuple(sorted(ids)), None) if ids else ((), "missing_reference")


def freeze_cohort(
    dataset: Dataset,
    catalog: tuple[CatalogNorm, ...],
    adjudications: Mapping[str, Adjudication] | None = None,
) -> Cohort:
    numbered, titles = defaultdict(set), defaultdict(set)
    if any(not row.id.strip() for row in catalog) or len({row.id for row in catalog}) != len(catalog):
        raise ProtocolError("missing or duplicate canonical catalog IDs")
    for row in catalog:
        if row.kind and row.number and row.year:
            numbered[_ref_key(_fold(row.kind), row.number, row.year)].add(row.id)
        for title in row.titles:
            if not _fold(title):
                raise ProtocolError("empty catalog title")
            titles[_fold(title)].add(row.id)
    titles = dict(sorted(titles.items(), key=lambda item: (-len(item[0]), item[0])))
    adjudications = dict(adjudications or {})
    if adjudications.keys() - {q.id for q in dataset.rows if q.legislative}:
        raise ProtocolError("adjudication outside the legislative frame")
    rows = []
    for question in dataset.rows:
        if not question.legislative:
            continue
        adj = adjudications.get(question.id)
        if adj and (adj.original != question.basis or not adj.rationale.strip()):
            raise ProtocolError(f"untraceable adjudication: {question.id}")
        expected, reason = _references(adj.normalized if adj else question.basis, numbered, titles)
        rows.append(Eligibility(question, expected, reason, adj))
    frozen_rows = tuple(rows)
    catalog_sha = digest([asdict(row) for row in sorted(catalog, key=lambda row: row.id)])
    framed = {row.question.position for row in frozen_rows}
    slots = tuple(slot for slot in dataset.slots if slot.position in framed)
    return Cohort(dataset.sha256, catalog_sha, frozen_rows,
                  _pilot_selection(frozen_rows, slots), slots)
