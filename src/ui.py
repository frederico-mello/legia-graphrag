"""Legia GraphRAG - Interface Gradio compartilhada

Construção da UI em gr.Blocks para reutilização entre main.py e teste-gradio.py
"""

import logging
import os
from typing import Any, Dict, List, Tuple

import gradio as gr

from src.legia_graphrag import (
    ChatMessage,
    query_graph_graphrag,
    query_hybrid_graphrag,
    sanitize_query,
)
from src.rate_limiter import get_query_limiter
from src.retrieval.sources import SearchSource

logger = logging.getLogger(__name__)

MENSAGEM_FALHA_PROCESSAMENTO = (
    "Não foi possível processar sua pergunta agora. Tente novamente em instantes."
)

_THEME_TOKEN_OVERRIDES: Dict[str, str] = {
    "block_label_text_color": "*primary_700",
    "block_title_text_color": "*primary_700",
    "button_primary_background_fill": "*primary_600",
    "button_primary_background_fill_hover": "*primary_700",
    "checkbox_label_background_fill_selected": "*primary_700",
    "input_placeholder_color": "*neutral_600",
    "body_text_color_subdued": "*neutral_600",
    "button_primary_background_fill_hover_dark": "*primary_700",
    "button_secondary_background_fill_hover_dark": "*primary_600",
    "input_placeholder_color_dark": "*neutral_300",
}

UI_CONTRAST_PAIRS: Dict[str, Tuple[str, str]] = {
    "rótulo de componente": ("block_label_text_color", "block_label_background_fill"),
    "título da abertura": ("block_title_text_color", "block_title_background_fill"),
    "texto normal do corpo": ("body_text_color", "body_background_fill"),
    "texto auxiliar": ("body_text_color_subdued", "body_background_fill"),
    "botão primário": (
        "button_primary_text_color",
        "button_primary_background_fill",
    ),
    "botão primário (hover)": (
        "button_primary_text_color_hover",
        "button_primary_background_fill_hover",
    ),
    "botão secundário": (
        "button_secondary_text_color",
        "button_secondary_background_fill",
    ),
    "botão secundário (hover)": (
        "button_secondary_text_color_hover",
        "button_secondary_background_fill_hover",
    ),
    "fonte selecionada (radio)": (
        "checkbox_label_text_color_selected",
        "checkbox_label_background_fill_selected",
    ),
    "placeholder do campo de pergunta": (
        "input_placeholder_color",
        "input_background_fill",
    ),
}


def build_theme() -> gr.themes.Base:
    """Monta o tema nativo do Gradio com pares de contraste WCAG AA (4,5:1).

    Os overrides cobrem explicitamente os dois modos: os tokens ``*_dark``
    do Gradio tem padroes proprios (hover e placeholder do modo escuro) e
    por isso recebem overrides separados dos tokens claros.
    """
    theme = gr.themes.Soft(primary_hue="blue")
    theme.set(**_THEME_TOKEN_OVERRIDES)
    return theme


def _normalize_sources(source: Any) -> List[SearchSource]:
    """Normaliza o parametro 'source' do Gradio para uma lista de SearchSource.

    O ``gr.Radio`` entrega um escalar; o contrato interno segue em lista
    unitária para os consumidores atuais.

    Args:
        source: Pode ser None, string (valor do Radio), ou lista de strings.

    Returns:
        Lista de SearchSource.
    """
    if source is None:
        return [SearchSource.default()]
    if isinstance(source, str):
        return [SearchSource.from_string(source)]
    if isinstance(source, list):
        return [SearchSource.from_string(s) for s in source]
    return [SearchSource.default()]


def _convert_gradio_item(item: Any) -> list[Dict[str, str]]:
    """Converte um item do historico do Gradio para lista de mensagens {role, content}.

    Suporta tanto o formato novo (dict) quanto o antigo (tupla/list).
    Retorna lista vazia se o item nao puder ser convertido.
    """
    # Gradio 6.x+ usa dicts com "role" e "content"
    if isinstance(item, dict):
        role = item.get("role", "user")
        content = item.get("content", "")
        if role in ("user", "assistant", "system"):
            return [{"role": role, "content": content}]
        return []

    # Formato antigo (tupla/list): (user_msg, assistant_msg)
    if isinstance(item, (list, tuple)):
        result = []
        if len(item) >= 1 and item[0]:
            result.append({"role": "user", "content": item[0]})
        if len(item) >= 2 and item[1]:
            result.append({"role": "assistant", "content": item[1]})
        return result

    return []


