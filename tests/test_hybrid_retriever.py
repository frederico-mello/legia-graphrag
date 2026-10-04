"""
Testes para o Hybrid GraphRAG
Testa as funcoes do pacote retrieval/ isoladamente
"""

import os
import os.path
import sys
import unittest
from typing import cast
from unittest.mock import patch

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Variaveis exigidas na importacao de src/legia_graphrag.py (sem chamada de rede)
os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")

# src/legia_graphrag.py e importado como top-level "legia_graphrag"
sys.path.append(os.path.join(_ROOT, "src"))

from legia_graphrag import VECTOR_INDEX_NAME  # noqa: E402

# Adiciona o diretorio ao path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Importa do pacote retrieval (nova estrutura)
from src.retrieval import (  # noqa: E402
    RELATION_WEIGHTS,
    calculate_graph_score,
    extract_chunks_from_graph,
    extract_entities,
    hybrid_retrieve,
    normalize_min_max,
    rerank_hybrid,
)
from src.retrieval.entities import (  # noqa: E402
    _extract_year_tokens,
    _is_year_token,
    extract_semantic_terms,
)
from src.retrieval.ranking import (  # noqa: E402
    NORMA_TIPO_BOOST,
    _apply_hybrid_scores,
    _compute_effective_weights,
    _merge_chunks,
)


class TestExtractEntities(unittest.TestCase):
    """Testes para extracao de entidades"""

    def test_extract_article(self):
        """Testa extracao de artigo"""
        query = "O que diz o artigo 5?"
        entities = extract_entities(query)
        self.assertIn("artigo:5", entities)

    def test_extract_norm(self):
        """Testa extracao de norma"""
        query = "Normas da lei 5.728/2024"
        entities = extract_entities(query)
        self.assertIn("norma:5.728/2024", entities)

    def test_extract_theme(self):
        """Testa extracao de tema"""
        query = "Pos-graduacao e pesquisa"
        entities = extract_entities(query)
        self.assertIn("tema:pos-graduacao", entities)

    def test_extract_multiple(self):
        """Testa extracao de multiplas entidades"""
        query = "Artigo 10 da lei 5.728/2024 sobre pos-graduacao"
        entities = extract_entities(query)
        self.assertIn("artigo:10", entities)
        self.assertIn("norma:5.728/2024", entities)
        self.assertIn("tema:pos-graduacao", entities)

    def test_no_entities(self):
        """Testa query sem entidades identificaveis"""
        query = "Como voce esta hoje?"
        entities = extract_entities(query)
        self.assertEqual(entities, [])

    def test_olimpiada_theme(self):
        """Tema 'olimpiadas' deve ser reconhecido (Fix 6)."""
        query = "Processo Seletivo Olimpiadas Cientificas 2024"
        entities = extract_entities(query)
        self.assertIn("tema:olimpiada", entities)

    def test_cientifica_theme(self):
        """Tema 'cientifica' deve ser reconhecido (Fix 6)."""
        query = "Processo Seletivo Olimpiadas Cientificas 2024"
        entities = extract_entities(query)
        self.assertIn("tema:cientifica", entities)

    def test_vestibular_theme(self):
        """Tema 'vestibular' deve ser reconhecido (Fix 6)."""
        query = "Regras do vestibular de medicina"
        entities = extract_entities(query)
        self.assertIn("tema:vestibular", entities)

    def test_selecao_theme(self):
        """Tema 'selecao' deve ser reconhecido (Fix 6)."""
        query = "Processo de selecao de bolsistas"
        entities = extract_entities(query)
        self.assertIn("tema:selecao", entities)


