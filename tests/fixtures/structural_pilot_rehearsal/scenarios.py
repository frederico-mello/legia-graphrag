"""Full synthetic source records and separately pinned v2 receipt expectations."""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from hashlib import sha256

from src.evaluation.structural_inputs import Manifest, Snapshot
from src.evaluation.structural_pilot_bundle import CONTENT_PROFILE
from src.evaluation.structural_pilot_rehearsal import (
    Capture,
    FixtureReader,
    Page,
    ReadProof,
    ReadRequest,
    ReadScope,
    TrustedCapture,
    rehearse,
)

REVISION = "5268f0af4f58fefdbf95097cf71390e6e1910051"
DATASET = "fixture:sky-rules-v1"
PILOT_POSITIONS = (2, 8, 11, 17, 21, 29)
PINS = {
    "below": "64d9c6449e7c5fe8e9194ec9792c879d3a698292145d13757fa9fb6218dd5a98",
    "meets": "0e217d4c1fe29f66097edb466be2dbe5c0f9c7a6fe04c65ad1f1400d8634d556",
}


def _source(capture: Capture, meets: bool) -> dict[ReadRequest, tuple[Page, ...]]:
    """Declare the complete upstream records before any delivery fault is applied."""
    source = {}

    def add(unit, operation, records, *, page_size=None, **parameters):
        request = ReadRequest.for_unit(unit, operation, **parameters)
        batches = ([records[i:i + page_size] for i in range(0, len(records), page_size)]
                   if page_size is not None else [records])
        batches = batches or [[]]
        source[request] = tuple(
            Page.of(capture, request, i, i == len(batches), batch)
            for i, batch in enumerate(batches, 1)
        )

    swarm = [f"S{i:02d}" for i in range(1, 54)]
    norms = ["N1", "N2", "N3", "N4", "N5", "Z", *swarm]
    add("catalog", "catalog", [{"id": n, "reference": f"Fictitious rule {n}"} for n in norms])
    add("cohort", "cohort", [
        {"position": pos, "type": kind, "expected": [] if exclusion else ["N1"],
         "exclusion": exclusion, "adjudication": None}
        for pos, kind, exclusion in (
            (1, "artigo", None), (2, "tema", None), (5, "tema", "fixture reference unresolved"),
            (8, "tema", None), (11, "tema", None), (17, "tema", None),
            (21, "tema", None), (29, "tema", None), (35, "tema", None), (40, "demais", None),
        )
    ])
    agenda = (
        (2, [("tema", "swarm"), ("tema", "orbits")], []),
        (8, [("tema", "rings")], []),
        (11, [("tema", "constellations")], []),
        (17, [("tema", "moons"), ("norma", "N1")], []),
        (21, [("tema", "silent")], []),
        (29, [], ["aurora"]),
    )
    queries = [
        {"id": f"{capture.dataset}:{pos}", "text": f"Fictitious question {pos}",
         "entities": [{"kind": kind, "value": value} for kind, value in entities], "terms": terms,
         "routes": ([{"kind": kind, "parameter": value} for kind, value in entities]
                    or [{"kind": "semantic", "parameter": terms}])}
        for pos, entities, terms in agenda
    ]
    add("queries", "queries", queries)
    projected = set()
    articles = set()

    def candidate(norm, score, chunk=None, origin="fixture:common", rank=1):
        projected.add(norm)
        return {"rank": rank, "norm": norm, "chunk": chunk, "score": score, "origin": origin}

    for (pos, _, _), query in zip(agenda, queries, strict=True):
        vector = []
        if pos == 17:
            vector = [
                candidate("N2", 0.95, "c-N2", "fixture:vector", 1),
                candidate("N1", 0.91, "c-N1", "fixture:vector", 2),
                candidate("N4", 0.41, "c-low", "fixture:vector", 3),
            ]
        add(f"q/{pos}/vector", "vector", vector, page_size=2, id=query["id"], text=query["text"])
        for ordinal, route in enumerate(query["routes"], 1):
            prefix = f"q/{pos}/r/{ordinal}"
            parameter = route["parameter"]
            params = {"id": query["id"], "route": ordinal, "parameter": parameter}
            if route["kind"] != "tema":
                add(f"{prefix}/common", "common", [candidate("N1", 0.2)], **params)
                continue
            key = f"t-{parameter}"
            direct, norm_links, bridge_links = {
                "swarm": (swarm, [], []),
                "orbits": (["N1"], [("N2", "a-orbits")], [("N2", "a-orbits", "c-N2")]) if meets
                          else ([], [], []),
                "rings": (["N1"], [], [("N3", "a-rings", "c-N3")]) if meets else ([], [], []),
                "constellations": (["N1", "N2", "N3", "N4", "N5"], [("Z", "a-constellations")], []),
                "moons": (["N1"], [("N2", "a-moons")], []),
                "silent": ([], [], []),
            }[parameter]
            # Neo4j-style returned alias/value records, not bundle rows for scalar matches.
            add(f"{prefix}/match", "match", [{"theme": key}, {"theme": f"{key}-without-pairs"}], **params)
            add(f"{prefix}/regulamenta", "regulamenta",
                [{"norm": norm, "theme": key} for norm in direct], page_size=25, **params)
            add(f"{prefix}/norm-article", "norm-article",
                [{"norm": norm, "theme": key, "article": a} for norm, a in norm_links], **params)
            add(f"{prefix}/chunk-article", "chunk-article", [
                {"norm": norm, "theme": key, "article": a, "bridge": bridge}
                for norm, a, bridge in bridge_links
            ], **params)
            projected.update(direct)
            projected.update(row[0] for row in (*norm_links, *bridge_links))
            articles.update(row[1] for row in (*norm_links, *bridge_links))
    add("articles", "articles", [{"article": a} for a in sorted(articles)])
    for norm in sorted(projected):
        chunks = [{"id": f"c-{norm}", "norm_type": "fixture-rule", "text": f"Fictitious text {norm}"}]
        if norm == "N1":
            chunks += [
                {"id": "c-N1-alias", "norm_type": "fixture-rule", "text": " Fictitious\ttext\u00a0N1 "},
                {"id": "c-N1-blank", "norm_type": "fixture-rule", "text": " \u2009\t"},
            ]
        if norm == "N4":
            chunks.append({"id": "c-low", "norm_type": "fixture-rule", "text": ""})
        add(f"chunks/{norm}", "chunks", chunks, norm=norm, content_profile=CONTENT_PROFILE)
    return source


