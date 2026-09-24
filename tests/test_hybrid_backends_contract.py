"""Contrato de saída dos dois backends de candidatos (spec hybrid-retrieval).

Testa o contrato de formato sem tocar no Neo4j: mocka o retriever do
pacote e o caminho custom para validar que as chaves e semântica de
score são idênticas (rollback transparente).
"""
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")

from src.retrieval import hybrid as h  # noqa: E402


def _fake_embedding():
    return [0.1] * 1024


class _FakeEmbedder:
    def embed_query(self, text):
        return _fake_embedding()


class GraphragCandidatesContract(unittest.TestCase):
    """_graphrag_vector_candidates: formato consumido por rerank_hybrid."""

    def _make_record(self, score=0.9):
        r = MagicMock()
        r.get = lambda k, d=None: {
            "score": score, "chunk_id": "c1", "texto": "T",
            "norma_id": "123", "norma_tipo": "Resolução",
        }.get(k, d)
        return r

    def test_contrato_de_chaves(self):
        retriever = MagicMock()
        retriever.get_search_results.return_value = MagicMock(
            records=[self._make_record(0.9), self._make_record(0.6)]
        )
        with patch.object(h, "_get_graphrag_retriever", return_value=retriever):
            chunks = h._graphrag_vector_candidates(
                driver=MagicMock(), embedder=_FakeEmbedder(),
                query_text="q", effective_index="legia", top_k=5,
            )
        self.assertEqual(len(chunks), 2)
        for c in chunks:
            self.assertEqual(
                sorted(c.keys()),
                sorted(["id", "texto", "score", "source", "norma_tipo", "norma_id"]),
            )
            self.assertEqual(c["source"], "vector")
            self.assertGreaterEqual(c["score"], h.MIN_VECTOR_SIMILARITY)

    def test_filtro_de_limiar_descarta_abaixo(self):
        retriever = MagicMock()
        retriever.get_search_results.return_value = MagicMock(
            records=[self._make_record(0.9), self._make_record(0.1)]
        )
        with patch.object(h, "_get_graphrag_retriever", return_value=retriever):
            chunks = h._graphrag_vector_candidates(
                MagicMock(), _FakeEmbedder(), "q", "legia", 5
            )
        self.assertEqual([c["score"] for c in chunks], [0.9])

    def test_overfetch_2x(self):
        retriever = MagicMock()
        retriever.get_search_results.return_value = MagicMock(records=[])
        with patch.object(h, "_get_graphrag_retriever", return_value=retriever):
            h._graphrag_vector_candidates(
                MagicMock(), _FakeEmbedder(), "q", "legia", 5
            )
        self.assertEqual(retriever.get_search_results.call_args.kwargs.get("top_k"), 10)


class BackendSwitch(unittest.TestCase):
    """HYBRID_RETRIEVER_BACKEND roteia para o backend certo."""

    def test_switch_para_graphrag(self):
        embedder = _FakeEmbedder()
        with patch.object(h, "HYBRID_RETRIEVER_BACKEND", "graphrag"), \
             patch.object(h, "_graphrag_vector_candidates", return_value=[{"ok": 1}]) as g:
            out = h._do_vector_search_for_hybrid(MagicMock(), embedder, "q", "legia", 5)
        g.assert_called_once()
        self.assertEqual(out, [{"ok": 1}])

    def test_switch_para_custom(self):
        embedder = _FakeEmbedder()
        embedder.embed_query = lambda t: _fake_embedding()
        with patch.object(h, "HYBRID_RETRIEVER_BACKEND", "custom"), \
             patch.object(h, "_vector_search", return_value=[{"id": "1"}]) as v:
            out = h._do_vector_search_for_hybrid(MagicMock(), embedder, "q", "legia", 5)
        v.assert_called_once()
        self.assertEqual(out, [{"id": "1"}])

    def test_backend_desconhecido_cai_no_custom(self):
        embedder = _FakeEmbedder()
        embedder.embed_query = lambda t: _fake_embedding()
        with patch.object(h, "HYBRID_RETRIEVER_BACKEND", "xyz"), \
             patch.object(h, "_vector_search", return_value=[{"id": "1"}]) as v:
            out = h._do_vector_search_for_hybrid(MagicMock(), embedder, "q", "legia", 5)
        v.assert_called_once()
        self.assertEqual(out, [{"id": "1"}])


class FulltextDegradation(unittest.TestCase):
    """Índice full-text ausente → VectorCypherRetriever (degradação da spec)."""

    def test_degrada_sem_fulltext(self):
        with patch.object(h, "_fulltext_index_exists", return_value=False), \
             patch("src.embedder.PackageEmbedderAdapter"), \
             patch("src.embedder.get_embedder", return_value=MagicMock()), \
             patch("neo4j_graphrag.retrievers.HybridCypherRetriever") as hyb, \
             patch("neo4j_graphrag.retrievers.VectorCypherRetriever") as vec:
            h._retriever_registry.clear()
            h._get_graphrag_retriever(MagicMock(), "legia")
        hyb.assert_not_called()
        vec.assert_called_once()


if __name__ == "__main__":
    unittest.main()