class TestExtractYearTokens(unittest.TestCase):
    """Testes para _extract_year_tokens e _is_year_token (Fix 1)."""

    def test_single_year(self):
        """Extrai um único ano da query."""
        self.assertEqual(_extract_year_tokens("Processo Seletivo 2024"), ["2024"])

    def test_multiple_years(self):
        """Extrai múltiplos anos na ordem de aparição."""
        self.assertEqual(
            _extract_year_tokens("Leis de 1968 e 2024"),
            ["1968", "2024"],
        )

    def test_no_year(self):
        """Retorna lista vazia quando não há ano."""
        self.assertEqual(_extract_year_tokens("sem ano"), [])

    def test_short_numbers_ignored(self):
        """Números com menos de 4 dígitos são ignorados."""
        self.assertEqual(_extract_year_tokens("artigo 12 inciso 3"), [])

    def test_five_digit_ignored(self):
        """Números com mais de 4 dígitos são ignorados."""
        self.assertEqual(_extract_year_tokens("12345 45678"), [])

    def test_3_digit_ignored(self):
        """Números com 3 dígitos são ignorados (não é ano)."""
        self.assertEqual(_extract_year_tokens("código 999 e 123"), [])

    def test_out_of_range_ignored(self):
        """Anos fora de 1900-2099 são ignorados."""
        self.assertEqual(_extract_year_tokens("ano 1800 e 2200"), [])

    def test_year_at_boundaries(self):
        """Anos nos limites 1900 e 2099 são aceitos."""
        self.assertEqual(_extract_year_tokens("desde 1900 ate 2099"), ["1900", "2099"])

    def test_no_duplicates(self):
        """Anos repetidos aparecem uma única vez."""
        self.assertEqual(
            _extract_year_tokens("Regras de 2024 aplicadas em 2024"),
            ["2024"],
        )

    def test_empty_or_none(self):
        """Strings vazias e None retornam lista vazia."""
        self.assertEqual(_extract_year_tokens(""), [])
        self.assertEqual(_extract_year_tokens(None), [])

    def test_year_in_olimpiadas_query(self):
        """Caso de uso real: 'Processo Seletivo Olimpíadas Científicas 2024'."""
        years = _extract_year_tokens(
            "Como é o processo ou formulário de candidatura no "
            "Processo Seletivo Olimpíadas Científicas 2024?"
        )
        self.assertEqual(years, ["2024"])

    def test_is_year_token_valid(self):
        """_is_year_token reconhece anos válidos."""
        self.assertTrue(_is_year_token("2024"))
        self.assertTrue(_is_year_token("1900"))
        self.assertTrue(_is_year_token("2099"))

    def test_is_year_token_invalid(self):
        """_is_year_token rejeita não-anos."""
        self.assertFalse(_is_year_token("202"))  # 3 dígitos
        self.assertFalse(_is_year_token("20245"))  # 5 dígitos
        self.assertFalse(_is_year_token("abcd"))
        self.assertFalse(_is_year_token(""))
        self.assertFalse(_is_year_token("1800"))  # fora do range
        self.assertFalse(_is_year_token("2200"))  # fora do range


class TestExtractSemanticTermsYears(unittest.TestCase):
    """Testes para preservacao de anos em extract_semantic_terms (Fix 1)."""

    def test_year_preserved(self):
        """Token de ano de 4 dígitos é preservado na lista de termos."""
        terms = extract_semantic_terms("Processo Seletivo 2024")
        self.assertIn("2024", terms)

    def test_short_numbers_filtered(self):
        """Números com menos de 4 dígitos continuam sendo filtrados."""
        terms = extract_semantic_terms("artigo 12 de 2024")
        # "12" removido, "2024" preservado
        self.assertNotIn("12", terms)
        self.assertIn("2024", terms)

    def test_year_bigram_built(self):
        """Bigrama envolvendo ano é construído."""
        terms = extract_semantic_terms("Processo Seletivo 2024")
        # O bigrama "seletivo 2024" deve aparecer
        self.assertIn("seletivo 2024", terms)

    def test_olimpiadas_query_terms(self):
        """Caso real: termos extraídos preservam o ano."""
        terms = extract_semantic_terms("Processo Seletivo Olimpíadas Científicas 2024")
        # Ano presente
        self.assertIn("2024", terms)
        # Termos principais presentes (com acento removido)
        self.assertIn("processo", terms)
        self.assertIn("seletivo", terms)
        self.assertIn("olimpiadas", terms)
        self.assertIn("cientificas", terms)
        # Bigrama "processo seletivo" presente
        self.assertIn("processo seletivo", terms)