def _formatar_historico_gradio(history) -> list[ChatMessage]:
    """Converte histórico do Gradio para o formato de mensagens LLM.

    Suporta tanto o formato antigo (tuplas) quanto o novo formato dict
    do Gradio 6.x+: [{"role": "user", "content": ...}, ...].
    """
    if not history:
        return []

    mensagens = []
    for item in history:
        mensagens.extend(_convert_gradio_item(item))

    return mensagens


def _dispatch_query(
    mode: str,
    message: str,
    top_k: int,
    alpha: float,
    beta: float,
    chat_history: list[ChatMessage],
    sources: List[SearchSource],
) -> Tuple[str, str, dict]:
    """Executa a busca conforme o modo (Hybrid ou Graph).

    Returns:
        Tupla (resposta, context_raw, graph_metadata).
    """
    if mode == "Graph":
        resposta, context_raw, graph_metadata = query_graph_graphrag(
            message,
            top_k=top_k,
            chat_history=chat_history,
            search_sources=sources,
        )
        return resposta, context_raw, graph_metadata

    # Default: Hybrid (ou qualquer outro valor)
    resposta, context_raw, graph_metadata = query_hybrid_graphrag(
        message,
        top_k=top_k,
        alpha=alpha,
        beta=beta,
        chat_history=chat_history,
        search_sources=sources,
    )
    return resposta, context_raw, graph_metadata


def _handle_error_response(
    message: str,
    history: List[Dict[str, str]],
    error_msg: str,
) -> Tuple[str, List[Dict[str, str]], str]:
    """Adiciona resposta de erro ao historico e retorna valores padrao."""
    history.append({"role": "user", "content": message})
    history.append({"role": "assistant", "content": error_msg})
    return "", history, ""


def respond(
    message: str,
    history: List[Dict[str, str]],
    source: Any,
    mode: str,
    top_k: int,
    alpha: float,
    beta: float,
) -> Tuple[str, List[Dict[str, str]], str]:
    """Processa mensagem e retorna resposta com historico atualizado.

    Args:
        message: Mensagem do usuario.
        history: Historico no formato Gradio (lista de dicts).
        source: Fonte(s) de busca selecionadas.
        mode: Modo de busca ('Hybrid' ou 'Graph').
        top_k: Numero maximo de resultados.
        alpha: Peso Vector (Hybrid).
        beta: Peso Graph (Hybrid).

    Returns:
        Tupla (mensagem vazia, historico atualizado, contexto raw).
    """
    if not message or not message.strip():
        return "", history, ""

    # Validacao da entrada antes da consulta: ValueError aqui e erro de
    # entrada, nao falha interna. A segunda chamada revalida o texto ja
    # sanitizado, pois a remocao de caracteres de controle pode esvaziar a
    # mensagem ('\x00') ou revelar padroes proibidos ('DE\x00LETE').
    try:
        message = sanitize_query(message)
        message = sanitize_query(message)
    except ValueError as e:
        return _handle_error_response(message, history, f"❌ Entrada inválida: {e}")

    try:
        # Rate limiting
        limiter = get_query_limiter()
        client_id = os.getenv("GRADIO_CLIENT_ID", "gradio-user")
        if not limiter.is_allowed(client_id):
            remaining = limiter.remaining(client_id)
            resposta = (
                f"⚠️ Rate limit excedido. Tente novamente em breve. "
                f"({remaining} restantes)"
            )
            return _handle_error_response(message, history, resposta)

        sources = _normalize_sources(source)
        chat_history = _formatar_historico_gradio(history)

        resposta, context_raw, _graph_metadata = _dispatch_query(
            mode, message, top_k, alpha, beta, chat_history, sources
        )

        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": resposta})

        return "", history, context_raw

    except Exception:
        logger.exception("Falha na consulta (modo=%s)", mode)
        return _handle_error_response(message, history, MENSAGEM_FALHA_PROCESSAMENTO)


