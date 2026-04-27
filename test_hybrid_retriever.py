"""
Testes para o Hybrid GraphRAG
Testa as funções do hybrid_retriever.py isoladamente
"""

import sys
import os
import unittest
from unittest.mock import MagicMock, patch

# Adiciona o diretório ao path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hybrid_retriever import (
    extract_entities,
    identify_entity_type,
    verify_entity_type,
    execute_cypher_queries,
    execute_cypher,
    extract_chunks_from_graph,
    normalize_min_max,
    calculate_graph_score,
    rerank_hybrid,
    hybrid_retrieve,
    RELATION_WEIGHTS,
)


class TestExtractEntities(unittest.TestCase):
    """Testes para extração de entidades"""

    def test_extract_article(self):
        """Testa extração de artigo"""
        query = "O que diz o artigo 5?"
        entities = extract_entities(query)
        self.assertIn("artigo:5", entities)

    def test_extract_norm(self):
        """Testa extração de norma"""
        query = "Normas da lei 5728/2024"
        entities = extract_entities(query)
        self.assertIn("norma:5728/2024", entities)

    def test_extract_theme(self):
        """Testa extração de tema"""
        query = "Pos-graduação e pesquisa"
        entities = extract_entities(query)
        self.assertIn("tema:pos-graduacao", entities)

    def test_extract_multiple(self):
        """Testa extração de múltiplas entidades"""
        query = "Artigo 10 da lei 5728/2024 sobre pos-graduação"
        entities = extract_entities(query)
        self.assertIn("artigo:10", entities)
        self.assertIn("norma:5728/2024", entities)
        self.assertIn("tema:pos-graduacao", entities)

    def test_no_entities(self):
        """Testa query sem entidades identificáveis"""
        query = "Como você está hoje?"
        entities = extract_entities(query)
        self.assertEqual(entities, [])


class TestNormalizeMinMax(unittest.TestCase):
    """Testes para normalização Min-Max"""

    def test_normalization_range(self):
        """Testa se a normalização está no intervalo [0, 1]"""
        scores: dict[str, float] = {"a": 10.0, "b": 20.0, "c": 30.0}
        normalized = normalize_min_max(scores)
        for key, val in normalized.items():
            self.assertGreaterEqual(val, 0.0)
            self.assertLessEqual(val, 1.0)

    def test_constant_scores(self):
        """Testa normalização com scores constantes"""
        scores: dict[str, float] = {"a": 10.0, "b": 10.0, "c": 10.0}
        normalized = normalize_min_max(scores)
        # Todos devem ser iguais
        self.assertAlmostEqual(normalized["a"], normalized["b"])
        self.assertAlmostEqual(normalized["b"], normalized["c"])


class TestRerankHybrid(unittest.TestCase):
    """Testes para reranking híbrido"""

    def test_hybrid_deduplication(self):
        """Testa deduplicação de resultados"""
        vector_chunks: list[dict] = [
            {"id": "chunk1", "vector_score": 0.8, "text": "Texto 1"}
        ]
        graph_chunks: list[dict] = [
            {"id": "chunk1", "graph_score": 0.9, "text": "Texto 1"},
            {"id": "chunk2", "graph_score": 0.7, "text": "Texto 2"}
        ]
        result = rerank_hybrid(vector_chunks, graph_chunks, alpha=0.6, beta=0.4, top_k=5)
        # chunk1 deve aparecer apenas uma vez
        ids = [r["id"] for r in result]
        self.assertEqual(ids.count("chunk1"), 1)

    def test_hybrid_weighting(self):
        """Testa ponderação dos pesos"""
        vector_chunks: list[dict] = [
            {"id": "a", "vector_score": 1.0, "text": "Alto vector"}
        ]
        graph_chunks: list[dict] = [
            {"id": "b", "graph_score": 1.0, "text": "Alto graph"}
        ]
        # Com alpha=0.8, vector deve pesar mais
        result = rerank_hybrid(vector_chunks, graph_chunks, alpha=0.8, beta=0.2, top_k=2)
        # O chunk "a" deve ter score híbrido maior
        self.assertGreater(result[0]["hybrid_score"], result[1]["hybrid_score"])


