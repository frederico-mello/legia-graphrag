"""
Geração de keywords via LLM para o Legia GraphRAG.

Este módulo extrai keywords de uma query do usuário usando LLM,
auxiliando no retrieval híbrido (vetorial + grafo).

Arquitetura:
    Query → KeywordGenerator.generate() → Keywords extraídas
                                   ↓
                          Pipeline de retrieval
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


# =============================================================================
# Prompt para geração de keywords
# =============================================================================

KEYWORD_GENERATION_SYSTEM_PROMPT = """Você é um especialista em extração de keywords de legislação brasileira.

Sua tarefa: analisar a pergunta e extrair keywords essenciais para busca vetorial.

**REGRAS:**
- Máximo 5 keywords (sintagmas nominais de 2-3 palavras) + até 2 conceitos
- NUNCA inclua: palavras interrogativas (quem, qual, como...) ou verbos isolados
- Inclua termo técnico formal quando usuário usar termo popular
  ex: "licença prêmio" → "prêmio assiduidade"; "aposentadoria" → "aposentadoria voluntária"

**CONTEXTO DA CONVERSA:**
- Quando o histórico da conversa for fornecido, use-o para entender a que assunto
  a pergunta atual se refere. Ex: se o usuario perguntou antes sobre "licenca-premio"
  e agora pergunta "CLT tem esse direito?", inclua keywords do tema anterior
  ("licenca premio", "premio assiduidade") alem das da pergunta atual ("clt").

**EXPANSÃO OBRIGATÓRIA:**
- "férias" → "férias anuais"
- "salário" → "vencimento"
- "estágio" → "estágio supervisionado"

**EXEMPLO:**
Entrada: "Quem tem direito a licença prêmio?"
Saída: {{"keywords": ["licença prêmio", "prêmio assiduidade", "servidor público"], "concepts": ["licença", "benefício"]}}

Retorne apenas JSON: {{"keywords": [...], "concepts": [...]}}"""


KEYWORD_GENERATION_USER_PROMPT = """Pergunta: {query}