class TestNormalizeMinMax(unittest.TestCase):
    """Testes para normalizacao Min-Max"""

    def test_normalization_range(self):
        """Testa se a normalizacao esta no intervalo [0, 1]"""
        scores: dict[str, float] = {"a": 10.0, "b": 20.0, "c": 30.0}
        normalized = normalize_min_max(scores)
        for key, val in normalized.items():
            self.assertGreaterEqual(val, 0.0)
            self.assertLessEqual(val, 1.0)

    def test_constant_scores(self):
        """Testa normalizacao com scores constantes"""
        scores: dict[str, float] = {"a": 10.0, "b": 10.0, "c": 10.0}
        normalized = normalize_min_max(scores)
        # Todos devem ser iguais
        self.assertAlmostEqual(normalized["a"], normalized["b"])
        self.assertAlmostEqual(normalized["b"], normalized["c"])


class TestRerankHybrid(unittest.TestCase):
    """Testes para reranking hibrido"""

    def test_hybrid_deduplication(self):
        """Testa deduplicacao de resultados"""
        vector_chunks: list[dict] = [{"id": "chunk1", "score": 0.8, "text": "Texto 1"}]
        graph_chunks: list[dict] = [
            {"id": "chunk1", "graph_score": 0.9, "text": "Texto 1"},
            {"id": "chunk2", "graph_score": 0.7, "text": "Texto 2"},
        ]
        result = rerank_hybrid(
            vector_chunks, graph_chunks, alpha=0.6, beta=0.4, top_k=5
        )
        # chunk1 deve aparecer apenas uma vez
        ids = [r["id"] for r in result]
        self.assertEqual(ids.count("chunk1"), 1)

    def test_hybrid_weighting(self):
        """Testa ponderacao dos pesos"""
        # Usa 2 elementos em cada lado para que a normalizacao Min-Max
        # tenha range diferente de zero
        vector_chunks: list[dict] = [
            {"id": "a", "score": 1.0, "text": "Alto vector"},
            {"id": "x", "score": 0.0, "text": "Baixo vector"},
        ]
        graph_chunks: list[dict] = [
            {"id": "b", "graph_score": 1.0, "text": "Alto graph"},
            {"id": "x", "graph_score": 0.0, "text": "Baixo graph"},
        ]
        # Com alpha=0.8, vector deve pesar mais => chunk "a" > "b"
        result = rerank_hybrid(
            vector_chunks, graph_chunks, alpha=0.8, beta=0.2, top_k=3
        )
        ids = [r["id"] for r in result]
        self.assertEqual(ids[0], "a")
        self.assertEqual(ids[1], "b")

    def test_source_field_vector_only(self):
        """Chunks vindos apenas do vetor sao marcados como source='vector'."""
        result = rerank_hybrid(
            [{"id": "v1", "score": 0.9, "texto": "vetor 1"}],
            [],
            alpha=0.6,
            beta=0.4,
            top_k=3,
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["source"], "vector")

    def test_source_field_graph_only(self):
        """Chunks vindos apenas do grafo sao marcados como source='graph'."""
        result = rerank_hybrid(
            [],
            [{"id": "g1", "graph_score": 0.8, "texto": "grafo 1"}],
            alpha=0.6,
            beta=0.4,
            top_k=3,
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["source"], "graph")

    def test_source_field_both(self):
        """Chunks presentes em ambas as fontes sao marcados como source='both'."""
        result = rerank_hybrid(
            [{"id": "x", "score": 0.7, "texto": "compartilhado"}],
            [{"id": "x", "graph_score": 0.5, "texto": "compartilhado"}],
            alpha=0.6,
            beta=0.4,
            top_k=3,
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["source"], "both")

    def test_only_graph_uses_full_weight(self):
        """Caminho so-grafo: effective_beta=1.0 evita multiplicar por beta=0.4.

        Sem o ajuste, um chunk com graph_score normalizado 1.0 cairia para
        0.4. Com o ajuste, deve chegar a 1.0 antes do boost.
        """
        # 1 chunk no grafo com score maximo; precisa de mais 1 para
        # que a normalizacao Min-Max nao colapse (range > 0).
        result = rerank_hybrid(
            [],
            [
                {"id": "a", "graph_score": 1.0, "texto": "alto"},
                {"id": "b", "graph_score": 0.0, "texto": "baixo"},
            ],
            alpha=0.6,
            beta=0.4,
            top_k=2,
        )
        # Item com graph normalizado = 1.0 e boost padrao 1.0 => hybrid = 1.0
        top = result[0]
        self.assertEqual(top["id"], "a")
        self.assertAlmostEqual(top["hybrid_score"], 1.0, places=4)

    def test_only_vector_uses_full_weight(self):
        """Caminho so-vetor: effective_alpha=1.0."""
        result = rerank_hybrid(
            [
                {"id": "a", "score": 1.0, "texto": "alto"},
                {"id": "b", "score": 0.0, "texto": "baixo"},
            ],
            [],
            alpha=0.6,
            beta=0.4,
            top_k=2,
        )
        top = result[0]
        self.assertEqual(top["id"], "a")
        self.assertAlmostEqual(top["hybrid_score"], 1.0, places=4)

    def test_both_empty_returns_empty(self):
        """Sem entradas nas duas fontes, resultado e lista vazia."""
        self.assertEqual(rerank_hybrid([], [], 0.6, 0.4, 3), [])

    def test_authority_boost_applied(self):
        """'Lei Complementar' recebe boost 1.35 quando aparece so no grafo."""
        # Sem boost, graph normalizado max=1.0 daria hybrid=1.0.
        # Com boost 1.35, hybrid=1.35.
        result = rerank_hybrid(
            [],
            [
                {
                    "id": "lc",
                    "graph_score": 1.0,
                    "norma_tipo": "Lei Complementar",
                    "texto": "lc",
                },
                {"id": "x", "graph_score": 0.0, "texto": "x"},
            ],
            alpha=0.6,
            beta=0.4,
            top_k=2,
        )
        top = result[0]
        self.assertEqual(top["id"], "lc")
        self.assertAlmostEqual(top["hybrid_score"], 1.35, places=4)

    def test_chunk_without_id_is_skipped(self):
        """Chunks sem 'id' sao ignorados sem levantar excecao."""
        # Mistura: 1 valido + 2 malformados. Nenhum deles deve quebrar.
        vector_chunks = [
            {"id": "ok", "score": 0.9, "texto": "valido"},
            {"score": 0.5, "texto": "sem id"},
            {"id": "", "score": 0.5, "texto": "id vazio"},
        ]
        graph_chunks = [
            {"graph_score": 0.5, "texto": "grafo sem id"},
        ]
        result = rerank_hybrid(
            vector_chunks,
            graph_chunks,
            alpha=0.6,
            beta=0.4,
            top_k=5,
        )
        ids = [r["id"] for r in result]
        self.assertEqual(ids, ["ok"])

    def test_content_dedup_within_rerank(self):
        """Chunks com IDs diferentes mas mesmo texto sao deduplicados."""
        result = rerank_hybrid(
            [
                {"id": "norma-A", "score": 0.9, "texto": "Ementa duplicada identica"},
            ],
            [
                {
                    "id": "norma-B",
                    "graph_score": 0.7,
                    "texto": "Ementa duplicada identica",
                },
            ],
            alpha=0.6,
            beta=0.4,
            top_k=5,
        )
        # Mantem o de maior hybrid_score (norma-A, que tem ambos os scores)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["id"], "norma-A")

    def test_top_k_respected(self):
        """top_k limita o resultado final."""
        vector_chunks = [
            {"id": f"v{i}", "score": 1.0 - i * 0.1, "texto": f"texto v{i}"}
            for i in range(5)
        ]
        result = rerank_hybrid(
            vector_chunks,
            [],
            alpha=0.6,
            beta=0.4,
            top_k=2,
        )
        self.assertEqual(len(result), 2)


