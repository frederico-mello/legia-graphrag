"""Legia GraphRAG - Interface Gradio compartilhada

Construção da UI em gr.Blocks para reutilização entre main.py e teste-gradio.py
"""

import os

import gradio as gr

from src.legia_graphrag import (
    query_graph_graphrag,
    query_hybrid_graphrag,
    sanitize_query,
)
from src.rate_limiter import get_query_limiter
from src.retrieval.sources import SearchSource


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
                    placeholder="Digite sua pergunta aqui... (ex: pos-graduacao, pesquisa, extensao)",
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

                # CheckboxGroup para selecionar fonte(s) de busca
                source_toggle = gr.CheckboxGroup(
                    choices=[
                        ("Legislação", SearchSource.LEGISLATION.value),
                        ("Notícias", SearchSource.NEWS.value),
                    ],
                    value=[SearchSource.LEGISLATION.value],
                    label="Fonte de Busca",
                    interactive=True,
                )

                # Combobox para selecionar tipo de busca (híbrida ou vetorial)
                mode_toggle = gr.Dropdown(
                    choices=["Hybrid", "Graph"],
                    value="Hybrid",
                    label="Tipo de Busca",
                    interactive=True,
                )

                # Sliders para alpha e beta (pesos do Hybrid)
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

        # Área de contexto avançado (minimizada por padrão)
        with gr.Accordion("🔽 Mais detalhes - Avançado", open=False):
            context_output = gr.Textbox(
                label="Contexto recebido pela LLM",
                lines=10,
                interactive=False,
            )

        # Evento: enviar mensagem
        def respond(
            message,
            history,
            source,
            mode,
            top_k,
            alpha,
            beta,
        ):
            """Processa mensagem e retorna resposta com histórico atualizado."""
            from src.retrieval.sources import SearchSource

            # Se message for vazio, retorna sem fazer nada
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
                    # Adiciona ao histórico mesmo assim
                    history.append({"role": "user", "content": message})
                    history.append({"role": "assistant", "content": resposta})
                    return "", history, ""

                # Sanitiza a mensagem
                message = sanitize_query(message)

                # Normaliza source para lista
                if source is None:
                    sources = [SearchSource.default()]
                elif isinstance(source, str):
                    sources = [SearchSource.from_string(source)]
                elif isinstance(source, list):
                    sources = [SearchSource.from_string(s) for s in source]
                else:
                    sources = [SearchSource.default()]

                # Converte histórico do formato Gradio para formato LLM
                chat_history = _formatar_historico_gradio(history)

                # Executa busca conforme modo e fonte
                if mode == "Hybrid":
                    resposta, context_raw = query_hybrid_graphrag(
                        message,
                        top_k=top_k,
                        alpha=alpha,
                        beta=beta,
                        chat_history=chat_history,
                        search_sources=sources,
                    )
                elif mode == "Graph":
                    resposta, context_raw = query_graph_graphrag(
                        message,
                        top_k=top_k,
                        chat_history=chat_history,
                        search_sources=sources,
                    )
                else:
                    resposta, context_raw = query_hybrid_graphrag(
                        message,
                        top_k=top_k,
                        alpha=alpha,
                        beta=beta,
                        chat_history=chat_history,
                        search_sources=sources,
                    )

                # Adiciona ao histórico do chatbot (formato Gradio: lista de {"role": ..., "content": ...})
                history.append({"role": "user", "content": message})
                history.append({"role": "assistant", "content": resposta})

                return "", history, context_raw

            except ValueError as e:
                resposta = f"❌ Entrada inválida: {e}"
                history.append({"role": "user", "content": message})
                history.append({"role": "assistant", "content": resposta})
                return "", history, ""
            except Exception as e:
                resposta = f"❌ Erro: {e}"
                history.append({"role": "user", "content": message})
                history.append({"role": "assistant", "content": resposta})
                return "", history, ""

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


def _formatar_historico_gradio(history):
    """Converte histórico do Gradio para o formato de mensagens LLM.

    Suporta tanto o formato antigo (tuplas) quanto o novo formato dict
    do Gradio 6.x+: [{"role": "user", "content": ...}, ...].
    """
    if not history:
        return []

    mensagens = []
    for item in history:
        # Gradio 6.x+ usa dicts com "role" e "content"
        if isinstance(item, dict):
            role = item.get("role", "user")
            content = item.get("content", "")
            if role in ("user", "assistant", "system"):
                mensagens.append({"role": role, "content": content})
        # Formato antigo (tupla/list): (user_msg, assistant_msg)
        elif isinstance(item, (list, tuple)):
            if len(item) >= 2:
                user_msg, assistant_msg = item[0], item[1]
            elif len(item) == 1:
                user_msg, assistant_msg = item[0], None
            else:
                continue

            if user_msg:
                mensagens.append({"role": "user", "content": user_msg})
            if assistant_msg:
                mensagens.append({"role": "assistant", "content": assistant_msg})

    return mensagens
