"""
Testes para as funcoes de UI (src/ui.py)

Cobre _normalize_sources, _convert_gradio_item, _formatar_historico_gradio.
O import do modulo ui.py dispara require_env no legia_graphrag,
portanto as variaveis de ambiente sao injetadas antes do import.
"""

import os
import unittest
from typing import get_args, get_type_hints
from unittest.mock import MagicMock, patch

# Injeta variaveis obrigatorias para evitar falha no import
with patch.dict(os.environ, {"NEO4J_PASSWORD": "test", "OPENROUTER_API_KEY": "test"}):
    from src.ui import (
        _convert_gradio_item,
        _dispatch_query,
        _formatar_historico_gradio,
        _normalize_sources,
        respond,
    )
    from src.retrieval.sources import SearchSource


class TestNormalizeSources(unittest.TestCase):
    """Testes para _normalize_sources"""

    def test_none_returns_default(self):
        result = _normalize_sources(None)
        self.assertEqual(result, [SearchSource.default()])
        self.assertEqual(result, [SearchSource.LEGISLATION])

    def test_string_legislacao(self):
        result = _normalize_sources("legislacao")
        self.assertEqual(result, [SearchSource.LEGISLATION])

    def test_string_noticias(self):
        result = _normalize_sources("noticias")
        self.assertEqual(result, [SearchSource.NEWS])

    def test_string_partial_match_legislacao(self):
        result = _normalize_sources("legis")
        self.assertEqual(result, [SearchSource.LEGISLATION])

    def test_string_partial_match_noticias(self):
        result = _normalize_sources("noticia")
        self.assertEqual(result, [SearchSource.NEWS])

    def test_string_unknown_falls_back_to_default(self):
        result = _normalize_sources("xyz_inexistente")
        self.assertEqual(result, [SearchSource.LEGISLATION])

    def test_list_of_strings(self):
        result = _normalize_sources(["legislacao", "noticias"])
        self.assertEqual(result, [SearchSource.LEGISLATION, SearchSource.NEWS])

    def test_list_mixed(self):
        result = _normalize_sources(["legislacao", "noticia", "desconhecido"])
        self.assertEqual(
            result,
            [SearchSource.LEGISLATION, SearchSource.NEWS, SearchSource.LEGISLATION],
        )

    def test_empty_list_returns_empty(self):
        result = _normalize_sources([])
        self.assertEqual(result, [])

    def test_non_iterable_int_returns_default(self):
        result = _normalize_sources(42)
        self.assertEqual(result, [SearchSource.LEGISLATION])

    def test_empty_string_returns_default(self):
        result = _normalize_sources("")
        self.assertEqual(result, [SearchSource.LEGISLATION])


class TestConvertGradioItem(unittest.TestCase):
    """Testes para _convert_gradio_item"""

    # --- dict (Gradio 6.x "messages" format) ---

    def test_dict_user_role(self):
        item = {"role": "user", "content": "ola"}
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "user", "content": "ola"}])

    def test_dict_assistant_role(self):
        item = {"role": "assistant", "content": "resposta"}
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "assistant", "content": "resposta"}])

    def test_dict_system_role(self):
        item = {"role": "system", "content": "instrucao"}
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "system", "content": "instrucao"}])

    def test_dict_unknown_role_returns_empty(self):
        item = {"role": "tool", "content": "dados"}
        result = _convert_gradio_item(item)
        self.assertEqual(result, [])

    def test_dict_missing_role_defaults_to_user(self):
        item = {"content": "sem role"}
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "user", "content": "sem role"}])

    def test_dict_missing_content_defaults_to_empty_string(self):
        item = {"role": "user"}
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "user", "content": ""}])

    def test_dict_empty(self):
        item = {}
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "user", "content": ""}])

    # --- tuple/list (formato antigo Gradio 4) ---

    def test_tuple_user_and_assistant(self):
        item = ("pergunta", "resposta")
        result = _convert_gradio_item(item)
        self.assertEqual(
            result,
            [
                {"role": "user", "content": "pergunta"},
                {"role": "assistant", "content": "resposta"},
            ],
        )

    def test_tuple_user_only(self):
        item = ("pergunta",)
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "user", "content": "pergunta"}])

    def test_tuple_user_none_assistant(self):
        item = ("pergunta", None)
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "user", "content": "pergunta"}])

    def test_tuple_none_user_assistant(self):
        item = (None, "resposta")
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "assistant", "content": "resposta"}])

    def test_tuple_empty_string_user(self):
        item = ("", "resposta")
        result = _convert_gradio_item(item)
        self.assertEqual(result, [{"role": "assistant", "content": "resposta"}])

    def test_list_user_and_assistant(self):
        item = ["pergunta", "resposta"]
        result = _convert_gradio_item(item)
        self.assertEqual(
            result,
            [
                {"role": "user", "content": "pergunta"},
                {"role": "assistant", "content": "resposta"},
            ],
        )

    def test_tuple_extra_elements_ignored(self):
        item = ("pergunta", "resposta", "extra")
        result = _convert_gradio_item(item)
        self.assertEqual(
            result,
            [
                {"role": "user", "content": "pergunta"},
                {"role": "assistant", "content": "resposta"},
            ],
        )

    def test_empty_tuple_returns_empty(self):
        item = ()
        result = _convert_gradio_item(item)
        self.assertEqual(result, [])

    def test_empty_list_returns_empty(self):
        item = []
        result = _convert_gradio_item(item)
        self.assertEqual(result, [])

    # --- tipos inesperados ---

    def test_int_returns_empty(self):
        item = 42
        result = _convert_gradio_item(item)
        self.assertEqual(result, [])

    def test_string_returns_empty(self):
        item = "string solta"
        result = _convert_gradio_item(item)
        self.assertEqual(result, [])

    def test_none_returns_empty(self):
        item = None
        result = _convert_gradio_item(item)
        self.assertEqual(result, [])

    def test_bool_returns_empty(self):
        item = True
        result = _convert_gradio_item(item)
        self.assertEqual(result, [])


