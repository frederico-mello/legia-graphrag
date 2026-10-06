"""
LCEL Pipeline para query_hybrid_graphrag.

Este módulo refatora a função query_hybrid_graphrag usando LangChain LCEL,
permitindo:
- Composição de passos como Runnable
- Testes unitários de cada etapa
- Reutilização de componentes
- Logging estruturado de cada etapa

Arquitetura LCEL:
    Query → Sanitize → HybridRetrieve → FormatContext → GenerateAnswer → Assemble

Uso:
    from src.retrieval.pipeline import create_hybrid_pipeline

    pipeline = create_hybrid_pipeline(driver, embedder, llm)
    result = pipeline.invoke({"query": "Normas sobre estágio"})
"""

import logging
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple

from langchain_core.runnables import Runnable, RunnablePassthrough

from src.retrieval.entities import RESULTADO_FALHOU
from src.retrieval.ranking import FONTES_COM_IDENTIDADE_DE_CHUNK

logger = logging.getLogger(__name__)


# =============================================================================
# _CustomRunnable — wrapper local para evitar conflito com langchain
# =============================================================================


class _CustomRunnable(Runnable):
    """Wrapper para funções (sync ou async) que retornam dict como Runnables.

    Diferente de langchain_core.runnables.RunnableLambda, esta versão:
    - Preserva inputs completos + outputs como dict (merge-style)
    - Suporta invoke, ainvoke
    - Detecta funções async e as chama diretamente (sem thread pool)
    - Não depende de serialização langchain
    """

    def __init__(self, fn):
        self._fn = fn
        import asyncio

        self._is_async = asyncio.iscoroutinefunction(fn)

    def invoke(self, input, config=None, **kwargs) -> Dict[str, Any]:
        if self._is_async:
            import asyncio

            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            return loop.run_until_complete(self._fn(input))
        return self._fn(input)

    async def ainvoke(self, input, config=None, **kwargs) -> Dict[str, Any]:
        if self._is_async:
            return await self._fn(input)
        import asyncio

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._fn, input)

    def batch(self, inputs, config=None, **kwargs) -> List[Dict[str, Any]]:
        return [self.invoke(i, config, **kwargs) for i in inputs]


# =============================================================================
# Step 1: Query Sanitization
# =============================================================================


def create_sanitize_step() -> Runnable:
    """
    Cria step de sanitização da query.

    Returns:
        Runnable que recebe dict com "query" e retorna dict com:
        - "query_sanitized": query sanitizada (para retrieval)
        - "query_wrapped": query com delimitadores de segurança (para LLM)
    """
    from src.utils.sanitize import sanitize_query, wrap_query_with_boundaries

    return RunnablePassthrough.assign(
        query_sanitized=lambda inputs: sanitize_query(inputs.get("query", "")),
        query_wrapped=lambda inputs: wrap_query_with_boundaries(
            sanitize_query(inputs.get("query", ""))
        ),
    )


# =============================================================================
# Step 1.5: Keyword Generation (via LLM)
# =============================================================================


def create_keyword_generation_step(llm: Any = None) -> Runnable:
    """
    Cria step de geração de keywords via LLM.

    Este step extrai keywords da query para enrichment do retrieval.

    Args:
        llm: Instância do LLM (LangChain-compatible). Se None, cria automaticamente.

    Returns:
        Runnable que adiciona "keywords" e "concepts" ao state.
    """
    from src.retrieval.keywords import KeywordGenerator

    def _generate_keywords(inputs: Dict[str, Any]) -> Dict[str, Any]:
        query = inputs.get("query_sanitized", "")
        history = inputs.get("chat_history", [])

        try:
            generator = KeywordGenerator(llm=llm)
            result = generator.generate(query, chat_history=history)

            logger.info(
                "[keywords] Generated %d keywords for query: %s...",
                len(result.get("keywords", [])),
                query[:30],
            )

            return {
                **inputs,
                "keywords": result.get("keywords", []),
                "concepts": result.get("concepts", []),
            }
        except Exception as e:
            logger.warning("[keywords] Error generating keywords: %s", e)
            return {
                **inputs,
                "keywords": [],
                "concepts": [],
            }

    return _CustomRunnable(_generate_keywords)


# =============================================================================
# Step 2: Entity Extraction
# =============================================================================


def create_entity_extraction_step() -> Runnable:
    """
    Extrai entidades da query para routing posterior.

    Returns:
        Runnable que adiciona "entities" ao state.
    """
    from src.retrieval.entities import extract_entities

    return RunnablePassthrough.assign(
        entities=lambda inputs: extract_entities(
            inputs.get("query_sanitized", inputs.get("query", ""))
        )
    )


# =============================================================================
# Step 3: Hybrid Retrieval (Vector + Graph)
# =============================================================================


def create_hybrid_retrieval_step(
    driver,
    embedder,
    vector_index_name: str,
    top_k: int = 10,
    alpha: float = 0.6,
    beta: float = 0.4,
    search_source: Any = None,
) -> Runnable:
    """
    Cria step de retrieval híbrido vector + graph.

    Args:
        driver: Neo4j driver
        embedder: Embedder instance
        vector_index_name: Nome do índice vetorial
        top_k: Número de resultados
        alpha: Peso vetorial
        beta: Peso grafo
        search_source: SearchSource enum para determinar estratégia de busca

    Returns:
        Runnable que adiciona "hybrid_results" e "graph_metadata" ao state.
    """
    from src.retrieval.hybrid import hybrid_retrieve

    def _retrieve_and_assign(inputs: Dict[str, Any]) -> Dict[str, Any]:
        query = inputs.get("query_sanitized", "")
        keywords = inputs.get("keywords", [])

        results, metadata, graph_metadata = hybrid_retrieve(
            driver=driver,
            vector_index_name=vector_index_name,
            embedder=embedder,
            query_text=query,
            top_k=top_k,
            alpha=alpha,
            beta=beta,
            search_source=search_source,
            keywords=keywords,
        )

        logger.info(
            "[retrieve] %d resultados híbridos (alpha=%.2f, beta=%.2f, source=%s)",
            len(results),
            alpha,
            beta,
            search_source if search_source else "default",
        )

        return {
            **inputs,
            "hybrid_results": results,
            "graph_metadata": graph_metadata,
            "graph_results": metadata,
        }

    return _CustomRunnable(_retrieve_and_assign)


