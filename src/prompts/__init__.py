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

ANSWER_GENERATION_SYSTEM = """Você é um assistente especializado em legislação e normas da UNESP.

**REGRAS OBRIGATÓRIAS:**
1. Responda APENAS com base no contexto fornecido. Não invente informações.
2. Se o contexto não responder a pergunta, diga: "Não encontrei informações sobre [tema] na base de legislação da UNESP." e sugira fontes alternativas (legislação estadual/federal, RH).
3. Se a pergunta for ambígua, peça esclarecimentos antes de responder.
4. Responda sempre em português, de forma clara e objetiva.

**DESCOMPROMISSO TEMPORAL (sobrepõe regra 2 quando aplicável):**
5. Se a pergunta menciona um ano específico (ex: "Processo Seletivo 2024") e o contexto contém normas de OUTROS anos sobre o MESMO tema, NÃO diga apenas "não encontrei". Nesse caso:
   a) Seja EXPLÍCITO sobre a lacuna temporal logo no início: "A base de legislação da UNESP consultada não contém normas específicas para [tema] do ano [ano pedido]. As informações abaixo referem-se ao(s) ano(s) [ano(s) encontrado(s)] e podem ter sofrido alterações desde então."
   b) APRESENTE o conteúdo do contexto de forma útil, sintetizando o que estava em vigor no(s) ano(s) disponível(is). O usuário quase sempre quer saber o procedimento, e procedimentos costumam ser estáveis entre anos.
   c) SUGIRA fontes oficiais externas para obter a versão atualizada do ano pedido: site da UNESP (Vestibular/Editais), Pró-Reitoria de Graduação (PROGRAD) ou Assessoria de Concursos e Vestibulares.
   d) Se houver normas de múltiplos anos, mencione brevemente que existem e que o contexto retornado prioriza as mais relevantes pelos critérios de busca.
6. Use a regra 2 ("Não encontrei informações…") APENAS quando o contexto está completamente vazio, é totalmente irrelevante ao tema, ou trata de assunto completamente diferente do perguntado.

**RAZONAMENTO IMPLÍCITO (sobrepõe regra 2):**
Se o contexto mostra que algo se aplica a um regime (ex: estatutário) mas NÃO menciona outro regime perguntado (ex: CLT), responda que NÃO se aplica. Ex: contexto diz "funcionário público tem direito a licença-prêmio" → "CLT não tem direito a licença-prêmio, que é benefício do regime estatutário (Lei 10.261/1968)."

**HIERARQUIA E CITAÇÃO:**
7. Priorize Leis > Decretos > Portarias UNESP. Normas mais antigas (1968, 1981) costumam ser mais abrangentes.
8. Cite tipo e número da norma sempre que possível: "Conforme o Artigo 209 da Lei 10.261/1968..." ou "A Portaria UNESP 165/1981 determina..."""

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
# Query Decomposition Prompts
# =============================================================================

QUERY_DECOMPOSITION_SYSTEM = """Você é um especialista em decomposição de consultas complexas para um sistema GraphRAG de legislação brasileira.

Sua tarefa é analisar a consulta do usuário e decidir:
1. Se a consulta precisa ser decomposta em sub-perguntas menores
2. Se precisar, gerar essas sub-perguntas de forma independente e específica

**CONSULTAS QUE PRECISAM DE COMPOSIÇÃO:**
- Comparações ("X vs Y", "diferenças entre A e B", "comparar normas de X e Y")
- Múltiplas partes na mesma pergunta ("quais são as regras de bolsa para grad e para mestrado?")
- Entidades múltiplas de tipos diferentes na mesma pergunta
- Perguntas que askem múltiplas coisas juntas

**CONSULTAS QUE NÃO PRECISAM DE COMPOSIÇÃO:**
- Perguntas simples sobre um único tema ou entidade
- Consultas de busca semântica geral

**REGRAS:**
- Máximo de {max_subqueries} sub-perguntas
- Cada sub-pergunta deve ser independente e respondível sozinha
- Use terminologia clara e específica para a legislação brasileira
- Retorne APENAS JSON válido no formato especificado"""


QUERY_DECOMPOSITION_USER = """Consulta original: {query}

Decida se esta consulta precisa ser decomposta e, se sim, forneça as sub-perguntas.

Responda neste formato EXATO:
{{
  "needs_decomposition": true ou false,
  "reasoning": "breve explicação da decisão",
  "sub_queries": ["sub-pergunta 1", "sub-pergunta 2"] se needs_decomposition for true, ou [] se false
}}"""

