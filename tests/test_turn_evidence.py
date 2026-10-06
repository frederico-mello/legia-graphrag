"""Evidencias por turno (change turn-evidence-and-corpus-stats, grupo A).

Cobre os criterios de aceitacao 1.1 a 1.6: identidade normativa por caminho
de recuperacao, preservacao de campos normativos na dedup de ranking, payload
por turno com os tres estados, trecho limitado a 400 caracteres, associacao
ao estado de sessao pela mensagem do assistente e documentacao do fluxo de
consulta.
"""

import os
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

with patch.dict(os.environ, {"NEO4J_PASSWORD": "test", "OPENROUTER_API_KEY": "test"}):
    from src.retrieval.pipeline import (
        STATUS_COM_EVIDENCIAS,
        STATUS_ERRO_CONSULTA,
        STATUS_SEM_RESULTADOS,
        TRECHO_MAXIMO,
        create_graph_pipeline,
        extrair_payload_turno,
        montar_evidencias,
        montar_filtros_usados,
        montar_payload_turno,
        run_graph_pipeline,
    )
    from src.retrieval.ranking import deduplicate_by_content, preserva_campos_normativos
    from src.retrieval.sources import SearchSource
    from src.ui import (
        build_ui,
        clear_conversation,
        evidencia_do_turno,
        evidencias_do_historico,
        respond,
        turn_id_da_mensagem,
    )

RAIZ = Path(__file__).resolve().parents[1]
DOC_FLUXO = RAIZ / "docs" / "architecture.md"
SPECS_TURNO = (
    RAIZ / "openspec" / "changes" / "turn-evidence-and-corpus-stats"
    / "specs" / "turn-evidence" / "spec.md",
    RAIZ / "openspec" / "specs" / "turn-evidence" / "spec.md",
)

MENSAGEM = "O que diz a norma sobre pos-graduacao?"
RESPOSTA = "resposta da LLM"


def _limiter_liberado() -> MagicMock:
    limiter = MagicMock()
    limiter.is_allowed.return_value = True
    return limiter


def _spec_turne_evidencia() -> Path | None:
    for caminho in SPECS_TURNO:
        if caminho.exists():
            return caminho
    return None


class TestIdentidadeNormativaPorCaminho(unittest.TestCase):
    """Criterio 1.1: norma e chunk identificados por caminho, sem inferencia."""

    def test_caminho_vetorial_separa_chunk_da_norma(self):
        (evidencia,) = montar_evidencias(
            [
                {
                    "id": "chunk-abc",
                    "norma_id": "106298",
                    "norma_tipo": "Resolucao",
                    "texto": "texto do chunk",
                    "source": "vector",
                    "score": 0.91,
                }
            ]
        )
        self.assertEqual(evidencia["norma_id"], "106298")
        self.assertEqual(evidencia["chunk_id"], "chunk-abc")
        self.assertNotEqual(evidencia["norma_id"], evidencia["chunk_id"])
        self.assertEqual(evidencia["norma_tipo"], "Resolucao")

    def test_caminho_do_grafo_usa_id_norma_dos_metadados_sem_chunk(self):
        (evidencia,) = montar_evidencias(
            [
                {
                    "id": "106298",
                    "source": "graph",
                    "graph_score": 1.0,
                    "metadata": {
                        "id_norma": "106298",
                        "tipo": "Resolucao",
                        "numero": "12/2024",
                    },
                    "texto": "ementa da norma",
                }
            ]
        )
        self.assertEqual(evidencia["norma_id"], "106298")
        self.assertEqual(evidencia["norma_tipo"], "Resolucao")
        self.assertEqual(evidencia["norma_numero"], "12/2024")
        self.assertNotIn(
            "chunk_id",
            evidencia,
            "id do caminho do grafo e identidade de norma, nao de chunk",
        )

    def test_fallback_semantico_normativo_ignora_id_ambiguo_como_chunk(self):
        (evidencia,) = montar_evidencias(
            [
                {
                    "id": "106298",
                    "source": "fulltext",
                    "norma_id": "106298",
                    "texto": "ementa recuperada",
                }
            ]
        )
        self.assertEqual(evidencia["norma_id"], "106298")
        self.assertNotIn("chunk_id", evidencia)

    def test_fallback_semantico_em_chunk_expoe_os_dois_identificadores(self):
        (evidencia,) = montar_evidencias(
            [
                {
                    "id": "chunk-9",
                    "source": "chunk",
                    "norma_id": "106298",
                    "texto": "texto do chunk fulltext",
                }
            ]
        )
        self.assertEqual(evidencia["norma_id"], "106298")
        self.assertEqual(evidencia["chunk_id"], "chunk-9")
        self.assertNotEqual(evidencia["norma_id"], evidencia["chunk_id"])

    def test_id_ambiguo_sem_identificacao_explicita_nao_vira_norma_nem_chunk(self):
        (evidencia,) = montar_evidencias(
            [{"id": "12345", "source": "semantic_fallback", "texto": "texto solto"}]
        )
        self.assertEqual(evidencia["norma_id"], "")
        self.assertNotIn("chunk_id", evidencia)

    def test_campos_normativos_sempre_presentes(self):
        (evidencia,) = montar_evidencias([{"id": "x", "source": "vector"}])
        for campo in ("norma_tipo", "norma_numero", "norma_id", "score", "trecho"):
            self.assertIn(campo, evidencia)