def create_graph_retrieval_step(
    driver,
    top_k: int = 10,
    search_source: Any = None,
) -> Runnable:
    """
    Cria step de retrieval puramente por grafo (sem busca vetorial).

    Args:
        driver: Neo4j driver
        top_k: Número de resultados
        search_source: SearchSource enum para determinar estratégia de busca

    Returns:
        Runnable que adiciona "hybrid_results" e "graph_metadata" ao state.
    """
    from src.retrieval.hybrid import graph_retrieve

    def _retrieve_and_assign(inputs: Dict[str, Any]) -> Dict[str, Any]:
        query = inputs.get("query_sanitized", "")
        keywords = inputs.get("keywords", [])

        results, metadata, graph_metadata = graph_retrieve(
            driver=driver,
            query_text=query,
            top_k=top_k,
            search_source=search_source,
            keywords=keywords,
        )

        logger.info(
            "[retrieve] %d resultados do grafo (source=%s)",
            len(results),
            search_source if search_source else "default",
        )

        return {
            **inputs,
            "hybrid_results": results,
            "graph_metadata": graph_metadata,
            "graph_results": metadata,
        }

    return _CustomRunnable(_retrieve_and_assign)


# =============================================================================
# Step 4: Context Formatting
# =============================================================================


FALLBACK_LABEL = "Fonte não identificada"


def _extract_result_label(result: Dict[str, Any]) -> str:
    """Extrai o rótulo normativo (tipo + número/identificador) de um resultado.

    O método de recuperação (``source``) nunca compõe o rótulo; sem dados
    normativos suficientes o fallback é ``FALLBACK_LABEL``.
    """
    metadata = result.get("metadata", {}) or {}
    norma_tipo = (
        result.get("norma_tipo")
        or result.get("tipo")
        or metadata.get("norma_tipo")
        or metadata.get("tipo")
        or ""
    )
    norma_numero = (
        result.get("norma_numero")
        or result.get("numero")
        or metadata.get("norma_numero")
        or metadata.get("numero")
        or ""
    )
    norma_id = (
        result.get("norma_id")
        or metadata.get("id_norma")
        or metadata.get("norma_id")
        or ""
    )
    identificacao = norma_numero or norma_id
    rotulo = f"{norma_tipo} {identificacao}".strip()
    return rotulo or FALLBACK_LABEL


def _format_single_result(
    index: int, result: Dict[str, Any], include_graph_context: bool
) -> List[str]:
    """Formata um unico resultado em linhas de contexto."""
    texto = result.get("texto", result.get("text", "Sem texto"))
    truncated = texto[:1200]
    suffix = "..." if len(texto) > 1200 else ""
    label = _extract_result_label(result)
    lines = [f"{index}. [{label}] {truncated}{suffix}"]
    if include_graph_context:
        hybrid_score = result.get("hybrid_score", 0.0)
        vector_score = result.get("vector_score", 0.0)
        graph_score = result.get("graph_score", 0.0)
        lines.append(
            f"   Score: {hybrid_score:.4f} "
            f"(Vet: {vector_score:.4f}, Graf: {graph_score:.4f})"
        )
    return lines


def create_format_context_step(
    include_graph_context: bool = True,
) -> Runnable:
    """
    Formata os resultados da busca em contexto legível para o LLM.

    Args:
        include_graph_context: Se True, inclui scores e metadados do grafo.

    Returns:
        Runnable que adiciona "context_formatted" ao state.
    """

    def _format(inputs: Dict[str, Any]) -> str:
        results = inputs.get("hybrid_results", [])
        entities = inputs.get("entities", [])

        if not results:
            return "⚠️ Nenhum resultado encontrado para esta consulta."

        lines: List[str] = []
        for i, result in enumerate(results, 1):
            lines.extend(_format_single_result(i, result, include_graph_context))

        context = "\n".join(lines)

        if include_graph_context and entities:
            context += f"\n\n📊 Entidades detectadas: {', '.join(entities[:10])}"

        logger.info("[format] Contexto gerado: %d caracteres", len(context))
        return context

    return RunnablePassthrough.assign(context_formatted=_format)


# =============================================================================
# Step 5: Answer Generation via LLM
# =============================================================================


