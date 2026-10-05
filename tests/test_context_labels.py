"""Rótulos do painel de contexto (change fix-ui-defects, itens 3.1 e 3.2).

Cobre:

- `_extract_result_label` compõe o rótulo só com dados normativos e usa
  "Fonte não identificada" como fallback, nunca o método de recuperação;
- `_build_results_section` não apresenta `source` (vector/graph/chunk/
  fulltext) como rótulo;
- a conversão de `semantic_fallback` preserva tipo, número e identificador
  normativo para que o rótulo consiga citar a norma, inclusive quando as
  buscas normativas entregam o identificador apenas em `id`.
"""

import os
import sys
import unittest

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")

from src.retrieval.entities import _semantic_norma_chunk  # noqa: E402
from src.retrieval.pipeline import (  # noqa: E402
    FALLBACK_LABEL,
    _build_results_section,
    _extract_result_label,
)

METODOS_RECUPERACAO = (
    "vector",
    "graph",
    "chunk",
    "fulltext",
    "semantic_fallback",
    "tema",
    "keyword",
)


class TestRotuloNormativo(unittest.TestCase):
    """Item 3.1: rótulo deriva dos dados normativos, nunca do método."""

    def test_rotulo_usa_tipo_e_numero_disponiveis(self):
        resultado = {"tipo": "Resolução", "numero": "12/2024", "source": "vector"}
        rotulo = _extract_result_label(resultado)
        self.assertEqual(rotulo, "Resolução 12/2024")
        self.assertNotIn("vector", rotulo)

    def test_rotulo_usa_norma_tipo_e_norma_id(self):
        resultado = {
            "norma_tipo": "Portaria",
            "norma_id": "PORTARIA_9",
            "source": "graph",
        }
        rotulo = _extract_result_label(resultado)
        self.assertEqual(rotulo, "Portaria PORTARIA_9")
        self.assertNotIn("graph", rotulo)

    def test_rotulo_usa_metadados_normativos(self):
        resultado = {
            "metadata": {"tipo": "Decreto", "id_norma": "DECRETO_1"},
            "source": "chunk",
        }
        rotulo = _extract_result_label(resultado)
        self.assertEqual(rotulo, "Decreto DECRETO_1")
        self.assertNotIn("chunk", rotulo)

    def test_rotulo_sem_metadados_normativos_usa_fallback(self):
        resultado = {"texto": "conteudo sem identificacao", "source": "fulltext"}
        rotulo = _extract_result_label(resultado)
        self.assertEqual(rotulo, "Fonte não identificada")
        self.assertEqual(rotulo, FALLBACK_LABEL)
        self.assertNotIn("fulltext", rotulo)

    def test_nenhum_metodo_de_recuperacao_vira_rotulo(self):
        for metodo in METODOS_RECUPERACAO:
            with self.subTest(metodo=metodo):
                rotulo = _extract_result_label({"source": metodo})
                self.assertEqual(rotulo, FALLBACK_LABEL)
                self.assertNotIn(metodo, rotulo)

    def test_id_de_reranking_nao_e_identificador_normativo(self):
        resultado = {"id": "chunk-abc123", "source": "chunk"}
        self.assertEqual(_extract_result_label(resultado), FALLBACK_LABEL)

    def test_apenas_tipo_ja_identifica_a_norma(self):
        resultado = {"norma_tipo": "Lei", "source": "vector"}
        self.assertEqual(_extract_result_label(resultado), "Lei")


class TestBuildResultsSection(unittest.TestCase):
    """Item 3.1: a seção de resultados não expõe o método de recuperação."""

    RESULTADOS = [
        {"texto": "ementa resolucao", "tipo": "Resolução", "numero": "12/2024", "source": "vector"},
        {"texto": "ementa portaria", "norma_tipo": "Portaria", "norma_id": "P_9", "source": "graph"},
        {"texto": "ementa sem metadados", "source": "fulltext"},
        {"texto": "ementa chunk", "source": "chunk"},
    ]

    def test_secao_rotula_com_dados_normativos_e_fallback(self):
        texto = "".join(_build_results_section(self.RESULTADOS))
        self.assertIn("[Resolução 12/2024]", texto)
        self.assertIn("[Portaria P_9]", texto)
        self.assertIn("[Fonte não identificada]", texto)

    def test_secao_nunca_apresenta_metodo_de_recuperacao(self):
        texto = "".join(_build_results_section(self.RESULTADOS))
        for metodo in METODOS_RECUPERACAO:
            with self.subTest(metodo=metodo):
                self.assertNotIn(f"[{metodo}]", texto)

    def test_secao_sem_resultados_nao_quebra(self):
        texto = "".join(_build_results_section([]))
        self.assertIn("Contexto do Grafo", texto)


