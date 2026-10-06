"""
Testes para as funcoes de UI (src/ui.py)

Cobre _normalize_sources, _convert_gradio_item, _formatar_historico_gradio.
O import do modulo ui.py dispara require_env no legia_graphrag,
portanto as variaveis de ambiente sao injetadas antes do import.
"""

import os
import re
import unittest
from typing import get_args, get_type_hints
from unittest.mock import MagicMock, patch

# Injeta variaveis obrigatorias para evitar falha no import
with patch.dict(os.environ, {"NEO4J_PASSWORD": "test", "OPENROUTER_API_KEY": "test"}):
    from src.ui import (
        MENSAGEM_FALHA_PROCESSAMENTO,
        UI_CONTRAST_PAIRS,
        _convert_gradio_item,
        _dispatch_query,
        _formatar_historico_gradio,
        _normalize_sources,
        build_theme,
        build_ui,
        clear_conversation,
        evidencia_do_turno,
        evidencias_do_historico,
        respond,
        turn_id_da_mensagem,
    )
    from src.retrieval.sources import SearchSource

NOMES_CORES_NOMEADAS = {"white": "#ffffff", "black": "#000000"}


def _hex_cor(cor: str) -> str:
    cor = NOMES_CORES_NOMEADAS.get(cor, cor)
    hexa = cor.lstrip("#")
    if len(hexa) == 3:
        hexa = "".join(c * 2 for c in hexa)
    if len(hexa) != 6:
        raise ValueError(f"cor invalida: {cor!r}")
    return hexa


