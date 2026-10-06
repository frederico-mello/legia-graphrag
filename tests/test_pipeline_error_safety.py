"""Seguranca de erros do pipeline (change fix-ui-defects, criterio 3).

Percorre o pipeline real (create_graph_pipeline + run_graph_pipeline /
run_hybrid_pipeline_async + respond) forcando (a) um ValueError lancado apos a
validacao da entrada e (b) uma falha do LLM, verificando que nenhum detalhe
interno chega ao texto exibido e que o traceback fica restrito ao log.

A falha e forcada na etapa de retrieval (graph_retrieve), que e a fronteira de
dados do pipeline; a composicao dos passos, o runner e o handler da UI rodam
de verdade.
"""

import asyncio
import os
import unittest
from unittest.mock import MagicMock, patch

with patch.dict(os.environ, {"NEO4J_PASSWORD": "test", "OPENROUTER_API_KEY": "test"}):
    from src.retrieval.pipeline import (
        create_graph_pipeline,
        run_graph_pipeline,
        run_hybrid_pipeline_async,
    )
    from src.retrieval.sources import SearchSource
    from src.ui import MENSAGEM_FALHA_PROCESSAMENTO, respond

MENSAGEM = "O que diz a norma sobre pos-graduacao?"
DETALHE_INTERNO = "segredo interno do banco"
DETALHE_LLM = "segredo interno do provedor LLM"

RESULTADO_GRAFO = [
    {
        "id": "106298",
        "texto": "Resolucao que rege a pos-graduacao na UNESP.",
        "norma_tipo": "Resolucao",
        "norma_numero": "12/2024",
        "norma_id": "106298",
        "source": "graph",
        "graph_score": 1.0,
        "vector_score": 0.0,
        "hybrid_score": 1.0,
    }
]
METADATA_GRAFO = {"entities": [], "chunks_returned": 1, "norms_returned": 1}

FRAGMENTOS_PROIBIDOS = (
    "Traceback",
    "ValueError",
    "RuntimeError",
    "Erro ao processar consulta",
    "Erro ao gerar resposta",
    "❌ Entrada inválida",
    "Nenhum resultado",
)


class _Resposta:
    def __init__(self, content: str):
        self.content = content


class _LLMFuncional:
    def invoke(self, *args, **kwargs):
        return _Resposta("resposta funcional da LLM")

    async def ainvoke(self, *args, **kwargs):
        return _Resposta("resposta funcional da LLM")


class _LLMComFalha:
    def invoke(self, *args, **kwargs):
        raise RuntimeError(DETALHE_LLM)

    async def ainvoke(self, *args, **kwargs):
        raise RuntimeError(DETALHE_LLM)


def _limiter_liberado() -> MagicMock:
    limiter = MagicMock()
    limiter.is_allowed.return_value = True
    return limiter


def _driver_falso() -> MagicMock:
    return MagicMock()


def _assert_mensagem_segura(test: unittest.TestCase, assistant: str, detalhe: str):
    test.assertEqual(assistant, MENSAGEM_FALHA_PROCESSAMENTO)
    test.assertNotIn(detalhe, assistant)
    for fragmento in FRAGMENTOS_PROIBIDOS:
        test.assertNotIn(fragmento, assistant)


class TestFalhaDoPipelineChegaAoHandlerSeguro(unittest.TestCase):
    """A falha do pipeline real e tratada pelo handler seguro da UI."""

    def _responder(self, llm, graph_retrieve):
        with patch("src.ui.get_query_limiter", return_value=_limiter_liberado()), patch(
            "src.legia_graphrag.create_openrouter_llm", return_value=llm
        ), patch(
            "src.legia_graphrag.get_neo4j_driver", return_value=_driver_falso()
        ), patch(
            "src.retrieval.hybrid.graph_retrieve", graph_retrieve
        ):
            return respond(MENSAGEM, [], "legislacao", "Graph", 5, 0.6, 0.4)

    def test_value_error_apos_validacao_exibe_mensagem_segura(self):
        falha = MagicMock(side_effect=ValueError(DETALHE_INTERNO))
        with self.assertLogs(level="ERROR") as registros:
            msg_out, history, context_out, _estado = self._responder(
                _LLMFuncional(), falha
            )

        assistant = history[-1]["content"]
        _assert_mensagem_segura(self, assistant, DETALHE_INTERNO)
        self.assertEqual((msg_out, context_out), ("", ""))

        log = "\n".join(registros.output)
        self.assertIn("Traceback", log)
        self.assertIn(DETALHE_INTERNO, log)

    def test_falha_do_llm_exibe_mensagem_segura(self):
        entrega = MagicMock(return_value=(RESULTADO_GRAFO, {}, METADATA_GRAFO))
        with self.assertLogs(level="ERROR") as registros:
            msg_out, history, context_out, _estado = self._responder(
                _LLMComFalha(), entrega
            )

        assistant = history[-1]["content"]
        _assert_mensagem_segura(self, assistant, DETALHE_LLM)
        self.assertEqual((msg_out, context_out), ("", ""))

        log = "\n".join(registros.output)
        self.assertIn("Traceback", log)
        self.assertIn(DETALHE_LLM, log)

    def test_falha_do_llm_nao_vira_resposta_de_ausencia_de_resultados(self):
        entrega = MagicMock(return_value=(RESULTADO_GRAFO, {}, METADATA_GRAFO))
        with self.assertLogs(level="ERROR"):
            _, history, context_out, _estado = self._responder(
                _LLMComFalha(), entrega
            )

        assistant = history[-1]["content"]
        self.assertNotIn("encontr", assistant)
        self.assertNotIn("⚠️", assistant)
        self.assertEqual(context_out, "")


class TestRunPipelinePropagaEmVezDeInterpolar(unittest.TestCase):
    """Os runners propagam a excecao original em vez de devolver texto com ``{e}``."""

    def _pipeline(self, llm):
        return create_graph_pipeline(
            driver=_driver_falso(),
            llm=llm,
            top_k=5,
            include_graph_context=True,
            search_sources=[SearchSource.default()],
            chat_history=None,
        )

    def test_run_graph_pipeline_propaga_a_excecao_original(self):
        falha = MagicMock(side_effect=ValueError(DETALHE_INTERNO))
        with patch("src.retrieval.hybrid.graph_retrieve", falha), self.assertLogs(
            level="ERROR"
        ):
            pipeline = self._pipeline(_LLMFuncional())
            with self.assertRaises(ValueError) as capturada:
                run_graph_pipeline(pipeline, MENSAGEM)

        self.assertEqual(str(capturada.exception), DETALHE_INTERNO)

    def test_run_hybrid_pipeline_async_propaga_a_excecao_original(self):
        falha = MagicMock(side_effect=ValueError(DETALHE_INTERNO))
        with patch("src.retrieval.hybrid.graph_retrieve", falha), self.assertLogs(
            level="ERROR"
        ):
            pipeline = self._pipeline(_LLMFuncional())
            with self.assertRaises(ValueError) as capturada:
                asyncio.run(run_hybrid_pipeline_async(pipeline, MENSAGEM))

        self.assertEqual(str(capturada.exception), DETALHE_INTERNO)


if __name__ == "__main__":
    unittest.main()