def create_generate_answer_step(
    llm,
    include_graph_context: bool = True,
    chat_history: Optional[Sequence[Dict[str, str]]] = None,
) -> Runnable:
    """
    Gera resposta final usando LLM com contexto formatado.

    Args:
        llm: LangChain LLM instance (ChatOpenAI)
        include_graph_context: Se True, inclui contexto do grafo.
        chat_history: Histórico da conversa no formato
            [{"role": "user"|"assistant", "content": ...}, ...].

    Returns:
        Runnable que adiciona "answer" ao state.
    """

    async def _generate(inputs: Dict[str, Any]) -> Dict[str, Any]:
        from src.prompts import format_answer_prompt_with_history

        context = inputs.get("context_formatted", "")
        query = inputs.get("query_sanitized", inputs.get("query", ""))
        metadata = inputs.get("graph_metadata", {})
        results = inputs.get("hybrid_results", [])

        # Obtém chat_history do inputs (passado em runtime) ou usa o do escopo
        history = inputs.get("chat_history", chat_history) or []

        # Verifica se ha contexto relevante antes de chamar o LLM
        if not context or context.startswith("⚠️ Nenhum resultado"):
            answer = (
                f'Não encontrei informações sobre "{query}" na base de '
                "legislação da UNESP.\n\n"
                "Este sistema contém normas, resoluções e portarias da UNESP, "
                "além de legislação estadual e federal relacionada à universidade. "
                "Para questões sobre direitos trabalhistas como licença prêmio, "
                "consulte a legislação estadual (ex: Lei 10.261/1968 - Estatuto "
                "dos Funcionários Públicos do Estado de SP) ou o departamento "
                "de Recursos Humanos da UNESP."
            )
            logger.info(
                "[generate] Contexto vazio ou sem resultados, retornando mensagem precoce"
            )
            return {**inputs, "answer": answer, "graph_metadata": metadata}

        # Verifica qualidade dos resultados hibridos
        # Usa apenas os top 10 resultados para calcular a media, evitando que
        # resultados de baixa relevancia na cauda (quando top_k e grande, ex: 50)
        # arrastem a media para baixo e causem falso negativo.
        if results:
            top_results = results[:10]
            avg_score = sum(r.get("hybrid_score", 0) for r in top_results) / len(
                top_results
            )
            if avg_score < 0.3:
                logger.info(
                    "[generate] Scores hibridos muito baixos (media=%.3f), "
                    "retornando mensagem de baixa confianca",
                    avg_score,
                )
                answer = (
                    f'Não encontrei informações confiáveis sobre "{query}" '
                    "na base de legislação da UNESP.\n\n"
                    "Os resultados encontrados têm baixa relevância para esta consulta. "
                    "Sugiro reformular a pergunta ou consultar outras fontes, como "
                    "a legislação estadual (ex: Lei 10.261/1968) ou o setor de RH."
                )
                return {**inputs, "answer": answer, "graph_metadata": metadata}

        prompt_value = format_answer_prompt_with_history(
            context=context, query=query, chat_history=history
        )

        try:
            # Converte LangChain ChatPromptValue → List[LLMMessage] (formato neo4j_graphrag)
            from src.prompts import _to_llm_messages

            llm_messages = _to_llm_messages(prompt_value)
            response = await llm.ainvoke(llm_messages)
            answer = response.content if hasattr(response, "content") else str(response)
        except Exception:
            logger.exception("[generate] Erro ao invocar LLM")
            raise

        logger.info("[generate] Resposta gerada: %d caracteres", len(answer))

        return {**inputs, "answer": answer, "graph_metadata": metadata}

    return _CustomRunnable(_generate)


# =============================================================================
# Step 6: Answer Validation
# =============================================================================

_HALLUCINATION_INDICATORS = [
    "não sei",
    "não tenho certeza",
    "não encontrei",
    "informação não disponível",
    "com base no meu conhecimento",
    "de acordo com a legislação geral",
]


def _check_hallucination_indicators(
    answer_lower: str, validation: Dict[str, Any]
) -> None:
    """Verifica indicadores de hallucination na resposta."""
    for indicator in _HALLUCINATION_INDICATORS:
        if indicator in answer_lower:
            validation["issues"].append(f"Indicador de hallucination: '{indicator}'")
            validation["confidence"] = min(validation["confidence"], 0.5)
            validation["should_regenerate"] = True


def _check_norm_references(
    answer_lower: str, context_lower: str, validation: Dict[str, Any]
) -> None:
    """Verifica se normas mencionadas na resposta estao no contexto."""
    law_refs_in_answer = _extract_norm_refs(answer_lower)
    law_refs_in_context = _extract_norm_refs(context_lower)
    for ref in law_refs_in_answer:
        found = any(ref in ctx_ref or ctx_ref in ref for ctx_ref in law_refs_in_context)
        if not found:
            validation["issues"].append(
                f"Norma '{ref}' mencionada na resposta mas não está no contexto"
            )
            validation["should_regenerate"] = True


def _check_context_and_scores(
    context: str, results: list, min_context_length: int, validation: Dict[str, Any]
) -> None:
    """Ajusta confidence baseado no tamanho do contexto e scores de retrieval."""
    if len(context) < min_context_length:
        validation["confidence"] = min(validation["confidence"], 0.4)
    elif len(context) > 500:
        validation["confidence"] = min(validation["confidence"] * 1.1, 1.0)

    if results:
        # Usa apenas os top 10 resultados para a media, evitando que
        # a cauda longa de resultados pouco relevantes (top_k grande)
        # arraste a media para baixo e cause falso negativo.
        top_results = results[:10]
        scores = [r.get("hybrid_score", 0.0) for r in top_results]
        avg_score = sum(scores) / len(scores)
        if avg_score < 0.35:
            validation["issues"].append(
                f"Scores de retrieval muito baixos (media={avg_score:.3f})"
            )
            validation["confidence"] = min(validation["confidence"], 0.5)


def create_validation_step(
    llm=None,
    min_context_length: int = 100,
) -> Runnable:
    """
    Valida a resposta gerada contra o contexto.

    Verifica:
    - Se a resposta menciona alguma Lei/Decreto que NAO esta no contexto
    - Se ha indicadores de hallucination
    - Se a resposta e muito curta

    Args:
        llm: LLM para validacao (opcional, usa heuristicas se None)
        min_context_length: Minimo de caracteres no contexto para validar

    Returns:
        Runnable que adiciona "validation" ao state.
    """

    def _validate(inputs: Dict[str, Any]) -> Dict[str, Any]:
        answer = inputs.get("answer", "")
        context = inputs.get("context_formatted", "")
        results = inputs.get("hybrid_results", [])

        validation = {
            "is_valid": True,
            "confidence": 0.8,
            "issues": [],
            "should_regenerate": False,
        }

        if not answer or len(answer.strip()) < 20:
            validation["is_valid"] = False
            validation["issues"].append("Resposta vazia ou muito curta")
            validation["confidence"] = 0.0
            validation["should_regenerate"] = True
            return {**inputs, "validation": validation}

        _check_hallucination_indicators(answer.lower(), validation)
        _check_norm_references(answer.lower(), context.lower(), validation)
        _check_context_and_scores(context, results, min_context_length, validation)

        if validation["should_regenerate"]:
            validation["confidence"] = max(validation["confidence"], 0.3)

        logger.info(
            "[validate] valid=%s conf=%.3f issues=%d regenerate=%s",
            validation["is_valid"],
            validation["confidence"],
            len(validation["issues"]),
            validation["should_regenerate"],
        )

        return {**inputs, "validation": validation}

    return _CustomRunnable(_validate)