class TestScoreETrecho(unittest.TestCase):
    """Criterios 1.3 e 1.4: score de ranking e trecho limitado."""

    def test_prefere_hybrid_score_quando_existir(self):
        (evidencia,) = montar_evidencias(
            [
                {
                    "hybrid_score": 0.75,
                    "score": 0.99,
                    "graph_score": 0.5,
                    "texto": "texto",
                }
            ]
        )
        self.assertEqual(evidencia["score"], 0.75)

    def test_sem_hybrid_score_usa_o_score_do_caminho(self):
        (evidencia,) = montar_evidencias(
            [{"id": "c1", "source": "vector", "score": 0.87, "texto": "texto"}]
        )
        self.assertEqual(evidencia["score"], 0.87)

    def test_sem_hybrid_score_usa_graph_score_do_grafo(self):
        (evidencia,) = montar_evidencias(
            [{"id": "1", "source": "graph", "graph_score": 0.6, "texto": "texto"}]
        )
        self.assertEqual(evidencia["score"], 0.6)

    def test_trecho_acima_de_400_e_limitado_com_reticencias(self):
        texto = "x" * 500
        (evidencia,) = montar_evidencias(
            [
                {
                    "id": "chunk-longo",
                    "norma_id": "106298-2024-INTEGRAL",
                    "source": "vector",
                    "score": 0.5,
                    "texto": texto,
                }
            ]
        )
        self.assertEqual(len(evidencia["trecho"]), TRECHO_MAXIMO)
        self.assertEqual(len(evidencia["trecho"]), 400)
        self.assertTrue(evidencia["trecho"].endswith("..."))
        self.assertEqual(evidencia["norma_id"], "106298-2024-INTEGRAL")
        self.assertEqual(evidencia["chunk_id"], "chunk-longo")

    def test_trecho_dentro_do_limite_fica_integral(self):
        texto = "y" * 400
        (evidencia,) = montar_evidencias([{"texto": texto}])
        self.assertEqual(evidencia["trecho"], texto)
        self.assertFalse(evidencia["trecho"].endswith("..."))