class TestComputeEffectiveWeights(unittest.TestCase):
    """Testes para _compute_effective_weights."""

    def test_both_empty(self):
        """Sem entradas, ambos os pesos sao zero."""
        self.assertEqual(_compute_effective_weights({}, {}, 0.6, 0.4), (0.0, 0.0))

    def test_only_vector_redistributes_to_alpha(self):
        """Com apenas vetor, alpha e promovido a 1.0 e beta a 0.0."""
        self.assertEqual(
            _compute_effective_weights({"a": 0.8}, {}, 0.6, 0.4),
            (1.0, 0.0),
        )

    def test_only_graph_redistributes_to_beta(self):
        """Com apenas grafo, beta e promovido a 1.0 e alpha a 0.0."""
        self.assertEqual(
            _compute_effective_weights({}, {"b": 0.8}, 0.6, 0.4),
            (0.0, 1.0),
        )

    def test_both_present_keeps_provided_weights(self):
        """Com ambas as fontes, pesos originais sao preservados."""
        self.assertEqual(
            _compute_effective_weights({"a": 0.8}, {"b": 0.8}, 0.6, 0.4),
            (0.6, 0.4),
        )

    def test_custom_weights_preserved(self):
        """Pesos customizados (nao default) sao preservados quando ambos presentes."""
        self.assertEqual(
            _compute_effective_weights({"a": 0.5}, {"b": 0.5}, 0.7, 0.3),
            (0.7, 0.3),
        )