def scenario(name: str):
    if name not in {"refused", "below", "meets"}:
        raise ValueError("unknown fixture scenario")
    baseline = "meets" if name == "refused" else name
    capture = Capture(
        Snapshot("fixture:sky-corpus", f"fixture:sky-snapshot-{baseline}",
                 f"fixture:sky-index-{baseline}", "fixture:sky-model"),
        f"fixture:sky-capture-{baseline}", "fixture:sky-origin", DATASET,
    )
    full_source = _source(capture, meets=baseline == "meets")
    scope = ReadScope(capture, frozenset(full_source))
    # Independent input: seal the complete fixture view before degrading the delivery.
    anchor = TrustedCapture(scope, {
        req: tuple(sha256(page.records).hexdigest() for page in pages)
        for req, pages in full_source.items()
    }, PINS[baseline])
    graph = {req: pages for req, pages in full_source.items() if req.operation != "vector"}
    vector = {req: pages for req, pages in full_source.items() if req.operation == "vector"}
    reader = FixtureReader(capture, capture, graph, vector, ReadProof(scope, successful=True))
    if name == "refused":
        req = request_for(graph, "q/2/r/1/regulamenta")
        reader = replace(reader, graph_pages={**graph, req: graph[req][:-1]})
    return reader, anchor, Manifest(capture.snapshot, REVISION)


def request_for(pages, key):
    return next(request for request in pages if request.unit == key)


def main():
    full = sys.argv[1:] == ["--report"]
    if sys.argv[1:] and not full:
        raise SystemExit("usage: python -m tests.fixtures.structural_pilot_rehearsal.scenarios [--report]")
    for name in ("refused", "below", "meets"):
        reader, anchor, manifest = scenario(name)
        result = rehearse(reader, anchor, manifest, authorization=anchor.scope)
        if "report" in result and not full:
            report = result.pop("report")
            result.update(pilot_ids=report["pilot_ids"], qualifying_ids=report["pilot_gate"]["qualifying_ids"])
        print(json.dumps({"scenario": name, **result}, sort_keys=True))


if __name__ == "__main__":
    main()