class TestConversaoSemanticFallback(unittest.TestCase):
    """Item 3.2: tipo, número e identificador normativo sobrevivem à conversão.

    O caso real vem de ``fulltext_search_normas``, ``search_norms_via_themes``
    e ``search_by_keywords``: essas buscas entregam o identificador
    normativo apenas em ``id``.
    """

    RESULTADO_NORMATIVO = {
        "id": "106298",
        "texto": "ementa da norma",
        "ementa": "ementa da norma",
        "full_text": "texto completo",
        "tipo": "Portaria",
        "numero": "45/2020",
        "ano": "2020",
        "orgao": "PROGRAD",
        "score": 21.0,
        "source": "fulltext",
    }

    RESULTADO_POR_TEMA = {
        "id": "114525",
        "texto": "ementa por tema",
        "ementa": "ementa por tema",
        "full_text": "",
        "tipo": "Resolução",
        "numero": "7/2021",
        "ano": "2021",
        "orgao": "PROGRAD",
        "tema": "Tema X",
        "score": 3.0,
        "source": "tema",
    }

    RESULTADO_POR_KEYWORD = {
        "id": "98765",
        "texto": "ementa por keyword",
        "ementa": "ementa por keyword",
        "full_text": "",
        "tipo": "Decreto",
        "numero": "12/2019",
        "ano": "2019",
        "orgao": "PROGESP",
        "keywords": ["bolsa"],
        "score": 4.0,
        "source": "keyword",
    }

    def test_conversao_preserva_tipo_numero_e_identificador(self):
        chunk = _semantic_norma_chunk(self.RESULTADO_NORMATIVO, ["bolsa", "pesquisa"])
        self.assertEqual(chunk["norma_tipo"], "Portaria")
        self.assertEqual(chunk["norma_numero"], "45/2020")
        self.assertEqual(chunk["norma_id"], "106298")
        self.assertEqual(chunk["id"], "106298")

    def test_rotulo_resultante_cita_a_norma(self):
        chunk = _semantic_norma_chunk(self.RESULTADO_NORMATIVO, ["bolsa"])
        rotulo = _extract_result_label(chunk)
        self.assertEqual(rotulo, "Portaria 45/2020")
        self.assertIn("Portaria", rotulo)
        self.assertIn("45/2020", rotulo)
        self.assertNotIn("fulltext", rotulo)

    def test_fonte_tema_preserva_tema_e_identificador(self):
        chunk = _semantic_norma_chunk(self.RESULTADO_POR_TEMA, ["tema x"])
        self.assertEqual(chunk["norma_id"], "114525")
        self.assertEqual(chunk["tema"], "Tema X")
        self.assertEqual(_extract_result_label(chunk), "Resolução 7/2021")

    def test_fonte_keyword_preserva_keywords_e_identificador(self):
        chunk = _semantic_norma_chunk(self.RESULTADO_POR_KEYWORD, ["bolsa"])
        self.assertEqual(chunk["norma_id"], "98765")
        self.assertEqual(chunk["keywords"], ["bolsa"])
        self.assertEqual(_extract_result_label(chunk), "Decreto 12/2019")

    def test_rotulo_sem_tipo_usa_identificador_normativo(self):
        chunk = _semantic_norma_chunk(
            {"id": "114525", "texto": "t", "source": "fulltext"}, []
        )
        self.assertEqual(chunk["norma_id"], "114525")
        rotulo = _extract_result_label(chunk)
        self.assertEqual(rotulo, "114525")
        self.assertNotIn("fulltext", rotulo)

    def test_conversao_preserva_demais_campos_do_reranking(self):
        chunk = _semantic_norma_chunk(self.RESULTADO_NORMATIVO, ["termo"])
        self.assertEqual(chunk["id"], "106298")
        self.assertEqual(chunk["texto"], "ementa da norma")
        self.assertEqual(chunk["source"], "fulltext")
        self.assertEqual(chunk["graph_score"], min(21.0 / 20.0, 1.0))
        self.assertEqual(chunk["matched_terms"], ["termo"])
        self.assertIsNone(chunk["tema"])
        self.assertEqual(chunk["keywords"], [])

    def test_conversao_sem_metadados_normativos_usa_fallback(self):
        chunk = _semantic_norma_chunk(
            {"id": "sem-norma", "texto": "conteudo", "source": "chunk"}, []
        )
        self.assertEqual(chunk["norma_tipo"], "")
        self.assertEqual(chunk["norma_numero"], "")
        self.assertEqual(chunk["norma_id"], "")
        self.assertEqual(_extract_result_label(chunk), FALLBACK_LABEL)

    def test_resultado_sem_source_usa_fonte_padrao_do_fallback(self):
        chunk = _semantic_norma_chunk({"id": "x", "texto": "t"}, [])
        self.assertEqual(chunk["source"], "semantic_fallback")
        self.assertEqual(chunk["norma_id"], "")
        self.assertEqual(_extract_result_label(chunk), FALLBACK_LABEL)


if __name__ == "__main__":
    unittest.main()