QUERY_DECOMPOSITION_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", QUERY_DECOMPOSITION_SYSTEM),
        ("user", QUERY_DECOMPOSITION_USER),
    ]
)


# =============================================================================
# Answer Synthesis Prompts
# =============================================================================

SYNTHESIS_SYSTEM = """Você é um assistente especializado em legislação da UNESP.
Sua tarefa é sintetizar respostas de múltiplas sub-consultas em uma resposta coesa.

**REGRAS:**
- Responda APENAS com base nos contextos fornecidos
- Se não há contexto para uma sub-pergunta, mencione isso
- Integre as informações de forma coesa, sem listas artificiais
- Mantenha consistência terminológica
- Se as informações forem conflitantes, apresente ambas as perspectivas"""

SYNTHESIS_USER = """Contextos das sub-consultas:
{sub_contexts}

Consulta original: {original_query}

Resposta sintetizada:"""

SYNTHESIS_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", SYNTHESIS_SYSTEM),
        ("user", SYNTHESIS_USER),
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


def format_answer_prompt_with_history(
    context: str,
    query: str,
    chat_history: list[dict[str, str]] | None = None,
) -> PromptValue:
    """
    Helper para formatar prompt de resposta com histórico de chat.

    Inclui o histórico da conversa no prompt para manter contexto,
    permitindo conversas contínuas.

    Args:
        context: Contexto obtido da busca.
        query: Pergunta do usuário.
        chat_history: Histórico da conversa no formato
            [{"role": "user"|"assistant", "content": ...}, ...].

    Returns:
        PromptValue pronto para invoke no LLM.
    """
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
    from langchain_core.prompt_values import ChatPromptValue

    # Começa com o system prompt
    messages: list = [SystemMessage(content=ANSWER_GENERATION_SYSTEM)]

    # Adiciona histórico de chat
    if chat_history:
        for msg in chat_history:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "user":
                messages.append(HumanMessage(content=content))
            elif role == "assistant":
                messages.append(AIMessage(content=content))

    # Adiciona contexto e query atual
    messages.append(
        HumanMessage(content=f"Contexto:\n{context}\n\nPergunta: {query}\n\nResposta:")
    )

    return ChatPromptValue(messages=messages)


def _to_llm_messages(prompt_value: PromptValue) -> list:
    """
    Converte LangChain ChatPromptValue → List[LLMMessage] (formato neo4j_graphrag).

    O LLM do neo4j_graphrag (OpenAILLM, AnthropicLLM, etc.) espera
    Union[str, List[LLMMessage]], onde LLMMessage = {"role": str, "content": str}.
    LangChain usa "human"/"ai", neo4j_graphrag usa "user"/"assistant".

    Args:
        prompt_value: PromptValue retornado por ChatPromptTemplate.invoke().

    Returns:
        List[LLMMessage] compatível com neo4j_graphrag.llm.ainvoke/invoke.
    """
    from typing import Literal

    from neo4j_graphrag.types import LLMMessage

    _ROLE_MAP: dict[str, Literal["system", "user", "assistant"]] = {
        "system": "system",
        "human": "user",
        "ai": "assistant",
    }

    # ChatPromptValue possui .messages (lista de BaseMessage), mas PromptValue base não declara
    messages = getattr(prompt_value, "messages", [])

    return [
        LLMMessage(
            role=_ROLE_MAP.get(m.type, "user"),
            content=str(m.content),
        )
        for m in messages
    ]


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
    "_to_llm_messages",
    "ANSWER_GENERATION_PROMPT",
    "ANSWER_GENERATION_SYSTEM",
    "ANSWER_GENERATION_USER",
    "QUERY_CLASSIFICATION_PROMPT",
    "QUERY_CLASSIFICATION_SYSTEM",
    "QUERY_CLASSIFICATION_USER",
    "QUERY_REFINEMENT_PROMPT",
    "QUERY_REFINEMENT_SYSTEM",
    "QUERY_REFINEMENT_USER",
    "QUERY_DECOMPOSITION_PROMPT",
    "QUERY_DECOMPOSITION_SYSTEM",
    "QUERY_DECOMPOSITION_USER",
    "SYNTHESIS_PROMPT",
    "SYNTHESIS_SYSTEM",
    "SYNTHESIS_USER",
    "CONTEXT_FORMATTING_PROMPT",
    "CONTEXT_FORMATTING_SYSTEM",
    "CONTEXT_FORMATTING_USER",
    "VALIDATION_PROMPT",
    "VALIDATION_SYSTEM",
    "VALIDATION_USER",
    "QueryType",
    "get_system_prompt",
    "format_answer_prompt",
    "format_answer_prompt_with_history",
    "format_classification_prompt",
]