class TestFormatarHistoricoGradio(unittest.TestCase):
    """Testes para _formatar_historico_gradio"""

    def test_none_returns_empty(self):
        result = _formatar_historico_gradio(None)
        self.assertEqual(result, [])

    def test_empty_list_returns_empty(self):
        result = _formatar_historico_gradio([])
        self.assertEqual(result, [])

    def test_only_dicts_new_format(self):
        history = [
            {"role": "user", "content": "ola"},
            {"role": "assistant", "content": "oi"},
            {"role": "user", "content": "tudo bem?"},
        ]
        result = _formatar_historico_gradio(history)
        self.assertEqual(
            result,
            [
                {"role": "user", "content": "ola"},
                {"role": "assistant", "content": "oi"},
                {"role": "user", "content": "tudo bem?"},
            ],
        )

    def test_only_tuples_old_format(self):
        history = [
            ("pergunta 1", "resposta 1"),
            ("pergunta 2", "resposta 2"),
        ]
        result = _formatar_historico_gradio(history)
        self.assertEqual(
            result,
            [
                {"role": "user", "content": "pergunta 1"},
                {"role": "assistant", "content": "resposta 1"},
                {"role": "user", "content": "pergunta 2"},
                {"role": "assistant", "content": "resposta 2"},
            ],
        )

    def test_mixed_formats(self):
        history = [
            {"role": "user", "content": "ola"},
            ("pergunta", "resposta"),
            {"role": "assistant", "content": "complemento"},
        ]
        result = _formatar_historico_gradio(history)
        self.assertEqual(
            result,
            [
                {"role": "user", "content": "ola"},
                {"role": "user", "content": "pergunta"},
                {"role": "assistant", "content": "resposta"},
                {"role": "assistant", "content": "complemento"},
            ],
        )

    def test_skips_unknown_items(self):
        history = [
            {"role": "user", "content": "valido"},
            42,
            "string solta",
            None,
            {"role": "tool", "content": "ignorado"},
            {"role": "assistant", "content": "valida"},
        ]
        result = _formatar_historico_gradio(history)
        self.assertEqual(
            result,
            [
                {"role": "user", "content": "valido"},
                {"role": "assistant", "content": "valida"},
            ],
        )

    def test_system_messages_preserved(self):
        history = [
            {"role": "system", "content": "instrucao"},
            {"role": "user", "content": "pergunta"},
            {"role": "assistant", "content": "resposta"},
        ]
        result = _formatar_historico_gradio(history)
        self.assertEqual(
            result,
            [
                {"role": "system", "content": "instrucao"},
                {"role": "user", "content": "pergunta"},
                {"role": "assistant", "content": "resposta"},
            ],
        )

    def test_partial_tuple_user_only(self):
        history = [("pergunta",)]
        result = _formatar_historico_gradio(history)
        self.assertEqual(result, [{"role": "user", "content": "pergunta"}])

    def test_return_type_is_list(self):
        result = _formatar_historico_gradio(
            [{"role": "user", "content": "teste"}]
        )
        self.assertIsInstance(result, list)

    def test_all_items_valid_type(self):
        history = [
            {"role": "user", "content": "a"},
            ("b", "c"),
            {"role": "assistant", "content": "d"},
        ]
        result = _formatar_historico_gradio(history)
        for item in result:
            self.assertIn("role", item)
            self.assertIn("content", item)
            self.assertIsInstance(item["role"], str)
            self.assertIsInstance(item["content"], str)