Analise e extraia as keywords relevantes."""


def _format_history_context(chat_history: List[Dict[str, str]]) -> str:
    """Formata o historico da conversa em texto conciso para o prompt.

    Args:
        chat_history: Lista de mensagens no formato
            [{"role": "user"|"assistant", "content": ...}, ...].

    Returns:
        String formatada com o historico da conversa.
    """
    if not chat_history:
        return ""

    lines = []
    for msg in chat_history:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "user":
            lines.append(f"Usuário: {content}")
        elif role == "assistant":
            lines.append(f"Assistente: {content}")

    return "\n".join(lines)


def _parse_llm_json_response(content: str) -> Dict[str, List[str]]:
    """Extrai e faz parse do JSON da resposta do LLM.

    Trata respostas com code fences (```json...```) e extrai
    o primeiro objeto JSON valido contendo 'keywords'.
    """
    content_clean = content.strip()

    # Normaliza respostas com chaves duplas (ex: DeepSeek retorna {{...}})
    if content_clean.startswith("{{") and content_clean.endswith("}}"):
        content_clean = content_clean[1:-1]

    if content_clean.startswith("```"):
        content_clean = content_clean.split("```")[1]
        if content_clean.startswith("json"):
            content_clean = content_clean[4:]
        content_clean = content_clean.strip()

    json_match = re.search(r'\{[^}]*"keywords"[^}]*\}', content_clean, re.DOTALL)
    if json_match:
        content_clean = json_match.group()
    else:
        start = content_clean.find("{")
        end = content_clean.rfind("}")
        if start != -1 and end != -1 and end > start:
            content_clean = content_clean[start : end + 1]

    return json.loads(content_clean)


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
            from src.config import get_keyword_llm

            self._llm = get_keyword_llm()
        return self._llm

    def generate(
        self, query: str, chat_history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, List[str]]:
        """
        Gera keywords para uma query.

        Args:
            query: Pergunta do usuário.
            chat_history: Historico da conversa no formato
                [{"role": "user"|"assistant", "content": ...}, ...].

        Returns:
            Dict com 'keywords' (lista de strings) e 'concepts' (lista de conceitos).
        """
        content = None  # Inicializado para evitar NameError no except

        try:
            messages = self._build_chat_messages(query, chat_history)
            response = self.llm.invoke(messages)
            content = (
                response.content if hasattr(response, "content") else str(response)
            )

            result = _parse_llm_json_response(content)

            keywords = result.get("keywords", [])
            concepts = result.get("concepts", [])

            logger.info(
                "[keywords] Generated %d keywords for query: %s...",
                len(keywords),
                query[:30],
            )

            return {
                "keywords": keywords[:5],
                "concepts": concepts[:2],
            }

        except json.JSONDecodeError as e:
            logger.warning(
                "[keywords] Failed to parse JSON: %s. Content: %s", e, content
            )
            return self._fallback_keywords(query)
        except Exception:
            logger.exception("[keywords] Error generating keywords")
            return self._fallback_keywords(query)

    def _build_chat_messages(
        self,
        query: str,
        chat_history: Optional[List[Dict[str, str]]],
    ) -> List[Dict[str, str]]:
        """Constrói a lista de mensagens para o LLM incluindo historico."""
        messages = [
            {"role": "system", "content": KEYWORD_GENERATION_SYSTEM_PROMPT},
        ]

        if not chat_history:
            messages.append(
                {
                    "role": "user",
                    "content": KEYWORD_GENERATION_USER_PROMPT.format(query=query),
                }
            )
            return messages

        for msg in chat_history:
            role = msg.get("role", "user")
            content_text = msg.get("content", "")
            if role in ("user", "assistant"):
                messages.append({"role": role, "content": content_text})

        history_summary = _format_history_context(chat_history)
        user_content = (
            f"Histórico da conversa:\n{history_summary}\n\n"
            f"Pergunta atual: {query}\n\n"
            "Extraia keywords considerando o contexto da conversa."
        )
        messages.append({"role": "user", "content": user_content})
        return messages

    def _fallback_keywords(self, query: str) -> Dict[str, List[str]]:
        """
        Fallback simples para gerar keywords quando o LLM falha.

        Usa heurísticas baseadas em n-grams e bigrams.
        """
        query_clean = query.lower().strip()

        stopwords = {
            "o",
            "a",
            "os",
            "as",
            "um",
            "uma",
            "uns",
            "umas",
            "de",
            "da",
            "do",
            "das",
            "dos",
            "em",
            "no",
            "na",
            "nos",
            "nas",
            "para",
            "com",
            "por",
            "ao",
            "à",
            "aos",
            "às",
            "que",
            "é",
            "são",
            "ser",
            "está",
            "estão",
            "foi",
            "como",
            "qual",
            "quais",
            "qualquer",
            "quaisquer",
            "se",
            "entre",
            "sobre",
            "após",
            "ante",
            "sem",
            "sob",
            "mais",
            "menos",
            "muito",
            "pouco",
            "já",
            "ainda",
            "tudo",
            "nada",
            "algo",
            "alguém",
            "ninguém",
            "todos",
            "todas",
            "cada",
            "quando",
            "onde",
            "quem",
            "cujo",
            "cuja",
            "cujas",
            "cujos",
            "isso",
            "esta",
            "este",
            "esse",
            "esses",
            "essas",
            "aquele",
            "aquela",
            "aqueles",
            "aquelas",
            "meu",
            "teu",
            "seu",
            "nosso",
            "dele",
            "dela",
            "deles",
            "delas",
            "tem",
            "ter",
            "têm",
            "possui",
            "possuem",
            "fazer",
            "faz",
            "pode",
            "podem",
            "deve",
            "devem",
            "haver",
            "saber",
            "querer",
            "ver",
            "dar",
            "ir",
            "fixar",
            "funciona",
            "diz",
            "dizer",
        }
        words = re.findall(r"\b\w+\b", query_clean)
        content_words = [w for w in words if w not in stopwords and len(w) > 2]

        keywords = []
        seen = set()

        for i in range(len(content_words) - 1):
            bigram = f"{content_words[i]} {content_words[i + 1]}"
            if bigram not in seen:
                keywords.append(bigram)
                seen.add(bigram)
            if len(keywords) >= 5:
                break

        for w in content_words:
            if w not in seen:
                keywords.append(w)
                seen.add(w)
            if len(keywords) >= 5:
                break

        return {
            "keywords": keywords[:5],
            "concepts": [],
        }

    async def agenerate(
        self, query: str, chat_history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, List[str]]:
        """
        Versão assíncrona de generate.

        Args:
            query: Pergunta do usuário.
            chat_history: Histórico da conversa.

        Returns:
            Dict com 'keywords' e 'concepts'.
        """
        import asyncio

        return await asyncio.to_thread(self.generate, query, chat_history)
