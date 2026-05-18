"""
CypherAgent: LangGraph-based agent para seleção e execução de queries Cypher.

O agente recebe entidades extraídas (normas, artigos, temas, órgãos) e usa
um modelo LLM para decidir QUAL query executar, baseando-se nas descrições
das tools (roteamento por LLM - Opção A da RFC).

Fluxo:
    1. recebe lista de entidades
    2. Para cada entidade: classifica tipo → seleciona query via LLM → executa
    3. Agrega resultados de todas as queries

Uso:
    from src.retrieval.cypher.agent import CypherAgent

    agent = CypherAgent(driver, llm)
    results = agent.invoke(entities=["Lei 10.261/1968", "Art. 12"])
"""

import logging
from dataclasses import dataclass, field
from typing import Annotated, Any, Dict, List, Literal, Optional

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

# Configurações do agente Cypher (usando OpenRouter)
CYPHER_AGENT_MODEL = "deepseek/deepseek-v4-flash"
CYPHER_AGENT_TEMPERATURE = 0.0
CYPHER_AGENT_REASONING = "xhigh"  # xhigh para raciocínio max
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import create_react_agent

from .queries import (
    ALL_QUERIES,
    QUERIES_BY_ENTITY_TYPE,
    QUERIES_BY_NAME,
    CypherQuery,
)
from .tools import ALL_TOOLS, TOOLS_BY_NAME

logger = logging.getLogger(__name__)


# =============================================================================
# State Definition
# =============================================================================


class CypherAgentState(dict):
    """State para o agente de queries Cypher.

    Attributes:
        entities: Lista de entidades extraídas da query original.
        selected_tools: Tools selecionadas pelo agente para executar.
        tool_results: Resultados da execução de cada tool.
        final_results: Resultados agregados prontos para uso no RAG.
        execution_plan: Plano de execução gerado pelo LLM.
        error: Erro se algo falhar.
    """

    entities: List[str] = field(default_factory=list)
    selected_tools: List[str] = field(default_factory=list)
    tool_results: Dict[str, Any] = field(default_factory=dict)
    final_results: Dict[str, Any] = field(default_factory=dict)
    execution_plan: str = ""
    error: Optional[str] = None


# =============================================================================
# System Prompt
# =============================================================================

CYPHER_AGENT_SYSTEM_PROMPT = """Você é um especialistas em queries Cypher para um sistema GraphRAG de legislação brasileira.

Seu trabalho é analisar as entidades fornecidas e decidir QUAIS queries Cypher executar para obter o melhor contexto para responder a pergunta do usuário.

**Entidades disponíveis:**
- Artigo (ex: "Art. 12", "artigo 57-A")
- Norma (ex: "Lei 10.261/1968", "Decreto 14.276/1965")
- Tema (ex: "pós-graduação", "matrícula")
- Órgão (ex: "UNESP", "Faculdade de Ciências Farmacêuticas")

**Tools disponíveis:**
{tool_descriptions}

**Instruções:**
1. Analise cada entidade e seu tipo
2. Selecione a tool mais apropriada para cada entidade
3. Para entidades "any" (genéricas), use fulltext se não houver match claro
4. Retorne apenas os nomes das tools selecionadas em formato JSON: {{"tools": ["tool1", "tool2"]}}

**Exemplo:**
- Entidades: ["Lei 10.261/1968", "pós-graduação"]
- Tools: ["normas_relacionadas_tool", "norms_por_tema_tool"]
"""


# =============================================================================
# Node Functions
# =============================================================================


def parse_entities_node(state: CypherAgentState) -> CypherAgentState:
    """
    Extrai e classifica entidades do input.

    Para cada entidade, determina o tipo (Artigo, Norma, Tema, Orgao)
    e adiciona à lista classificada.
    """
    entities = state.get("entities", [])
    classified = []

    for entity in entities:
        # Limpa e extrai valor
        parts = entity.split(":", 1)
        value = parts[-1].strip() if len(parts) > 1 else parts[0].strip()

        if not value:
            continue

        # Classificação simples baseada em padrões
        entity_type = _classify_entity(value)
        classified.append(
            {
                "original": entity,
                "value": value,
                "type": entity_type,
            }
        )

    logger.info(f"Entidades classificadas: {classified}")
    return {"classified_entities": classified}