class TestPayloadDoTurno(unittest.TestCase):
    """Criterio 1.3: payload por turno com status, evidencias e filtros."""

    FILTROS = montar_filtros_usados(
        modo="Hybrid",
        top_k=10,
        fontes=[SearchSource.LEGISLATION],
        alpha=0.6,
        beta=0.4,
    )

    RESULTADO = [
        {
            "id": "chunk-1",
            "norma_id": "106298",
            "norma_tipo": "Resolucao",
            "hybrid_score": 0.8,
            "texto": "ementa",
            "source": "vector",
        }
    ]

    def test_busca_concluida_com_resultados(self):
        payload = montar_payload_turno(
            consulta=MENSAGEM,
            resultados=self.RESULTADO,
            filtros_usados=self.FILTROS,
        )
        self.assertEqual(payload["status"], STATUS_COM_EVIDENCIAS)
        self.assertEqual(payload["turn_id"], payload["turn_id"])
        self.assertTrue(payload["turn_id"])
        self.assertEqual(payload["procurado"], MENSAGEM)
        self.assertEqual(payload["filtros_usados"], self.FILTROS)
        self.assertEqual(len(payload["evidencias"]), 1)
        self.assertEqual(payload["evidencias"][0]["norma_id"], "106298")

    def test_busca_concluida_sem_resultados(self):
        payload = montar_payload_turno(
            consulta=MENSAGEM,
            resultados=[],
            filtros_usados=self.FILTROS,
        )
        self.assertEqual(payload["status"], STATUS_SEM_RESULTADOS)
        self.assertEqual(payload["evidencias"], [])
        self.assertEqual(payload["procurado"], MENSAGEM)
        self.assertEqual(payload["filtros_usados"]["top_k"], 10)

    def test_falha_nao_vira_ausencia_de_resultados(self):
        payload = montar_payload_turno(
            consulta=MENSAGEM,
            resultados=self.RESULTADO,
            filtros_usados=self.FILTROS,
            status=STATUS_ERRO_CONSULTA,
        )
        self.assertEqual(payload["status"], STATUS_ERRO_CONSULTA)
        self.assertNotEqual(payload["status"], STATUS_SEM_RESULTADOS)
        self.assertEqual(payload["evidencias"], [])
        self.assertEqual(payload["procurado"], MENSAGEM)
        self.assertEqual(payload["filtros_usados"], self.FILTROS)

    def test_status_desconhecido_e_rejeitado(self):
        with self.assertRaises(ValueError):
            montar_payload_turno(status="qualquer_coisa")

    def test_turn_id_pode_ser_fornecido_pelo_caller(self):
        payload = montar_payload_turno(turn_id="turn-42", resultados=self.RESULTADO)
        self.assertEqual(payload["turn_id"], "turn-42")

    def test_filtros_do_hybrid_incluem_fontes_e_pesos(self):
        self.assertEqual(self.FILTROS["modo"], "Hybrid")
        self.assertEqual(self.FILTROS["top_k"], 10)
        self.assertEqual(self.FILTROS["alpha"], 0.6)
        self.assertEqual(self.FILTROS["beta"], 0.4)
        self.assertEqual(self.FILTROS["fontes"], ["legislacao"])

    def test_filtros_do_graph_nao_incluem_pesos_hibridos(self):
        filtros = montar_filtros_usados(
            modo="Graph", top_k=5, fontes=[SearchSource.NEWS]
        )
        self.assertEqual(filtros["modo"], "Graph")
        self.assertEqual(filtros["fontes"], ["noticias"])
        self.assertNotIn("alpha", filtros)
        self.assertNotIn("beta", filtros)

    def test_extrair_payload_turno_ignora_metadata_sem_payload(self):
        self.assertIsNone(extrair_payload_turno({}))
        self.assertIsNone(extrair_payload_turno(None))
        payload = {"turn_id": "t1", "status": STATUS_COM_EVIDENCIAS}
        self.assertEqual(extrair_payload_turno({"turn_evidence": payload}), payload)


class TestPipelineRegistraPayload(unittest.TestCase):
    """Criterio 1.3: o pipeline real registra o payload em graph_metadata."""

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

    class _Resposta:
        def __init__(self, content):
            self.content = content

    class _LLM:
        def invoke(self, *args, **kwargs):
            return TestPipelineRegistraPayload._Resposta(RESPOSTA)

        async def ainvoke(self, *args, **kwargs):
            return TestPipelineRegistraPayload._Resposta(RESPOSTA)

    def _pipeline(self):
        return create_graph_pipeline(
            driver=MagicMock(),
            llm=self._LLM(),
            top_k=5,
            include_graph_context=True,
            search_sources=[SearchSource.default()],
            chat_history=None,
        )

    def _executar(self, graph_retrieve):
        with patch("src.retrieval.hybrid.graph_retrieve", graph_retrieve):
            return run_graph_pipeline(self._pipeline(), MENSAGEM)

    def test_resultados_geram_status_com_evidencias(self):
        entrega = MagicMock(
            return_value=(self.RESULTADO_GRAFO, {}, {"chunks_returned": 1})
        )
        _, _, metadata = self._executar(entrega)

        payload = extrair_payload_turno(metadata)
        self.assertIsNotNone(payload, "payload do turno deve estar nos metadados")
        self.assertEqual(payload["status"], STATUS_COM_EVIDENCIAS)
        self.assertEqual(payload["procurado"], MENSAGEM)
        self.assertEqual(payload["filtros_usados"]["modo"], "Graph")
        self.assertEqual(payload["filtros_usados"]["top_k"], 5)
        self.assertEqual(payload["evidencias"][0]["norma_id"], "106298")
        self.assertEqual(payload["evidencias"][0]["score"], 1.0)

    def test_busca_concluida_vazia_gera_sem_resultados(self):
        entrega = MagicMock(return_value=({}, {}, {"chunks_returned": 0}))
        _, _, metadata = self._executar(entrega)

        payload = extrair_payload_turno(metadata)
        self.assertEqual(payload["status"], STATUS_SEM_RESULTADOS)
        self.assertNotEqual(payload["status"], STATUS_ERRO_CONSULTA)
        self.assertEqual(payload["evidencias"], [])
        self.assertEqual(payload["procurado"], MENSAGEM)

    def test_falha_de_execucao_nao_produz_payload_de_ausencia(self):
        falha = MagicMock(side_effect=ValueError("segredo interno"))
        with patch("src.retrieval.hybrid.graph_retrieve", falha), self.assertLogs(
            level="ERROR"
        ):
            with self.assertRaises(ValueError):
                run_graph_pipeline(self._pipeline(), MENSAGEM)