def clear_conversation() -> Tuple[List[Dict[str, str]], str]:
    """Limpa o histórico da conversa e o painel de contexto."""
    return [], ""


def build_ui():
    """Constrói a interface Gradio (gr.Blocks) com todos os componentes."""
    theme = build_theme()
    with gr.Blocks(title="Legia GraphRAG - Busca Inteligente", theme=theme) as demo:
        gr.Markdown("# 🔍 Legia GraphRAG - Busca Inteligente")
        gr.Markdown("💬 **Chatbot com contexto de conversa**")

        with gr.Row():
            with gr.Column(scale=2):
                chatbot = gr.Chatbot(
                    label="Conversa",
                    height=400,
                )
                msg_input = gr.Textbox(
                    label="Pergunta",
                    placeholder="Digite sua pergunta aqui... "
                    "(ex: pos-graduacao, pesquisa, extensao)",
                    lines=1,
                    max_lines=2,
                    show_label=False,
                    container=False,
                    autofocus=True,
                )
                with gr.Row():
                    send_btn = gr.Button("📤 Enviar", variant="primary")
                    clear_btn = gr.Button("🗑️ Limpar conversa")

            with gr.Column(scale=1):
                top_k_input = gr.Slider(
                    minimum=1,
                    maximum=100,
                    value=50,
                    step=1,
                    label="Número de resultados (top_k)",
                )

                source_toggle = gr.Radio(
                    choices=[
                        ("Legislação", SearchSource.LEGISLATION.value),
                        ("Notícias", SearchSource.NEWS.value),
                    ],
                    value=SearchSource.LEGISLATION.value,
                    label="Fonte de Busca",
                    interactive=True,
                )

                mode_toggle = gr.Dropdown(
                    choices=["Hybrid", "Graph"],
                    value="Hybrid",
                    label="Tipo de Busca",
                    interactive=True,
                )

                with gr.Accordion("⚙️ Configurações Avançadas (Hybrid)", open=False):
                    with gr.Row():
                        alpha_input = gr.Slider(
                            minimum=0.0,
                            maximum=1.0,
                            value=0.6,
                            step=0.1,
                            label="Alpha (peso Vector)",
                        )
                        beta_input = gr.Slider(
                            minimum=0.0,
                            maximum=1.0,
                            value=0.4,
                            step=0.1,
                            label="Beta (peso Graph)",
                        )

        with gr.Accordion("🔽 Mais detalhes - Avançado", open=False):
            context_output = gr.Textbox(
                label="Contexto recebido pela LLM",
                lines=10,
                interactive=False,
            )

        # Evento: enviar com botão
        send_btn.click(
            fn=respond,
            inputs=[
                msg_input,
                chatbot,
                source_toggle,
                mode_toggle,
                top_k_input,
                alpha_input,
                beta_input,
            ],
            outputs=[msg_input, chatbot, context_output],
        )

        # Evento: enviar com Enter (Shift+Enter para nova linha)
        msg_input.submit(
            fn=respond,
            inputs=[
                msg_input,
                chatbot,
                source_toggle,
                mode_toggle,
                top_k_input,
                alpha_input,
                beta_input,
            ],
            outputs=[msg_input, chatbot, context_output],
        )

        # Evento: limpar conversa
        clear_btn.click(
            fn=clear_conversation,
            inputs=[],
            outputs=[chatbot, context_output],
        )

        # Exemplos
        gr.Markdown("### 💡 Exemplos de perguntas:")
        gr.Examples(
            inputs=[msg_input],
            examples=[
                ["O que diz a norma sobre pós-graduação na UNESP?"],
                ["Quais são os requisitos para bolsas de pesquisa?"],
                ["Como funciona o programa de extensão universitária?"],
                ["Quais normas regem estágios para estudantes?"],
                ["Onde encontro informações sobre especializações?"],
            ],
        )

    return demo
