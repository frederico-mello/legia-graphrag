from dataclasses import replace
from pathlib import Path

import pytest

from src.evaluation.structural_inputs import AUDITED_BASE, Access, Manifest, ProtocolError, Snapshot
from src.evaluation.structural_pilot_bundle import BundleError, freeze_bundle
from src.evaluation.structural_retrieval import (
    DIRECT,
    INDIRECT_CHUNK,
    INDIRECT_NORM,
    Candidate,
    Chunk,
    Entity,
    GraphFixture,
    QueryInput,
    Source,
    Theme,
    prepare_materialized,
    replay_materialized_pair,
    replay_pair,
)

MANIFEST = Manifest(Snapshot("fixture", "s1", "synthetic-index", "synthetic-scores"), AUDITED_BASE)
QUERY = QueryInput("q", "pergunta sobre pesquisa", (Entity("tema", "pesquisa"),))


def test_contrast_preserves_direct_and_traces_both_indirect_subforms():
    graph = GraphFixture(
        ("D", "S", "N", "C"), (Theme("t", "Pesquisa pública"), Theme("unmatched", "Ensino")),
        (Chunk("d", "D", "direct"), Chunk("s", "S", "shared"), Chunk("n", "N", "norm"),
         Chunk("c", "C", "chunk")),
        (("D", "t"), ("S", "t"), ("N", "unmatched")),
        (("a", "t"),), (("N", "a"), ("S", "a")), (("c", "a"),),
    )
    pair = replay_pair(MANIFEST, graph, QUERY)
    assert pair.a.input_sha256 == pair.b.input_sha256
    assert pair.prepared.exposed and pair.prepared.target_ran
    assert set(pair.a.norms) == {"D", "S", "N", "C"}
    assert set(pair.b.norms) == {"D", "S"}
    assert pair.a.exclusive == ("C", "N")
    a = {entry.chunk.norm: entry for entry in pair.a.top}
    assert set(a["S"].origins) == {DIRECT, INDIRECT_NORM}
    assert a["C"].origins == (INDIRECT_CHUNK,)
    assert a["D"].score == a["S"].score == a["N"].score == a["C"].score
    assert {e.norm for e in pair.b.trace if e.reason == "ablated"} == {"C", "N", "S"}


def test_theme_invocations_keep_last_result_even_if_empty():
    graph = GraphFixture(
        ("N",), (Theme("t", "pesquisa"),), (Chunk("c", "N", "N"),),
        discusses=(("a", "t"),), norm_articles=(("N", "a"),),
    )
    query = replace(QUERY, entities=(*QUERY.entities, Entity("tema", "ausente")))
    pair = replay_pair(MANIFEST, graph, query)
    assert pair.prepared.exposed
    assert pair.a.status == pair.b.status == "empty"
    assert any(e.reason == "overwritten_by_later_theme" for e in pair.a.trace)
    assert not pair.a.exclusive


@pytest.mark.parametrize("mode", ["semantic", "structured", "no_graph"])
def test_non_treated_routes_are_common(mode):
    graph = GraphFixture(("N",), chunks=(Chunk("c", "N", "content"),))
    result = Source((Candidate("N", 0.8, INDIRECT_CHUNK, "c"),))
    query = {
        "semantic": QueryInput("q", "consulta", semantic_terms=("pesquisa",), semantic=result),
        "structured": QueryInput(
            "q", "consulta", (Entity("artigo", "1"), Entity("norma", "N"), Entity("orgao", "O")),
            direct=(result, Source(), Source()),
        ),
        "no_graph": QueryInput("q", "consulta"),
    }[mode]
    pair = replay_pair(MANIFEST, graph, query)
    assert not pair.prepared.exposed and not pair.prepared.target_ran
    assert pair.a == replace(pair.b, label="A")
    if mode == "semantic":
        assert pair.a.top[0].origins == (f"semantic[1]:{INDIRECT_CHUNK}",)


