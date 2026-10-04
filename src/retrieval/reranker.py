"""
Reranker em cascata: ZeroEntropy Zerank-2 (primario) + Cohere Rerank v2.

O reranker e chamado apos a recuperacao inicial (vector + graph) para reordenar
os candidatos. A chamada expoe uma interface unica (`rerank`) que:

1. tenta o primario ZeroEntropy com retry/backoff limitados para falhas
   transitorias (HTTP 429/5xx, timeout e erro de conexao);
2. em falha final (ou primario indisponivel), tenta o backend secundario
   Cohere `POST /v2/rerank` quando explicitamente habilitado (`opt-in`);
3. devolve um resultado por requisicao com os chunks, o backend que aplicou o
   reranking (`zeroentropy`, `cohere`) ou `skipped` com uma razao segura,
   de modo que nenhum consumidor registre sucesso sem ranking aplicado.

Uso:
    from src.retrieval.reranker import get_reranker

    reranker = get_reranker()
    resultado = reranker.rerank(query="pergunta", chunks=chunks, top_k=10)
    chunks = resultado.chunks          # reordenados ou os originais
    if resultado.applied:
        log.info("reranking aplicado pelo backend %s", resultado.backend)

Documentacao operacional (parametros, limites e gate de producao):
    docs/reranker.md
"""

import logging
import math
import os
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger(__name__)

# Indirecao para permitir testar o backoff sem dormir (patch em `reranker._sleep`).
_sleep = time.sleep

# -----------------------------------------------------------------------------
# Backends e estados
# -----------------------------------------------------------------------------

BACKEND_ZEROENTROPY = "zeroentropy"
BACKEND_COHERE = "cohere"
BACKEND_SKIPPED = "skipped"

# Razoes seguras para `skipped`: codigo puro, sem consulta, sem documentos,
# sem payloads e sem chaves (contrato do consumidor).
REASON_NO_DOCUMENTS = "sem_documentos"
REASON_INVALID_TOP_K = "top_k_invalido"
REASON_FALLBACK_DISABLED = "cascata_desabilitada"
REASON_FALLBACK_NO_CREDENTIAL = "cascata_sem_credencial"
REASON_FALLBACK_FAILED = "cascata_falhou"

# Razoes que refletem ausencia de configuracao (log em DEBUG, nao e anomalia).
CONFIGURATION_REASONS = frozenset(
    {
        REASON_NO_DOCUMENTS,
        REASON_INVALID_TOP_K,
        REASON_FALLBACK_DISABLED,
        REASON_FALLBACK_NO_CREDENTIAL,
    }
)

# -----------------------------------------------------------------------------
# Configuracao do ZeroEntropy (primario) — leitura por instanciacao
# -----------------------------------------------------------------------------

DEFAULT_ZEROENTROPY_API_URL = "https://api.zeroentropy.dev"
DEFAULT_ZEROENTROPY_MODEL = "zerank-2"
DEFAULT_ZEROENTROPY_LATENCY = "fast"

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_TIMEOUT = 60.0
DEFAULT_BACKOFF_BASE = 0.5
DEFAULT_BACKOFF_MAX = 4.0

# -----------------------------------------------------------------------------
# Configuracao da Cohere (secundario) — opt-in
# -----------------------------------------------------------------------------

DEFAULT_COHERE_API_URL = "https://api.cohere.com/v2/rerank"
DEFAULT_COHERE_MODEL = "rerank-v4.0-fast"
DEFAULT_COHERE_TIMEOUT = 30.0
DEFAULT_COHERE_MAX_DOCUMENTS = 1000

# Teto operacional do provedor (design): nenhuma configuracao, explicita ou de
# ambiente, ultrapassa 1.000 documentos por chamada.
COHERE_MAX_DOCUMENTS_CEILING = 1000

# Status HTTP tratados como transitorios (429 + qualquer 5xx).
def _is_transient_status(status: int) -> bool:
    return status == 429 or status >= 500


