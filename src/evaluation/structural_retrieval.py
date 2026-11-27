"""Opt-in in-memory replay; no drivers, network, or production entry points."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from math import isfinite

from src.constants import RELATION_WEIGHTS

from .structural_inputs import (
    Access,
    Manifest,
    ProtocolError,
    access_gate,
    digest,
    require_comparable,
)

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

    @property
    def input_sha256(self) -> str:
        return digest(asdict(self))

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


def _expand(graph: GraphFixture, value: str) -> tuple[Hit, ...]:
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
    return tuple(sorted(hits))


def _prepare(graph: GraphFixture, query: QueryInput) -> Prepared:
    if not query.id.strip() or not query.normalized_query.strip():
        raise ProtocolError("query requires a stable ID and normalized text")
    routes = _routes(query)
    profile, errors = [], []
    for route in routes:
        try:
            hits = (_expand(graph, route.parameter) if isinstance(route.parameter, str)
                    and route.name == "direct:tema" else ())
        except (re.error, OverflowError, RecursionError):
            hits, error = (), "invalid theme pattern"
        else:
            error = None
        profile.append(hits)
        errors.append(error)
    return Prepared(query, routes, tuple(profile), graph.sha256, tuple(errors))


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
    chunk: Chunk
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


def _normalize(scores: dict[str, float], min_ref: float) -> dict[str, float]:
    if not scores:
        return {}
    lo, hi = min(min(scores.values()), min_ref), max(max(scores.values()), 1.0)
    return {key: (value - lo) / (hi - lo) for key, value in scores.items()}


def _rank(manifest, vector, graph, chunks, trace, *, provenance):
    vector_scores = {item.chunk_id: item.score for item in vector}
    graph_scores = defaultdict(list)
    origins = defaultdict(set)
    for item, labels in provenance:
        origins[item.chunk_id].update(labels)
    for item in graph:
        graph_scores[item.chunk_id].append(item.score)
    v = _normalize(vector_scores, 0.5)
    g = _normalize({key: sum(values) / len(values) for key, values in graph_scores.items()}, 0.0)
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
        entries.append(Ranked(chunks[key], tuple(sorted(origins[key])), x, y, score))
    multiplicity = Counter(item.chunk_id for item in (*vector, *graph))
    contents, top = set(), []
    for pos, item in enumerate(sorted(entries, key=lambda r: (-r.score, r.chunk.id)), 1):
        fields = dict(norm=item.chunk.norm, chunk_id=item.chunk.id, origins=item.origins, score=item.score)
        trace.append(Event("fusion", "hybrid", **fields, rank=pos,
                           reason="merged_by_chunk_id" if multiplicity[item.chunk.id] > 1 else ""))
        text = " ".join(item.chunk.text.split())
        if text and text in contents:
            trace.append(Event("content_dedup", "hybrid", **fields, reason="duplicate_content"))
        else:
            if text:
                contents.add(text)
            trace.append(Event("content_dedup", "hybrid", **fields))
            if len(top) < manifest.top_k:
                top.append(item)
                trace.append(Event("top5", "hybrid", **fields, rank=len(top)))
            else:
                trace.append(Event("top5", "hybrid", **fields, reason="top_k"))
    return tuple(top), weights, reason


def _arm(manifest: Manifest, graph: GraphFixture, p: Prepared, label: str) -> Arm:
    trace, errors, vector, common, thematic = [], [], [], [], []
    chunks = {c.id: c for c in graph.chunks}
    by_norm = {}
    for c in sorted(graph.chunks, key=lambda c: c.id):
        if c.text.strip():
            by_norm.setdefault(c.norm, c.id)
    known_norms = set(graph.norms)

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
        if key not in chunks or chunks[key].norm != candidate.norm or not chunks[key].text.strip():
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
    top, weights, reason = _rank(
        manifest, [item for item, _ in vector],
        [item for item, _ in (*common, *thematic)], chunks, trace,
        provenance=(*vector, *common, *thematic),
    )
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
    prepared = _prepare(graph, query)
    a, b = (_arm(manifest, graph, prepared, label) for label in ("A", "B"))
    require_comparable(manifest, manifest, a.input_sha256, b.input_sha256)
    return Pair(manifest, prepared, a, b)