def test_empty_b_does_not_trigger_fallback_and_empty_is_not_failure():
    graph = GraphFixture(
        ("N",), (Theme("t", "pesquisa"),), (Chunk("c", "N", "content"),),
        discusses=(("a", "t"),), norm_articles=(("N", "a"),),
    )
    query = replace(QUERY, semantic_terms=("pesquisa",))
    pair = replay_pair(MANIFEST, graph, query)
    assert pair.a.status == "ok" and pair.b.status == "empty"
    assert pair.b.weights == (0.0, 0.0)
    assert not any("semantic" in e.route for e in pair.b.trace)
    with pytest.raises(ProtocolError, match="exactly"):
        replay_pair(MANIFEST, graph, replace(query, semantic=Source()))
    failed = replay_pair(MANIFEST, graph, replace(query, vector=Source(error="fixture failure")))
    assert failed.a.status == failed.b.status == "failed"
    assert failed.b.errors == ("vector: fixture failure",)
    assert failed.b.weights is None


def test_real_access_denied_before_any_graph_read():
    real = replace(MANIFEST, snapshot=replace(MANIFEST.snapshot, kind="real"))
    with pytest.raises(ProtocolError, match="missing_authorization"):
        replay_pair(real, None, QUERY)
    with pytest.raises(ProtocolError, match="offline_build_no_real_reader"):
        replay_pair(real, None, QUERY, access=Access("simulated", "s1", True, True))


def test_deterministic_pair_limit_displaces_norm_and_tracks_losses():
    norms = tuple(f"N{i:02}" for i in range(55))
    graph = GraphFixture(
        norms, (Theme("t", "pesquisa"),),
        tuple(Chunk(f"c{i:02}", norm, f"text {i}") for i, norm in enumerate(norms) if i != 0),
        tuple((n, "t") for n in norms[1:]),
        (("a", "t"),), (("N00", "a"), ("N49", "a")),
    )
    pair = replay_pair(MANIFEST, graph, QUERY)
    permuted = replace(graph, norms=norms[::-1], regulates=graph.regulates[::-1],
                       norm_articles=graph.norm_articles[::-1], chunks=graph.chunks[::-1])
    assert pair == replay_pair(MANIFEST, permuted, QUERY)
    assert pair.a.exclusive == ("N00",)
    assert any(e.norm == "N00" and e.reason == "no_associated_chunk" for e in pair.a.trace)
    assert any(e.norm == "N50" and e.reason == "theme_limit" and e.rank == 51 for e in pair.a.trace)
    assert any(e.norm == "N50" and e.stage == "projection" for e in pair.b.trace)
    assert any(e.norm == "N49" and e.reason == "top_k" for e in pair.a.trace)
    assert len(pair.a.top) == len(pair.b.top) == 5


def test_projection_fusion_ties_and_dedup_without_refilling_norms():
    graph = GraphFixture(
        ("N", "S", "C", "X"), (Theme("t", "pesquisa"),),
        (Chunk("a", "N", "same text"), Chunk("z", "N", "other version"),
         Chunk("b", "S", " same  text "), Chunk("c", "C", "independent"),
         Chunk("x", "X", "filtered")),
        (("N", "t"),), (("a", "t"),), (("C", "a"),),
    )
    vector = Source((
        Candidate("S", 0.9, "fixture", "b"), Candidate("N", 0.9, "fixture", "a"),
        Candidate("N", 0.9, "fixture", "z"), Candidate("X", 0.54, "fixture", "x"),
    ))
    query = replace(
        QUERY, entities=(*QUERY.entities, Entity("norma", "S")), vector=vector,
        direct=(Source((Candidate("S", 0.8, "fixture"),)),),
    )
    pair = replay_pair(MANIFEST, graph, query)
    assert [entry.chunk.id for entry in pair.a.top] == ["a", "z", "c"]
    assert pair.a.norms == ("N", "C")
    assert pair.a.weights == pair.b.weights == (0.6, 0.4)
    assert pair.a.top[0].vector_score == pytest.approx(0.8)
    assert pair.a.top[0].graph_score == pytest.approx(0.8)
    assert pair.a.top[0].score == pytest.approx(0.8)
    assert set(pair.a.top[0].origins) == {DIRECT, "vector:fixture"}
    assert any(e.chunk_id == "b" and e.reason == "duplicate_content" for e in pair.a.trace)
    assert any(e.chunk_id == "x" and e.reason == "below_threshold" for e in pair.a.trace)