def _extract_norm_refs(text: str) -> set:
    """Extrai referencias de normas de um texto.

    Normaliza para comparacao: remove espacos e acentos,
    converte para minusculas.
    """
    import re

    refs = set()
    patterns = [
        r"lei\s*(?:complementar\s*)?\d+[\.,]?\d*\s*/\d{4}",
        r"lei\s*(?:complementar\s*)?\d+[\.,]?\d*",
        r"decreto\s*(?:lei\s*)?\d+[\.,]?\d*\s*/\d{4}",
        r"portaria\s*(?:unesp\s*)?\d+/\d{4}",
        r"resolu[çc][ãa]o\s*(?:unesp\s*)?\d+/\d{4}",
    ]
    for p in patterns:
        for m in re.findall(p, text, re.IGNORECASE):
            normalized = re.sub(r"\s+", "", m.lower())
            normalized = normalized.replace("complementar", "")
            refs.add(normalized)
    return refs


# =============================================================================
# Step 4.5: Evidencias por turno (contrato turn-evidence)
# =============================================================================

TRECHO_MAXIMO = 400
"""Numero maximo de caracteres do ``trecho`` de uma evidencia."""

STATUS_COM_EVIDENCIAS = "com_evidencias"
STATUS_SEM_RESULTADOS = "sem_resultados_apos_busca_concluida"
STATUS_ERRO_CONSULTA = "erro_ou_consulta_nao_concluida"
STATUS_DE_EVIDENCIA = (
    STATUS_COM_EVIDENCIAS,
    STATUS_SEM_RESULTADOS,
    STATUS_ERRO_CONSULTA,
)

MENSAGEM_BUSCA_NAO_CONCLUIDA = (
    "Não foi possível concluir a busca agora. Tente novamente em instantes."
)
"""Mensagem segura do payload de turno quando a consulta não concluiu.

Nunca carrega excecao, stack trace ou detalhe interno, e nunca e a
mensagem de ausencia de resultados (spec turn-evidence).
"""


def montar_filtros_usados(
    modo: str,
    top_k: Any,
    fontes: Optional[Sequence[Any]] = None,
    alpha: Optional[float] = None,
    beta: Optional[float] = None,
) -> Dict[str, Any]:
    """Monta o registro dos filtros aplicados a uma consulta.

    Args:
        modo: Modo de busca ('Hybrid' ou 'Graph').
        top_k: Numero maximo de resultados.
        fontes: Fontes de busca (SearchSource ou string).
        alpha: Peso vetorial (apenas Hybrid).
        beta: Peso grafo (apenas Hybrid).

    Returns:
        Dict com os filtros usados, prontos para o payload do turno.
    """
    filtros: Dict[str, Any] = {"modo": modo, "top_k": top_k}
    if alpha is not None:
        filtros["alpha"] = alpha
    if beta is not None:
        filtros["beta"] = beta
    if fontes:
        filtros["fontes"] = [getattr(fonte, "value", str(fonte)) for fonte in fontes]
    return filtros


def _identidade_da_evidencia(result: Dict[str, Any]) -> Dict[str, Any]:
    """Extrai a identidade normativa e (quando existir) a do chunk.

    Cada caminho de recuperacao tem uma convencao propria para ``id``:
    o caminho vetorial e o fulltext de chunks guardam o id do chunk, o
    caminho do grafo guarda o ``id_norma`` nos metadados e as buscas
    normativas do fallback semantico guardam o ``id_norma`` em ``id``.
    A normalizacao e feita na fronteira da evidencia, a partir dos campos
    explicitos de cada caminho; ``id`` ambiguo nao e inferido como norma
    nem como chunk. Quando o ranking ja gravou ``chunk_id`` explicito
    antes de trocar a fonte (ex.: fallback em chunks virando ``graph``),
    esse ``chunk_id`` tem precedencia sobre a inferencia por fonte.

    Args:
        result: Resultado bruto de um dos caminhos de recuperacao.

    Returns:
        Dict com ``norma_tipo``, ``norma_numero``, ``norma_id`` e, apenas
        quando identificada pelo caminho, ``chunk_id``.
    """
    metadata = result.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}

    norma_tipo = (
        result.get("norma_tipo")
        or result.get("tipo")
        or metadata.get("norma_tipo")
        or metadata.get("tipo")
        or ""
    )
    norma_numero = (
        result.get("norma_numero")
        or result.get("numero")
        or metadata.get("norma_numero")
        or metadata.get("numero")
        or ""
    )
    norma_id = (
        result.get("norma_id") or metadata.get("id_norma") or metadata.get("norma_id")
    )

    identidade: Dict[str, Any] = {
        "norma_tipo": norma_tipo,
        "norma_numero": norma_numero,
        "norma_id": "" if norma_id is None else str(norma_id),
    }
    chunk_id = result.get("chunk_id")
    if not chunk_id and result.get("source") in FONTES_COM_IDENTIDADE_DE_CHUNK:
        chunk_id = result.get("id")
    if chunk_id:
        identidade["chunk_id"] = str(chunk_id)
    return identidade


def _score_da_evidencia(result: Dict[str, Any]) -> float:
    """Retorna o score que ranqueou o item.

    Usa ``hybrid_score`` quando existir; senao o score do caminho que
    produziu o resultado (``score`` vetorial ou ``graph_score`` do
    grafo/fallback semantico).
    """
    for campo in ("hybrid_score", "score", "graph_score"):
        if campo not in result or result[campo] is None:
            continue
        try:
            return float(result[campo])
        except (TypeError, ValueError):
            continue
    return 0.0


def _trecho_limitado(texto: Any) -> str:
    """Limita o trecho a ``TRECHO_MAXIMO`` caracteres com reticencias.

    Apenas o texto e truncado: identificadores normativos vem de campos
    proprios da evidencia e nunca sao cortados junto com o trecho.
    """
    if texto is None:
        return ""
    if not isinstance(texto, str):
        texto = str(texto)
    if len(texto) <= TRECHO_MAXIMO:
        return texto
    return texto[: TRECHO_MAXIMO - 3] + "..."