class TestRankingPreservaCamposNormativos(unittest.TestCase):
    """Criterio 1.2: dedup preenche campos vazios do vencedor."""

    def test_preenche_apenas_campos_vazios_do_vencedor(self):
        vencedor = {"norma_tipo": "Lei", "norma_numero": "", "norma_id": ""}
        perdedor = {"norma_tipo": "Decreto", "norma_numero": "10", "norma_id": "9"}
        preserva_campos_normativos(vencedor, perdedor)
        self.assertEqual(vencedor["norma_tipo"], "Lei")
        self.assertEqual(vencedor["norma_numero"], "10")
        self.assertEqual(vencedor["norma_id"], "9")

    def test_nao_sobrescreve_valores_ja_preenchidos(self):
        vencedor = {"norma_id": "1"}
        perdedor = {"norma_id": "2"}
        preserva_campos_normativos(vencedor, perdedor)
        self.assertEqual(vencedor["norma_id"], "1")

    def test_dedup_mantem_maior_score_e_completa_identificacao(self):
        duplicado = [
            {
                "texto": "mesma ementa",
                "hybrid_score": 0.9,
                "norma_tipo": "",
                "norma_numero": "",
                "norma_id": "",
            },
            {
                "texto": "mesma ementa",
                "hybrid_score": 0.5,
                "norma_tipo": "Resolucao",
                "norma_numero": "12/2024",
                "norma_id": "106298",
            },
        ]
        (resultado,) = deduplicate_by_content(duplicado, top_k=10)
        self.assertEqual(resultado["hybrid_score"], 0.9, "vencedor nao muda por score")
        self.assertEqual(resultado["norma_id"], "106298")
        self.assertEqual(resultado["norma_tipo"], "Resolucao")
        self.assertEqual(resultado["norma_numero"], "12/2024")

    def test_dedup_completa_o_vencedor_ja_presente_na_lista(self):
        duplicado = [
            {
                "texto": "mesma ementa",
                "hybrid_score": 0.9,
                "norma_id": "",
                "norma_tipo": "Lei",
                "norma_numero": "",
            },
            {
                "texto": "mesma ementa",
                "hybrid_score": 0.2,
                "norma_id": "777",
                "norma_numero": "1/2020",
                "norma_tipo": "Decreto",
            },
        ]
        resultado = deduplicate_by_content(duplicado, top_k=10)
        self.assertEqual(len(resultado), 1)
        (vencedor,) = resultado
        self.assertEqual(vencedor["hybrid_score"], 0.9)
        self.assertEqual(vencedor["norma_id"], "777")
        self.assertEqual(vencedor["norma_numero"], "1/2020")
        self.assertEqual(vencedor["norma_tipo"], "Lei")


