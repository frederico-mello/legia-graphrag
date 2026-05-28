"""
Reranker ZeroEntropy Zerank 2 para refinamento de resultados de busca.

O reranker é chamado após a recuperação inicial (vector + graph) para
reeordenar os candidatos usando um modelo cross-encoder que avalia
a relevância query-documento em conjunto.

Uso:
    from src.retrieval.reranker import ZeroEntropyReranker

    reranker = ZeroEntropyReranker(api_key="sk-ze-...")
    chunks = [...]  # Resultados da busca inicial
    reranked = reranker.rerank(query="pergunta", chunks=chunks, top_k=10)
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# Configurações do ZeroEntropy
# -----------------------------------------------------------------------------

ZEROENTROPY_API_URL = os.getenv("ZEROENTROPY_API_URL", "https://api.zeroentropy.dev")
ZEROENTROPY_API_KEY = os.getenv("ZEROENTROPY_API_KEY", "")
ZEROENTROPY_MODEL = os.getenv("ZEROENTROPY_RERANK_MODEL", "zerank-2")
ZEROENTROPY_LATENCY = os.getenv("ZEROENTROPY_RERANK_LATENCY", "fast")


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


def _call_rerank_api(
    api_url: str,
    headers: Dict[str, str],
    payload: Dict[str, Any],
    query: str,
    doc_count: int,
) -> Optional[Dict[str, Any]]:
    """Chama a API de reranking e retorna os dados JSON, ou None em caso de erro."""
    url = f"{api_url}/v1/models/rerank"
    try:
        logger.info(
            f"Reranking {doc_count} documentos com Zerank-2 "
            f"para query: '{query[:50]}...'"
        )
        response = requests.post(url, json=payload, headers=headers, timeout=60)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        logger.error("Timeout na requisição ao ZeroEntropy reranker")
    except requests.exceptions.ConnectionError:
        logger.exception("Erro de conexão com ZeroEntropy reranker")
    except requests.exceptions.HTTPError as e:
        logger.exception(
            f"Erro HTTP no reranker: {e.response.status_code} - {e.response.text}"
        )
    except requests.exceptions.RequestException:
        logger.exception("Erro na requisição ao ZeroEntropy reranker")
    except json.JSONDecodeError:
        logger.exception("Resposta inválida do ZeroEntropy reranker (JSON)")
    except Exception:
        logger.exception("Erro inesperado no reranker")
    return None


def _apply_rerank_scores(
    chunks: List[Dict[str, Any]],
    data: Dict[str, Any],
    chunk_map: List[int],
    top_k: int,
) -> List[Dict[str, Any]]:
    """Aplica scores de reranking aos chunks e retorna os top_k reordenados."""
    results = data.get("results", [])
    score_map = {}
    for item in results:
        idx = item.get("index")
        score = item.get("relevance_score", 0.0)
        if idx is not None and 0 <= idx < len(chunk_map):
            score_map[chunk_map[idx]] = score

    logger.info(
        f"Reranking concluído: {len(results)} resultados "
        f"(tokens: {data.get('total_tokens', 'N/A')}, "
        f"latência: {data.get('actual_latency_mode', '?')})"
    )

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


class ZeroEntropyReranker:
    """
    Cliente para o reranker ZeroEntropy Zerank 2.

    Realiza chamada REST ao endpoint /v1/models/rerank com o query
    e uma lista de documentos (textos dos chunks). Retorna os mesmos
    chunks reordenados por relevância, com o campo `rerank_score` adicionado.

    Attributes:
        api_url: URL base da API ZeroEntropy.
        api_key: Chave da API (Bearer token).
        model: Nome do modelo de reranking (default: zerank-2).
        latency: Modo de latência ('fast' ou 'slow').
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        model: str = "zerank-2",
        latency: str = "fast",
    ):
        """
        Inicializa o reranker.

        Args:
            api_key: Chave da API. Se None, usa ZEROENTROPY_API_KEY do env.
            api_url: URL base. Se None, usa ZEROENTROPY_API_URL do env.
            model: Nome do modelo de reranking.
            latency: Modo de latência ('fast' ou 'slow').
        """
        self.api_key = api_key or ZEROENTROPY_API_KEY
        self.api_url = api_url or ZEROENTROPY_API_URL
        self.model = model
        self.latency = latency

        if not self.api_key:
            logger.warning(
                "ZeroEntropyReranker inicializado sem API key. "
                "Chame configure() ou defina ZEROENTROPY_API_KEY no ambiente."
            )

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
        """
        Reordena chunks pelo reranker ZeroEntropy Zerank 2.

        Args:
            query: Texto da consulta original do usuário.
            chunks: Lista de dicts com campos 'texto' (ou 'content') e 'id'.
            top_k: Número máximo de resultados a retornar.

        Returns:
            Lista de chunks reordenados por `rerank_score` decrescente.
            Cada chunk recebe os campos:
            - `rerank_score`: score de relevância do reranker (0 a 1)
            - `rerank_rank`: posição após reranking (1-based)
            - `original_rank`: posição no array de entrada (1-based)

            Chunks que falham no reranking recebem `rerank_score=0.0`.
        """
        if not self.api_key:
            logger.error("API key não configurada, retornando chunks originais")
            return chunks

        if not chunks:
            return []

        documents, chunk_map = _extract_documents(chunks)
        if not documents:
            logger.warning("Nenhum documento válido para reranking")
            return chunks

        payload = {
            "model": self.model,
            "query": query,
            "documents": documents,
            "top_n": min(top_k, len(documents)),
            "latency": self.latency,
        }

        data = _call_rerank_api(
            self.api_url,
            self._build_headers(),
            payload,
            query,
            len(documents),
        )

        if data is None:
            return chunks

        return _apply_rerank_scores(chunks, data, chunk_map, top_k)

    def is_configured(self) -> bool:
        """Retorna True se o reranker tem API key configurada."""
        return bool(self.api_key)


_reranker: Optional[ZeroEntropyReranker] = None


def get_reranker() -> ZeroEntropyReranker:
    """
    Factory que retorna uma instância singleton do reranker.

    Returns:
        ZeroEntropyReranker configurado com credenciais do ambiente.
    """
    global _reranker
    if _reranker is None:
        _reranker = ZeroEntropyReranker()
    return _reranker
