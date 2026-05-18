"""
Legia GraphRAG - Cypher Agent Prompts

Prompts centralizados para o agente Cypher que decide quais queries
Cypher executar no grafo Neo4j.
"""

from langchain_core.prompt_values import PromptValue
from langchain_core.prompts import ChatPromptTemplate

# =============================================================================
# System Prompt (versão canônica — unificada com agent.py)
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
- Órgão → expanded_orgao_graph_tool"""


# =============================================================================
# User Prompt
# =============================================================================

CYPHER_AGENT_USER_PROMPT = """Entidades extraídas:
{entities_summary}

Pergunta do usuário: {query}

Com base nas entidades e tools disponíveis, decida quais tools usar."""


# =============================================================================
# Full ChatPromptTemplate
# =============================================================================

CYPHER_AGENT_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", CYPHER_AGENT_SYSTEM_PROMPT),
        ("user", CYPHER_AGENT_USER_PROMPT),
    ]
)


# =============================================================================
# Helpers
# =============================================================================


def build_cypher_agent_prompt(
    tool_descriptions: str,
    entities_summary: str,
    query: str = "",
) -> PromptValue:
    """
    Constrói o prompt completo para o agente Cypher.

    Args:
        tool_descriptions: Descrição das tools disponíveis (formatadas).
        entities_summary: Resumo das entidades extraídas.
        query: Pergunta original do usuário (opcional).

    Returns:
        PromptValue pronto para ser usado com o LLM.
    """
    return CYPHER_AGENT_PROMPT.invoke(
        {
            "tool_descriptions": tool_descriptions,
            "entities_summary": entities_summary,
            "query": query,
        }
    )


def format_tool_descriptions(tools: list) -> str:
    """
    Formata descrições de tools para o prompt.

    Args:
        tools: Lista de objetos tool com name e description.

    Returns:
        String formatada com todas as descrições.
    """
    return "\n".join([f"- {t.name}: {t.description}" for t in tools])


def get_system_prompt_with_tools(tools: list) -> str:
    """
    Retorna o system prompt com as descrições das tools formatadas.

    Args:
        tools: Lista de objetos tool.

    Returns:
        System prompt pronto para uso.
    """
    return CYPHER_AGENT_SYSTEM_PROMPT.format(
        tool_descriptions=format_tool_descriptions(tools)
    )


__all__ = [
    "CYPHER_AGENT_PROMPT",
    "CYPHER_AGENT_SYSTEM_PROMPT",
    "CYPHER_AGENT_USER_PROMPT",
    "build_cypher_agent_prompt",
    "format_tool_descriptions",
    "get_system_prompt_with_tools",
]