def montar_evidencias(resultados: Optional[Sequence[Dict[str, Any]]]) -> List[Dict]:
    """Converte resultados ranqueados na lista de evidencias do turno.

    Args:
        resultados: Resultados brutos dos caminhos de recuperacao.

    Returns:
        Lista de evidencias com ``norma_tipo``, ``norma_numero``,
        ``norma_id``, ``score``, ``trecho`` (ate 400 caracteres) e
        ``chunk_id`` apenas quando o caminho informou um.
    """
    evidencias: List[Dict] = []
    for result in resultados or []:
        if not isinstance(result, dict):
            continue
        evidencia = _identidade_da_evidencia(result)
        evidencia["score"] = _score_da_evidencia(result)
        evidencia["trecho"] = _trecho_limitado(
            result.get("texto") or result.get("text") or ""
        )
        evidencias.append(evidencia)
    return evidencias


def montar_payload_turno(
    turn_id: Optional[str] = None,
    *,
    consulta: str = "",
    resultados: Optional[Sequence[Dict[str, Any]]] = None,
    filtros_usados: Optional[Dict[str, Any]] = None,
    status: Optional[str] = None,
    resultado_por_fonte: Optional[Dict[str, str]] = None,
    mensagem: Optional[str] = None,
) -> Dict[str, Any]:
    """Monta o payload de evidencias de um turno de consulta.

    O payload distingue explicitamente busca concluida com resultados,
    busca concluida sem resultados e consulta falha/nao concluida: uma
    falha nunca vira ausencia de resultados. Os tres status existentes
    continuam sendo os unicos (nao ha quarto estado); a cobertura por
    fonte fica registrada em ``resultado_por_fonte``.

    Args:
        turn_id: Identificador do turno. Gerado quando nao informado.
        consulta: O que foi procurado (texto da busca).
        resultados: Resultados ranqueados, quando a busca concluiu.
        filtros_usados: Filtros aplicados a consulta.
        status: Status explicito; derivado dos resultados e das falhas
            de fonte quando ausente.
        resultado_por_fonte: Par fonte -> ``ok``/``vazio``/``falhou``
            gravado pelos adapters de recuperacao.
        mensagem: Mensagem segura para o consumidor. Quando ausente, o
            status de erro recebe ``MENSAGEM_BUSCA_NAO_CONCLUIDA``.

    Returns:
        Dict com ``turn_id``, ``status``, ``evidencias``,
        ``filtros_usados``, ``procurado``, ``resultado_por_fonte`` e
        ``mensagem``.
    """
    fontes: Dict[str, str] = dict(resultado_por_fonte or {})

    if status is None:
        if resultados:
            status = STATUS_COM_EVIDENCIAS
        elif any(valor == RESULTADO_FALHOU for valor in fontes.values()):
            # Alguma fonte falhou e nenhum resultado chegou: a consulta
            # nao concluiu e nao pode ser apresentada como ausencia.
            status = STATUS_ERRO_CONSULTA
        else:
            status = STATUS_SEM_RESULTADOS
    if status not in STATUS_DE_EVIDENCIA:
        raise ValueError(f"status de turno desconhecido: {status!r}")

    if status == STATUS_COM_EVIDENCIAS:
        evidencias = montar_evidencias(resultados)
    else:
        # Falha ou busca concluida sem itens: nenhuma evidencia e
        # apresentada e a ausencia de resultados nao e inferida de erro.
        evidencias = []

    if mensagem is None:
        mensagem = (
            MENSAGEM_BUSCA_NAO_CONCLUIDA if status == STATUS_ERRO_CONSULTA else ""
        )

    return {
        "turn_id": turn_id or uuid.uuid4().hex,
        "status": status,
        "evidencias": evidencias,
        "filtros_usados": dict(filtros_usados or {}),
        "procurado": consulta,
        "resultado_por_fonte": fontes,
        "mensagem": mensagem,
    }


def extrair_payload_turno(graph_metadata: Optional[Dict[str, Any]]) -> Optional[Dict]:
    """Recupera o payload de turno registrado pelo pipeline.

    Args:
        graph_metadata: Metadados devolvidos pelo runner do pipeline.

    Returns:
        O payload do turno ou ``None`` quando o pipeline nao registrou um.
    """
    if not isinstance(graph_metadata, dict):
        return None
    payload = graph_metadata.get("turn_evidence")
    if isinstance(payload, dict) and payload.get("turn_id"):
        return payload
    return None


def create_evidence_step(
    modo: str,
    top_k: Any,
    alpha: Optional[float] = None,
    beta: Optional[float] = None,
    search_sources: Optional[Sequence[Any]] = None,
) -> Runnable:
    """
    Registra o payload de evidencias do turno a partir dos resultados.

    Consome ``graph_metadata["resultado_por_fonte"]`` (par fonte ->
    ok/vazio/falhou gravado pelos adapters) para nao inferir que uma
    busca concluida quando alguma fonte falhou.

    Args:
        modo: Modo de busca ('Hybrid' ou 'Graph').
        top_k: Numero maximo de resultados.
        alpha: Peso vetorial (apenas Hybrid).
        beta: Peso grafo (apenas Hybrid).
        search_sources: Fontes de busca aplicadas.

    Returns:
        Runnable que adiciona "turn_evidence" ao state.
    """
    filtros_usados = montar_filtros_usados(
        modo=modo, top_k=top_k, fontes=search_sources, alpha=alpha, beta=beta
    )

    def _build(inputs: Dict[str, Any]) -> Dict[str, Any]:
        consulta = inputs.get("query_sanitized", inputs.get("query", ""))
        graph_metadata = inputs.get("graph_metadata")
        fontes = (
            graph_metadata.get("resultado_por_fonte")
            if isinstance(graph_metadata, dict)
            else None
        )
        payload = montar_payload_turno(
            consulta=consulta,
            resultados=inputs.get("hybrid_results", []),
            filtros_usados=filtros_usados,
            resultado_por_fonte=fontes,
        )
        logger.info(
            "[evidence] turn=%s status=%s evidencias=%d fontes=%s",
            payload["turn_id"],
            payload["status"],
            len(payload["evidencias"]),
            payload["resultado_por_fonte"],
        )
        return {**inputs, "turn_evidence": payload}

    return _CustomRunnable(_build)