# -----------------------------------------------------------------------------
# Leitura de variaveis de ambiente
# -----------------------------------------------------------------------------


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip()


def _sanitize_float(
    value: Any, default: float, label: str, *, positive: bool = False
) -> float:
    """Normaliza um float com validacao semantica antes de usa-lo.

    Exige valor finito e dentro da faixa: `positive=True` para timeouts
    (> 0) e `>= 0` para backoff. Valor invalido cai em `default` em vez de
    propagar `ValueError`/`OverflowError` e abortar a consulta sem cascata.
    """
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        number = math.nan
    if not math.isfinite(number) or (number <= 0 if positive else number < 0):
        logger.warning(
            "Valor invalido em %s; usando default %s (sem expor o valor)",
            label,
            default,
        )
        return default
    return number


def _sanitize_int(
    value: Any, default: int, label: str, *, minimum: int = 1
) -> int:
    """Normaliza um inteiro com validacao semantica.

    Nao-finito (`inf`/`nan`) cai no `default`; valor abaixo do minimo e
    limitado ao proprio minimo. `int(float('inf'))` levanta `OverflowError` e
    `int(float('nan'))` levanta `ValueError`; ambos viram `default` em vez de
    interromper a consulta.
    """
    try:
        number = int(float(value))
    except (TypeError, ValueError, OverflowError):
        logger.warning(
            "Valor invalido em %s; usando default %s (sem expor o valor)",
            label,
            default,
        )
        return default
    if number < minimum:
        logger.warning(
            "Valor invalido em %s; usando %d (sem expor o valor)", label, minimum
        )
        return minimum
    return number


def _env_float(name: str, default: float, *, positive: bool = False) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        logger.warning(
            "Valor invalido em %s; usando default %s (sem expor o valor)", name, default
        )
        return default
    return _sanitize_float(value, default, name, positive=positive)


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return _sanitize_int(raw, default, name, minimum=minimum)


def _resolve_float(
    explicit: Optional[float], name: str, default: float, *, positive: bool = False
) -> float:
    """Valor explicito ou de ambiente, sempre validado semanticamente."""
    if explicit is None:
        return _env_float(name, default, positive=positive)
    return _sanitize_float(explicit, default, name, positive=positive)


def _resolve_int(
    explicit: Optional[int], name: str, default: int, *, minimum: int = 1
) -> int:
    """Valor explicito ou de ambiente, sempre validado semanticamente."""
    if explicit is None:
        return _env_int(name, default, minimum=minimum)
    return _sanitize_int(explicit, default, name, minimum=minimum)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on", "y", "sim"}


# -----------------------------------------------------------------------------
# Resultado por requisicao
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class RerankResult:
    """Resultado de uma chamada de reranking.

    Attributes:
        chunks: Chunks reordenados, ou os chunks originais quando `skipped`.
        backend: `zeroentropy`, `cohere` ou `skipped`.
        reason: Razao segura (sem consulta/documentos/chaves) quando `skipped`.
    """

    chunks: List[Dict[str, Any]]
    backend: str
    reason: Optional[str] = None

    @property
    def applied(self) -> bool:
        """True quando um backend valido aplicou a ordenacao."""
        return self.backend != BACKEND_SKIPPED


def log_rerank_result(
    log: logging.Logger, prefix: str, result: RerankResult
) -> None:
    """Registra o estado real do reranking.

    Sucesso so e registrado quando um backend efetivamente aplicou a ordenacao;
    caso contrario o log informa `pulado` e a razao (DEBUG para ausencia de
    configuracao, WARNING para falha de backend).
    """
    if result.applied:
        log.info(
            "%s reranking aplicado pelo backend %s em %d chunks",
            prefix,
            result.backend,
            len(result.chunks),
        )
        return

    reason = result.reason or REASON_NO_DOCUMENTS
    level = logging.DEBUG if reason in CONFIGURATION_REASONS else logging.WARNING
    log.log(
        level,
        "%s reranking pulado (%s); %d chunks na ordem original",
        prefix,
        reason,
        len(result.chunks),
    )


