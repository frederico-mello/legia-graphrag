"""Opt-in in-memory replay; no drivers, network, or production entry points."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from fractions import Fraction
from math import isfinite

from src.constants import RELATION_WEIGHTS

from .structural_inputs import (
    Access,
    Manifest,
    ProtocolError,
    access_gate,
    digest,
    freeze_values,
    require_comparable,
)
from .structural_pilot_bundle import BundleEvidence, CONTENT_PROFILE, SCHEMA_V2, describe_chunk_content

DIRECT = "REGULAMENTA"
INDIRECT_NORM = "DISCUTE_SOBRE:HAS_ARTIGO:Norma"
INDIRECT_CHUNK = "DISCUTE_SOBRE:HAS_ARTIGO:Chunk:BELONGS_TO"
INDIRECT = frozenset((INDIRECT_NORM, INDIRECT_CHUNK))
SUPPORTED = frozenset(("tema", "norma", "artigo", "orgao"))
# Frozen equivalent of the authority multiplier in src/retrieval/ranking.py.
BOOST = {"Lei": 1.3, "Lei Complementar": 1.35, "Decreto": 1.15, "Decreto Lei": 1.15}


@dataclass(frozen=True)
class Chunk:
    id: str
    norm: str
    text: str
    norm_type: str = ""


@dataclass(frozen=True)
class ChunkDescriptor:
    id: str
    norm: str
    norm_type: str
    usable: bool
    content_fingerprint: str | None

    @classmethod
    def from_fixture(cls, chunk: Chunk) -> ChunkDescriptor:
        return cls(chunk.id, chunk.norm, chunk.norm_type, *describe_chunk_content(chunk.text))


@dataclass(frozen=True)
class Theme:
    id: str
    name: str


@dataclass(frozen=True)
class GraphFixture:
    norms: tuple[str, ...] = ()
    themes: tuple[Theme, ...] = ()
    chunks: tuple[Chunk, ...] = ()
    regulates: tuple[tuple[str, str], ...] = ()  # norm -> theme
    discusses: tuple[tuple[str, str], ...] = ()  # article -> theme
    norm_articles: tuple[tuple[str, str], ...] = ()  # norm -> article
    chunk_articles: tuple[tuple[str, str], ...] = ()  # chunk -> article

    def __post_init__(self):
        for keys in (self.norms, tuple(t.id for t in self.themes), tuple(c.id for c in self.chunks)):
            if any(not key.strip() for key in keys) or len(set(keys)) != len(keys):
                raise ProtocolError("missing or colliding stable graph keys")
        norms, themes, chunks = set(self.norms), {t.id for t in self.themes}, {c.id for c in self.chunks}
        if any(c.norm not in norms for c in self.chunks) or any(
            node not in allowed
            for edges, column, allowed in (
                (self.regulates, 0, norms), (self.regulates, 1, themes),
                (self.discusses, 1, themes), (self.norm_articles, 0, norms),
                (self.chunk_articles, 0, chunks),
            )
            for node in (edge[column] for edge in edges)
        ):
            raise ProtocolError("invalid fixture relationship endpoint")
        if any(not article.strip() for edges, position in (
            (self.discusses, 0), (self.norm_articles, 1), (self.chunk_articles, 1)
        ) for article in (edge[position] for edge in edges)):
            raise ProtocolError("missing stable article key")

    @property
    def sha256(self) -> str:
        # The graph is an unordered logical snapshot, independent of row order.
        return digest({
            key: sorted(values, key=digest) for key, values in asdict(self).items()
        })


@dataclass(frozen=True)
class Candidate:
    norm: str
    score: float
    origin: str
    chunk_id: str | None = None  # None means a norm record, not a chunk

    def __post_init__(self):
        if not isfinite(self.score):
            raise ProtocolError("non-finite candidate score")


@dataclass(frozen=True)
class Source:
    candidates: tuple[Candidate, ...] = ()
    error: str | None = None

    def __post_init__(self):
        if self.error is not None and (not self.error.strip() or self.candidates):
            raise ProtocolError("a failed source must have a reason and no candidates")


@dataclass(frozen=True)
class Entity:
    kind: str
    value: str


@dataclass(frozen=True)
class QueryInput:
    id: str
    normalized_query: str
    entities: tuple[Entity, ...] = ()
    semantic_terms: tuple[str, ...] = ()
    vector: Source = Source()
    direct: tuple[Source, ...] = ()  # one per scheduled non-theme entity
    semantic: Source | None = None


@dataclass(frozen=True)
class Route:
    name: str
    parameter: str | tuple[str, ...]
    common: Source | None = None


@dataclass(frozen=True, order=True)
class Hit:
    norm: str
    theme: str
    origin: str
    article: str = ""
    bridge_chunk: str = ""


@dataclass(frozen=True)
class PairRow:
    norm: str
    theme: str
    origins: tuple[str, ...]


@dataclass(frozen=True)
class Prepared:
    query: QueryInput
    routes: tuple[Route, ...]
    profile: tuple[tuple[Hit, ...], ...]  # aligned with routes
    snapshot_sha256: str
    route_errors: tuple[str | None, ...]  # aligned with routes
    matches: tuple[tuple[str, ...], ...]  # includes matched themes without pairs
    input_kind: str
    manifest_sha256: str

    @property
    def input_sha256(self) -> str:
        return digest(["structural-prepared-input/v2", CONTENT_PROFILE, asdict(self)])

    @property
    def target_ran(self) -> bool:
        return any(route.name == "direct:tema" for route in self.routes)

    @property
    def exposed(self) -> bool | None:
        if any(hit.origin in INDIRECT for hits in self.profile for hit in hits):
            return True
        return None if any(self.route_errors) else False


def _routes(query: QueryInput) -> tuple[Route, ...]:
    entities = [e for e in query.entities if e.kind in SUPPORTED and e.value.strip()]
    if entities:
        non_theme = sum(e.kind != "tema" for e in entities)
        if query.semantic is not None or len(query.direct) != non_theme:
            raise ProtocolError("supply exactly the materialized non-theme routes in entity order")
        common = iter(query.direct)
        return tuple(Route(
            f"direct:{e.kind}", e.value.strip(), None if e.kind == "tema" else next(common)
        ) for e in entities)
    if query.direct:
        raise ProtocolError("non-theme direct candidates without a scheduled route")
    if query.semantic_terms:
        if query.semantic is None:
            raise ProtocolError("missing materialized semantic source (use Source() for a valid empty result)")
        return (Route("semantic", query.semantic_terms, query.semantic),)
    if query.semantic is not None:
        raise ProtocolError("unscheduled semantic source")
    return ()


def _expand(graph: GraphFixture, value: str) -> tuple[tuple[str, ...], tuple[Hit, ...]]:
    # Same case treatment as toLower(t.nome) =~ $tema_pattern. Regex syntax is
    # Python's here, not a claim of parity for Java-specific features.
    pattern = re.compile(f".*{value}.*")
    themes = {t.id for t in graph.themes if pattern.fullmatch(t.name.lower())}
    hits = [Hit(n, t, DIRECT) for n, t in graph.regulates if t in themes]
    norm_links, chunk_links = defaultdict(list), defaultdict(list)
    for norm, article in graph.norm_articles:
        norm_links[article].append(norm)
    chunk_norms = {c.id: c.norm for c in graph.chunks}
    for chunk, article in graph.chunk_articles:
        chunk_links[article].append(chunk)
    for article, theme in graph.discusses:
        if theme in themes:
            hits.extend(Hit(norm, theme, INDIRECT_NORM, article) for norm in norm_links[article])
            hits.extend(Hit(chunk_norms[chunk], theme, INDIRECT_CHUNK, article, chunk)
                        for chunk in chunk_links[article])
    return tuple(sorted(themes)), tuple(sorted(hits))


def _prepare(manifest: Manifest, graph: GraphFixture, query: QueryInput) -> Prepared:
    if not query.id.strip() or not query.normalized_query.strip():
        raise ProtocolError("query requires a stable ID and normalized text")
    routes = _routes(query)
    profile, errors, matches = [], [], []
    for route in routes:
        try:
            keys, hits = (_expand(graph, route.parameter) if isinstance(route.parameter, str)
                          and route.name == "direct:tema" else ((), ()))
        except (re.error, OverflowError, RecursionError):
            keys, hits, error = (), (), "invalid theme pattern"
        else:
            error = None
        profile.append(hits)
        errors.append(error)
        matches.append(keys)
    return Prepared(query, routes, tuple(profile), graph.sha256, tuple(errors),
                    tuple(matches), "graph_fixture", digest(asdict(manifest)))


def _admit_materialized(manifest: Manifest, evidence: BundleEvidence, access: Access) -> dict:
    denied = access_gate(manifest.snapshot, access)
    if denied:
        raise ProtocolError(", ".join(denied))
    if type(evidence) is not BundleEvidence:
        raise ProtocolError("validated bundle evidence required")
    package = evidence.validated_package()
    header = package["manifest"]
    if header["schema"] != SCHEMA_V2:
        raise ProtocolError("materialized replay requires structural-pilot-bundle/v2")
    identity = header["identity"]
    snapshot = manifest.snapshot
    if (snapshot.corpus, snapshot.snapshot_id, snapshot.index_version, snapshot.model_version) != (
            identity["corpus"], identity["snapshot"], identity["index"], identity["model"]):
        raise ProtocolError("manifest and bundle snapshot identity mismatch")
    return package


def _materialized_query(row: dict, units: dict) -> QueryInput:
    def source(unit: str) -> Source:
        return Source(tuple(Candidate(c["norm"], c["score"], c["origin"], c["chunk"])
                            for c in units[unit]["rows"]))

    prefix = f"q/{row['id'].rsplit(':', 1)[1]}"
    direct, semantic = [], None
    for i, route in enumerate(row["routes"], 1):
        kind = route["kind"]
        if kind == "tema":
            continue
        result = source(f"{prefix}/r/{i}/common")
        if kind == "semantic":
            semantic = result
        else:
            direct.append(result)
    return QueryInput(row["id"], row["text"],
                      tuple(Entity(item["kind"], item["value"]) for item in row["entities"]),
                      tuple(row["terms"]), source(f"{prefix}/vector"), tuple(direct), semantic)


def _prepare_materialized(manifest: Manifest, package: dict, seal: str, query_id: str) -> Prepared:
    if type(query_id) is not str:
        raise ProtocolError("materialized query ID required, not prepared input")
    units = package["units"]
    row = next((row for row in units["queries"]["rows"] if row["id"] == query_id), None)
    if row is None:
        raise ProtocolError("query is outside materialized pilot coverage")
    query = _materialized_query(row, units)
    expected = _routes(query)
    routes, profile, matches = [], [], []
    for i, (route, protocol) in enumerate(zip(row["routes"], expected, strict=True), 1):
        kind, parameter = route["kind"], route["parameter"]
        name = "semantic" if kind == "semantic" else f"direct:{kind}"
        parameter = tuple(parameter) if kind == "semantic" else parameter
        if (name, parameter) != (protocol.name, protocol.parameter):
            raise ProtocolError("materialized agenda differs from frozen protocol")
        routes.append(Route(name, parameter, protocol.common))
        if kind != "tema":
            matches.append(())
            profile.append(())
            continue
        prefix = f"q/{query_id.rsplit(':', 1)[1]}/r/{i}"
        matches.append(tuple(sorted(units[f"{prefix}/match"]["rows"])))
        hits = []
        for key, origin in (("regulamenta", DIRECT), ("norm-article", INDIRECT_NORM),
                            ("chunk-article", INDIRECT_CHUNK)):
            hits.extend(Hit(hit["norm"], hit["theme"], origin, hit.get("article", ""),
                            hit.get("bridge", "")) for hit in units[f"{prefix}/{key}"]["rows"])
        profile.append(tuple(sorted(hits)))
    return Prepared(query, tuple(routes), tuple(profile), seal, (None,) * len(routes),
                    tuple(matches), "materialized_pilot", digest(asdict(manifest)))


def prepare_materialized(
    manifest: Manifest, evidence: BundleEvidence, query_id: str, *, access: Access = Access(),
) -> Prepared:
    """Inspect one admitted input without computing scores or rankings."""
    package = _admit_materialized(manifest, evidence, access)
    return _prepare_materialized(manifest, package, evidence.sha256, query_id)


def _pairs(hits: tuple[Hit, ...], include_indirect: bool) -> tuple[PairRow, ...]:
    pairs = defaultdict(set)
    for hit in hits:
        if include_indirect or hit.origin == DIRECT:
            pairs[hit.norm, hit.theme].add(hit.origin)
    return tuple(PairRow(n, t, tuple(sorted(origins)))
                 for (n, t), origins in sorted(pairs.items()))


@dataclass(frozen=True)
class Event:
    stage: str
    route: str
    norm: str = ""
    theme: str = ""
    chunk_id: str = ""
    origins: tuple[str, ...] = ()
    score: float | None = None
    rank: int | None = None
    reason: str = ""
    article: str = ""


@dataclass(frozen=True)
class Ranked:
    chunk: Chunk | ChunkDescriptor
    origins: tuple[str, ...]
    vector_score: float
    graph_score: float
    score: float


@dataclass(frozen=True)
class Arm:
    label: str
    input_sha256: str
    status: str
    errors: tuple[str, ...]
    weights: tuple[float, float] | None
    weight_reason: str
    top: tuple[Ranked, ...]
    trace: tuple[Event, ...]
    exclusive: tuple[str, ...]

    @property
    def norms(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(item.chunk.norm for item in self.top))


@dataclass(frozen=True)
class Pair:
    manifest: Manifest
    prepared: Prepared
    a: Arm
    b: Arm


def _mean(scores: list[float]) -> float:
    try:
        mean = sum(scores) / len(scores)
        if isfinite(mean):
            return mean
    except OverflowError:
        pass
    # A sum can overflow even when its mean is representable. Accumulate the
    # exact input values before rounding the mean, including cancellation.
    return float(sum(map(Fraction, scores)) / len(scores))


def _normalize(scores: dict[str, float], min_ref: float) -> dict[str, float]:
    if not scores:
        return {}
    lo, hi = min(min(scores.values()), min_ref), max(max(scores.values()), 1.0)
    try:
        span = hi - lo
        if isfinite(span):
            return {key: (value - lo) / span for key, value in scores.items()}
    except OverflowError:
        pass
    # The span of finite scores with opposite signs can exceed float range,
    # while the original min-max quotient is still between zero and one.
    exact_lo = Fraction(lo)
    exact_span = Fraction(hi) - exact_lo
    return {key: float((Fraction(value) - exact_lo) / exact_span)
            for key, value in scores.items()}


def _rank(manifest, vector, graph, chunks, trace, *, provenance, fixture_chunks):
    vector_scores = {item.chunk_id: item.score for item in vector}
    graph_scores = defaultdict(list)
    origins = defaultdict(set)
    for item, labels in provenance:
        origins[item.chunk_id].update(labels)
    for item in graph:
        graph_scores[item.chunk_id].append(item.score)
    v = _normalize(vector_scores, 0.5)
    g = _normalize({key: _mean(values) for key, values in graph_scores.items()}, 0.0)
    weights, reason = {
        (True, True): ((manifest.alpha, manifest.beta), "both_sources"),
        (True, False): ((1.0, 0.0), "only_vector"),
        (False, True): ((0.0, 1.0), "only_graph"),
        (False, False): ((0.0, 0.0), "both_empty"),
    }[bool(v), bool(g)]
    entries = []
    for key in v.keys() | g.keys():
        x, y = v.get(key, 0.0), g.get(key, 0.0)
        score = (weights[0] * x + weights[1] * y) * BOOST.get(chunks[key].norm_type, 1.0)
        if not all(map(isfinite, (x, y, score))):
            raise ArithmeticError("unrepresentable score")
        entries.append(Ranked(fixture_chunks.get(key, chunks[key]), tuple(sorted(origins[key])),
                              x, y, score))
    multiplicity = Counter(item.chunk_id for item in (*vector, *graph))
    contents, top = set(), []
    for pos, item in enumerate(sorted(entries, key=lambda r: (-r.score, r.chunk.id)), 1):
        fields = dict(norm=item.chunk.norm, chunk_id=item.chunk.id, origins=item.origins, score=item.score)
        trace.append(Event("fusion", "hybrid", **fields, rank=pos,
                           reason="merged_by_chunk_id" if multiplicity[item.chunk.id] > 1 else ""))
        fingerprint = chunks[item.chunk.id].content_fingerprint
        if fingerprint in contents:
            trace.append(Event("content_dedup", "hybrid", **fields, reason="duplicate_content"))
        else:
            contents.add(fingerprint)
            trace.append(Event("content_dedup", "hybrid", **fields))
            if len(top) < manifest.top_k:
                top.append(item)
                trace.append(Event("top5", "hybrid", **fields, rank=len(top)))
            else:
                trace.append(Event("top5", "hybrid", **fields, reason="top_k"))
    return tuple(top), weights, reason


def _arm(manifest, known_norms, chunks, p: Prepared, label: str, fixture_chunks) -> Arm:
    trace, errors, vector, common, thematic = [], [], [], [], []
    by_norm = {}
    for c in sorted(chunks.values(), key=lambda c: c.id):
        if c.usable:
            by_norm.setdefault(c.norm, c.id)

    def project(candidate, route, target, origins, theme=""):
        if candidate.norm not in known_norms or not isfinite(candidate.score) or not candidate.origin.strip():
            errors.append(f"{route}: invalid candidate identity, score or provenance")
            trace.append(Event("projection", route, candidate.norm, theme,
                               candidate.chunk_id or "", origins, reason="invalid_candidate"))
            return
        key = candidate.chunk_id if candidate.chunk_id is not None else by_norm.get(candidate.norm)
        if key is None:
            trace.append(Event("projection", route, candidate.norm, theme, origins=origins,
                               score=candidate.score, reason="no_associated_chunk"))
            return
        if key not in chunks or chunks[key].norm != candidate.norm or not chunks[key].usable:
            errors.append(f"{route}: invalid chunk identity/content {key!r}")
            trace.append(Event("projection", route, candidate.norm, theme, key, origins,
                               reason="invalid_chunk"))
            return
        trace.append(Event("projection", route, candidate.norm, theme, key, origins,
                           score=candidate.score))
        # One graph score per projected pair/route hit; provenance does not
        # multiply its weight. Expand origins only as fusion metadata below.
        target.append((Candidate(candidate.norm, candidate.score, candidate.origin, key), origins))

    def source(route, result, target, is_vector=False):
        if result.error is not None:
            errors.append(f"{route}: {result.error}")
            trace.append(Event("source", route, reason="failed"))
            return
        trace.append(Event("source", route, reason="ok" if result.candidates else "empty"))
        if is_vector and len(result.candidates) > manifest.vector_limit:
            errors.append("vector: exceeds frozen upstream candidate limit")
            return
        seen = set()
        for ordinal, item in enumerate(result.candidates, 1):
            fields = dict(norm=item.norm, chunk_id=item.chunk_id or "",
                          origins=(item.origin,), score=item.score, rank=ordinal)
            trace.append(Event("source_input", route, **fields))
            if is_vector:
                if not item.chunk_id or item.chunk_id in seen or not isfinite(item.score):
                    errors.append("vector: missing, duplicated or invalid candidate")
                    continue
                seen.add(item.chunk_id)
                if item.score < manifest.vector_min:
                    trace.append(Event("vector_filter", route, **fields, reason="below_threshold"))
                    continue
            project(item, route, target, (f"{route}:{item.origin}",))

    source("vector", p.query.vector, vector, is_vector=True)
    direct_norms, kept = set(), ()
    last_theme = max((i for i, route in enumerate(p.routes) if route.name == "direct:tema"), default=-1)
    for i, (route, hits, error) in enumerate(zip(p.routes, p.profile, p.route_errors, strict=True)):
        name = f"{route.name}[{i + 1}]"
        if route.name != "direct:tema":
            source(name, route.common, common)
            continue
        if error is not None:
            source(name, Source(error=error), thematic)
            continue
        for hit in hits:
            if hit.origin == DIRECT:
                direct_norms.add(hit.norm)
            trace.append(Event("theme_raw", name, hit.norm, hit.theme, hit.bridge_chunk,
                               (hit.origin,), article=hit.article,
                               reason="ablated" if label == "B" and hit.origin in INDIRECT else ""))
        pairs = _pairs(hits, label == "A")
        trace.append(Event("source", name, reason="ok" if pairs else "empty"))
        for rank, row in enumerate(pairs, 1):
            trace.append(Event("theme_distinct", name, row.norm, row.theme, origins=row.origins, rank=rank))
            reason = ("theme_limit" if rank > manifest.theme_limit
                      else "overwritten_by_later_theme" if i != last_theme else "")
            trace.append(Event("theme_limit", name, row.norm, row.theme,
                               origins=row.origins, rank=rank, reason=reason))
            if not reason:
                project(Candidate(row.norm, RELATION_WEIGHTS[DIRECT], name),
                        name, thematic, row.origins, row.theme)
        if i == last_theme:
            kept = pairs[:manifest.theme_limit]
    if errors:
        return Arm(label, p.input_sha256, "failed", tuple(errors), None, "", (), tuple(trace), ())

    other_norms = {entry.norm for entry, _ in (*vector, *common)}
    exclusive = tuple(sorted({row.norm for row in kept if INDIRECT.intersection(row.origins)}
                             - direct_norms - other_norms))
    for row in kept:
        if row.norm in exclusive:
            trace.append(Event("exclusive", "direct:tema", row.norm, row.theme, origins=row.origins))
    # Add per-source provenance at fusion without re-counting duplicate paths.
    try:
        top, weights, reason = _rank(
            manifest, [item for item, _ in vector],
            [item for item, _ in (*common, *thematic)], chunks, trace,
            provenance=(*vector, *common, *thematic), fixture_chunks=fixture_chunks,
        )
    except ArithmeticError:
        trace.append(Event("fusion", "hybrid", reason="unrepresentable_score"))
        return Arm(label, p.input_sha256, "failed", ("hybrid: unrepresentable score",),
                   None, "", (), tuple(trace), ())
    return Arm(label, p.input_sha256, "ok" if top else "empty", (),
               weights, reason, top, tuple(trace), exclusive)


def replay_pair(
    manifest: Manifest,
    graph: GraphFixture,
    query: QueryInput,
    *,
    access: Access = Access(),
) -> Pair:
    """Explicitly run a synthetic paired replay with one common candidate input."""
    denied = access_gate(manifest.snapshot, access)
    if denied:
        raise ProtocolError(", ".join(denied))
    if type(graph) is not GraphFixture or type(query) is not QueryInput:
        raise ProtocolError("graph fixture and raw QueryInput required")
    graph, query = freeze_values(graph), freeze_values(query)
    descriptors = {c.id: ChunkDescriptor.from_fixture(c) for c in graph.chunks}
    prepared = _prepare(manifest, graph, query)
    return _compare(manifest, prepared, set(graph.norms), descriptors, {c.id: c for c in graph.chunks})


def replay_materialized_pair(
    manifest: Manifest, evidence: BundleEvidence, query_id: str, *, access: Access = Access(),
) -> Pair:
    """Replay from admitted evidence, never from caller-supplied Prepared."""
    package = _admit_materialized(manifest, evidence, access)
    prepared = _prepare_materialized(manifest, package, evidence.sha256, query_id)
    units = package["units"]
    norms = {row["id"] for row in units["catalog"]["rows"]}
    chunks = {}
    for unit, payload in units.items():
        if unit.startswith("chunks/"):
            for row in payload["rows"]:
                chunks[row["id"]] = ChunkDescriptor(norm=unit.split("/", 1)[1], **row)
    return _compare(manifest, prepared, norms, chunks, {})


def _compare(manifest, prepared, norms, chunks, fixture_chunks) -> Pair:
    a, b = (_arm(manifest, norms, chunks, prepared, label, fixture_chunks) for label in ("A", "B"))
    require_comparable(manifest, manifest, a.input_sha256, b.input_sha256)
    return Pair(manifest, prepared, a, b)