# =============================================================================
# Step 6: Context Assembly (para retorno)
# =============================================================================


def _build_keywords_section(keywords: list, concepts: list) -> List[str]:
    """Monta a secao de palavras-chave utilizadas."""
    if not keywords and not concepts:
        return []
    parts = ["🔑 **Palavras-chave utilizadas:**\n"]
    if keywords:
        parts.append(f"   Keywords: {', '.join(keywords)}\n")
    if concepts:
        parts.append(f"   Conceitos: {', '.join(concepts)}\n")
    parts.append("\n")
    return parts


def _build_results_section(results: list) -> List[str]:
    """Monta a secao de resultados do grafo."""
    parts = ["📊 **Contexto do Grafo:**\n"]
    for i, result in enumerate(results, 1):
        texto = result.get("texto", result.get("text", ""))
        label = _extract_result_label(result)
        parts.append(f"{i}. [{label}] {texto}\n")
        vector_score = result.get("vector_score", 0.0)
        graph_score = result.get("graph_score", 0.0)
        hybrid_score = result.get("hybrid_score", 0.0)
        parts.append(
            f"   Score: {hybrid_score:.4f} "
            f"(Vet: {vector_score:.4f}, Graf: {graph_score:.4f})\n\n"
        )
    return parts


def _build_metadata_section(metadata: dict, entities: list) -> List[str]:
    """Monta a secao de metadados do grafo."""
    parts = ["🔍 **Metadados do Grafo:**\n"]
    if entities:
        parts.append(f"   Entidades detectadas: {entities}\n")
    queries_executadas = sum(
        1 for v in metadata.values() if isinstance(v, list) and len(v) > 0
    )
    parts.append(f"   Queries executadas: {queries_executadas}\n")
    return parts


def create_context_assembly_step(
    include_graph_context: bool = True,
) -> Runnable:
    """
    Monta o contexto completo para retorno junto com a resposta.

    Returns:
        Runnable que adiciona "context_raw" ao state (para UI/debug).
    """

    def _assemble(inputs: Dict[str, Any]) -> Dict[str, Any]:
        results = inputs.get("hybrid_results", [])
        metadata = inputs.get("graph_metadata", {})
        entities = inputs.get("entities", [])
        keywords = inputs.get("keywords", [])
        concepts = inputs.get("concepts", [])

        parts: List[str] = []
        parts.extend(_build_keywords_section(keywords, concepts))
        if include_graph_context and results:
            parts.extend(_build_results_section(results))
        if metadata:
            parts.extend(_build_metadata_section(metadata, entities))

        return {**inputs, "context_raw": "".join(parts)}

    return _CustomRunnable(_assemble)


# =============================================================================
# Pipeline Composer
# =============================================================================


def create_hybrid_pipeline(
    driver,
    embedder,
    llm,
    vector_index_name: str = "legia",
    top_k: int = 10,
    alpha: float = 0.6,
    beta: float = 0.4,
    include_graph_context: bool = True,
    search_sources: list | None = None,
    chat_history: Optional[Sequence[Dict[str, str]]] = None,
) -> Runnable:
    """
    Cria pipeline LCEL completo para query híbrida.

    Fluxo:
        query → sanitize → extract_entities → hybrid_retrieve →
        turn_evidence → format_context → generate_answer → assemble_context

    Args:
        driver: Neo4j driver
        embedder: Embedder instance
        llm: LangChain LLM (ChatOpenAI)
        vector_index_name: Nome do índice vetorial
        top_k: Número de resultados
        alpha: Peso vetorial
        beta: Peso grafo
        include_graph_context: Incluir metadados do grafo na resposta
        search_sources: Lista de SearchSource para estratégia de busca
        chat_history: Histórico da conversa no formato
            [{"role": "user"|"assistant", "content": ...}, ...].

    Returns:
        Pipeline LCEL como Runnable único.
    """
    # Step 1: Sanitize
    sanitize = create_sanitize_step()

    # Step 1.5: Keyword Generation (via LLM)
    keywords = create_keyword_generation_step(llm=llm)

    # Step 2: Extract entities
    extract = create_entity_extraction_step()

    # Step 3: Hybrid retrieval
    retrieve = create_hybrid_retrieval_step(
        driver=driver,
        embedder=embedder,
        vector_index_name=vector_index_name,
        top_k=top_k,
        alpha=alpha,
        beta=beta,
        search_source=search_sources[0] if search_sources else None,
    )

    # Step 3.5: Evidencias do turno
    evidence = create_evidence_step(
        modo="Hybrid",
        top_k=top_k,
        alpha=alpha,
        beta=beta,
        search_sources=search_sources,
    )

    # Step 4: Format context
    format_ctx = create_format_context_step(include_graph_context=include_graph_context)

    # Step 5: Generate answer
    generate = create_generate_answer_step(
        llm=llm,
        include_graph_context=include_graph_context,
        chat_history=chat_history,
    )

    # Step 6: Assemble context for return
    assemble = create_context_assembly_step(include_graph_context=include_graph_context)

    # Compose using LCEL pipe operator
    pipeline = (
        sanitize
        | keywords
        | extract
        | retrieve
        | evidence
        | format_ctx
        | generate
        | assemble
    )

    logger.info(
        "[pipeline] Pipeline criado: sanitize → keywords → extract → retrieve → evidence → format → generate → assemble"
    )

    return pipeline


def _build_regeneration_instruction(validation: Dict[str, Any]) -> str:
    """Constrói a instrução extra para regeneração baseada nos issues de validação."""
    if validation.get("issues"):
        return (
            "Importante: "
            + ". ".join(validation["issues"][:2])
            + ". Verifique se sua resposta está correta."
        )
    return "Por favor, reformule a resposta de forma mais precisa e completa."


