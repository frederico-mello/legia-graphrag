"""Contrato de falha dos adapters e fronteira de evidência (APPLY-FIX-A).

Cobre o BLOCKER (estado vazio inferido como busca concluída quando o
adapter converte exceção em lista vazia) e os dois MEDIUM do grupo A:

- um teste por adapter que lança exceção (os oito) e as duas sondas
  isentas, que só mantêm a isenção enquanto logarem a falha;
- composição do ``semantic_fallback`` (uma fonte fora do ar não derruba
  as demais nem a consulta inteira);
- status do turno no payload: falha vira ``erro_ou_consulta_nao_concluida``
  e busca concluída vazia continua sendo estado válido;
- preservação da identificação normativa que vem em ``metadata`` na
  deduplicação, sem trocar vencedor nem score;
- ``chunk_id`` sobrevivendo à troca de fonte feita pelo ranking até a
  fronteira da evidência;
- texto final exibido no chatbot, um caso por produtor (FIX-R2), com a
  reprodução do review usando driver indisponível.

Nenhum teste toca em ``src/graph_analysis``.
"""

import os
import unittest
from unittest.mock import MagicMock, patch

with patch.dict(os.environ, {"NEO4J_PASSWORD": "test", "OPENROUTER_API_KEY": "test"}):
    from src.retrieval import entities as ent
    from src.retrieval import hybrid as h
    from src.retrieval.chunks import extract_chunks_from_graph
    from src.retrieval.pipeline import (
        MENSAGEM_BUSCA_NAO_CONCLUIDA,
        STATUS_COM_EVIDENCIAS,
        STATUS_DE_EVIDENCIA,
        STATUS_ERRO_CONSULTA,
        STATUS_SEM_RESULTADOS,
        create_graph_pipeline,
        create_hybrid_pipeline,
        extrair_payload_turno,
        montar_evidencias,
        montar_payload_turno,
        run_graph_pipeline,
        run_hybrid_pipeline,
    )
    from src.retrieval.ranking import deduplicate_by_content, rerank_hybrid
    from src.retrieval.sources import SearchSource
    from src.ui import evidencia_do_turno, respond

MENSAGEM = "O que diz a norma sobre pos-graduacao?"
DETALHE_INTERNO = "neo4j travado"
TERMS = ["licenca", "premio"]


class _DriverComFalha:
    """Driver cujo ``session()`` levanta ConnectionError (reprodução do review)."""

    def session(self):
        raise ConnectionError(DETALHE_INTERNO)