def test_identity_collision_and_incompatible_chunk_cannot_score():
    with pytest.raises(ProtocolError, match="colliding"):
        GraphFixture(("N",), (Theme("t", "a"), Theme("t", "b")))
    graph = GraphFixture(("N", "M"), chunks=(Chunk("c", "N", "content"),))
    query = replace(QUERY, vector=Source((Candidate("M", 0.9, "fixture", "c"),)))
    pair = replay_pair(MANIFEST, graph, query)
    assert pair.a.status == pair.b.status == "failed"
    assert any(e.reason == "invalid_chunk" for e in pair.a.trace)


def test_shared_norms_from_other_input_do_not_qualify_as_exclusive():
    graph = GraphFixture(
        ("N", "V"), (Theme("t", "pesquisa"),), (Chunk("n", "N", "common"), Chunk("v", "V", "vector")),
        discusses=(("a", "t"),), norm_articles=(("N", "a"), ("V", "a")),
    )
    pair = replay_pair(MANIFEST, graph, replace(
        QUERY, entities=(*QUERY.entities, Entity("norma", "N")),
        direct=(Source((Candidate("N", 0.3, "fixture"),)),),
        vector=Source((Candidate("V", 0.65, "fixture", "v"),)),
    ))
    assert pair.prepared.exposed
    assert not pair.a.exclusive
    assert {e.norm for e in pair.a.trace if e.stage == "fusion"} == {"N", "V"}


def test_first_usable_chunk_no_replacement_and_vector_filter_precedes_projection():
    graph = GraphFixture(
        ("A", "B"), (Theme("t", "pesquisa"), Theme("no-hits", "pesquisa sem pares")),
        (Chunk("z", "A", "usable"), Chunk("0", "A", "\u001c\u2003"),
         Chunk("a", "A", "first usable", "Lei"), Chunk("b", "B", "\u3000")),
        (("A", "t"), ("B", "t")),
    )
    low = Candidate("A", 0.54, "fixture", "0")
    pair = replay_pair(MANIFEST, graph, replace(QUERY, vector=Source((low,))))
    assert pair.prepared.matches == (("no-hits", "t"),)
    for arm in (pair.a, pair.b):
        assert arm.status == "ok"
        assert [rank.chunk.id for rank in arm.top] == ["a"]
        assert arm.top[0].score == pytest.approx(0.8 * 1.3)
        assert any(e.reason == "no_associated_chunk" and e.norm == "B" for e in arm.trace)
        assert any(e.reason == "below_threshold" and e.chunk_id == "0" for e in arm.trace)
        assert not any(e.stage == "projection" and e.chunk_id == "0" for e in arm.trace)
    invalid = replace(QUERY, entities=(Entity("norma", "A"),),
                      direct=(Source((replace(low, score=0.8),)),))
    pair = replay_pair(MANIFEST, graph, invalid)
    for arm in (pair.a, pair.b):
        assert arm.status == "failed" and not arm.top
        assert any(e.reason == "invalid_chunk" and e.chunk_id == "0" for e in arm.trace)
        assert not any(e.chunk_id == "a" for e in arm.trace)


def test_legacy_bundle_imports_but_cannot_enter_materialized_replay():
    fixture = Path(__file__).parent / "fixtures" / "structural_pilot_bundle"
    evidence = freeze_bundle(
        fixture / "bundle.json", receipts_path=fixture / "origin.json",
        trusted_receipts_sha256="f996e124ef09461b9020189bdbb6229acdad97b0e2e8a952fcd6a701d2e7068e",
    )
    assert evidence.validated_package()["manifest"]["schema"] == "structural-pilot-bundle/v1"
    manifest = replace(MANIFEST, snapshot=Snapshot(
        "fixture:imaginary-corpus", "fixture:immutable-1", "fixture:index-1", "fixture:model-1",
    ))
    for entry in (prepare_materialized, replay_materialized_pair):
        with pytest.raises(ProtocolError, match="requires structural-pilot-bundle/v2"):
            entry(manifest, evidence, "fixture:ordered-1:5")


def test_fixture_chunk_must_be_representable_in_content_profile():
    graph = GraphFixture(("N",), chunks=(Chunk("c", "N", "\ud800"),))
    with pytest.raises(BundleError, match="unrepresentable_content"):
        replay_pair(MANIFEST, graph, QUERY)