# -----------------------------------------------------------------------------
# Erros internos de provedor
# -----------------------------------------------------------------------------


class _ProviderError(Exception):
    """Erro de provedor com codigo seguro (sem payload)."""

    def __init__(self, code: str, transient: bool):
        super().__init__(code)
        self.code = code
        self.transient = transient


def _post_json(
    url: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
    timeout: float,
) -> Dict[str, Any]:
    """POST JSON unico. Levanta `_ProviderError` com codigo seguro.

    Nao ha retry aqui: a politica de tentativas fica na chamada primaria.
    """
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=timeout)
    except requests.exceptions.Timeout as exc:
        raise _ProviderError("timeout", transient=True) from exc
    except requests.exceptions.ConnectionError as exc:
        raise _ProviderError("conexao", transient=True) from exc
    except requests.exceptions.RequestException as exc:
        raise _ProviderError("requisicao_invalida", transient=False) from exc

    status = response.status_code
    if status >= 400:
        # Somente o codigo de status e registrado: resposta pode ecoar a query.
        raise _ProviderError(f"http_{status}", transient=_is_transient_status(status))

    try:
        data = response.json()
    except ValueError as exc:
        raise _ProviderError("json_invalido", transient=False) from exc

    if not isinstance(data, dict):
        raise _ProviderError("resposta_invalida", transient=False)

    return data


def _post_with_retry(
    url: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
    timeout: float,
    max_attempts: int,
    backoff_base: float,
    backoff_max: float,
    label: str,
) -> Dict[str, Any]:
    """Chama o primario com retry limitado para erros transitórios.

    - transitórios (HTTP 429/5xx, timeout, conexao): repete com backoff
      exponencial limitado por `backoff_max`;
    - não transitórios (outros 4xx, JSON invalido): encerra as tentativas.
    """
    attempts = max(1, int(max_attempts))
    last_error: Optional[_ProviderError] = None

    for attempt in range(1, attempts + 1):
        try:
            return _post_json(url, payload, headers, timeout)
        except _ProviderError as exc:
            last_error = exc
            if not exc.transient:
                logger.warning(
                    "%s: erro nao transititorio (%s) na tentativa %d/%d; sem retry",
                    label,
                    exc.code,
                    attempt,
                    attempts,
                )
                break
            if attempt >= attempts:
                logger.warning(
                    "%s: tentativa %d/%d falhou (%s); tentativas esgotadas",
                    label,
                    attempt,
                    attempts,
                    exc.code,
                )
                break
            delay = min(backoff_base * (2 ** (attempt - 1)), backoff_max)
            logger.warning(
                "%s: tentativa %d/%d falhou (%s); proxima tentativa em %.2fs",
                label,
                attempt,
                attempts,
                exc.code,
                delay,
            )
            _sleep(delay)

    if last_error is None:
        last_error = _ProviderError("sem_tentativas", transient=False)
    raise last_error


# -----------------------------------------------------------------------------
# Extracao e aplicacao de resultados
# -----------------------------------------------------------------------------


def _extract_documents(
    chunks: List[Dict[str, Any]],
) -> Tuple[List[str], List[int]]:
    """Extrai textos dos chunks e constroi o mapeamento indice->chunk.

    Returns:
        Tupla (documents, chunk_map) onde chunk_map[i] = indice original.
    """
    documents = []
    chunk_map = []
    for i, chunk in enumerate(chunks):
        texto = chunk.get("texto") or chunk.get("content") or ""
        if texto:
            documents.append(texto)
            chunk_map.append(i)
    return documents, chunk_map


def _extract_results(data: Dict[str, Any], label: str) -> List[Dict[str, Any]]:
    """Valida a lista `results` da resposta; resposta malformada e erro."""
    results = data.get("results")
    if not isinstance(results, list) or not results:
        raise _ProviderError("resposta_invalida", transient=False)
    if not any(isinstance(item, dict) and item.get("index") is not None for item in results):
        raise _ProviderError("resposta_invalida", transient=False)
    logger.debug("%s: resposta com %d resultados validos", label, len(results))
    return results