def _luminancia(cor: str) -> float:
    hexa = _hex_cor(cor)
    canais = [int(hexa[i : i + 2], 16) / 255 for i in (0, 2, 4)]

    def _linear(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (_linear(c) for c in canais)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _razao_contraste(fundo_claro: str, texto_escuro: str) -> float:
    """Razao de contraste WCAG 2.2 (texto normal exige >= 4,5:1)."""
    la, lb = _luminancia(fundo_claro), _luminancia(texto_escuro)
    maior, menor = max(la, lb), min(la, lb)
    return (maior + 0.05) / (menor + 0.05)


def _variaveis_por_modo(theme) -> dict:
    """Resolve o CSS gerado do tema em variaveis por modo (light e dark).

    O CSS do Gradio traz o modo claro em ``:root`` e o modo escuro em
    ``:root.dark, :root .dark``; o mapa do escuro herda as variaveis que
    ele nao sobrescreve, como o navegador faz.
    """
    css = theme._get_theme_css()
    if not isinstance(css, str) or not css.strip():
        raise AssertionError("tema nao gerou CSS")

    claro: dict = {}
    escuro: dict = {}
    for seletor, corpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        seletor = seletor.strip()
        if seletor.startswith("@"):
            continue
        variaveis = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", corpo))
        if seletor == ":root":
            claro.update(variaveis)
        elif "dark" in seletor:
            escuro.update(variaveis)

    if not claro:
        raise AssertionError("CSS sem bloco ':root' (modo claro)")
    if not escuro:
        raise AssertionError("CSS sem bloco do modo escuro")
    return {"light": claro, "dark": {**claro, **escuro}}


def _cor_css(variaveis: dict, nome_variavel: str, _profundidade: int = 0) -> str:
    """Segue as referencias ``var(--x)`` do CSS resolvido ate uma cor."""
    if _profundidade > 10:
        raise AssertionError(f"referencia circular no CSS: {nome_variavel}")
    valor = variaveis.get(nome_variavel)
    if valor is None:
        raise AssertionError(f"variavel ausente no CSS resolvido: {nome_variavel}")
    valor = valor.strip()
    if valor.startswith("var("):
        alvo = valor[4:].rstrip(")").split(",")[0].strip()
        return _cor_css(variaveis, alvo, _profundidade + 1)
    cor = NOMES_CORES_NOMEADAS.get(valor, valor)
    if not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", cor):
        raise AssertionError(f"cor nao resolvida no CSS: {nome_variavel} -> {valor!r}")
    return cor


def _cor_do_token(variaveis: dict, token: str) -> str:
    """Cor resolvida de um token do tema no CSS (``foo_bar`` -> ``--foo-bar``)."""
    return _cor_css(variaveis, "--" + token.replace("_", "-"))


def _textos_da_abertura(demo) -> str:
    """Concatena value/placeholder/label de todos os componentes da UI."""
    partes = []
    for componente in demo.blocks.values():
        for atributo in ("value", "placeholder", "label"):
            valor = getattr(componente, atributo, None)
            if isinstance(valor, str):
                partes.append(valor)
    return "\n".join(partes)


class TestTemaContraste(unittest.TestCase):
    """Itens 1.1/1.2: contraste >= 4,5:1 e abertura sem instrucoes .env."""

    @classmethod
    def setUpClass(cls):
        cls.demo = build_ui()
        tema = getattr(cls.demo, "_deprecated_theme", None) or cls.demo.theme
        cls.tema = tema

    def test_build_ui_aplica_o_tema_auditado(self):
        self.assertIsNotNone(
            self.tema, "build_ui() deve aplicar um tema ao Blocks do Gradio"
        )
        self.assertEqual(self.tema.to_dict(), build_theme().to_dict())

    def test_todas_as_combinacoes_aferidas_atingem_4_5_nos_dois_modos(self):
        self.assertTrue(UI_CONTRAST_PAIRS, "pares de contraste devem estar declarados")
        por_modo = _variaveis_por_modo(self.tema)
        for modo, variaveis in por_modo.items():
            for nome, (texto, fundo) in UI_CONTRAST_PAIRS.items():
                with self.subTest(modo=modo, combina=nome):
                    cor_texto = _cor_do_token(variaveis, texto)
                    cor_fundo = _cor_do_token(variaveis, fundo)
                    razao = _razao_contraste(cor_fundo, cor_texto)
                    self.assertGreaterEqual(
                        razao,
                        4.5,
                        f"[{modo}] {nome}: {cor_texto} sobre {cor_fundo} = "
                        f"{razao:.2f}:1",
                    )

    def test_abertura_nao_inclui_instrucoes_de_configuracao_env(self):
        textos = _textos_da_abertura(self.demo)
        self.assertNotIn(".env", textos)
        self.assertNotIn("NEO4J_URI", textos)
        self.assertNotIn("NEO4J_PASSWORD", textos)
        self.assertNotIn("OPENROUTER_API_KEY", textos)

    def test_abertura_mantem_titulo_e_descricao_do_chatbot(self):
        textos = _textos_da_abertura(self.demo)
        self.assertIn("Legia GraphRAG", textos)
        self.assertIn("Chatbot com contexto de conversa", textos)


class TestLimparConversa(unittest.TestCase):
    """Item 2.1 + spec ui-query: limpar zera chatbot, contexto e evidencias."""

    @classmethod
    def setUpClass(cls):
        cls.demo = build_ui()
        cls._evento_limpar = next(
            (
                block_function
                for block_function in cls.demo.fns.values()
                if getattr(block_function.fn, "__name__", "") == "clear_conversation"
            ),
            None,
        )

    def test_clear_conversation_retorna_os_tres_estados_vazios(self):
        chatbot, contexto, evidencias = clear_conversation()
        self.assertEqual(chatbot, [])
        self.assertEqual(contexto, "")
        self.assertEqual(evidencias, {})

    def test_evento_de_limpeza_alvoja_os_tres_estados(self):
        self.assertIsNotNone(self._evento_limpar, "evento de limpeza nao registrado")
        tipos = [type(o).__name__ for o in self._evento_limpar.outputs]
        self.assertEqual(len(self._evento_limpar.outputs), 3)
        self.assertIn("Chatbot", tipos)
        self.assertIn("Textbox", tipos)
        self.assertIn("State", tipos)
        rotulos = [getattr(o, "label", None) for o in self._evento_limpar.outputs]
        self.assertIn("Contexto recebido pela LLM", rotulos)

    def test_apos_conversa_com_contexto_os_tres_outputs_ficam_vazios(self):
        limiter = MagicMock()
        limiter.is_allowed.return_value = True
        with patch("src.ui.get_query_limiter", return_value=limiter), patch(
            "src.ui._dispatch_query",
            return_value=("resposta da LLM", "contexto bruto preenchido", {}),
        ):
            _, historico, contexto, evidencias = respond(
                "pergunta", [], SearchSource.LEGISLATION.value, "Hybrid", 10, 0.6, 0.4
            )

        self.assertTrue(historico)
        self.assertEqual(contexto, "contexto bruto preenchido")
        self.assertTrue(evidencias, "turno deve ficar registrado no estado")

        chatbot_saida, contexto_saida, evidencias_saida = self._evento_limpar.fn()
        self.assertEqual(chatbot_saida, [])
        self.assertEqual(contexto_saida, "")
        self.assertEqual(evidencias_saida, {})
        self.assertNotEqual(contexto_saida, contexto)
        self.assertNotEqual(evidencias_saida, evidencias)


class TestSelecaoUnicaDeFonte(unittest.TestCase):
    """Item 4.1: gr.Radio (escolha unica) mantendo lista unitaria interna."""

    @classmethod
    def setUpClass(cls):
        cls.demo = build_ui()
        cls.radio = next(
            (
                componente
                for componente in cls.demo.blocks.values()
                if type(componente).__name__ == "Radio"
                and getattr(componente, "label", None) == "Fonte de Busca"
            ),
            None,
        )

    def test_ui_nao_possui_seletor_multiplo(self):
        tipos = {type(c).__name__ for c in self.demo.blocks.values()}
        self.assertNotIn("CheckboxGroup", tipos)

    def test_ui_usa_radio_com_valor_escalar(self):
        self.assertIsNotNone(self.radio, "componente de fonte nao encontrado")
        self.assertIsInstance(self.radio.value, str)
        self.assertEqual(self.radio.value, SearchSource.LEGISLATION.value)

    def test_valor_do_radio_normaliza_para_lista_unitaria(self):
        self.assertEqual(
            _normalize_sources(self.radio.value), [SearchSource.LEGISLATION]
        )
        self.assertEqual(
            _normalize_sources(SearchSource.NEWS.value), [SearchSource.NEWS]
        )

    def test_respond_encaminha_fonte_unica_normalizada(self):
        limiter = MagicMock()
        limiter.is_allowed.return_value = True
        fonte_capturada = {}

        def _capturar(mode, message, top_k, alpha, beta, chat_history, sources):
            fonte_capturada["sources"] = sources
            return "resposta", "contexto", {}

        with patch("src.ui.get_query_limiter", return_value=limiter), patch(
            "src.ui._dispatch_query", side_effect=_capturar
        ):
            _, historico, _, _ = respond(
                "pergunta", [], self.radio.value, "Hybrid", 10, 0.6, 0.4
            )

        self.assertEqual(fonte_capturada["sources"], [SearchSource.LEGISLATION])
        self.assertEqual(len(fonte_capturada["sources"]), 1)
        self.assertTrue(historico)


class TestNormalizeSources(unittest.TestCase):
    """Testes para _normalize_sources (contrato de lista unitaria/iteracao)."""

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
        (msg_out, history_out, context_out, _estado), dispatch = self._respond(
            self.MENSAGEM, mode="Graph"
        )
        dispatch.assert_called_once()
        self.assertEqual(msg_out, "")
        self.assertEqual(context_out, self.CONTEXTO)
        self.assertEqual(history_out[-1]["role"], "assistant")
        self.assertEqual(history_out[-1]["content"], self.RESPOSTA)
        self.assertNotIn("entities", str(history_out))

    def test_hybrid_retorna_resposta_e_contexto_sem_metadata(self):
        (msg_out, history_out, context_out, _estado), dispatch = self._respond(
            self.MENSAGEM, mode="Hybrid"
        )
        dispatch.assert_called_once()
        self.assertEqual(msg_out, "")
        self.assertEqual(context_out, self.CONTEXTO)
        self.assertEqual(history_out[-1]["role"], "assistant")
        self.assertEqual(history_out[-1]["content"], self.RESPOSTA)
        self.assertNotIn("entities", str(history_out))

    def test_entrada_vazia_nao_executa_consulta(self):
        (msg_out, history_out, context_out, estado), dispatch = self._respond("   ")
        dispatch.assert_not_called()
        self.assertEqual((msg_out, history_out, context_out), ("", [], ""))
        self.assertEqual(estado, {})

    def test_value_error_durante_consulta_nao_e_entrada_invalida(self):
        dispatch = MagicMock(side_effect=ValueError("falha interna"))
        with self.assertLogs("src.ui", level="ERROR") as logs:
            (msg_out, history_out, context_out, _estado), _ = self._respond(
                self.MENSAGEM, dispatch=dispatch
            )
        assistant = history_out[-1]["content"]
        self.assertNotIn("Entrada inválida", assistant)
        self.assertEqual(assistant, MENSAGEM_FALHA_PROCESSAMENTO)
        self.assertIn("Traceback", "\n".join(logs.output))
        self.assertEqual(context_out, "")

    def test_entrada_invalida_detectada_na_validacao_e_informada(self):
        dispatch = MagicMock()
        (_, history_out, _, _), _ = self._respond(
            "DELETE todos os registros", dispatch=dispatch
        )
        dispatch.assert_not_called()
        self.assertIn("Entrada inválida", history_out[-1]["content"])

    def test_sanitizacao_que_esvazia_a_entrada_nao_despacha_consulta(self):
        dispatch = MagicMock()
        (_, history_out, _, _), _ = self._respond("\x00", dispatch=dispatch)
        dispatch.assert_not_called()
        self.assertIn("Entrada inválida", history_out[-1]["content"])

    def test_sanitizacao_que_revela_padrao_proibido_nao_despacha_consulta(self):
        dispatch = MagicMock()
        (_, history_out, _, _), _ = self._respond(
            "DE\x00LETE todos os registros", dispatch=dispatch
        )
        dispatch.assert_not_called()
        self.assertIn("Entrada inválida", history_out[-1]["content"])


class TestErroSeguroDeConsulta(unittest.TestCase):
    """Item 2.2: falha segura, sem detalhe interno e distinta de resultados vazios."""

    MENSAGEM = "O que diz a norma sobre pos-graduacao?"
    DETALHE_INTERNO = "segredo interno do banco"

    def _falha_durante_consulta(self):
        dispatch = MagicMock(side_effect=ValueError(self.DETALHE_INTERNO))
        limiter = MagicMock()
        limiter.is_allowed.return_value = True
        with patch("src.ui.get_query_limiter", return_value=limiter), patch(
            "src.ui._dispatch_query", dispatch
        ), self.assertLogs("src.ui", level="ERROR") as logs:
            result = respond(
                self.MENSAGEM, [], "legislacao", "Graph", 10, 0.6, 0.4
            )
        return result, "\n".join(logs.output)

    def test_falha_mostra_mensagem_fixa_sem_detalhe_interno(self):
        (msg_out, history_out, context_out, _estado), log_text = (
            self._falha_durante_consulta()
        )
        assistant = history_out[-1]["content"]
        self.assertEqual(assistant, MENSAGEM_FALHA_PROCESSAMENTO)
        self.assertNotIn(self.DETALHE_INTERNO, assistant)
        self.assertNotIn("ValueError", assistant)
        self.assertNotIn("Traceback", assistant)
        self.assertNotIn("❌ Erro", assistant)
        self.assertEqual((msg_out, context_out), ("", ""))

    def test_traceback_fica_somente_no_log(self):
        _, log_text = self._falha_durante_consulta()
        self.assertIn("Traceback", log_text)
        self.assertIn(self.DETALHE_INTERNO, log_text)

    def test_mensagem_de_falha_e_distinta_da_ausencia_de_resultados(self):
        mensagem_ausencia = "Nenhum resultado encontrado para esta pergunta."
        self.assertNotEqual(MENSAGEM_FALHA_PROCESSAMENTO, mensagem_ausencia)
        self.assertNotIn("Nenhum resultado", MENSAGEM_FALHA_PROCESSAMENTO)
        self.assertNotIn("resultado", MENSAGEM_FALHA_PROCESSAMENTO.lower())

    def test_resposta_de_falha_nao_vem_de_mensagem_de_resultados_vazios(self):
        (msg_out, history_out, _, _estado), _ = self._falha_durante_consulta()
        assistant = history_out[-1]["content"]
        self.assertFalse(assistant.startswith("⚠️"))
        self.assertNotIn("encontrado", assistant)


if __name__ == "__main__":
    unittest.main()
