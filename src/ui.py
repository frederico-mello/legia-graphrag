"""
Legia GraphRAG - Interface Gradio compartilhada
Construção da UI em gr.Blocks para reutilização entre main.py e teste-gradio.py
"""

import os

import gradio as gr

from legia_graphrag import (
    query_hybrid_graphrag,
    query_neo4j_graphrag,
    sanitize_query,
)
from src.rate_limiter import QUERY_LIMITER


def build_ui():
    """Constrói a interface Gradio (gr.Blocks) com todos os componentes."""
    with gr.Blocks(title="Legia GraphRAG - Busca Inteligente") as demo:
        gr.Markdown("# 🔍 Legia GraphRAG - Busca Inteligente")
        gr.Markdown(
            "🔗 **Modo: Neo4J + OpenRouter (exclusivo)**\n\n"
            "⚠️ Configure as variáveis de ambiente no arquivo `.env`:\n"
            "- `NEO4J_URI` (ex: `bolt://127.0.0.1:7687`)\n"
            "- `NEO4J_PASSWORD`\n"
            "- `OPENROUTER_API_KEY`"
        )

        with gr.Row():
            with gr.Column(scale=2):
                search_input = gr.Textbox(
                    label="Consulta",
                    placeholder="Digite sua busca aqui... (ex: pos-graduacao, pesquisa, extensao)",
                    lines=3,
                )
                search_button = gr.Button("🔍 Buscar", variant="primary")

            with gr.Column(scale=1):
                top_k_input = gr.Slider(
                    minimum=1,
                    maximum=10,
                    value=3,
                    step=1,
                    label="Número de resultados (top_k)",
                )

        # Combobox para selecionar tipo de busca (híbrida ou grafo)
        mode_toggle = gr.Dropdown(
            choices=["Vector", "Hybrid"],
            value="Vector",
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

        output = gr.Textbox(label="Resultados", lines=25)

        # Área de contexto avançado (minimizada por padrão)
        with gr.Accordion("🔽 Mais detalhes - Avançado", open=False):
            context_output = gr.Textbox(
                label="Contexto recebido pela LLM",
                lines=15,
                interactive=False,
            )

        # Conecta eventos
        search_input.submit(
            fn=respond,
            inputs=[
                search_input,
                gr.State(),
                mode_toggle,
                top_k_input,
                alpha_input,
                beta_input,
            ],
            outputs=[output, context_output],
        )
        search_button.click(
            fn=respond,
            inputs=[
                search_input,
                gr.State(),
                mode_toggle,
                top_k_input,
                alpha_input,
                beta_input,
            ],
            outputs=[output, context_output],
        )

        # Exemplos
        gr.Markdown("### 💡 Exemplos de buscas:")
        gr.Examples(
            inputs=[search_input],
            examples=[
                ["pos-graduacao"],
                ["extensao"],
                ["pesquisa"],
                ["especializacao"],
                ["curso"],
            ],
        )

    return demo


def respond(message, history, mode="vector", top_k=10, alpha=0.6, beta=0.4):
    """Callback de busca para o Gradio."""
    try:
        # Rate limiting
        client_id = os.getenv("GRADIO_CLIENT_ID", "gradio-user")
        if not QUERY_LIMITER.is_allowed(client_id):
            remaining = QUERY_LIMITER.remaining(client_id)
            return (
                f"⚠️ Rate limit excedido. Tente novamente em breve. "
                f"({remaining} restantes)"
            ), ""

        # Sanitiza a mensagem
        message = sanitize_query(message)

        # Converte histórico do formato Gradio para formato LLM
        chat_history = _formatar_historico_gradio(history)

        # Executa busca conforme modo
        if mode == "Hybrid":
            resposta, context_raw = query_hybrid_graphrag(
                message,
                top_k=top_k,
                alpha=alpha,
                beta=beta,
                chat_history=chat_history,
            )
        else:
            resposta, context_raw = query_neo4j_graphrag(
                message,
                top_k=top_k,
                chat_history=chat_history,
            )

        return resposta, context_raw

    except ValueError as e:
        return f"❌ Entrada inválida: {e}", ""
    except Exception as e:
        return f"❌ Erro: {e}", ""


def _formatar_historico_gradio(history):
    """Converte histórico do Gradio para o formato de mensagens LLM."""
    if not history:
        return []

    mensagens = []
    for item in history:
        if not isinstance(item, (list, tuple)):
            continue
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
