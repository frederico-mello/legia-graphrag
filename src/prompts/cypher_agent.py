"""
Legia GraphRAG - Cypher Agent Prompts

Prompts centralizados para o agente Cypher que decide quais queries
Cypher executar no grafo Neo4j.
"""

from langchain_core.prompt_values import PromptValue
from langchain_core.prompts import ChatPromptTemplate

# =============================================================================
# System Prompt
# =============================================================================

CYPHER_AGENT_SYSTEM_PROMPT_TEMPLATE = """Você é um especialistas em queries Cypher para um sistema GraphRAG de legislação brasileira.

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
- Tools: ["normas_relacionadas_tool", "norms_por_tema_tool"]"""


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
        ("system", CYPHER_AGENT_SYSTEM_PROMPT_TEMPLATE),
        ("user", CYPHER_AGENT_USER_PROMPT),
    ]
)


# =============================================================================
# Helpers
# =============================================================================


def build_cypher_agent_prompt(
    tool_descriptions: str,
    entities_summary: str,
    query: str,
) -> PromptValue:
    """
    Constrói o prompt completo para o agente Cypher.

    Args:
        tool_descriptions: Descrição das tools disponíveis (formatadas).
        entities_summary: Resumo das entidades extraídas.
        query: Pergunta original do usuário.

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
    tool_desc = format_tool_descriptions(tools)
    return CYPHER_AGENT_SYSTEM_PROMPT_TEMPLATE.format(tool_descriptions=tool_desc)


__all__ = [
    "CYPHER_AGENT_PROMPT",
    "CYPHER_AGENT_SYSTEM_PROMPT_TEMPLATE",
    "CYPHER_AGENT_USER_PROMPT",
    "build_cypher_agent_prompt",
    "format_tool_descriptions",
    "get_system_prompt_with_tools",
]
