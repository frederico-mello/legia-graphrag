"""
CypherAgent: LangGraph-based agent para seleção e execução de queries Cypher.

Arquitetura:
    1. Classifica entidades via identify_entity_type (entities.py)
    2. LLM seleciona as tools mais apropriadas (roteamento por LLM)
    3. Executa as tools selecionadas contra Neo4j
    4. Agrega resultados em formato compatível com hybrid.py

Uso:
    from src.retrieval.cypher_agent import execute_cypher_queries_agent

    results = execute_cypher_queries_agent(driver, ["Lei 10.261/1968", "Art. 12"])
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from src.prompts.cypher_agent import (
    CYPHER_AGENT_SYSTEM_PROMPT,  # noqa: F401 — re-exportado para compatibilidade
    get_system_prompt_with_tools,
)

from .queries import ALL_QUERIES, QUERIES_BY_NAME
from .tools import create_cypher_tools

logger = logging.getLogger(__name__)


# =============================================================================
# Configuração do LLM
# =============================================================================

# Provider ativo (lê do ambiente, fallback para LLM_PROVIDER → "openrouter")
CYPHER_AGENT_PROVIDER = (
    os.getenv("CYPHER_AGENT_PROVIDER", os.getenv("LLM_PROVIDER", "openrouter"))
    .lower()
    .strip()
)
CYPHER_AGENT_MODEL = os.getenv("CYPHER_AGENT_MODEL", "deepseek/deepseek-v4-flash")
CYPHER_AGENT_TEMPERATURE = 0.0
CYPHER_AGENT_REASONING = "medium"  # tool selection não precisa de xhigh

# URLs default para provedores OpenAI-compatíveis (usados quando não há env var)
_CYPHER_AGENT_BASE_URLS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "inception": "https://api.inceptionlabs.ai/v1",
    "maritaca": "https://chat.maritaca.ai/api/v1",
}


def _create_llm() -> ChatOpenAI:
    """Cria instância do ChatOpenAI configurada pelo ambiente.

    Ordem de resolução:
      Provider: CYPHER_AGENT_PROVIDER → LLM_PROVIDER → "openrouter"
      API key : CYPHER_AGENT_API_KEY → <PROVIDER>_API_KEY → None
      Base URL: CYPHER_AGENT_BASE_URL → <PROVIDER>_BASE_URL → default interno
    """
    provider = CYPHER_AGENT_PROVIDER

    # API key
    api_key = os.getenv("CYPHER_AGENT_API_KEY")
    if not api_key:
        provider_key_env = f"{provider.upper()}_API_KEY"
        api_key = os.getenv(provider_key_env)

    # Base URL
    base_url = os.getenv("CYPHER_AGENT_BASE_URL")
    if not base_url:
        provider_url_env = f"{provider.upper()}_BASE_URL"
        base_url = os.getenv(provider_url_env) or _CYPHER_AGENT_BASE_URLS.get(
            provider, "https://openrouter.ai/api/v1"
        )

    return ChatOpenAI(
        model=CYPHER_AGENT_MODEL,
        temperature=CYPHER_AGENT_TEMPERATURE,
        api_key=SecretStr(api_key) if api_key else None,
        base_url=base_url.rstrip("/"),
        default_headers={"HTTP-Referer": "Legia-GraphRAG"},
    )


# =============================================================================
# System Prompt para seleção de tools (importado do módulo centralizado)
# =============================================================================

# CYPHER_AGENT_SYSTEM_PROMPT é importado de src.prompts.cypher_agent
# e re-exportado aqui para compatibilidade com __init__.py


# =============================================================================
# Funções auxiliares
# =============================================================================


def _parse_tool_selection(response: str) -> List[str]:
    """Extrai lista de nomes de tools da resposta do LLM."""
    # Limpa blocos markdown
    import re

    content = response.strip()
    if content.startswith("```"):
        content = re.sub(r"```(?:json)?\s*\n", "", content)
        content = content.replace("```", "").strip()

    # Tenta JSON primeiro
    try:
        data = json.loads(content)
        if isinstance(data, dict) and "tools" in data:
            return data["tools"]
        if isinstance(data, list):
            return data
    except json.JSONDecodeError:
        pass

    # Fallback: busca nomes de tools no texto
    tool_names = []
    for query in ALL_QUERIES:
        tool_name = query.name + "_tool"
        if tool_name in content:
            tool_names.append(tool_name)
    return tool_names


def _convert_to_legacy_format(tool_name: str, tool_result: dict) -> Dict[str, Any]:
    """Converte resultado de uma tool para o formato esperado por hybrid.py.

    Usa o result_key da CypherQuery para mapeamento preciso,
    em vez de string matching frágil.
    """
    # Encontra a query correspondente a esta tool
    query_name = tool_name.replace("_tool", "")
    query = QUERIES_BY_NAME.get(query_name)

    if query is None:
        logger.warning("Query não encontrada para tool: %s", tool_name)
        return {}

    result_key = query.result_key
    data = tool_result.get(result_key, [])

    return {result_key: data}


def _build_entities_prompt(entities: List[str]) -> str:
    """Constrói prompt com entidades classificadas para o LLM."""
    from ..entities import identify_entity_type  # lazy import para evitar ciclo

    lines = []
    for entity in entities:
        parts = entity.split(":", 1)
        value = parts[-1].strip() if len(parts) > 1 else parts[0].strip()
        if not value:
            continue
        # Usa identify_entity_type (consulta Neo4j para classificação precisa)
        etype = identify_entity_type(None, entity)  # None driver = fallback heurístico
        lines.append(f"  - {value} ({etype})")

    if not lines:
        return "Nenhuma entidade fornecida."

    return "Entidades extraídas:\n" + "\n".join(lines)


# =============================================================================
# Helpers para a função principal
# =============================================================================


def _normalize_llm_content(raw: Any) -> str:
    """Normaliza o conteudo da resposta do LLM para string."""
    if isinstance(raw, list):
        parts: list[str] = []
        for item in raw:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(item["text"])
            else:
                parts.append(str(item))
        return "\n".join(parts)
    if raw is None:
        return ""
    return raw


def _select_tools_via_llm(
    llm: ChatOpenAI, entities: List[str], tools
) -> Optional[List[str]]:
    """Invoca o LLM para selecionar as tools apropriadas."""
    entities_text = _build_entities_prompt(entities)
    prompt = get_system_prompt_with_tools(tools)
    messages = [
        SystemMessage(content=prompt),
        HumanMessage(
            content=f"{entities_text}\n\nSelecione as tools apropriadas. Retorne JSON."
        ),
    ]
    response = llm.invoke(messages)
    raw = response.content if hasattr(response, "content") else str(response)
    content = _normalize_llm_content(raw)
    selected_tools = _parse_tool_selection(content)
    logger.info("LLM selecionou %d tools: %s", len(selected_tools), selected_tools)
    return selected_tools


def _execute_tool_for_entity(
    tool_name: str,
    tool,
    entity: str,
    value: str,
    aggregated: Dict[str, Any],
) -> None:
    """Executa uma tool para uma entidade e agrega os resultados."""
    try:
        # Extrai o nome do primeiro parâmetro obrigatório do schema da tool
        # (ex: 'artigo' para artigo_by_numero_tool, 'tema' para norms_por_tema_tool)
        if hasattr(tool, "args_schema") and tool.args_schema is not None:
            first_param = next(iter(tool.args_schema.model_fields))
        else:
            first_param = "value"
        tool_result_raw = tool.invoke({first_param: value})
        if isinstance(tool_result_raw, str):
            tool_result = json.loads(tool_result_raw)
        else:
            tool_result = tool_result_raw

        legacy = _convert_to_legacy_format(tool_name, tool_result)
        for key, data in legacy.items():
            if key in aggregated and isinstance(aggregated[key], list):
                aggregated[key].extend(data)

        aggregated["entity_scores"][entity] = {
            "type": _infer_type_from_tool(tool_name),
            "score": len(legacy.get(list(legacy.keys())[0] if legacy else "", [])),
        }
    except Exception:
        logger.exception("Erro ao executar tool")


def _create_empty_aggregated_result() -> Dict[str, Any]:
    """Retorna dict de resultados agregados vazio."""
    return {
        "article_connections": [],
        "theme_norms": [],
        "related_norms": [],
        "applying_organs": [],
        "expanded_graph": [],
        "entity_scores": {},
        "_tools_executed": [],
        "_entities_processed": [],
        "_cypher_errors": 0,
    }


# =============================================================================
# Função principal de execução
# =============================================================================


def execute_cypher_queries_agent(
    driver,
    entities: List[str],
    llm: Optional[ChatOpenAI] = None,
) -> Dict[str, Any]:
    """
    Executa queries Cypher via agente LangGraph com seleção por LLM.

    Fluxo:
        1. Constrói prompt com entidades e descrições das tools
        2. LLM seleciona quais tools executar (JSON response)
        3. Executa cada tool selecionada contra Neo4j
        4. Agrega resultados no formato compatível com hybrid.py

    Args:
        driver: Driver do Neo4j
        entities: Lista de entidades extraídas da query
        llm: Instância do LLM (se None, cria automaticamente)

    Returns:
        Dict com resultados no mesmo formato do execute_cypher_queries original
    """
    if not entities:
        return _create_empty_aggregated_result()

    # 1. Cria LLM se necessario
    if llm is None:
        try:
            llm = _create_llm()
        except Exception as e:
            logger.exception("Falha ao criar LLM")
            return _empty_result(str(e))

    # 2. Cria tools com driver injetado
    tools = create_cypher_tools(driver)
    tools_by_name = {t.name: t for t in tools}

    # 3. LLM seleciona tools
    try:
        selected_tools = _select_tools_via_llm(llm, entities, tools)
    except Exception as e:
        logger.exception("Falha ao invocar LLM para seleção")
        return _empty_result(str(e))

    if not selected_tools:
        logger.warning("LLM não selecionou nenhuma tool")
        return _empty_result("Nenhuma tool selecionada")

    # 4. Executa cada tool para cada entidade
    aggregated = _create_empty_aggregated_result()

    for entity in entities:
        parts = entity.split(":", 1)
        value = parts[-1].strip() if len(parts) > 1 else parts[0].strip()
        if not value:
            continue
        for tool_name in selected_tools:
            tool = tools_by_name.get(tool_name)
            if tool is None:
                logger.warning("Tool desconhecida: %s", tool_name)
                continue
            if tool_name not in aggregated["_tools_executed"]:
                aggregated["_tools_executed"].append(tool_name)
            if entity not in aggregated["_entities_processed"]:
                aggregated["_entities_processed"].append(entity)
            try:
                _execute_tool_for_entity(tool_name, tool, entity, value, aggregated)
            except Exception:
                aggregated["_cypher_errors"] += 1
                logger.exception("Tool %s falhou para entidade %s", tool_name, entity)

    return aggregated


# =============================================================================
# Helpers
# =============================================================================


def _empty_result(error: str = "") -> Dict[str, Any]:
    """Retorna resultado vazio no formato esperado."""
    return {
        "article_connections": [],
        "theme_norms": [],
        "related_norms": [],
        "applying_organs": [],
        "expanded_graph": [],
        "entity_scores": {},
        "_tools_executed": [],
        "_entities_processed": [],
        "_cypher_errors": 0,
        "_error": error if error else None,
    }


def _infer_type_from_tool(tool_name: str) -> str:
    """Infere tipo de entidade baseado no nome da tool."""
    base = tool_name.replace("_tool", "")
    type_map = {
        "artigo_by_numero": "Artigo",
        "artigo_in_norma": "Artigo",
        "normas_relacionadas": "Norma",
        "orgaos_aplicadores": "Norma",
        "normas_por_tipo_ano": "Norma",
        "norms_por_tema": "Tema",
        "expanded_orgao_graph": "Orgao",
        "orgao_by_sigla": "Orgao",
        "fulltext_norma": "Norma",
        "conceitos_relacionados": "any",
    }
    return type_map.get(base, "unknown")