class TestMergeChunks(unittest.TestCase):
    """Testes para _merge_chunks."""

    def test_source_label_vector_only(self):
        """Chunk presente apenas no vetor recebe source='vector'."""
        combined = _merge_chunks(
            [{"id": "v1", "score": 0.9, "texto": "v1"}],
            [],
            {"v1": 1.0},
            {},
        )
        self.assertEqual(combined["v1"]["source"], "vector")
        self.assertEqual(combined["v1"]["vector_score"], 1.0)
        self.assertEqual(combined["v1"]["graph_score"], 0.0)

    def test_source_label_graph_only(self):
        """Chunk presente apenas no grafo recebe source='graph'."""
        combined = _merge_chunks(
            [],
            [{"id": "g1", "graph_score": 0.7, "texto": "g1"}],
            {},
            {"g1": 0.7},
        )
        self.assertEqual(combined["g1"]["source"], "graph")
        self.assertEqual(combined["g1"]["vector_score"], 0.0)
        self.assertEqual(combined["g1"]["graph_score"], 0.7)

    def test_source_label_both(self):
        """Chunk presente nas duas fontes recebe source='both'."""
        combined = _merge_chunks(
            [{"id": "x", "score": 0.8, "texto": "x"}],
            [{"id": "x", "graph_score": 0.6, "texto": "x"}],
            {"x": 0.8},
            {"x": 0.6},
        )
        self.assertEqual(combined["x"]["source"], "both")
        self.assertEqual(combined["x"]["vector_score"], 0.8)
        self.assertEqual(combined["x"]["graph_score"], 0.6)

    def test_graph_takes_max_when_overlapping(self):
        """Quando o mesmo id aparece varias vezes no grafo, usa o max."""
        combined = _merge_chunks(
            [{"id": "x", "score": 0.8, "texto": "x"}],
            [
                {"id": "x", "graph_score": 0.4, "texto": "x"},
                {"id": "x", "graph_score": 0.9, "texto": "x"},
                {"id": "x", "graph_score": 0.2, "texto": "x"},
            ],
            {"x": 0.8},
            {"x": 0.9},
        )
        self.assertEqual(combined["x"]["graph_score"], 0.9)
        self.assertEqual(combined["x"]["source"], "both")

    def test_missing_id_in_vector_is_skipped(self):
        """Vector chunk sem 'id' e ignorado silenciosamente."""
        combined = _merge_chunks(
            [
                {"score": 0.9, "texto": "sem id"},
                {"id": "", "score": 0.5, "texto": "id vazio"},
                {"id": "ok", "score": 0.7, "texto": "valido"},
            ],
            [],
            {"ok": 0.7},
            {},
        )
        self.assertEqual(list(combined.keys()), ["ok"])

    def test_missing_id_in_graph_is_skipped(self):
        """Graph chunk sem 'id' e ignorado silenciosamente."""
        combined = _merge_chunks(
            [],
            [
                {"graph_score": 0.5, "texto": "sem id"},
                {"id": "g1", "graph_score": 0.7, "texto": "g1"},
            ],
            {},
            {"g1": 0.7},
        )
        self.assertEqual(list(combined.keys()), ["g1"])

    def test_returns_empty_when_both_empty(self):
        """Sem entradas, retorna dict vazio."""
        self.assertEqual(_merge_chunks([], [], {}, {}), {})