class TestDispatchQuery(unittest.TestCase):
    """Contrato de retorno de _dispatch_query (resposta, context_raw, metadata)."""

    RETORNO_ESPERADO = ("resposta da LLM", "contexto bruto", {"entities": 2})

    def test_graph_retorna_tres_valores(self):
        with patch(
            "src.ui.query_graph_graphrag", return_value=self.RETORNO_ESPERADO
        ) as mock_graph:
            resultado = _dispatch_query(
                "Graph", "pergunta", 10, 0.6, 0.4, [], [SearchSource.LEGISLATION]
            )
        mock_graph.assert_called_once()
        self.assertEqual(resultado, self.RETORNO_ESPERADO)

    def test_hybrid_retorna_tres_valores(self):
        with patch(
            "src.ui.query_hybrid_graphrag", return_value=self.RETORNO_ESPERADO
        ) as mock_hybrid:
            resultado = _dispatch_query(
                "Hybrid", "pergunta", 10, 0.6, 0.4, [], [SearchSource.LEGISLATION]
            )
        mock_hybrid.assert_called_once()
        self.assertEqual(resultado, self.RETORNO_ESPERADO)

    def test_anotacao_de_retorno_declara_tres_valores(self):
        args = get_args(get_type_hints(_dispatch_query)["return"])
        self.assertEqual(len(args), 3)
        self.assertEqual(args[0], str)
        self.assertEqual(args[1], str)
        self.assertEqual(args[2], dict)


class TestRespondContratoDeRetorno(unittest.TestCase):
    """Regressao: respond() consome o retorno triplo sem expor graph_metadata."""

    MENSAGEM = "O que diz a norma sobre pos-graduacao?"
    RESPOSTA = "resposta da LLM"
    CONTEXTO = "contexto bruto"
    METADATA = {"entities": 5}

    def _respond(self, message, mode="Graph", dispatch=None):
        """Chama respond() com rate limit liberado e dispatch controlado."""
        history = []
        if dispatch is None:
            dispatch = MagicMock(
                return_value=(self.RESPOSTA, self.CONTEXTO, self.METADATA)
            )
        limiter = MagicMock()
        limiter.is_allowed.return_value = True
        with patch("src.ui.get_query_limiter", return_value=limiter), patch(
            "src.ui._dispatch_query", dispatch
        ):
            result = respond(message, history, "legislacao", mode, 10, 0.6, 0.4)
        return result, dispatch

    def test_graph_retorna_resposta_e_contexto_sem_metadata(self):
        (msg_out, history_out, context_out), dispatch = self._respond(
            self.MENSAGEM, mode="Graph"
        )
        dispatch.assert_called_once()
        self.assertEqual(msg_out, "")
        self.assertEqual(context_out, self.CONTEXTO)
        self.assertEqual(
            history_out[-1], {"role": "assistant", "content": self.RESPOSTA}
        )
        self.assertNotIn("entities", str(history_out))

    def test_hybrid_retorna_resposta_e_contexto_sem_metadata(self):
        (msg_out, history_out, context_out), dispatch = self._respond(
            self.MENSAGEM, mode="Hybrid"
        )
        dispatch.assert_called_once()
        self.assertEqual(msg_out, "")
        self.assertEqual(context_out, self.CONTEXTO)
        self.assertEqual(
            history_out[-1], {"role": "assistant", "content": self.RESPOSTA}
        )
        self.assertNotIn("entities", str(history_out))

    def test_entrada_vazia_nao_executa_consulta(self):
        (msg_out, history_out, context_out), dispatch = self._respond("   ")
        dispatch.assert_not_called()
        self.assertEqual((msg_out, history_out, context_out), ("", [], ""))

    def test_value_error_durante_consulta_nao_e_entrada_invalida(self):
        dispatch = MagicMock(side_effect=ValueError("falha interna"))
        with self.assertLogs("src.ui", level="ERROR") as logs:
            (msg_out, history_out, context_out), _ = self._respond(
                self.MENSAGEM, dispatch=dispatch
            )
        assistant = history_out[-1]["content"]
        self.assertNotIn("Entrada inválida", assistant)
        self.assertIn("Erro", assistant)
        self.assertIn("Traceback", "\n".join(logs.output))
        self.assertEqual(context_out, "")

    def test_entrada_invalida_detectada_na_validacao_e_informada(self):
        dispatch = MagicMock()
        (_, history_out, _), _ = self._respond(
            "DELETE todos os registros", dispatch=dispatch
        )
        dispatch.assert_not_called()
        self.assertIn("Entrada inválida", history_out[-1]["content"])

    def test_sanitizacao_que_esvazia_a_entrada_nao_despacha_consulta(self):
        dispatch = MagicMock()
        (_, history_out, _), _ = self._respond("\x00", dispatch=dispatch)
        dispatch.assert_not_called()
        self.assertIn("Entrada inválida", history_out[-1]["content"])

    def test_sanitizacao_que_revela_padrao_proibido_nao_despacha_consulta(self):
        dispatch = MagicMock()
        (_, history_out, _), _ = self._respond(
            "DE\x00LETE todos os registros", dispatch=dispatch
        )
        dispatch.assert_not_called()
        self.assertIn("Entrada inválida", history_out[-1]["content"])


if __name__ == "__main__":
    unittest.main()