class TestExtractChunksFromGraph(unittest.TestCase):
    """Testes para extração de chunks do grafo"""

    def test_extract_chunks(self):
        """Testa extração de chunks de resultados Cypher"""
        graph_results = {
            "article_query": [
                {"node": {"text": "Artigo 5", "id_norma": "5728/2024"}}
            ],
            "norm_query": [
                {"node": {"text": "Norma completa", "id_norma": "5728/2024"}}
            ]
        }
        chunks = extract_chunks_from_graph(graph_results)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0]["text"], "Artigo 5")
        self.assertEqual(chunks[1]["text"], "Norma completa")


class TestCalculateGraphScore(unittest.TestCase):
    """Testes para cálculo de score do grafo"""

    def test_graph_score_calculation(self):
        """Testa cálculo de score baseado em relações"""
        graph_chunks: list[dict] = [
            {"id": "chunk1", "depth": 1, "relations": ["HAS_ARTIGO"]},
            {"id": "chunk2", "depth": 3, "relations": ["REGULAMENTA"]}
        ]
        score1 = calculate_graph_score("chunk1", graph_chunks)
        score2 = calculate_graph_score("chunk2", graph_chunks)
        # chunk1 deve ter score maior (mais próximo, mais relevante)
        self.assertGreater(score1, score2)


class TestHybridRetrieveIntegration(unittest.TestCase):
    """Testes de integração para hybrid_retrieve"""

    @patch('hybrid_retriever.extract_entities')
    @patch('hybrid_retriever.execute_cypher_queries')
    @patch('hybrid_retriever.VectorRetriever')
    def test_hybrid_retrieve_flow(self, mock_vector_retriever, mock_cypher, mock_extract):
        """Testa fluxo completo de hybrid_retrieve"""
        # Mock da extração de entidades
        mock_extract.return_value = ["artigo:5"]
        
        # Mock dos resultados Cypher
        mock_cypher.return_value = {
            "article_query": [
                {"node": {"text": "Artigo 5", "id_norma": "5728/2024"}}
            ]
        }
        
        # Mock do retriever vetorial
        mock_vector_instance = MagicMock()
        mock_vector_instance.retrieve.return_value = []
        mock_vector_retriever.return_value = mock_vector_instance
        
        # Executa
        from openrouter_embedder import OpenRouterEmbedder
        embedder = OpenRouterEmbedder(model_name="test")
        
        result_chunks, metadata = hybrid_retrieve(
            driver=None,  # Será mockado
            vector_index_name="legia",
            embedder=embedder,
            query_text="O que diz o artigo 5?",
            top_k=5,
            alpha=0.6,
            beta=0.4
        )
        
        # Verifica
        mock_extract.assert_called_once_with("O que diz o artigo 5?")


class TestRelationWeights(unittest.TestCase):
    """Testes para pesos das relações"""

    def test_relation_weights(self):
        """Testa pesos das relações (valores oficiais do schema)"""
        self.assertEqual(RELATION_WEIGHTS["HAS_ARTIGO"], 1.0)
        self.assertEqual(RELATION_WEIGHTS["BELONGS_TO"], 1.0)
        self.assertEqual(RELATION_WEIGHTS["NEXT_CHUNK"], 0.3)
        self.assertEqual(RELATION_WEIGHTS["GENERATES"], 1.0)
        self.assertEqual(RELATION_WEIGHTS["ALTERA"], 0.8)
        self.assertEqual(RELATION_WEIGHTS["REVOGA"], 0.9)
        self.assertEqual(RELATION_WEIGHTS["SUPERSEEDS"], 0.7)
        self.assertEqual(RELATION_WEIGHTS["RELATED_TO"], 0.4)
        self.assertEqual(RELATION_WEIGHTS["REGULAMENTA"], 0.8)
        self.assertEqual(RELATION_WEIGHTS["APLICA_A"], 0.6)
        self.assertEqual(RELATION_WEIGHTS["DISCUTE_SOBRE"], 0.7)
        self.assertEqual(RELATION_WEIGHTS["MENTIONS"], 0.5)
        self.assertEqual(RELATION_WEIGHTS["SIMILAR_TO"], 0.6)


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("🧪 TESTES - Hybrid GraphRAG")
    print("=" * 60)
    
    # Executa testes
    unittest.main(verbosity=2)