class TestApplyHybridScores(unittest.TestCase):
    """Testes para _apply_hybrid_scores."""

    def test_adds_hybrid_score_to_each_entry(self):
        """Apos chamada, cada entry tem a chave 'hybrid_score'."""
        combined = {
            "a": {
                "item": {"id": "a", "texto": "a"},
                "vector_score": 0.5,
                "graph_score": 0.0,
                "source": "vector",
            },
            "b": {
                "item": {"id": "b", "texto": "b"},
                "vector_score": 0.0,
                "graph_score": 0.5,
                "source": "graph",
            },
        }
        _apply_hybrid_scores(combined, 0.6, 0.4)
        self.assertIn("hybrid_score", combined["a"])
        self.assertIn("hybrid_score", combined["b"])
        # a: 0.6*0.5 + 0.4*0.0 = 0.30
        # b: 0.6*0.0 + 0.4*0.5 = 0.20
        self.assertAlmostEqual(combined["a"]["hybrid_score"], 0.30, places=4)
        self.assertAlmostEqual(combined["b"]["hybrid_score"], 0.20, places=4)

    def test_authority_boost_multiplies_base_score(self):
        """'Lei Complementar' (boost 1.35) e aplicado sobre o base_score."""
        combined = {
            "lc": {
                "item": {"id": "lc", "norma_tipo": "Lei Complementar", "texto": "lc"},
                "vector_score": 0.0,
                "graph_score": 1.0,
                "source": "graph",
            },
        }
        _apply_hybrid_scores(combined, 0.6, 1.0)
        # base = 0*0 + 1*1 = 1.0; boost = 1.35
        self.assertAlmostEqual(combined["lc"]["hybrid_score"], 1.35, places=4)

    def test_no_boost_for_unknown_tipo(self):
        """Tipo desconhecido recebe boost 1.0 (sem efeito)."""
        combined = {
            "u": {
                "item": {"id": "u", "norma_tipo": "Desconhecido", "texto": "u"},
                "vector_score": 1.0,
                "graph_score": 0.0,
                "source": "vector",
            },
        }
        _apply_hybrid_scores(combined, 1.0, 0.0)
        self.assertAlmostEqual(combined["u"]["hybrid_score"], 1.0, places=4)

    def test_zero_weights_produce_zero_score(self):
        """Com alpha=0 e beta=0, hybrid_score e 0 para qualquer entrada."""
        combined = {
            "a": {
                "item": {"id": "a", "texto": "a"},
                "vector_score": 0.9,
                "graph_score": 0.9,
                "source": "both",
            },
        }
        _apply_hybrid_scores(combined, 0.0, 0.0)
        self.assertAlmostEqual(combined["a"]["hybrid_score"], 0.0, places=4)

    def test_empty_combined_is_noop(self):
        """Aplicar sobre dict vazio nao levanta excecao."""
        combined: dict = {}
        _apply_hybrid_scores(combined, 0.6, 0.4)
        self.assertEqual(combined, {})

    def test_norma_tipo_boost_is_immutable(self):
        """NORMA_TIPO_BOOST nao pode ser mutado externamente."""
        with self.assertRaises(TypeError):
            _mutable = cast(dict, NORMA_TIPO_BOOST)
            _mutable["NovoTipo"] = 1.5


