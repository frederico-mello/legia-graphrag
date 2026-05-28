"""Legia GraphRAG - Interface Gradio compartilhada

Construção da UI em gr.Blocks para reutilização entre main.py e teste-gradio.py
"""

import os
from typing import Any, Dict, List, Optional, Tuple

import gradio as gr

from src.legia_graphrag import (
    ChatMessage,
    query_graph_graphrag,
    query_hybrid_graphrag,
    sanitize_query,
)
from src.rate_limiter import get_query_limiter
from src.retrieval.sources import SearchSource


def _normalize_sources(source: Any) -> List[SearchSource]:
    """Normaliza o parametro 'source' do Gradio para uma lista de SearchSource.

    Args:
        source: Pode ser None, string, ou lista de strings.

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


def _convert_gradio_item(item: Any) -> Optional[Dict[str, str]]:
    """Converte um item do historico do Gradio para o formato {role, content}.

    Suporta formato novo (dict) e antigo (tupla/list).
    Retorna None se o item nao puder ser convertido.
    """
    # Gradio 6.x+ usa dicts com "role" e "content"
    if isinstance(item, dict):
        role = item.get("role", "user")
        content = item.get("content", "")
        if role in ("user", "assistant", "system"):
            return {"role": role, "content": content}
        return None

    # Formato antigo (tupla/list): (user_msg, assistant_msg)
    if isinstance(item, (list, tuple)):
        return None  # Sinaliza que eh formato antigo (tratado pelo caller)

    return None


def _formatar_historico_gradio(history) -> list[ChatMessage]:
    """Converte histórico do Gradio para o formato de mensagens LLM.

    Suporta tanto o formato antigo (tuplas) quanto o novo formato dict
    do Gradio 6.x+: [{"role": "user", "content": ...}, ...].
    """
    if not history:
        return []

    mensagens = []
    for item in history:
        converted = _convert_gradio_item(item)
        if converted is not None:
            # Formato novo (dict)
            mensagens.append(converted)
            continue

        # Formato antigo (tupla/list)
        if isinstance(item, (list, tuple)):
            user_msg = item[0] if len(item) >= 1 else None
            assistant_msg = item[1] if len(item) >= 2 else None
            if user_msg:
                mensagens.append({"role": "user", "content": user_msg})
            if assistant_msg:
                mensagens.append({"role": "assistant", "content": assistant_msg})

    return mensagens


def _dispatch_query(
    mode: str,
    message: str,
    top_k: int,
    alpha: float,
    beta: float,
    chat_history: list[ChatMessage],
    sources: List[SearchSource],
) -> Tuple[str, str]:
    """Executa a busca conforme o modo (Hybrid ou Graph).

    Returns:
        Tupla (resposta, context_raw).
    """
    if mode == "Graph":
        return query_graph_graphrag(
            message,
            top_k=top_k,
            chat_history=chat_history,
            search_sources=sources,
        )

    # Default: Hybrid (ou qualquer outro valor)
    return query_hybrid_graphrag(
        message,
        top_k=top_k,
        alpha=alpha,
        beta=beta,
        chat_history=chat_history,
        search_sources=sources,
    )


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

        message = sanitize_query(message)
        sources = _normalize_sources(source)
        chat_history = _formatar_historico_gradio(history)

        resposta, context_raw = _dispatch_query(
            mode, message, top_k, alpha, beta, chat_history, sources
        )

        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": resposta})

        return "", history, context_raw

    except ValueError as e:
        return _handle_error_response(message, history, f"❌ Entrada inválida: {e}")
    except Exception as e:
        return _handle_error_response(message, history, f"❌ Erro: {e}")


def build_ui():
    """Constrói a interface Gradio (gr.Blocks) com todos os componentes."""
    with gr.Blocks(title="Legia GraphRAG - Busca Inteligente") as demo:
        gr.Markdown("# 🔍 Legia GraphRAG - Busca Inteligente")
        gr.Markdown(
            "💬 **Chatbot com contexto de conversa**\n\n"
            "⚠️ Configure as variáveis de ambiente no arquivo `.env`:\n"
            "- `NEO4J_URI` (ex: `bolt://127.0.0.1:7687`)\n"
            "- `NEO4J_PASSWORD`\n"
            "- `OPENROUTER_API_KEY`"
        )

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

                source_toggle = gr.CheckboxGroup(
                    choices=[
                        ("Legislação", SearchSource.LEGISLATION.value),
                        ("Notícias", SearchSource.NEWS.value),
                    ],
                    value=[SearchSource.LEGISLATION.value],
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
        def clear_conversation():
            """Limpa o histórico da conversa."""
            return []

        clear_btn.click(
            fn=clear_conversation,
            inputs=[],
            outputs=[chatbot],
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