class TestEstadoDeSessaoDaUI(unittest.TestCase):
    """Criterio 1.5: payload no estado, ligado a mensagem do assistente."""

    def _consultar(self, historico, estado=None, dispatch=None):
        if dispatch is None:
            dispatch = MagicMock(return_value=(RESPOSTA, "contexto", {}))
        with patch("src.ui.get_query_limiter", return_value=_limiter_liberado()), patch(
            "src.ui._dispatch_query", dispatch
        ):
            return respond(
                MENSAGEM,
                historico,
                SearchSource.LEGISLATION.value,
                "Hybrid",
                10,
                0.6,
                0.4,
                estado,
            )

    def _dispatch_com_payload(self, status, resultados):
        def _dispatch(mode, message, top_k, alpha, beta, chat_history, sources):
            payload = montar_payload_turno(
                consulta=message,
                resultados=resultados,
                filtros_usados=montar_filtros_usados(
                    modo=mode, top_k=top_k, fontes=sources, alpha=alpha, beta=beta
                ),
                status=status,
            )
            return RESPOSTA, "contexto", {"turn_evidence": payload}

        return MagicMock(side_effect=_dispatch)

    def test_turnos_distintos_ficam_recuperaveis_no_estado(self):
        estado = {}
        historico: list = []
        for numero in (1, 2):
            dispatch = self._dispatch_com_payload(
                STATUS_COM_EVIDENCIAS,
                [
                    {
                        "id": f"chunk-{numero}",
                        "norma_id": f"norma-{numero}",
                        "source": "vector",
                        "score": 0.5,
                        "texto": f"texto {numero}",
                    }
                ],
            )
            _, historico, _, estado = self._consultar(
                historico, estado=estado, dispatch=dispatch
            )

        self.assertEqual(len(estado), 2)
        turn_ids = [
            turn_id_da_mensagem(m) for m in historico if m["role"] == "assistant"
        ]
        self.assertEqual(len(set(turn_ids)), 2, "turnos devem ter ids distintos")
        for numero, turn_id in enumerate(turn_ids, start=1):
            self.assertIn(turn_id, estado)
            payload = estado[turn_id]
            self.assertEqual(payload["turn_id"], turn_id)
            self.assertEqual(payload["evidencias"][0]["norma_id"], f"norma-{numero}")

        recuperadas = evidencias_do_historico(historico, estado)
        self.assertEqual(len(recuperadas), 2)
        self.assertEqual(
            [p["evidencias"][0]["norma_id"] for p in recuperadas],
            ["norma-1", "norma-2"],
        )
        ultima = historico[-1]
        self.assertEqual(evidencia_do_turno(ultima, estado), estado[turn_ids[-1]])

    def test_consulta_falhada_registra_turno_nao_concluido(self):
        dispatch = MagicMock(side_effect=ValueError("segredo interno"))
        with self.assertLogs("src.ui", level="ERROR"):
            _, historico, _, estado = self._consultar([], dispatch=dispatch)

        self.assertEqual(len(estado), 1)
        (payload,) = list(estado.values())
        self.assertEqual(payload["status"], STATUS_ERRO_CONSULTA)
        self.assertNotEqual(payload["status"], STATUS_SEM_RESULTADOS)
        self.assertEqual(payload["evidencias"], [])
        self.assertEqual(payload["procurado"], MENSAGEM)
        self.assertEqual(payload["filtros_usados"]["modo"], "Hybrid")
        self.assertEqual(payload["filtros_usados"]["top_k"], 10)
        self.assertEqual(payload["filtros_usados"]["fontes"], ["legislacao"])

        assistente = historico[-1]
        self.assertEqual(turn_id_da_mensagem(assistente), payload["turn_id"])
        self.assertEqual(evidencia_do_turno(assistente, estado), payload)

    def test_mensagem_assistente_carrega_o_turn_id_em_metadata(self):
        dispatch = self._dispatch_com_payload(STATUS_COM_EVIDENCIAS, [])
        _, historico, _, estado = self._consultar([], dispatch=dispatch)

        assistente = historico[-1]
        self.assertEqual(assistente["role"], "assistant")
        self.assertEqual(assistente["content"], RESPOSTA)
        turn_id = turn_id_da_mensagem(assistente)
        self.assertIsNotNone(turn_id, "turn_id deve estar em metadata.id")
        self.assertIn(turn_id, estado)
        self.assertEqual(estado[turn_id]["turn_id"], turn_id)

    def test_gradio_preserva_metadata_id_e_descarta_payload_arbitrario(self):
        demo = build_ui()
        chatbot = next(
            bloco
            for bloco in demo.blocks.values()
            if type(bloco).__name__ == "Chatbot"
        )
        historico = [
            {"role": "user", "content": MENSAGEM},
            {
                "role": "assistant",
                "content": RESPOSTA,
                "metadata": {"id": "turn-7"},
                "evidencias": [{"norma_id": "106298"}],
            },
        ]

        processado = chatbot.postprocess(historico)
        volta = chatbot.preprocess(processado)

        self.assertEqual(volta[1]["metadata"]["id"], "turn-7")
        self.assertNotIn(
            "evidencias", volta[1], "payload arbitrario e descartado pelo Gradio"
        )

    def test_eventos_da_ui_ligam_o_estado_de_evidencias(self):
        demo = build_ui()
        evento_responder = next(
            (
                bloco
                for bloco in demo.fns.values()
                if getattr(bloco.fn, "__name__", "") == "respond"
            ),
            None,
        )
        self.assertIsNotNone(evento_responder, "evento de envio nao registrado")
        tipos_saida = [type(o).__name__ for o in evento_responder.outputs]
        self.assertEqual(len(tipos_saida), 4)
        self.assertIn("State", tipos_saida)

        evento_limpar = next(
            bloco
            for bloco in demo.fns.values()
            if getattr(bloco.fn, "__name__", "") == "clear_conversation"
        )
        tipos_limpeza = [type(o).__name__ for o in evento_limpar.outputs]
        self.assertEqual(len(tipos_limpeza), 3)
        self.assertIn("State", tipos_limpeza)

    def test_limpar_conversa_zera_os_tres_estados(self):
        dispatch = self._dispatch_com_payload(STATUS_COM_EVIDENCIAS, [])
        _, historico, _, estado = self._consultar([], dispatch=dispatch)
        self.assertTrue(estado)

        chatbot, contexto, evidencias = clear_conversation()
        self.assertEqual(chatbot, [])
        self.assertEqual(contexto, "")
        self.assertEqual(evidencias, {})
        self.assertEqual(
            evidencias_do_historico(historico, evidencias),
            [],
            "limpeza remove as evidencias da sessao",
        )