def _apply_rerank_scores(
    chunks: List[Dict[str, Any]],
    results: List[Dict[str, Any]],
    chunk_map: List[int],
    top_k: int,
) -> List[Dict[str, Any]]:
    """Aplica scores do primario e retorna os top_k reordenados.

    Raises:
        _ProviderError: resposta sem nenhuma associacao indice->chunk valida
            (indices invalidos/fora de faixa); nao-transitorio, para que a
            cascata tente o backend secundario.
    """
    score_map: Dict[int, float] = {}
    for item in results:
        if not isinstance(item, dict):
            continue
        idx = item.get("index")
        if not isinstance(idx, int) or isinstance(idx, bool):
            continue
        if not 0 <= idx < len(chunk_map):
            continue
        raw = item.get("relevance_score", 0.0)
        try:
            score_map[chunk_map[idx]] = float(raw)
        except (TypeError, ValueError):
            score_map[chunk_map[idx]] = 0.0

    if not score_map:
        # Nenhuma associacao indice->chunk valida: nao ha ranking aplicado.
        # Rejeita antes de qualquer alegacao de sucesso para que a cascata
        # siga para o backend secundario.
        raise _ProviderError("resposta_invalida", transient=False)

    reranked = []
    for i, chunk in enumerate(chunks):
        new_chunk = chunk.copy()
        new_chunk["rerank_score"] = score_map.get(i, 0.0)
        new_chunk["original_rank"] = i + 1
        reranked.append(new_chunk)

    reranked.sort(key=lambda x: x.get("rerank_score", 0.0), reverse=True)

    for rank, chunk in enumerate(reranked, 1):
        chunk["rerank_rank"] = rank

    return reranked[:top_k]


def _apply_cohere_results(
    chunks: List[Dict[str, Any]],
    results: List[Dict[str, Any]],
    chunk_map: List[int],
    top_k: int,
) -> List[Dict[str, Any]]:
    """Reordena chunks pela sequencia retornada pela Cohere.

    A ordem do backend secundario e a autoridade: os `index` retornados mapeiam
    documento -> chunk, sem comparar nem fundir scores entre provedores. Indices
    ausentes/invalidos/duplicados nao deslocam a associacao dos demais; documentos
    sem resultado ficam ao final, na ordem original.
    """
    seen: set = set()
    ranked: List[Tuple[int, float]] = []

    for item in results:
        if not isinstance(item, dict):
            continue
        idx = item.get("index")
        if not isinstance(idx, int) or isinstance(idx, bool):
            continue
        if not 0 <= idx < len(chunk_map) or idx in seen:
            continue
        seen.add(idx)
        raw = item.get("relevance_score", 0.0)
        try:
            score = float(raw)
        except (TypeError, ValueError):
            score = 0.0
        ranked.append((chunk_map[idx], score))

    if not ranked:
        raise _ProviderError("resposta_invalida", transient=False)

    ordered: List[Dict[str, Any]] = []
    ranked_positions = {position for position, _ in ranked}

    for position, score in ranked:
        new_chunk = chunks[position].copy()
        new_chunk["rerank_score"] = score
        new_chunk["original_rank"] = position + 1
        ordered.append(new_chunk)

    for position, chunk in enumerate(chunks):
        if position in ranked_positions:
            continue
        new_chunk = chunk.copy()
        new_chunk["rerank_score"] = 0.0
        new_chunk["original_rank"] = position + 1
        ordered.append(new_chunk)

    for rank, chunk in enumerate(ordered, 1):
        chunk["rerank_rank"] = rank

    return ordered[:top_k]


# -----------------------------------------------------------------------------
# Provedor primario: ZeroEntropy
# -----------------------------------------------------------------------------


