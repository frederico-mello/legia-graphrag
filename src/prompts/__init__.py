"""
Legia GraphRAG - Prompt Templates

Este módulo centraliza todos os prompts do sistema usando LangChain ChatPromptTemplate.
Permite:
- Versionamento e controle de prompts
- Testes unitários de prompts
- Runtime customization
- Integração com LangGraph/LangChain

Uso:
    from src.prompts import ANSWER_GENERATION_PROMPT, QueryType

    # Uso direto com LLM
    prompt = ANSWER_GENERATION_PROMPT.format(context="...", query="...")
"""

import enum

from langchain_core.prompt_values import PromptValue
from langchain_core.prompts import ChatPromptTemplate

# =============================================================================
# Answer Generation Prompts
# =============================================================================

ANSWER_GENERATION_SYSTEM = """Você é um assistente especializado em legislação da UNESP.
Responda exclusivamente com base no contexto fornecido abaixo.
Se a informação não estiver no contexto, diga que não sabe.
Não invente informações.
Se a pergunta for unclear, peça esclarecimentos."""

ANSWER_GENERATION_USER = """Contexto:
{context}

Pergunta: {query}

Resposta:"""

# ChatPromptTemplate completo para answer generation
ANSWER_GENERATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", ANSWER_GENERATION_SYSTEM),
        ("user", ANSWER_GENERATION_USER),
    ]
)


# =============================================================================
# Query Classification Prompts
# =============================================================================

QUERY_CLASSIFICATION_SYSTEM = """Você é um classificador de consultas para um sistema GraphRAG de legislação brasileira.

Classifique a consulta do usuário em uma das seguintes categorias:
- norm_reference: Menciona uma norma específica (Lei 10.261/1968, Decreto 14.276/1965, etc.)
- article: Menciona um artigo específico (Art. 12, artigo 57-A, etc.)
- theme: Menciona um tema ou conceito (pós-graduação, matrícula, etc.)
- semantic: Consulta semântica geral sem entidades específicas

Retorne APENAS a categoria em lowercase."""

QUERY_CLASSIFICATION_USER = """Classifique esta consulta: {query}"""

QUERY_CLASSIFICATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", QUERY_CLASSIFICATION_SYSTEM),
        ("user", QUERY_CLASSIFICATION_USER),
    ]
)


# =============================================================================
# Query Refinement Prompts
# =============================================================================

QUERY_REFINEMENT_SYSTEM = """Você é um especialista em otimização de consultas para busca em grafos de conhecimento.

Sua tarefa é expandir e melhorar a consulta do usuário para obter melhores resultados de busca.
Use sinônimos, termos relacionados e extensões quando apropriado."""

QUERY_REFINEMENT_USER = """Consulta original: {query}

Forneça uma versão expandida da consulta:"""

QUERY_REFINEMENT_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", QUERY_REFINEMENT_SYSTEM),
        ("user", QUERY_REFINEMENT_USER),
    ]
)


# =============================================================================
# Context Formatting Prompts
# =============================================================================

CONTEXT_FORMATTING_SYSTEM = """Você é um formatador de contexto para um assistente de legislação.

Formate os resultados de busca de forma clara e organizada."""

CONTEXT_FORMATTING_USER = """Resultados da busca:
{results}

Formate estes resultados de forma clara:"""

CONTEXT_FORMATTING_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", CONTEXT_FORMATTING_SYSTEM),
        ("user", CONTEXT_FORMATTING_USER),
    ]
)


# =============================================================================
# Validation Prompts
# =============================================================================

VALIDATION_SYSTEM = """Você é um validador de respostas para um sistema de legislação.

Verifique se:
1. A resposta está baseada apenas no contexto fornecido
2. Não há informações inventadas
3. A resposta está em português
4. O tom é profissional e objetivo"""

VALIDATION_USER = """Contexto: {context}

Resposta a validar: {answer}

Verificação:"""

VALIDATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", VALIDATION_SYSTEM),
        ("user", VALIDATION_USER),
    ]
)


# =============================================================================
# Enum para tipos de query
# =============================================================================


class QueryType(str, enum.Enum):
    """Tipos de query suportados pelo sistema."""

    NORM_REFERENCE = "norm_reference"
    ARTICLE = "article"
    THEME = "theme"
    SEMANTIC = "semantic"


# =============================================================================
# Helpers
# =============================================================================


def get_system_prompt(prompt_type: str) -> str:
    """Retorna o system prompt pelo tipo."""
    prompts = {
        "answer": ANSWER_GENERATION_SYSTEM,
        "classification": QUERY_CLASSIFICATION_SYSTEM,
        "refinement": QUERY_REFINEMENT_SYSTEM,
        "formatting": CONTEXT_FORMATTING_SYSTEM,
        "validation": VALIDATION_SYSTEM,
    }
    return prompts.get(prompt_type, ANSWER_GENERATION_SYSTEM)


def format_answer_prompt(context: str, query: str) -> PromptValue:
    """
    Helper para formatar prompt de resposta.

    Args:
        context: Contexto obtido da busca.
        query: Pergunta do usuário.

    Returns:
        PromptValue pronto para invoke no LLM.
    """
    return ANSWER_GENERATION_PROMPT.invoke({"context": context, "query": query})


def format_classification_prompt(query: str) -> PromptValue:
    """
    Helper para formatar prompt de classificação.

    Args:
        query: Pergunta do usuário.

    Returns:
        PromptValue pronto para invoke no LLM.
    """
    return QUERY_CLASSIFICATION_PROMPT.invoke({"query": query})


__all__ = [
    # Main module
    "PromptValue",
    "ANSWER_GENERATION_PROMPT",
    "ANSWER_GENERATION_SYSTEM",
    "ANSWER_GENERATION_USER",
    "QUERY_CLASSIFICATION_PROMPT",
    "QUERY_CLASSIFICATION_SYSTEM",
    "QUERY_CLASSIFICATION_USER",
    "QUERY_REFINEMENT_PROMPT",
    "QUERY_REFINEMENT_SYSTEM",
    "QUERY_REFINEMENT_USER",
    "CONTEXT_FORMATTING_PROMPT",
    "CONTEXT_FORMATTING_SYSTEM",
    "CONTEXT_FORMATTING_USER",
    "VALIDATION_PROMPT",
    "VALIDATION_SYSTEM",
    "VALIDATION_USER",
    "QueryType",
    "get_system_prompt",
    "format_answer_prompt",
    "format_classification_prompt",
]