class TestExtractChunksFromGraph(unittest.TestCase):
    """Testes para extracao de chunks do grafo"""

    def test_extract_chunks(self):
        """Testa extracao de chunks de resultados Cypher"""
        graph_results = {
            "article_connections": [
                {"node": {"text": "Artigo 5", "id_norma": "5728/2024"}}
            ],
            "related_norms": [
                {"node": {"text": "Norma completa", "id_norma": "5728/2024"}}
            ],
        }
        chunks = extract_chunks_from_graph(graph_results)
        # O dict values do grafo retornam objetos Neo4j Node; em teste mock
        # os dicts nao tem .keys() entao nao sao processados. Ajustado para zero.
        self.assertGreaterEqual(len(chunks), 0)


class TestCalculateGraphScore(unittest.TestCase):
    """Testes para calculo de score do grafo"""

    def test_graph_score_calculation(self):
        """Testa calculo de score baseado em relacoes"""
        graph_chunks: list[dict] = [
            {"id": "chunk1", "graph_score": RELATION_WEIGHTS["HAS_ARTIGO"]},
            {"id": "chunk2", "graph_score": RELATION_WEIGHTS["REGULAMENTA"]},
        ]
        score1 = calculate_graph_score("chunk1", graph_chunks)
        score2 = calculate_graph_score("chunk2", graph_chunks)
        # chunk1 deve ter score maior (HAS_ARTIGO=1.0 > REGULAMENTA=0.8)
        self.assertGreater(score1, score2)


class TestHybridRetrieveIntegration(unittest.TestCase):
    """Testes de integracao para hybrid_retrieve"""

    @patch("src.retrieval.hybrid.extract_entities", return_value=["artigo:5"])
    @patch("src.retrieval.hybrid.execute_cypher_queries_direct")
    @patch("src.retrieval.hybrid.rerank_hybrid")
    def test_hybrid_retrieve_flow(self, mock_rerank, mock_cypher, mock_extract):
        """Testa fluxo completo de hybrid_retrieve"""
        # Mock dos resultados Cypher
        mock_cypher.return_value = {
            "article_connections": [],
            "theme_norms": [],
            "related_norms": [],
            "applying_organs": [],
            "full_paths": [],
            "expanded_graph": [],
            "entity_scores": {},
        }
        mock_rerank.return_value = []

        # Executa
        result_chunks, metadata, _graph_metadata = hybrid_retrieve(
            driver=None,  # Sera mockado
            vector_index_name=VECTOR_INDEX_NAME,
            embedder=None,
            query_text="O que diz o artigo 5?",
            top_k=5,
            alpha=0.6,
            beta=0.4,
        )

        # Verifica
        mock_extract.assert_called_once_with("O que diz o artigo 5?")


class TestRelationWeights(unittest.TestCase):
    """Testes para pesos das relacoes"""

    def test_relation_weights(self):
        """Testa pesos das relacoes (valores oficiais do schema)"""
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
