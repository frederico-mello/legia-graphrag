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

from .queries import ALL_QUERIES, QUERIES_BY_NAME
from .tools import create_cypher_tools

logger = logging.getLogger(__name__)


# =============================================================================
# Configuração do LLM
# =============================================================================

CYPHER_AGENT_MODEL = "deepseek/deepseek-v4-flash"
CYPHER_AGENT_TEMPERATURE = 0.0
CYPHER_AGENT_REASONING = "xhigh"  # raciocínio máximo


def _create_llm() -> ChatOpenAI:
    """Cria instância do ChatOpenAI apontando para OpenRouter."""
    return ChatOpenAI(
        model=CYPHER_AGENT_MODEL,
        temperature=CYPHER_AGENT_TEMPERATURE,
        api_key=os.getenv("OPENROUTER_API_KEY"),
        base_url=os.getenv("OPENROUTER_API_URL", "https://openrouter.ai/api/v1").rstrip(
            "/"
        ),
        model_kwargs={"reasoning_trigger": CYPHER_AGENT_REASONING},
        default_headers={"HTTP-Referer": "Legia-GraphRAG"},
    )


# =============================================================================
# System Prompt para seleção de tools
# =============================================================================

CYPHER_AGENT_SYSTEM_PROMPT = """Você é um especialista em consultas Cypher para um sistema GraphRAG de legislação brasileira.

Seu trabalho é analisar as entidades fornecidas e decidir QUAIS queries Cypher executar.

**Entidades possíveis:**
- Artigo (ex: "Art. 12", "artigo 57-A")
- Norma (ex: "Lei 10.261/1968", "Decreto 14.276/1965")
- Tema (ex: "pós-graduação", "matrícula", "ensino")
- Órgão (ex: "UNESP", "Faculdade de Ciências Farmacêuticas")

**Tools disponíveis:**
{tool_descriptions}

**Instruções:**
1. Analise cada entidade e seu tipo
2. Para cada entidade, selecione a tool correspondente ao tipo
3. Se houver múltiplas tools para o mesmo tipo de entidade, selecione a mais específica
4. Retorne APENAS um objeto JSON no formato: {{"tools": ["tool1", "tool2"]}}

**Mapeamento:**
- Artigo → artigo_by_numero_tool (se só número) ou artigo_in_norma_tool (se tem norma também)
- Norma → normas_relacionadas_tool E orgaos_aplicadores_tool (ambas são úteis)
- Tema → norms_por_tema_tool
- Órgão → expanded_orgao_graph_tool
"""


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
    from .entities import identify_entity_type  # lazy import para evitar ciclo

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
        return {
            "article_connections": [],
            "theme_norms": [],
            "related_norms": [],
            "applying_organs": [],
            "expanded_graph": [],
            "entity_scores": {},
        }

    # 1. Cria LLM se necessário
    if llm is None:
        try:
            llm = _create_llm()
        except Exception as e:
            logger.error("Falha ao criar LLM: %s", e)
            return _empty_result(str(e))

    # 2. Cria tools com driver injetado
    tools = create_cypher_tools(driver)
    tools_by_name = {t.name: t for t in tools}

    # 3. Constrói descrições das tools para o prompt
    tool_descriptions = "\n".join([f"- {t.name}: {t.description}" for t in tools])

    # 4. Prompt para LLM selecionar tools
    entities_text = _build_entities_prompt(entities)
    prompt = CYPHER_AGENT_SYSTEM_PROMPT.format(tool_descriptions=tool_descriptions)

    messages = [
        SystemMessage(content=prompt),
        HumanMessage(
            content=f"{entities_text}\n\nSelecione as tools apropriadas. Retorne JSON."
        ),
    ]

    # 5. Invoca LLM para selecionar tools
    try:
        response = llm.invoke(messages)
        content = response.content if hasattr(response, "content") else str(response)
        selected_tools = _parse_tool_selection(content)
        logger.info("LLM selecionou %d tools: %s", len(selected_tools), selected_tools)
    except Exception as e:
        logger.error("Falha ao invocar LLM para seleção: %s", e)
        return _empty_result(str(e))

    if not selected_tools:
        logger.warning("LLM não selecionou nenhuma tool")
        return _empty_result("Nenhuma tool selecionada")

    # 6. Executa cada tool selecionada
    aggregated: Dict[str, Any] = {
        "article_connections": [],
        "theme_norms": [],
        "related_norms": [],
        "applying_organs": [],
        "expanded_graph": [],
        "entity_scores": {},
    }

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

            try:
                # Invoca a tool com o parâmetro apropriado
                # (a tool infere qual parâmetro usar baseado no schema)
                tool_result_raw = tool.invoke({"value": value})
                # Parseia JSON de volta
                if isinstance(tool_result_raw, str):
                    tool_result = json.loads(tool_result_raw)
                else:
                    tool_result = tool_result_raw

                # Converte para formato legado via result_key da query
                legacy = _convert_to_legacy_format(tool_name, tool_result)
                for key, data in legacy.items():
                    if key in aggregated and isinstance(aggregated[key], list):
                        aggregated[key].extend(data)

                # Atualiza entity_scores
                aggregated["entity_scores"][entity] = {
                    "type": _infer_type_from_tool(tool_name),
                    "score": len(
                        legacy.get(list(legacy.keys())[0] if legacy else "", [])
                    ),
                }

            except Exception as e:
                logger.error("Erro ao executar tool %s: %s", tool_name, e)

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
        "fulltext_norma": "Norma",
        "conceitos_relacionados": "any",
    }
    return type_map.get(base, "unknown")
