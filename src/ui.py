"""Legia GraphRAG - Interface Gradio compartilhada

Construção da UI em gr.Blocks para reutilização entre main.py e teste-gradio.py
"""

import logging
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
from src.retrieval.pipeline import (
    MENSAGEM_BUSCA_NAO_CONCLUIDA,
    STATUS_ERRO_CONSULTA,
    extrair_payload_turno,
    montar_filtros_usados,
    montar_payload_turno,
)
from src.retrieval.sources import SearchSource

logger = logging.getLogger(__name__)

MENSAGEM_FALHA_PROCESSAMENTO = (
    "Não foi possível processar sua pergunta agora. Tente novamente em instantes."
)

# Marcador EXCLUSIVO do texto de ausencia do passo de geracao quando a
# busca conclui sem itens ("Nao encontrei informacoes sobre X na base de ...").
# O produtor de score baixo ("Nao encontrei informacoes CONFIAVEIS sobre X",
# status com_evidencias) nao casa com ele e fica intocado; ver spec
# turn-evidence. Mesmo casando, o texto so e trocado se o status do turno
# for erro_ou_consulta_nao_concluida.
_MARCADOR_AUSENCIA = "não encontrei informações sobre"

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


def _estado_evidencias(evidencias_estado: Any) -> Dict[str, Dict[str, Any]]:
    """Retorna uma copia do estado de evidencias da sessao (ou vazio)."""
    return dict(evidencias_estado) if isinstance(evidencias_estado, dict) else {}


def turn_id_da_mensagem(mensagem: Any) -> Optional[str]:
    """Le o ``turn_id`` gravado em ``metadata.id`` da mensagem.

    O payload arbitrario de uma mensagem e descartado pelo postprocess do
    Gradio; ``metadata`` (inclusive ``id``) e preservado, por isso o
    identificador do turno vive la e nao em um campo proprio da mensagem.
    """
    if not isinstance(mensagem, dict):
        return None
    metadata = mensagem.get("metadata")
    if not isinstance(metadata, dict):
        return None
    turn_id = metadata.get("id")
    if turn_id is None or turn_id == "":
        return None
    return str(turn_id)


def evidencia_do_turno(
    mensagem: Any, evidencias_estado: Any
) -> Optional[Dict[str, Any]]:
    """Recupera o payload de evidencias de um turno pela mensagem."""
    turn_id = turn_id_da_mensagem(mensagem)
    if turn_id is None:
        return None
    if not isinstance(evidencias_estado, dict):
        return None
    payload = evidencias_estado.get(turn_id)
    return payload if isinstance(payload, dict) else None


def evidencias_do_historico(
    historico: Any, evidencias_estado: Any
) -> List[Dict[str, Any]]:
    """Recupera os payloads dos turnos na ordem das mensagens do assistente."""
    payloads: List[Dict[str, Any]] = []
    for item in historico or []:
        if not isinstance(item, dict) or item.get("role") != "assistant":
            continue
        payload = evidencia_do_turno(item, evidencias_estado)
        if payload is not None:
            payloads.append(payload)
    return payloads


def _filtros_da_consulta(
    source: Any, mode: str, top_k: int, alpha: float, beta: float
) -> Dict[str, Any]:
    """Monta os filtros da consulta do ponto de vista da UI."""
    hibrido = mode == "Hybrid"
    return montar_filtros_usados(
        modo=mode,
        top_k=top_k,
        fontes=_normalize_sources(source),
        alpha=alpha if hibrido else None,
        beta=beta if hibrido else None,
    )


def _payload_do_turno(
    graph_metadata: Any, message: str, filtros_usados: Dict[str, Any]
) -> Dict[str, Any]:
    """Recupera o payload do turno registrado pelo pipeline.

    Sem payload do pipeline a consulta nao pode ser classificada como
    busca concluida: o turno e registrado como nao concluido em vez de
    ausencia de resultados.
    """
    payload = extrair_payload_turno(graph_metadata)
    if payload is not None:
        return payload
    logger.warning(
        "[evidence] Pipeline sem payload de turno; registrando consulta nao concluida"
    )
    return montar_payload_turno(
        consulta=message,
        filtros_usados=filtros_usados,
        status=STATUS_ERRO_CONSULTA,
    )


def _e_texto_de_ausencia(resposta: Any) -> bool:
    """Detecta o texto de ausencia de resultados vindo do pipeline.

    E a mensagem precoce do passo de geracao quando a busca conclui sem
    itens (contexto vazio). NAO casa com o produtor de score baixo
    ("Nao encontrei informacoes CONFIAVEIS ..."), que acompanha status
    ``com_evidencias`` e deve ser exibido como esta. Fora dos dois formatos
    a resposta nao e texto de ausencia e segue sem intervencao.
    """
    if not isinstance(resposta, str):
        return False
    return _MARCADOR_AUSENCIA in resposta.lower()


def _resposta_para_exibir(resposta: Any, payload: Dict[str, Any]) -> str:
    """Aplica a precedencia do status de erro sobre o texto de ausencia.

    Spec ``turn-evidence``: com ``status=erro_ou_consulta_nao_concluida`` o
    resultado NAO pode ser apresentado como ausencia de resultados. Por
    isso a mensagem segura do payload substitui o texto de vazio ANTES que
    ele chegue ao chatbot. Nos demais status a resposta do pipeline passa
    inalterada: ausencia real continua sendo ausencia.

    Args:
        resposta: Texto devolvido pelo despacho da consulta.
        payload: Payload de evidencias do turno.

    Returns:
        O texto final exibido no chatbot.
    """
    texto = resposta if isinstance(resposta, str) else ""
    if payload.get("status") != STATUS_ERRO_CONSULTA:
        return texto
    if not _e_texto_de_ausencia(texto):
        return texto
    mensagem_segura = payload.get("mensagem") or MENSAGEM_BUSCA_NAO_CONCLUIDA
    logger.warning(
        "[ui] status=%s; texto de ausencia substituido pela mensagem segura",
        STATUS_ERRO_CONSULTA,
    )
    return mensagem_segura