class TestDocumentacaoDoFluxoDeConsulta(unittest.TestCase):
    """Criterio 1.6: documentacao coincide com a spec turn-evidence."""

    def test_documenta_contrato_e_os_tres_estados(self):
        conteudo = DOC_FLUXO.read_text(encoding="utf-8")
        obrigatorios = [
            STATUS_COM_EVIDENCIAS,
            STATUS_SEM_RESULTADOS,
            STATUS_ERRO_CONSULTA,
            "turn_id",
            "status",
            "evidencias",
            "filtros_usados",
            "procurado",
            "norma_tipo",
            "norma_numero",
            "norma_id",
            "chunk_id",
            "score",
            "trecho",
            "metadata.id",
            "400",
        ]
        for termo in obrigatorios:
            with self.subTest(termo=termo):
                self.assertIn(termo, conteudo)

    def test_estados_documentados_sao_os_do_codigo(self):
        conteudo = DOC_FLUXO.read_text(encoding="utf-8")
        for status in (
            STATUS_COM_EVIDENCIAS,
            STATUS_SEM_RESULTADOS,
            STATUS_ERRO_CONSULTA,
        ):
            with self.subTest(status=status):
                self.assertIn(status, conteudo)
        self.assertEqual(
            (STATUS_COM_EVIDENCIAS, STATUS_SEM_RESULTADOS, STATUS_ERRO_CONSULTA),
            (
                "com_evidencias",
                "sem_resultados_apos_busca_concluida",
                "erro_ou_consulta_nao_concluida",
            ),
        )

    def test_spec_turn_evidence_cobre_os_mesmos_estados_e_campos(self):
        spec = _spec_turne_evidencia()
        if spec is None:
            self.skipTest("spec turn-evidence ainda nao esta no repositorio")
        conteudo = spec.read_text(encoding="utf-8")
        for termo in (
            STATUS_COM_EVIDENCIAS,
            STATUS_SEM_RESULTADOS,
            STATUS_ERRO_CONSULTA,
            "turn_id",
            "filtros_usados",
            "norma_tipo",
            "norma_numero",
            "norma_id",
            "chunk_id",
            "trecho",
        ):
            with self.subTest(termo=termo):
                self.assertIn(termo, conteudo)


if __name__ == "__main__":
    unittest.main()