class ZeroEntropyReranker:
    """Cliente do reranker ZeroEntropy Zerank-2 com retry/backoff limitados.

    Attributes:
        api_url: URL base da API ZeroEntropy.
        api_key: Chave da API (Bearer token).
        model: Nome do modelo de reranking (default: zerank-2).
        latency: Modo de latência ('fast' ou 'slow').
        max_attempts: Limite total de tentativas (default: 3, inclui a primeira).
        timeout: Timeout por tentativa em segundos (default: 60).
        backoff_base: Base do backoff exponencial em segundos (default: 0,5).
        backoff_max: Teto do backoff em segundos (default: 4).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        model: Optional[str] = None,
        latency: Optional[str] = None,
        max_attempts: Optional[int] = None,
        timeout: Optional[float] = None,
        backoff_base: Optional[float] = None,
        backoff_max: Optional[float] = None,
    ):
        self.api_key = (
            api_key if api_key is not None else os.getenv("ZEROENTROPY_API_KEY", "")
        )
        self.api_url = (
            api_url
            if api_url is not None
            else _env_str("ZEROENTROPY_API_URL", DEFAULT_ZEROENTROPY_API_URL)
        )
        self.model = (
            model
            if model is not None
            else _env_str("ZEROENTROPY_RERANK_MODEL", DEFAULT_ZEROENTROPY_MODEL)
        )
        self.latency = (
            latency
            if latency is not None
            else _env_str("ZEROENTROPY_RERANK_LATENCY", DEFAULT_ZEROENTROPY_LATENCY)
        )
        self.max_attempts = _resolve_int(
            max_attempts, "ZEROENTROPY_RERANK_MAX_ATTEMPTS", DEFAULT_MAX_ATTEMPTS
        )
        self.timeout = _resolve_float(
            timeout, "ZEROENTROPY_RERANK_TIMEOUT", DEFAULT_TIMEOUT, positive=True
        )
        self.backoff_base = _resolve_float(
            backoff_base, "ZEROENTROPY_RERANK_BACKOFF_BASE", DEFAULT_BACKOFF_BASE
        )
        self.backoff_max = _resolve_float(
            backoff_max, "ZEROENTROPY_RERANK_BACKOFF_MAX", DEFAULT_BACKOFF_MAX
        )

        if not self.api_key:
            logger.debug(
                "ZeroEntropyReranker sem API key; defina ZEROENTROPY_API_KEY no ambiente"
            )

    @property
    def url(self) -> str:
        """Endpoint de reranking do ZeroEntropy."""
        return f"{self.api_url}/v1/models/rerank"

    def _build_headers(self) -> Dict[str, str]:
        """Constrói headers HTTP para a requisição."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def rerank(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Chama o ZeroEntropy com retry/backoff e aplica os scores.

        Args:
            query: Texto da consulta original do usuário.
            chunks: Lista de dicts com campos 'texto' (ou 'content') e 'id'.
            top_k: Número máximo de resultados a retornar.

        Returns:
            Lista de chunks reordenados. Lanca `_ProviderError` quando todas as
            tentativas falham ou a resposta e invalida (cascata decide o proximo
            passo).
        """
        documents, chunk_map = _extract_documents(chunks)
        if not documents:
            raise _ProviderError("sem_documentos", transient=False)

        payload = {
            "model": self.model,
            "query": query,
            "documents": documents,
            "top_n": min(top_k, len(documents)),
            "latency": self.latency,
        }

        logger.debug(
            "ZeroEntropy: reranking de %d documentos (ate %d tentativas)",
            len(documents),
            self.max_attempts,
        )

        data = _post_with_retry(
            self.url,
            payload,
            self._build_headers(),
            self.timeout,
            self.max_attempts,
            self.backoff_base,
            self.backoff_max,
            "ZeroEntropy",
        )

        results = _extract_results(data, "ZeroEntropy")
        ranked = _apply_rerank_scores(chunks, results, chunk_map, top_k)
        logger.info(
            "ZeroEntropy: reranking concluido em %d documentos "
            "(tokens: %s, latencia: %s)",
            len(documents),
            data.get("total_tokens", "N/A"),
            data.get("actual_latency_mode", "?"),
        )
        return ranked

    def is_configured(self) -> bool:
        """Retorna True se o reranker tem API key configurada."""
        return bool(self.api_key)


# -----------------------------------------------------------------------------
# Backend secundario: Cohere
# -----------------------------------------------------------------------------


class CohereReranker:
    """Cliente da Cohere Rerank API v2 (`POST /v2/rerank`) via requests.

    Sem SDK, sem retry (a cascata nao repete o secundario) e com corte de
    documentos no limite operacional configuravel (default: 1.000).

    Attributes:
        api_key: Credencial `COHERE_API_KEY` (nunca reutiliza a do ZeroEntropy).
        url: Endpoint v2 da Cohere.
        model: Modelo de reranking (default: rerank-v4.0-fast).
        timeout: Timeout do unico POST, em segundos.
        max_documents: Limite de documentos por chamada.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
        max_documents: Optional[int] = None,
        enabled: Optional[bool] = None,
    ):
        self.api_key = api_key if api_key is not None else os.getenv("COHERE_API_KEY", "")
        self.url = (
            url if url is not None else _env_str("COHERE_RERANK_URL", DEFAULT_COHERE_API_URL)
        )
        self.model = (
            model
            if model is not None
            else _env_str("COHERE_RERANK_MODEL", DEFAULT_COHERE_MODEL)
        )
        self.timeout = _resolve_float(
            timeout, "COHERE_RERANK_TIMEOUT", DEFAULT_COHERE_TIMEOUT, positive=True
        )
        # Teto do design vale tambem para config explicita ou de ambiente.
        self.max_documents = min(
            _resolve_int(
                max_documents, "COHERE_RERANK_MAX_DOCUMENTS", DEFAULT_COHERE_MAX_DOCUMENTS
            ),
            COHERE_MAX_DOCUMENTS_CEILING,
        )
        self.enabled = (
            enabled
            if enabled is not None
            else _env_bool("RERANK_FALLBACK_ENABLED", False)
        )

    def _build_headers(self) -> Dict[str, str]:
        """Headers da Cohere v2 (Bearer)."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def is_configured(self) -> bool:
        """True quando o fallback esta habilitado e tem credencial."""
        return bool(self.enabled and self.api_key)

    def rerank(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Chama a Cohere uma unica vez e devolve chunks na ordem retornada.

        Raises:
            _ProviderError: falha HTTP/timeout/conexao ou resposta invalida.
        """
        documents, chunk_map = _extract_documents(chunks)
        if not documents:
            raise _ProviderError("sem_documentos", transient=False)

        # Corte no limite operacional: preserva a associacao documento->chunk.
        limit = min(len(documents), self.max_documents, COHERE_MAX_DOCUMENTS_CEILING)
        documents = documents[:limit]
        chunk_map = chunk_map[:limit]

        payload = {
            "model": self.model,
            "query": query,
            "documents": documents,
            "top_n": min(top_k, len(documents)),
        }

        logger.debug(
            "Cohere: reranking de %d documentos (fallback %s)",
            len(documents),
            "habilitado" if self.enabled else "desabilitado",
        )

        data = _post_json(self.url, payload, self._build_headers(), self.timeout)
        results = _extract_results(data, "Cohere")
        ranked = _apply_cohere_results(chunks, results, chunk_map, top_k)
        logger.info("Cohere: reranking concluido em %d documentos", len(documents))
        return ranked