def _handle_error_response(
    message: str,
    history: List[Dict[str, str]],
    error_msg: str,
    evidencias_estado: Any = None,
    filtros_usados: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[Dict[str, str]], str, Dict[str, Dict[str, Any]]]:
    """Registra a consulta nao concluida e retorna valores padrao.

    O turno recebe status ``erro_ou_consulta_nao_concluida`` preservando o
    que foi procurado e os filtros conhecidos; a falha nunca vira
    ausencia de resultados.
    """
    estado = _estado_evidencias(evidencias_estado)
    payload = montar_payload_turno(
        consulta=message,
        filtros_usados=filtros_usados,
        status=STATUS_ERRO_CONSULTA,
    )
    turn_id = payload["turn_id"]

    history.append({"role": "user", "content": message})
    history.append(
        {"role": "assistant", "content": error_msg, "metadata": {"id": turn_id}}
    )
    return "", history, "", {**estado, turn_id: payload}


def respond(
    message: str,
    history: List[Dict[str, str]],
    source: Any,
    mode: str,
    top_k: int,
    alpha: float,
    beta: float,
    evidencias_estado: Any = None,
) -> Tuple[str, List[Dict[str, str]], str, Dict[str, Dict[str, Any]]]:
    """Processa mensagem e retorna resposta com historico atualizado.

    Args:
        message: Mensagem do usuario.
        history: Historico no formato Gradio (lista de dicts).
        source: Fonte(s) de busca selecionadas.
        mode: Modo de busca ('Hybrid' ou 'Graph').
        top_k: Numero maximo de resultados.
        alpha: Peso Vector (Hybrid).
        beta: Peso Graph (Hybrid).
        evidencias_estado: Estado de sessao {turn_id: payload de turno}.

    Returns:
        Tupla (mensagem vazia, historico atualizado, contexto raw,
        estado de evidencias com o turno registrado). O ``turn_id`` do
        payload e gravado em ``metadata.id`` da mensagem do assistente.
    """
    estado = _estado_evidencias(evidencias_estado)

    if not message or not message.strip():
        return "", history, "", estado

    filtros_usados = _filtros_da_consulta(source, mode, top_k, alpha, beta)

    # Validacao da entrada antes da consulta: ValueError aqui e erro de
    # entrada, nao falha interna. A segunda chamada revalida o texto ja
    # sanitizado, pois a remocao de caracteres de controle pode esvaziar a
    # mensagem ('\x00') ou revelar padroes proibidos ('DE\x00LETE').
    try:
        message = sanitize_query(message)
        message = sanitize_query(message)
    except ValueError as e:
        return _handle_error_response(
            message, history, f"❌ Entrada inválida: {e}", estado, filtros_usados
        )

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
            return _handle_error_response(
                message, history, resposta, estado, filtros_usados
            )

        sources = _normalize_sources(source)
        chat_history = _formatar_historico_gradio(history)

        resposta, context_raw, graph_metadata = _dispatch_query(
            mode, message, top_k, alpha, beta, chat_history, sources
        )

        payload = _payload_do_turno(graph_metadata, message, filtros_usados)
        turn_id = payload["turn_id"]
        # Status de erro tem precedencia: o texto de ausencia nunca vai ao
        # chatbot quando a consulta nao concluiu (spec turn-evidence).
        resposta = _resposta_para_exibir(resposta, payload)

        history.append({"role": "user", "content": message})
        history.append(
            {"role": "assistant", "content": resposta, "metadata": {"id": turn_id}}
        )

        return "", history, context_raw, {**estado, turn_id: payload}

    except Exception:
        logger.exception("Falha na consulta (modo=%s)", mode)
        return _handle_error_response(
            message, history, MENSAGEM_FALHA_PROCESSAMENTO, estado, filtros_usados
        )


def clear_conversation() -> Tuple[List[Dict[str, str]], str, Dict[str, Dict[str, Any]]]:
    """Limpa historico da conversa, painel de contexto e evidencias.

    Os tres estados sao zerados na mesma acao: chatbot vazio, contexto
    vazio e estado de evidencias da sessao removido.
    """
    return [], "", {}


def build_ui():
    """Constrói a interface Gradio (gr.Blocks) com todos os componentes."""
    theme = build_theme()
    with gr.Blocks(title="Legia GraphRAG - Busca Inteligente", theme=theme) as demo:
        gr.Markdown("# 🔍 Legia GraphRAG - Busca Inteligente")
        gr.Markdown("💬 **Chatbot com contexto de conversa**")

        # Estado de sessao: {turn_id: payload de evidencias do turno}.
        evidencias_estado = gr.State({})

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
                evidencias_estado,
            ],
            outputs=[msg_input, chatbot, context_output, evidencias_estado],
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
                evidencias_estado,
            ],
            outputs=[msg_input, chatbot, context_output, evidencias_estado],
        )

        # Evento: limpar conversa (chatbot, contexto e evidencias)
        clear_btn.click(
            fn=clear_conversation,
            inputs=[],
            outputs=[chatbot, context_output, evidencias_estado],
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