class _SessaoVazia:
    """Sessão saudável que conclui a busca sem registros."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, *args, **kwargs):
        return self

    def data(self):
        return []

    def single(self):
        return None


class _DriverVazio:
    def session(self):
        return _SessaoVazia()


class _Embedder:
    def embed_query(self, text):
        return [0.1] * 8


class _EmbedderSemVetor:
    def embed_query(self, text):
        return []


class _EmbedderQuebrado:
    def embed_query(self, text):
        raise ConnectionError(DETALHE_INTERNO)


class _Resposta:
    def __init__(self, content: str):
        self.content = content


class _LLM:
    def invoke(self, *args, **kwargs):
        return _Resposta("resposta da LLM")

    async def ainvoke(self, *args, **kwargs):
        return _Resposta("resposta da LLM")


def _registros(logs) -> str:
    return "\n".join(logs.output)


class TestFalhaPorAdapter(unittest.TestCase):
    """Um teste por adapter que lança exceção (spec turn-evidence).

    Contrato: exceção capturada e logada no adapter, devolvida como
    marcador ``None`` distinto de ``[]`` (busca concluída sem itens).
    """

    def test_vector_search_falha_devolve_marcador_e_log(self):
        with self.assertLogs("src.retrieval.hybrid", level="ERROR") as logs:
            resultado = h._vector_search(_DriverComFalha(), "legia", [0.1], 5)
        self.assertIsNone(resultado, "falha não pode virar lista vazia")
        self.assertIn(DETALHE_INTERNO, _registros(logs))

        self.assertEqual(h._vector_search(_DriverVazio(), "legia", [0.1], 5), [])

    def test_graphrag_candidates_falha_devolve_marcador_e_log(self):
        with patch.object(
            h, "_get_graphrag_retriever", side_effect=ConnectionError(DETALHE_INTERNO)
        ), self.assertLogs("src.retrieval.hybrid", level="ERROR") as logs:
            resultado = h._graphrag_vector_candidates(
                _DriverComFalha(), _Embedder(), "q", "legia", 5
            )
        self.assertIsNone(resultado)
        self.assertIn(DETALHE_INTERNO, _registros(logs))

        sem_embedding = h._graphrag_vector_candidates(
            _DriverVazio(), _EmbedderSemVetor(), "q", "legia", 5
        )
        self.assertIsNone(
            sem_embedding, "embedding vazio é falha, não busca concluída vazia"
        )

    def test_do_vector_search_falha_de_embedding_devolve_marcador_e_log(self):
        with self.assertLogs("src.retrieval.hybrid", level="ERROR") as logs:
            resultado = h._do_vector_search_for_hybrid(
                _DriverComFalha(), _EmbedderQuebrado(), "q", "legia", 5
            )
        self.assertIsNone(resultado)
        self.assertIn(DETALHE_INTERNO, _registros(logs))

        sem_embedding = h._do_vector_search_for_hybrid(
            _DriverVazio(), _EmbedderSemVetor(), "q", "legia", 5
        )
        self.assertIsNone(sem_embedding)

        with patch.object(h, "_vector_search", return_value=None):
            self.assertIsNone(
                h._do_vector_search_for_hybrid(_DriverVazio(), _Embedder(), "q", "l", 5)
            )

    def test_fulltext_search_normas_falha_devolve_marcador_e_log(self):
        with self.assertLogs("src.retrieval.entities", level="ERROR") as logs:
            resultado = ent.fulltext_search_normas(_DriverComFalha(), TERMS)
        self.assertIsNone(resultado)
        self.assertIn(DETALHE_INTERNO, _registros(logs))

        self.assertEqual(ent.fulltext_search_normas(_DriverVazio(), TERMS), [])

    def test_fulltext_search_conceitos_falha_devolve_marcador_e_log(self):
        with self.assertLogs("src.retrieval.entities", level="ERROR") as logs:
            resultado = ent.fulltext_search_conceitos(_DriverComFalha(), TERMS)
        self.assertIsNone(resultado)
        self.assertIn(DETALHE_INTERNO, _registros(logs))

        self.assertEqual(ent.fulltext_search_conceitos(_DriverVazio(), TERMS), [])

    def test_search_norms_via_themes_falha_devolve_marcador_e_log(self):
        with self.assertLogs("src.retrieval.entities", level="ERROR") as logs:
            resultado = ent.search_norms_via_themes(_DriverComFalha(), TERMS)
        self.assertIsNone(resultado)
        self.assertIn(DETALHE_INTERNO, _registros(logs))

        self.assertEqual(ent.search_norms_via_themes(_DriverVazio(), TERMS), [])

    def test_search_by_keywords_falha_devolve_marcador_e_log(self):
        with self.assertLogs("src.retrieval.entities", level="ERROR") as logs:
            resultado = ent.search_by_keywords(_DriverComFalha(), TERMS)
        self.assertIsNone(resultado)
        self.assertIn(DETALHE_INTERNO, _registros(logs))

        self.assertEqual(ent.search_by_keywords(_DriverVazio(), TERMS), [])

    def test_search_chunks_fulltext_falha_devolve_marcador_e_log(self):
        with self.assertLogs("src.retrieval.entities", level="ERROR") as logs:
            resultado = ent.search_chunks_fulltext(_DriverComFalha(), TERMS)
        self.assertIsNone(resultado)
        self.assertIn(DETALHE_INTERNO, _registros(logs))

        self.assertEqual(ent.search_chunks_fulltext(_DriverVazio(), TERMS), [])


class TestSondasIsentasMantemLog(unittest.TestCase):
    """Sondas isentas do invariante: degradam, mas mantêm o log."""

    def test_fulltext_index_exists_degrada_com_log(self):
        with self.assertLogs("src.retrieval.hybrid", level="ERROR") as logs:
            existe = h._fulltext_index_exists(_DriverComFalha(), "qualquer_fulltext")
        self.assertFalse(existe, "sonda degrada para False")
        self.assertIn(DETALHE_INTERNO, _registros(logs))

    def test_ensure_chunk_fulltext_index_nao_levant_e_loga(self):
        with self.assertLogs("src.retrieval.entities", level="WARNING") as logs:
            resultado = ent._ensure_chunk_fulltext_index(_DriverComFalha())
        self.assertIsNone(resultado, "sonda não propaga a exceção")
        self.assertIn(DETALHE_INTERNO, _registros(logs))


class TestComposicaoDoFallback(unittest.TestCase):
    """A captura por future afeta só o slot da fonte que falhou."""

    def test_uma_fonte_fora_do_ar_nao_derruba_as_demais(self):
        com_tema = [
            {
                "id": "106298",
                "texto": "ementa recuperada pelo tema",
                "ementa": "ementa recuperada pelo tema",
                "full_text": "",
                "tipo": "Resolucao",
                "numero": "12/2024",
                "ano": 2024,
                "orgao": "UNESP",
                "tema": "licenca",
                "score": 3.0,
                "source": "tema",
            }
        ]
        with patch.object(
            ent, "fulltext_search_normas", side_effect=ConnectionError(DETALHE_INTERNO)
        ), patch.object(
            ent, "search_norms_via_themes", return_value=com_tema
        ), patch.object(
            ent, "search_by_keywords", return_value=[]
        ), patch.object(
            ent, "_ensure_chunk_fulltext_index"
        ), patch.object(
            ent, "search_chunks_fulltext", return_value=[]
        ), self.assertLogs(
            "src.retrieval.entities", level="ERROR"
        ) as logs:
            chunks, metadata = ent.semantic_fallback(
                _DriverVazio(), MENSAGEM, TERMS, top_k=5
            )

        self.assertIn(DETALHE_INTERNO, _registros(logs))
        fontes = metadata["resultado_por_fonte"]
        self.assertEqual(fontes["fulltext"], "falhou")
        self.assertEqual(fontes["tema"], "ok")
        self.assertEqual(fontes["keyword"], "vazio")
        self.assertEqual(fontes["chunk"], "vazio")
        self.assertTrue(
            chunks, "as fontes saudáveis continuam combinadas normalmente"
        )

    def test_fontes_nao_executadas_nao_entram_no_registro(self):
        with patch.object(ent, "_ensure_chunk_fulltext_index"), patch.object(
            ent, "search_chunks_fulltext", return_value=[]
        ):
            _, metadata = ent.semantic_fallback(
                _DriverVazio(), MENSAGEM, [], keywords=[], top_k=5
            )
        self.assertEqual(metadata["resultado_por_fonte"], {})


class TestStatusDoTurnoNaFronteira(unittest.TestCase):
    """BLOCKER: falha do adapter não vira busca concluída sem resultados."""

    def _pipeline(self, driver):
        return create_hybrid_pipeline(
            driver=driver,
            embedder=_Embedder(),
            llm=_LLM(),
            vector_index_name="legia",
            top_k=5,
            search_sources=[SearchSource.NEWS],
            chat_history=None,
        )

    def test_driver_fora_do_ar_vira_erro_e_nao_ausencia(self):
        with self.assertLogs("src.retrieval.hybrid", level="ERROR"):
            _, _, metadata = run_hybrid_pipeline(
                self._pipeline(_DriverComFalha()), MENSAGEM
            )

        payload = extrair_payload_turno(metadata)
        self.assertIsNotNone(payload, "o turno precisa ficar registrado")
        self.assertEqual(payload["status"], STATUS_ERRO_CONSULTA)
        self.assertNotEqual(payload["status"], STATUS_SEM_RESULTADOS)
        self.assertEqual(payload["evidencias"], [])
        self.assertEqual(payload["resultado_por_fonte"]["vector"], "falhou")
        self.assertEqual(payload["procurado"], MENSAGEM)
        self.assertEqual(payload["mensagem"], MENSAGEM_BUSCA_NAO_CONCLUIDA)
        self.assertNotIn(DETALHE_INTERNO, payload["mensagem"])
        self.assertNotIn("ConnectionError", payload["mensagem"])
        self.assertNotIn("Traceback", payload["mensagem"])

    def test_busca_concluida_vazia_continua_sendo_estado_valido(self):
        _, _, metadata = run_hybrid_pipeline(
            self._pipeline(_DriverVazio()), MENSAGEM
        )

        payload = extrair_payload_turno(metadata)
        self.assertEqual(payload["status"], STATUS_SEM_RESULTADOS)
        self.assertNotEqual(payload["status"], STATUS_ERRO_CONSULTA)
        self.assertEqual(payload["resultado_por_fonte"]["vector"], "vazio")
        self.assertEqual(payload["mensagem"], "")

    def test_driver_fora_do_ar_com_grafo_ativado_tambem_vira_erro(self):
        """Reprodução do review com a fonte que usa as duas pernas."""
        pipeline = create_hybrid_pipeline(
            driver=_DriverComFalha(),
            embedder=_Embedder(),
            llm=_LLM(),
            vector_index_name="legia",
            top_k=5,
            search_sources=[SearchSource.LEGISLATION],
            chat_history=None,
        )
        # O caminho do agente Cypher usa LLM; aqui só interessa a fronteira,
        # então ele devolve "sem resultados" sem rede.
        with patch.object(h, "execute_cypher_queries_agent", return_value={}), (
            self.assertLogs("src.retrieval.hybrid", level="ERROR")
        ):
            _, _, metadata = run_hybrid_pipeline(pipeline, MENSAGEM)

        payload = extrair_payload_turno(metadata)
        fontes = payload["resultado_por_fonte"]
        self.assertEqual(payload["status"], STATUS_ERRO_CONSULTA)
        self.assertEqual(fontes.get("vector"), "falhou")
        self.assertEqual(fontes.get("graph"), "vazio")
        # O fallback semântico rodou e cada fonte dele registra a própria
        # falha (nunca vazio).
        for fonte in ("fulltext", "tema", "keyword", "chunk"):
            self.assertEqual(fontes.get(fonte), "falhou", fonte)

    def test_falha_parcial_registra_cobertura_com_os_tres_status(self):
        """O par fonte -> outcome é gravado; o quarto status fica adiado."""
        payload = montar_payload_turno(
            consulta=MENSAGEM,
            resultados=[{"id": "chunk-1", "texto": "texto", "source": "vector"}],
            resultado_por_fonte={"vector": "falhou", "graph": "ok"},
        )
        self.assertEqual(payload["resultado_por_fonte"]["vector"], "falhou")
        self.assertEqual(payload["resultado_por_fonte"]["graph"], "ok")
        self.assertIn(payload["status"], STATUS_DE_EVIDENCIA)
        self.assertEqual(len(STATUS_DE_EVIDENCIA), 3, "não há quarto estado")

    def test_status_desconhecido_continua_rejeitado(self):
        with self.assertRaises(ValueError):
            montar_payload_turno(status="com_evidencias_parciais")


class TestDedupPreservaMetadataDoGrafo(unittest.TestCase):
    """MEDIUM: dedup lê os aliases de ``metadata`` dos chunks do grafo."""

    @staticmethod
    def _chunk_do_grafo(texto: str, props: dict) -> dict:
        """Formato real devolvido pelo adapter ``extract_chunks_from_graph``."""
        chunks = extract_chunks_from_graph(
            {"theme_norms": [{"n": {**props, "full_text": texto}}]}
        )
        return chunks[0]

    def test_vencedor_vetorial_recebe_identificacao_do_perdedor_de_grafo(self):
        texto = "ementa replicada nas duas fontes"
        grafo = self._chunk_do_grafo(
            texto, {"id_norma": "106298", "tipo": "Resolucao", "numero": "12/2024"}
        )
        self.assertEqual(grafo["source"], "graph")
        self.assertNotIn("norma_id", grafo, "o adapter do grafo só traz metadata")

        vencedor = {
            "id": "chunk-v",
            "texto": texto,
            "score": 0.9,
            "source": "vector",
            "hybrid_score": 0.9,
            "norma_tipo": "",
            "norma_numero": "",
            "norma_id": "",
        }
        perdedor = {**grafo, "hybrid_score": 0.4}

        resultado = deduplicate_by_content([vencedor, perdedor], top_k=10)

        self.assertEqual(len(resultado), 1)
        mantido = resultado[0]
        self.assertEqual(mantido["id"], "chunk-v", "vencedor não muda")
        self.assertEqual(mantido["hybrid_score"], 0.9, "score não muda")
        self.assertEqual(mantido["norma_id"], "106298")
        self.assertEqual(mantido["norma_tipo"], "Resolucao")
        self.assertEqual(mantido["norma_numero"], "12/2024")

        evidencia = montar_evidencias([mantido])[0]
        self.assertEqual(evidencia["norma_id"], "106298")
        self.assertEqual(evidencia["chunk_id"], "chunk-v")

    def test_vencedor_de_grafo_recebe_campos_planos_do_perdedor_vetorial(self):
        texto = "ementa replicada nas duas fontes"
        grafo = self._chunk_do_grafo(texto, {"id_norma": ""})
        vencedor = {
            "id": "chunk-v",
            "texto": texto,
            "score": 0.5,
            "source": "vector",
            "hybrid_score": 0.4,
            "norma_id": "9",
            "norma_tipo": "Lei",
            "norma_numero": "9/2020",
        }
        perdedor = {**grafo, "hybrid_score": 0.9}

        resultado = deduplicate_by_content([vencedor, perdedor], top_k=10)

        self.assertEqual(len(resultado), 1)
        mantido = resultado[0]
        self.assertEqual(mantido["source"], "graph", "vencedor não muda")
        self.assertEqual(mantido["hybrid_score"], 0.9, "score não muda")
        self.assertEqual(mantido["norma_id"], "9")
        self.assertEqual(mantido["norma_tipo"], "Lei")
        self.assertEqual(mantido["norma_numero"], "9/2020")

    def test_rerank_integra_dedup_sem_perder_identificacao(self):
        texto = "ementa replicada nas duas fontes"
        grafo = self._chunk_do_grafo(
            texto, {"id_norma": "106298", "tipo": "Resolucao", "numero": "12/2024"}
        )
        vector = [
            {
                "id": "chunk-v",
                "texto": texto,
                "score": 0.9,
                "source": "vector",
                "norma_tipo": "",
                "norma_numero": "",
                "norma_id": "",
            }
        ]

        resultado = rerank_hybrid(vector, [grafo], alpha=0.6, beta=0.4, top_k=10)

        self.assertEqual(len(resultado), 1)
        evidencia = montar_evidencias(resultado)[0]
        self.assertEqual(evidencia["norma_id"], "106298")
        self.assertEqual(evidencia["chunk_id"], "chunk-v")


class TestChunkIdSobreviveAteOPayload(unittest.TestCase):
    """MEDIUM: ``chunk_id`` gravado antes de o ranking trocar a fonte."""

    @staticmethod
    def _chunk_do_fallback() -> dict:
        """Formato real do fallback semântico (``source='chunk'``)."""
        return {
            "id": "chunk-77",
            "texto": "texto completo do chunk recuperado",
            "source": "chunk",
            "graph_score": 0.8,
            "matched_terms": ["licenca"],
            "norma_id": "106298",
        }

    def test_fronteira_usa_chunk_id_explicito_mesmo_com_fonte_graph(self):
        (evidencia,) = montar_evidencias(
            [
                {
                    "id": "chunk-77",
                    "chunk_id": "chunk-77",
                    "source": "graph",
                    "norma_id": "106298",
                    "texto": "texto",
                }
            ]
        )
        self.assertEqual(evidencia["chunk_id"], "chunk-77")
        self.assertEqual(evidencia["norma_id"], "106298")

    def test_rank_graph_only_preserva_chunk_id_do_fallback(self):
        resultado = h._rank_graph_only([self._chunk_do_fallback()], top_k=5)

        self.assertEqual(resultado[0]["source"], "graph", "a fonte troca")
        self.assertEqual(resultado[0]["chunk_id"], "chunk-77")

        payload = montar_payload_turno(resultados=resultado)
        evidencia = payload["evidencias"][0]
        self.assertEqual(evidencia["chunk_id"], "chunk-77")
        self.assertEqual(evidencia["norma_id"], "106298")
        self.assertNotEqual(evidencia["chunk_id"], evidencia["norma_id"])

    def test_rerank_preserva_chunk_id_antes_da_troca_de_fonte(self):
        vector = [
            {
                "id": "chunk-v",
                "texto": "outro texto qualquer",
                "score": 0.9,
                "source": "vector",
                "norma_id": "1",
            }
        ]
        graph_chunks = [self._chunk_do_fallback()]

        resultado = rerank_hybrid(vector, graph_chunks, alpha=0.6, beta=0.4, top_k=10)

        do_grafo = next(item for item in resultado if item["id"] == "chunk-77")
        self.assertEqual(do_grafo["source"], "graph", "a fonte troca")
        self.assertEqual(do_grafo["chunk_id"], "chunk-77")

        evidencia = montar_evidencias([do_grafo])[0]
        self.assertEqual(evidencia["chunk_id"], "chunk-77")
        self.assertEqual(evidencia["norma_id"], "106298")


class TestTextoFinalPorProdutor(unittest.TestCase):
    """FIX-R2: um caso por produtor do texto, asserindo o TEXTO FINAL.

    Produtores em ``pipeline.py``:

    - contexto vazio  -> "Não encontrei informações sobre ..." (legítimo
      com ``status=sem_resultados_apos_busca_concluida``);
    - score baixo     -> "Não encontrei informações confiáveis ..." com
      ``status=com_evidencias`` (mantido por decisão, ver spec
      ``turn-evidence``);
    - falha da busca  -> o texto de ausência NUNCA chega ao chatbot.

    A troca é condicionada ao status; nenhuma regra é aplicada só pelo
    formato do texto.
    """

    RESULTADO_FRACO = [
        {
            "id": "chunk-1",
            "texto": "texto recuperado com score fraco para a consulta",
            "norma_tipo": "Lei",
            "norma_numero": "1/2020",
            "norma_id": "1",
            "source": "graph",
            "graph_score": 0.05,
            "vector_score": 0.0,
            "hybrid_score": 0.05,
        }
    ]

    @staticmethod
    def _limiter_liberado() -> MagicMock:
        limiter = MagicMock()
        limiter.is_allowed.return_value = True
        return limiter

    def _respond_com_despacho(self, resposta: str, metadata: dict):
        """Leva ao chatbot um texto produzido pelo pipeline real."""
        with patch(
            "src.ui.get_query_limiter", return_value=self._limiter_liberado()
        ), patch(
            "src.ui._dispatch_query",
            return_value=(resposta, "contexto bruto", metadata),
        ):
            return respond(MENSAGEM, [], "legislacao", "Graph", 5, 0.6, 0.4)

    @staticmethod
    def _pipeline_hibrido(driver):
        return create_hybrid_pipeline(
            driver=driver,
            embedder=_Embedder(),
            llm=_LLM(),
            vector_index_name="legia",
            top_k=5,
            search_sources=[SearchSource.NEWS],
            chat_history=None,
        )

    def test_a_falha_do_driver_vira_mensagem_de_falha_no_chatbot(self):
        """(a) driver indisponível -> status de erro -> mensagem de falha.

        Reprodução do review: o chatbot não pode exibir o texto de vazio
        quando o payload diz que a consulta não concluiu.
        """
        with patch(
            "src.ui.get_query_limiter", return_value=self._limiter_liberado()
        ), patch(
            "src.legia_graphrag.create_openrouter_llm", return_value=_LLM()
        ), patch(
            "src.legia_graphrag.get_neo4j_driver", return_value=_DriverComFalha()
        ), patch.object(
            h, "execute_cypher_queries_direct", return_value={}
        ), patch.object(
            h, "execute_cypher_queries_agent", return_value={}
        ):
            _, historico, _, estado = respond(
                MENSAGEM, [], "legislacao", "Graph", 5, 0.6, 0.4
            )

        payload = evidencia_do_turno(historico[-1], estado)
        self.assertEqual(payload["status"], STATUS_ERRO_CONSULTA)

        texto_final = historico[-1]["content"]
        self.assertEqual(texto_final, MENSAGEM_BUSCA_NAO_CONCLUIDA)
        self.assertEqual(texto_final, payload["mensagem"])
        self.assertNotIn("encontrei", texto_final.lower())
        self.assertNotIn(DETALHE_INTERNO, texto_final)

    def test_b_vazio_legitimo_exibe_o_texto_de_ausencia(self):
        """(b) busca concluída vazia -> texto de ausência, sem troca."""
        resposta, _, metadata = run_hybrid_pipeline(
            self._pipeline_hibrido(_DriverVazio()), MENSAGEM
        )
        payload = extrair_payload_turno(metadata)
        self.assertEqual(payload["status"], STATUS_SEM_RESULTADOS)
        self.assertIn("não encontrei informações sobre", resposta.lower())

        _, historico, _, estado = self._respond_com_despacho(resposta, metadata)

        texto_final = historico[-1]["content"]
        self.assertEqual(texto_final, resposta)
        self.assertEqual(
            evidencia_do_turno(historico[-1], estado)["status"],
            STATUS_SEM_RESULTADOS,
        )

    def test_c_score_baixo_exibe_o_texto_de_baixa_confianca(self):
        """(c) score baixo com resultados -> texto de confiável, sem troca."""
        entrega = MagicMock(
            return_value=(self.RESULTADO_FRACO, {}, {"chunks_returned": 1})
        )
        # O pipeline captura o graph_retrieve na criação do step, então o
        # patch precisa cobrir a criação do pipeline.
        with patch("src.retrieval.hybrid.graph_retrieve", entrega):
            pipeline = create_graph_pipeline(
                driver=MagicMock(),
                llm=_LLM(),
                top_k=5,
                include_graph_context=True,
                search_sources=[SearchSource.default()],
                chat_history=None,
            )
            resposta, _, metadata = run_graph_pipeline(pipeline, MENSAGEM)

        payload = extrair_payload_turno(metadata)
        self.assertEqual(payload["status"], STATUS_COM_EVIDENCIAS)
        self.assertIn("confiáveis", resposta)
        self.assertNotIn("confiáveis", MENSAGEM_BUSCA_NAO_CONCLUIDA)

        _, historico, _, estado = self._respond_com_despacho(resposta, metadata)

        texto_final = historico[-1]["content"]
        self.assertEqual(texto_final, resposta)
        self.assertIn("confiáveis", texto_final)
        self.assertEqual(
            evidencia_do_turno(historico[-1], estado)["status"],
            STATUS_COM_EVIDENCIAS,
        )


if __name__ == "__main__":
    unittest.main()