def _invoke_regeneration(
    llm,
    query: str,
    context: str,
    extra_instruction: str,
    chat_history,
    fallback_answer: str,
) -> str:
    """Invoca o LLM para regenerar a resposta."""
    augmented_query = f"{query}\n\n[{extra_instruction}]"

    from src.prompts import format_answer_prompt_with_history

    prompt_value = format_answer_prompt_with_history(
        context=context,
        query=augmented_query,
        chat_history=chat_history or [],
    )

    try:
        from src.prompts import _to_llm_messages

        llm_messages = _to_llm_messages(prompt_value)
        response = llm.invoke(llm_messages)
        return response.content if hasattr(response, "content") else str(response)
    except Exception:
        logger.exception("[pipeline] Regeneration error")
        return fallback_answer


def create_hybrid_pipeline_with_validation(
    driver,
    embedder,
    llm,
    vector_index_name: str = "legia",
    top_k: int = 10,
    alpha: float = 0.6,
    beta: float = 0.4,
    include_graph_context: bool = True,
    search_sources: list | None = None,
    chat_history: Optional[Sequence[Dict[str, str]]] = None,
    max_regenerations: int = 2,
) -> Runnable:
    """
    Cria pipeline LCEL completo COM validacao e regeneracao.

    Fluxo:
        query → sanitize → keywords → extract → retrieve →
        turn_evidence → format_ctx → generate → validate →
        [regenerate?] → assemble

    Se a validacao indicar problemas, o pipeline regenera a resposta
    ate max_regenerations vezes.

    Args:
        driver: Neo4j driver
        embedder: Embedder instance
        llm: LangChain LLM (ChatOpenAI)
        vector_index_name: Nome do indice vetorial
        top_k: Numero de resultados
        alpha: Peso vetorial
        beta: Peso grafo
        include_graph_context: Incluir metadados do grafo na resposta
        search_sources: Lista de SearchSource para estrategia de busca
        chat_history: Historico da conversa
        max_regenerations: Maximo de tentativas de regeneracao

    Returns:
        Pipeline LCEL como Runnable unico.
    """
    sanitize = create_sanitize_step()
    keywords = create_keyword_generation_step(llm=llm)
    extract = create_entity_extraction_step()
    retrieve = create_hybrid_retrieval_step(
        driver=driver,
        embedder=embedder,
        vector_index_name=vector_index_name,
        top_k=top_k,
        alpha=alpha,
        beta=beta,
        search_source=search_sources[0] if search_sources else None,
    )
    evidence = create_evidence_step(
        modo="Hybrid",
        top_k=top_k,
        alpha=alpha,
        beta=beta,
        search_sources=search_sources,
    )
    format_ctx = create_format_context_step(include_graph_context=include_graph_context)
    generate = create_generate_answer_step(
        llm=llm,
        include_graph_context=include_graph_context,
        chat_history=chat_history,
    )
    validate = create_validation_step(llm=None)
    assemble = create_context_assembly_step(include_graph_context=include_graph_context)

    def _maybe_regenerate(inputs: Dict[str, Any]) -> Dict[str, Any]:
        validation = inputs.get("validation", {})
        if not validation.get("should_regenerate", False):
            return inputs

        attempts = inputs.get("_regeneration_attempts", 0)
        if attempts >= max_regenerations:
            logger.info("[pipeline] Max regenerations reached, skipping")
            return inputs

        logger.info(
            "[pipeline] Regenerating answer (attempt %d/%d)",
            attempts + 1,
            max_regenerations,
        )

        inputs["_regeneration_attempts"] = attempts + 1
        query = inputs.get("query_sanitized", inputs.get("query", ""))
        context = inputs.get("context_formatted", "")
        extra_instruction = _build_regeneration_instruction(validation)

        inputs["answer"] = _invoke_regeneration(
            llm,
            query,
            context,
            extra_instruction,
            inputs.get("chat_history", chat_history),
            inputs.get("answer", ""),
        )
        return inputs

    class _ConditionalRegen(Runnable):
        def invoke(self, input, config=None, **kwargs):
            result = input
            for _ in range(max_regenerations):
                validation = result.get("validation", {})
                if not validation.get("should_regenerate", False):
                    break
                result = _maybe_regenerate(result)
                del result["validation"]
                validate_fn = validate.invoke
                result = validate_fn(result)
            return result

        async def ainvoke(self, input, config=None, **kwargs):
            return self.invoke(input, config, **kwargs)

    pipeline = (
        sanitize
        | keywords
        | extract
        | retrieve
        | evidence
        | format_ctx
        | generate
        | validate
        | _ConditionalRegen()
        | assemble
    )

    logger.info(
        "[pipeline] Pipeline com validacao criado: sanitize → keywords → extract → retrieve → evidence → format → generate → validate → [regen?] → assemble"
    )

    return pipeline


def create_graph_pipeline(
    driver,
    llm,
    top_k: int = 10,
    include_graph_context: bool = True,
    search_sources: list | None = None,
    chat_history: Optional[Sequence[Dict[str, str]]] = None,
) -> Runnable:
    """
    Cria pipeline LCEL completo para query puramente por grafo (sem vetor).

    Fluxo:
        query → sanitize → keywords → extract → graph_retrieve →
        turn_evidence → format_context → generate_answer → assemble_context

    Args:
        driver: Neo4j driver
        llm: LangChain LLM (ChatOpenAI)
        top_k: Número de resultados
        include_graph_context: Incluir metadados do grafo na resposta
        search_sources: Lista de SearchSource para estratégia de busca
        chat_history: Histórico da conversa no formato
            [{"role": "user"|"assistant", "content": ...}, ...].

    Returns:
        Pipeline LCEL como Runnable único.
    """
    sanitize = create_sanitize_step()
    keywords = create_keyword_generation_step(llm=llm)
    extract = create_entity_extraction_step()
    retrieve = create_graph_retrieval_step(
        driver=driver,
        top_k=top_k,
        search_source=search_sources[0] if search_sources else None,
    )
    evidence = create_evidence_step(
        modo="Graph",
        top_k=top_k,
        search_sources=search_sources,
    )
    format_ctx = create_format_context_step(include_graph_context=include_graph_context)
    generate = create_generate_answer_step(
        llm=llm,
        include_graph_context=include_graph_context,
        chat_history=chat_history,
    )
    assemble = create_context_assembly_step(include_graph_context=include_graph_context)

    pipeline = (
        sanitize
        | keywords
        | extract
        | retrieve
        | evidence
        | format_ctx
        | generate
        | assemble
    )

    logger.info(
        "[pipeline] Graph pipeline criado: sanitize → keywords → extract → graph_retrieve → evidence → format → generate → assemble"
    )

    return pipeline