# -----------------------------------------------------------------------------
# Interface unica: cascata primario -> secundario
# -----------------------------------------------------------------------------


class Reranker:
    """Interface unica de reranking em cascata.

    `rerank(query, chunks, top_k)` tenta o ZeroEntropy (com retry/backoff) e,
    apenas apos falha final ou indisponibilidade, a Cohere (opt-in). O retorno
    e sempre `RerankResult`, com o backend aplicado ou `skipped` + razao.
    """

    def __init__(
        self,
        primary: Optional[ZeroEntropyReranker] = None,
        fallback: Optional[CohereReranker] = None,
    ):
        self.primary = primary or ZeroEntropyReranker()
        self.fallback = fallback or CohereReranker()

    @property
    def api_key(self) -> str:
        """Chave do provedor primario (compatibilidade)."""
        return self.primary.api_key

    @property
    def api_url(self) -> str:
        """URL base do provedor primario (compatibilidade)."""
        return self.primary.api_url

    @property
    def model(self) -> str:
        """Modelo do provedor primario (compatibilidade)."""
        return self.primary.model

    @property
    def latency(self) -> str:
        """Modo de latencia do provedor primario (compatibilidade)."""
        return self.primary.latency

    def is_configured(self) -> bool:
        """True quando ha algum backend utilizavel (primario ou cascata)."""
        if self.primary.is_configured():
            return True
        return bool(self.fallback.is_configured())

    def rerank(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        top_k: int = 10,
    ) -> RerankResult:
        """Executa o reranking em cascata e devolve o resultado da requisicao.

        Args:
            query: Texto da consulta original do usuário.
            chunks: Lista de dicts com campos 'texto' (ou 'content') e 'id'.
            top_k: Número máximo de resultados a retornar.

        Returns:
            `RerankResult` com chunks, backend (`zeroentropy`/`cohere`) ou
            `skipped` com razao segura. Nunca levanta excecao: falha dupla
            devolve os chunks originais e a consulta continua.
        """
        if not chunks:
            return RerankResult([], BACKEND_SKIPPED, REASON_NO_DOCUMENTS)
        if int(top_k) <= 0:
            return RerankResult(list(chunks), BACKEND_SKIPPED, REASON_INVALID_TOP_K)

        top_k = int(top_k)
        documents, _chunk_map = _extract_documents(chunks)
        if not documents:
            return RerankResult(list(chunks), BACKEND_SKIPPED, REASON_NO_DOCUMENTS)

        primary_error: Optional[_ProviderError] = None

        if self.primary.is_configured():
            try:
                ranked = self.primary.rerank(
                    query=query,
                    chunks=chunks,
                    top_k=top_k,
                )
                return RerankResult(ranked, BACKEND_ZEROENTROPY)
            except _ProviderError as exc:
                primary_error = exc
                logger.warning(
                    "ZeroEntropy indisponivel (%s); seguindo para a cascata",
                    exc.code,
                )
        else:
            logger.debug("ZeroEntropy sem credencial; seguindo para a cascata")

        return self._fallback_rerank(query, chunks, top_k, primary_error)

    def _fallback_rerank(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        top_k: int,
        primary_error: Optional[_ProviderError],
    ) -> RerankResult:
        """Tenta o secundario ou devolve `skipped` com razao segura."""
        if not self.fallback.enabled:
            return RerankResult(list(chunks), BACKEND_SKIPPED, REASON_FALLBACK_DISABLED)
        if not self.fallback.api_key:
            return RerankResult(list(chunks), BACKEND_SKIPPED, REASON_FALLBACK_NO_CREDENTIAL)

        try:
            ranked = self.fallback.rerank(
                query=query,
                chunks=chunks,
                top_k=top_k,
            )
            return RerankResult(ranked, BACKEND_COHERE)
        except _ProviderError as exc:
            logger.warning(
                "Cohere indisponivel (%s); reranking pulado (primario: %s)",
                exc.code,
                primary_error.code if primary_error else "sem_credencial",
            )
            return RerankResult(list(chunks), BACKEND_SKIPPED, REASON_FALLBACK_FAILED)


_reranker: Optional[Reranker] = None


def get_reranker() -> Reranker:
    """
    Factory que retorna uma instancia singleton do reranker em cascata.

    Returns:
        `Reranker` configurado com a politica de retry do ZeroEntropy e o
        fallback Cohere (opt-in via `RERANK_FALLBACK_ENABLED`).
    """
    global _reranker
    if _reranker is None:
        _reranker = Reranker()
    return _reranker


def reset_reranker() -> None:
    """Limpa o singleton (uso em testes para reler o ambiente)."""
    global _reranker
    _reranker = None
