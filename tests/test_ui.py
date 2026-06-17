"""
Testes para as funcoes de UI (src/ui.py)

Cobre _normalize_sources, _convert_gradio_item, _formatar_historico_gradio.
O import do modulo ui.py dispara require_env no legia_graphrag,
portanto as variaveis de ambiente sao injetadas antes do import.
"""

import os
import unittest
from unittest.mock import patch

# Injeta variaveis obrigatorias para evitar falha no import
with patch.dict(os.environ, {"NEO4J_PASSWORD": "test", "OPENROUTER_API_KEY": "test"}):
    from src.ui import (
        _convert_gradio_item,
        _formatar_historico_gradio,
        _normalize_sources,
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


if __name__ == "__main__":
    unittest.main()