def plan_queries_node(
    state: CypherAgentState,
    llm: ChatOpenAI,
) -> CypherAgentState:
    """
    Usa LLM para selecionar quais queries/tools executar.

    O LLM recebe as entidades classificadas e decide quais
    tools são mais relevantes baseado nas descrições.
    """
    classified = state.get("classified_entities", [])

    if not classified:
        return {"error": "Nenhuma entidade para processar"}

    # Prepara descrição das tools
    tool_descriptions = []
    for t in ALL_TOOLS:
        tool_descriptions.append(f"- {t.name}: {t.description}")

    tool_desc_text = "\n".join(tool_descriptions)

    # Monta prompt
    entities_summary = "\n".join(
        [f"  - {e['value']} ({e['type']})" for e in classified]
    )

    user_prompt = f"""Entidades extraídas:
{entities_summary}

Selecione as tools mais apropriadas para buscar contexto sobre essas entidades.
"""

    messages = [
        SystemMessage(
            content=CYPHER_AGENT_SYSTEM_PROMPT.format(tool_descriptions=tool_desc_text)
        ),
        HumanMessage(content=user_prompt),
    ]

    # Invoca LLM
    response = llm.invoke(messages)
    content = response.content if hasattr(response, "content") else str(response)

    # Parseia resposta - espera JSON com lista de tools
    selected_tools = _parse_tool_selection(content)

    logger.info(f"Tools selecionadas pelo LLM: {selected_tools}")

    return {
        "selected_tools": selected_tools,
        "execution_plan": content,
    }


def execute_tools_node(state: CypherAgentState) -> CypherAgentState:
    """
    Executa as tools selecionadas pelo LLM.

    Para cada tool selecionada, executa a query Cypher
    correspondente no Neo4j via driver.
    """
    driver = getattr(state.get("graph", None), "driver", None)
    if not driver:
        return {"error": "Driver não disponível no state"}

    selected_tools = state.get("selected_tools", [])
    classified_entities = state.get("classified_entities", [])

    if not selected_tools:
        return {"error": "Nenhuma tool selecionada para execução"}

    tool_results: Dict[str, Any] = {}
    entities_by_type: Dict[str, List[str]] = {}

    # Agrupa entidades por tipo
    for e in classified_entities:
        etype = e["type"]
        if etype not in entities_by_type:
            entities_by_type[etype] = []
        entities_by_type[etype].append(e["value"])

    # Executa cada tool
    for tool_name in selected_tools:
        if tool_name not in TOOLS_BY_NAME:
            logger.warning(f"Tool desconhecida: {tool_name}")
            continue

        tool = TOOLS_BY_NAME[tool_name]

        # Determina parâmetros baseados no tipo de entidade
        entity_type = _infer_entity_type_from_tool(tool_name)
        entities = entities_by_type.get(entity_type, entities_by_type.get("any", []))

        if not entities:
            logger.warning(f"Sem entidades para tool {tool_name}")
            continue

        # Executa a tool com a primeira entidade do tipo
        # (pode ser ampliado para múltiplas)
        params = _build_tool_params(tool_name, entities[0])

        try:
            # Simula execução - em produção, o ReAct agent faz isso
            tool_results[tool_name] = {
                "status": "planned",
                "params": params,
                "query": _get_query_for_tool(tool_name),
            }
        except Exception as e:
            logger.error(f"Erro ao executar tool {tool_name}: {e}")
            tool_results[tool_name] = {"status": "error", "error": str(e)}

    return {"tool_results": tool_results}


def aggregate_results_node(state: CypherAgentState) -> CypherAgentState:
    """
    Agrega resultados de todas as tools em formato final.

    Transforma os resultados das tools em um dicionário
    compatível com o restante do sistema (hybrid.py).
    """
    tool_results = state.get("tool_results", {})
    final_results = {
        "article_connections": [],
        "theme_norms": [],
        "related_norms": [],
        "applying_organs": [],
        "full_paths": [],
        "expanded_graph": [],
        "entity_scores": {},
    }

    # Agrega cada resultado na chave apropriada
    for tool_name, result in tool_results.items():
        if result.get("status") != "success":
            continue

        data = result.get("data", [])

        if "artigo" in tool_name:
            final_results["article_connections"].extend(data)
        elif "normas_relacionadas" in tool_name:
            final_results["related_norms"].extend(data)
        elif "orgaos" in tool_name:
            final_results["applying_organs"].extend(data)
        elif "tema" in tool_name:
            final_results["theme_norms"].extend(data)
        elif "orgao" in tool_name:
            final_results["expanded_graph"].extend(data)

    return {"final_results": final_results}


# =============================================================================
# Helper Functions
# =============================================================================


def _classify_entity(value: str) -> Literal["Artigo", "Norma", "Tema", "Orgao"]:
    """Classifica tipo de entidade baseado no valor."""
    value_lower = value.lower()

    # Padrões de artigo
    if any(p in value_lower for p in ["art.", "artigo ", "art "]) or _is_artigo_number(
        value
    ):
        return "Artigo"

    # Padrões de norma (Lei, Decreto, etc)
    if any(p in value_lower for p in ["lei ", "decreto ", "resolução", "portaria"]):
        return "Norma"

    # Padrões de órgão
    if any(
        p in value_lower
        for p in ["universidade", "faculdade", "instituto", "unesp", "usp"]
    ):
        return "Orgao"

    # Padrões de tema (conceitos acadêmicos)
    if any(
        p in value_lower for p in ["pós-grad", "graduação", "matrícula", "disciplina"]
    ):
        return "Tema"

    # Default: Norma ( IDs como "10.261/1968" )
    if "/" in value or _is_norma_id(value):
        return "Norma"

    return "Norma"  # Default