def run_graph_pipeline(
    pipeline: Runnable,
    query: str,
    chat_history: Optional[Sequence[Dict[str, str]]] = None,
) -> Tuple[str, str, Dict[str, Any]]:
    """
    Executa o pipeline de grafo e retorna tuple (answer, context, graph_metadata).

    Args:
        pipeline: LCEL pipeline criado por create_graph_pipeline
        query: Query do usuário
        chat_history: Histórico de conversa

    Returns:
        Tuple (resposta, contexto_raw, graph_metadata).
    """
    return run_hybrid_pipeline(pipeline, query, chat_history)


# =============================================================================
# Helper: Run pipeline with dict input, return tuple (answer, context)
# =============================================================================


def _anexa_payload_turno(
    result: Dict[str, Any], graph_metadata: Dict[str, Any]
) -> Dict[str, Any]:
    """Expoe o payload de evidencias do turno nos metadados do runner.

    O contrato de retorno do runner continua triplo; o payload do turno
    trafega em ``graph_metadata["turn_evidence"]`` para a UI associa-lo a
    mensagem do assistente correspondente.

    Args:
        result: Estado final do pipeline.
        graph_metadata: Metadados de grafo a complementar.

    Returns:
        Novo dict de metadados com "turn_evidence" quando o pipeline
        registrou o payload do turno.
    """
    payload = result.get("turn_evidence")
    if isinstance(payload, dict):
        return {**graph_metadata, "turn_evidence": payload}
    return graph_metadata


def run_hybrid_pipeline(
    pipeline: Runnable,
    query: str,
    chat_history: Optional[Sequence[Dict[str, str]]] = None,
) -> Tuple[str, str, Dict[str, Any]]:
    """
    Executa o pipeline e retorna tuple (answer, context, graph_metadata).

    Args:
        pipeline: LCEL pipeline criado por create_hybrid_pipeline
        query: Query do usuário
        chat_history: Histórico de conversa no formato
            [{"role": "user"|"assistant", "content": "..."}, ...].

    Returns:
        Tuple (resposta, contexto_raw, graph_metadata). graph_metadata
        e o dict com metricas em tempo real (entities, tools, norms),
        incluindo o payload de evidencias do turno em "turn_evidence".

    Raises:
        Exception: Qualquer falha da execucao e propagada com o traceback
            registrado no log. A mensagem da excecao NUNCA vira texto de
            resposta, para que o handler seguro da UI a trate.
    """
    inputs = {"query": query, "chat_history": chat_history or []}

    try:
        result = pipeline.invoke(inputs)
    except Exception:
        logger.exception("[pipeline] Erro na execução")
        raise

    answer = result.get("answer", "Sem resposta")
    context_raw = result.get("context_raw", result.get("context_formatted", ""))
    graph_metadata = _anexa_payload_turno(result, result.get("graph_metadata", {}))

    return answer, context_raw, graph_metadata


# =============================================================================
# Async versions for high-throughput scenarios
# =============================================================================


async def run_hybrid_pipeline_async(
    pipeline: Runnable,
    query: str,
    chat_history: Optional[Sequence[Dict[str, str]]] = None,
) -> Tuple[str, str, Dict[str, Any]]:
    """
    Executa o pipeline assincronamente.

    Args:
        pipeline: LCEL pipeline criado por create_hybrid_pipeline
        query: Query do usuário
        chat_history: Histórico de chat

    Returns:
        Tuple (resposta, contexto_raw, graph_metadata).

    Raises:
        Exception: Qualquer falha da execucao e propagada com o traceback
            registrado no log. A mensagem da excecao NUNCA vira texto de
            resposta, para que o handler seguro da UI a trate.
    """
    inputs = {"query": query, "chat_history": chat_history or []}

    try:
        result = await pipeline.ainvoke(inputs)
    except Exception:
        logger.exception("[pipeline] Erro na execução async")
        raise

    answer = result.get("answer", "Sem resposta")
    context_raw = result.get("context_raw", result.get("context_formatted", ""))
    graph_metadata = _anexa_payload_turno(result, result.get("graph_metadata", {}))

    return answer, context_raw, graph_metadata


# =============================================================================
# exports
# =============================================================================

__all__ = [
    "create_hybrid_pipeline",
    "create_hybrid_pipeline_with_validation",
    "create_graph_pipeline",
    "create_sanitize_step",
    "create_entity_extraction_step",
    "create_hybrid_retrieval_step",
    "create_graph_retrieval_step",
    "create_evidence_step",
    "create_format_context_step",
    "create_generate_answer_step",
    "create_validation_step",
    "create_context_assembly_step",
    "montar_evidencias",
    "montar_filtros_usados",
    "montar_payload_turno",
    "extrair_payload_turno",
    "STATUS_COM_EVIDENCIAS",
    "STATUS_SEM_RESULTADOS",
    "STATUS_ERRO_CONSULTA",
    "STATUS_DE_EVIDENCIA",
    "TRECHO_MAXIMO",
    "MENSAGEM_BUSCA_NAO_CONCLUIDA",
    "run_hybrid_pipeline",
    "run_hybrid_pipeline_async",
    "run_graph_pipeline",
]
