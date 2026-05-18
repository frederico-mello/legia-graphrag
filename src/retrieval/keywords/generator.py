"""
Geração de keywords via LLM para o Legia GraphRAG.

Este módulo extrai keywords de uma query do usuário usando LLM,
auxiliando no retrieval híbrido (vetorial + grafo).

Arquitetura:
    Query → KeywordGenerator.generate() → Keywords extraídas
                                   ↓
                          Pipeline de retrieval
"""

import logging
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage

logger = logging.getLogger(__name__)


# =============================================================================
# Prompt para geração de keywords
# =============================================================================

KEYWORD_GENERATION_SYSTEM_PROMPT = """Você é um especialista em extração de keywords de legislação brasileira.

Sua tarefa é analisar a pergunta do usuário e extrair as keywords mais relevantes
para buscar legislação e normas relacionadas.

**Instruções:**
1. Analise a pergunta e identifique os conceitos principais
2. Extraia keywords que capturam a essência da busca
3. Inclua sinônimos e termos relacionados quando apropriado
4. Priorize termos técnicos do domínio educacional/legislativo
5. Retorne APENAS um JSON no formato: {{"keywords": ["kw1", "kw2", ...], "concepts": ["conceito1", "conceito2"]}}

**Regras:**
- Máximo de 10 keywords
- Use termos em português brasileiro
- Inclua variações singular/plural quando relevante
- Keywords devem ser relevantes para busca vetorial no Neo4j
"""


KEYWORD_GENERATION_USER_PROMPT = """Pergunta: {query}

Analise e extraia as keywords relevantes."""


# =============================================================================
# KeywordGenerator
# =============================================================================


class KeywordGenerator:
    """
    Gera keywords via LLM para enrichment da busca.

    Usa o mesmo LLM configurado na aplicação (OpenRouter por padrão).

    Uso:
        generator = KeywordGenerator()
        result = generator.generate("Quais são os requisitos para pós-graduação?")
        # {'keywords': ['pos-graduacao', 'requisitos', 'inscricao'], 'concepts': [...]}
    """

    def __init__(self, llm: Optional[Any] = None):
        """
        Inicializa o generator de keywords.

        Args:
            llm: Instância de LLM (LangChain-compatible). Se None, cria automaticamente.
        """
        self._llm = llm

    @property
    def llm(self) -> Any:
        """Lazy load do LLM para evitar importações desnecessárias."""
        if self._llm is None:
            from legia_graphrag import create_openrouter_llm

            self._llm = create_openrouter_llm()
        return self._llm

    def generate(self, query: str) -> Dict[str, List[str]]:
        """
        Gera keywords para uma query.

        Args:
            query: Pergunta do usuário.

        Returns:
            Dict com 'keywords' (lista de strings) e 'concepts' (lista de conceitos).
        """
        import json

        content = None  # Inicializado para evitar NameError no except

        try:
            messages = [
                SystemMessage(content=KEYWORD_GENERATION_SYSTEM_PROMPT),
                HumanMessage(
                    content=KEYWORD_GENERATION_USER_PROMPT.format(query=query)
                ),
            ]

            response = self.llm.invoke(messages)
            content = (
                response.content if hasattr(response, "content") else str(response)
            )

            # Parse JSON da resposta
            # Limpa blocos markdown se houver
            content_clean = content.strip()
            if content_clean.startswith("```"):
                content_clean = content_clean.split("```")[1]
                if content_clean.startswith("json"):
                    content_clean = content_clean[4:]
                content_clean = content_clean.strip()

            result = json.loads(content_clean)

            keywords = result.get("keywords", [])
            concepts = result.get("concepts", [])

            logger.info(
                "[keywords] Generated %d keywords for query: %s...",
                len(keywords),
                query[:30],
            )

            return {
                "keywords": keywords[:10],  # Limita a 10
                "concepts": concepts[:5],  # Limita a 5 conceitos
            }

        except json.JSONDecodeError as e:
            logger.warning(
                "[keywords] Failed to parse JSON: %s. Content: %s", e, content
            )
            return self._fallback_keywords(query)
        except Exception as e:
            logger.error("[keywords] Error generating keywords: %s", e)
            return self._fallback_keywords(query)

    def _fallback_keywords(self, query: str) -> Dict[str, List[str]]:
        """
        Fallback simples para gerar keywords quando o LLM falha.

        Usa heurísticas básicas baseadas em n-grams da query.
        """
        import re

        # Limpa query
        query_clean = query.lower().strip()

        # Remove pontuação e stopwords
        stopwords = {
            "o",
            "a",
            "os",
            "as",
            "um",
            "uma",
            "de",
            "da",
            "do",
            "em",
            "no",
            "na",
            "para",
            "com",
            "por",
            "que",
            "é",
            "são",
            "como",
            "qual",
            "quais",
            "se",
            "ao",
            "à",
        }
        words = re.findall(r"\b\w+\b", query_clean)
        keywords = [w for w in words if w not in stopwords and len(w) > 2]

        # Limita a 10
        return {
            "keywords": keywords[:10],
            "concepts": [],
        }

    async def agenerate(self, query: str) -> Dict[str, List[str]]:
        """
        Versão assíncrona de generate.

        Args:
            query: Pergunta do usuário.

        Returns:
            Dict com 'keywords' e 'concepts'.
        """
        import asyncio

        return await asyncio.to_thread(self.generate, query)