def _is_artigo_number(value: str) -> bool:
    """Verifica se o valor parece um número de artigo."""
    import re

    return bool(re.match(r"^\d+[A-Z]?$", value.strip()))


def _is_norma_id(value: str) -> bool:
    """Verifica se o valor parece um ID de norma."""
    import re

    return bool(re.match(r"^\d+\.\d+/\d+$", value.strip()))


def _parse_tool_selection(response_content: str) -> List[str]:
    """Parseia resposta do LLM para extrair lista de tools."""
    import json
    import re

    # Limpa markdown se presente
    content = response_content.strip()
    if content.startswith("```"):
        content = re.sub(r"```.*?\n", "", content)
        content = content.replace("```", "").strip()

    # Tenta parsear JSON
    try:
        data = json.loads(content)
        if isinstance(data, dict) and "tools" in data:
            return data["tools"]
    except json.JSONDecodeError:
        pass

    # Fallback: extrai nomes de tools do texto
    tool_names = []
    for tool in ALL_TOOLS:
        if tool.name in content:
            tool_names.append(tool.name)

    return tool_names


def _infer_entity_type_from_tool(tool_name: str) -> str:
    """Infere tipo de entidade baseado no nome da tool."""
    if "artigo" in tool_name:
        return "Artigo"
    if "norma" in tool_name or "relacionadas" in tool_name:
        return "Norma"
    if "tema" in tool_name:
        return "Tema"
    if "orgao" in tool_name:
        return "Orgao"
    return "any"


def _build_tool_params(tool_name: str, entity_value: str) -> dict:
    """Constrói parâmetros para a tool baseado na entidade."""
    # Normaliza: remove _tool se presente
    base_name = tool_name.replace("_tool", "")

    if base_name == "artigo_by_numero":
        return {"artigo": entity_value}
    if base_name == "artigo_in_norma":
        # Assume formato "numero:norma_id" se houver ":"
        parts = entity_value.split(":", 1)
        if len(parts) == 2:
            return {"artigo": parts[0].strip(), "norma_id": parts[1].strip()}
        return {"artigo": entity_value, "norma_id": ""}
    if base_name == "normas_relacionadas":
        return {"norma_id": entity_value}
    if base_name == "orgaos_aplicadores":
        return {"norma_id": entity_value}
    if base_name == "normas_por_tipo_ano":
        parts = entity_value.split("/")
        return {"tipo": "Lei", "ano": int(parts[-1]) if parts else 2024, "limit": 20}
    if base_name == "norms_por_tema":
        return {"tema": entity_value, "limit": 20}
    if base_name == "expanded_orgao_graph":
        return {"orgao": entity_value, "limit": 50}
    if base_name == "fulltext_norma":
        return {"query": entity_value, "limit": 20}
    if base_name == "conceitos_relacionados":
        return {"conceito": entity_value, "limit": 10}

    return {"query": entity_value}


def _get_query_for_tool(tool_name: str) -> str:
    """Retorna a query Cypher para uma tool."""
    for query in ALL_QUERIES:
        if query.name in tool_name:
            return query.query
    return ""


# =============================================================================
# ReAct Agent (principal)
# =============================================================================


def create_cypher_agent(
    driver,
    llm: Optional[ChatOpenAI] = None,
) -> Any:
    """
    Cria um ReAct agent usando LangGraph prebuilt.

    Este agente recebe entidades e usa o padrão ReAct para:
    1. Raciocinar sobre quais tools usar
    2. Executar a tool selecionada
    3. Observar resultados e decidir se precisa de mais

    Args:
        driver: Driver do Neo4j
        llm: Instância do LLM (ChatOpenAI compatible)

    Returns:
        Agente compilado (Runnable)
    """
    import os

    if llm is None:
        # Usa ChatOpenAI com OpenRouter (deepseek-v4-flash com reasoning xhigh)
        # Passa reasoning_trigger via model_kwargs para o provedor OpenRouter
        llm = ChatOpenAI(
            model=CYPHER_AGENT_MODEL,
            temperature=CYPHER_AGENT_TEMPERATURE,
            api_key=os.getenv("OPENROUTER_API_KEY"),
            base_url=f"{os.getenv('OPENROUTER_API_URL', 'https://openrouter.ai/api/v1')}".rstrip(
                "/"
            ),
            model_kwargs={
                "reasoning_trigger": CYPHER_AGENT_REASONING,  # xhigh = raciocínio max
            },
            default_headers={"HTTP-Referer": "Legia-GraphRAG"},
        )

    # Prepara as tools com bind ao driver
    def create_tool_with_driver(tool_func):
        """Wraps tool para injetar driver."""
        from functools import wraps

        @wraps(tool_func)
        def wrapped(**kwargs):
            return tool_func(**kwargs)

        # Adiciona driver ao schema da tool
        wrapped.driver = driver
        return wrapped

    # Cria o ReAct agent
    agent = create_react_agent(
        llm,
        tools=[t for t in ALL_TOOLS],
        state_modifier=_build_state_modifier(),
    )

    # Armazena driver no agente
    agent.driver = driver

    return agent


def _build_state_modifier() -> str:
    """Constrói o prompt de sistema para o ReAct agent."""
    tool_descriptions = []
    for t in ALL_TOOLS:
        tool_descriptions.append(f"- {t.name}: {t.description}")

    return CYPHER_AGENT_SYSTEM_PROMPT.format(
        tool_descriptions="\n".join(tool_descriptions)
    )


def run_cypher_agent(
    agent,
    entities: List[str],
) -> Dict[str, Any]:
    """
    Executa o agente com uma lista de entidades.

    Args:
        agent: Agente criado por create_cypher_agent
        entities: Lista de entidades para processar

    Returns:
        Dicionário com resultados agregados
    """
    # Prepara input no formato do ReAct agent
    entities_text = ", ".join(entities)

    input_msg = f"""Analise as seguintes entidades e execute as queries Cypher apropriadas:

Entidades: {entities_text}

Para cada entidade, selecione a tool mais apropriada e execute.
"""

    # Invoca agente
    result = agent.invoke({"messages": [HumanMessage(content=input_msg)]})

    # Extrai/tool results da resposta
    messages = result.get("messages", [])
    tool_results = _extract_tool_results_from_messages(messages)

    return {
        "agent_result": result,
        "tool_results": tool_results,
    }


def _extract_tool_results_from_messages(messages: List[BaseMessage]) -> Dict[str, Any]:
    """Extrai resultados de tools das mensagens do agente."""
    results = {}

    for msg in messages:
        if hasattr(msg, "type") and msg.type == "tool":
            content = msg.content
            if isinstance(content, str):
                try:
                    # Tenta parsear JSON
                    import json

                    data = json.loads(content)
                    if isinstance(data, dict) and "tool" in data:
                        tool_name = data["tool"]
                        results[tool_name] = data
                except (json.JSONDecodeError, KeyError):
                    pass

    return results


# =============================================================================
# Alias para compatibilidade com hybrid.py
# =============================================================================


def execute_cypher_queries_agent(
    driver,
    entities: List[str],
    llm: Optional[ChatOpenAI] = None,
) -> Dict[str, Any]:
    """
    Executa queries Cypher via agente LangGraph.

    Esta é a função de interface que substitui execute_cypher_queries
    do cypher.py original, mantendo a mesma assinatura.

    Args:
        driver: Driver do Neo4j
        entities: Lista de entidades extraídas
        llm: Instância do LLM

    Returns:
        Dict com resultados no mesmo formato do execute_cypher_queries original
    """
    try:
        agent = create_cypher_agent(driver, llm)
        result = run_cypher_agent(agent, entities)

        # Converte para formato esperado por hybrid.py
        return _convert_to_legacy_format(result.get("tool_results", {}))

    except Exception as e:
        logger.error(f"Erro no agente Cypher: {e}")
        return {
            "article_connections": [],
            "theme_norms": [],
            "related_norms": [],
            "applying_organs": [],
            "expanded_graph": [],
            "entity_scores": {},
            "error": str(e),
        }


def _convert_to_legacy_format(tool_results: Dict[str, Any]) -> Dict[str, Any]:
    """Converte resultados do agente para o formato do execute_cypher_queries original."""
    legacy = {
        "article_connections": [],
        "theme_norms": [],
        "related_norms": [],
        "applying_organs": [],
        "expanded_graph": [],
        "entity_scores": {},
    }

    for tool_name, result in tool_results.items():
        data = result.get("data", result)

        if "artigo" in tool_name:
            legacy["article_connections"].extend(
                data if isinstance(data, list) else [data]
            )
        elif "normas_relacionadas" in tool_name:
            legacy["related_norms"].extend(data if isinstance(data, list) else [data])
        elif "orgaos" in tool_name:
            legacy["applying_organs"].extend(data if isinstance(data, list) else [data])
        elif "tema" in tool_name:
            legacy["theme_norms"].extend(data if isinstance(data, list) else [data])
        elif "orgao" in tool_name:
            legacy["expanded_graph"].extend(data if isinstance(data, list) else [data])

    return legacy
