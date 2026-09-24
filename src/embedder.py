"""
Embedder canônico do projeto Legia GraphRAG.
Usa Ollama local com modelo bge-m3:latest como padrão,
com fallback automático para OpenRouter se Ollama estiver inacessível.

Estratégia de provider (OTIMIZADA):
    1. Verifica disponibilidade do Ollama UMA ÚNICA VEZ no startup
    2. Se Ollama responder, usa Ollama para TODA a execução
    3. Se Ollama NÃO responder, usa OpenRouter para TODO o processo
    4. NUNCA tenta Ollama novamente após falha no startup

Otimizações de performance:
    - LRU cache em memória (hash SHA256 do texto como key, limite 10.000 itens)
    - ThreadPoolExecutor (max 10 workers) para paralelizar chamadas de embedding
    - Sub-batches de 50 textos por worker para maximizar throughput
    - Verificação única de startup evita timeouts repetidos por batch

Compatibilidade:
    - OpenRouterEmbedder mantido como alias de OllamaEmbedder
    - Interface compatível com neo4j_graphrag (embed_query, embed)
    - Mapeamento automático de nomes de modelo OpenRouter -> Ollama

Reference: https://docs.ollama.com/api/embed
Reference: https://openrouter.ai/docs/api/api-reference/embeddings/create-embeddings
"""

import hashlib
import json
import logging
import os
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()

# Tenta importar Embedder do neo4j_graphrag para compatibilidade de tipos.
# Se nao disponivel, usa object como fallback (duck typing do Python resolve).
if TYPE_CHECKING:
    from neo4j_graphrag.embeddings import Embedder as _EmbedderBase
else:
    try:
        from neo4j_graphrag.embeddings import Embedder as _EmbedderBase
    except ImportError:
        _EmbedderBase = object  # type: ignore[assignment,no-redef]

logger = logging.getLogger(__name__)

# =============================================================================
# LRU Cache para embeddings (evita re-embeddar textos idênticos)
# =============================================================================


class _EmbeddingCache:
    """LRU cache thread-safe para embeddings, keyed by SHA256 hash do texto."""

    def __init__(self, max_size: int = 50000):
        self._max_size = max_size
        self._cache: Dict[str, List[float]] = {}
        self._access_order: List[str] = []  # Lista ordenada por uso (MRU no final)
        self._hits = 0
        self._misses = 0
        self._lock = threading.Lock()

    def _make_key(self, text: str) -> str:
        """Gera uma chave de cache baseada no hash SHA256 do texto."""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def get(self, text: str) -> Optional[List[float]]:
        """Retorna embedding do cache se existir, None caso contrário."""
        key = self._make_key(text)
        with self._lock:
            if key in self._cache:
                # Move para o final (MRU)
                self._access_order.remove(key)
                self._access_order.append(key)
                self._hits += 1
                return self._cache[key]
            self._misses += 1
            return None

    def put(self, text: str, embedding: List[float]) -> None:
        """Armazena um embedding no cache. Evicta o LRU se necessário."""
        key = self._make_key(text)
        with self._lock:
            if key in self._cache:
                self._access_order.remove(key)
            elif len(self._cache) >= self._max_size:
                # Evicta o menos recentemente usado (primeiro da lista)
                oldest_key = self._access_order.pop(0)
                del self._cache[oldest_key]
            self._cache[key] = embedding
            self._access_order.append(key)

    @property
    def stats(self) -> Dict[str, int]:
        """Retorna estatísticas do cache."""
        with self._lock:
            return {
                "size": len(self._cache),
                "max_size": self._max_size,
                "hits": self._hits,
                "misses": self._misses,
            }

    def clear(self) -> None:
        """Limpa o cache."""
        with self._lock:
            self._cache.clear()
            self._access_order.clear()
            self._hits = 0
            self._misses = 0


# =============================================================================
# Configuração do Ollama (provedor primário)
# =============================================================================


def _get_ollama_base_url() -> str:
    """Retorna OLLAMA_BASE_URL ou levanta erro se não configurada.

    Lazy: só valida quando o embedder é efetivamente instanciado,
    evitando crash no import do módulo.
    """
    url = os.getenv("OLLAMA_BASE_URL", "")
    if not url:
        raise RuntimeError(
            "OLLAMA_BASE_URL nao configurada. "
            "Defina no .env: OLLAMA_BASE_URL=http://localhost:11434"
        )
    return url


OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "bge-m3:latest")
OLLAMA_EMBED_DIMENSIONS = int(os.getenv("OLLAMA_EMBED_DIMENSIONS", "1024"))
# Limite de caracteres por chunk. O truncate=True da API ja protege contra
# overflow de tokens; este limite serve para cache key e reducao de payload.
# 7000 chars deixa margem para idiomas densos (ex.: CJK com ~1 token/char).
EMBED_MAX_CHARS = 7000

_JSON_CONTENT_TYPE = "application/json"

# =============================================================================
# Configuração do OpenRouter (fallback)
# =============================================================================

OPENROUTER_BASE_URL = os.getenv(
    "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
).rstrip("/")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_EMBED_MODEL = "baai/bge-m3"

# Timeout de 5 segundos para cada tentativa de embedding
EMBED_TIMEOUT = 5

# Configuração de paralelismo
MAX_EMBED_WORKERS = int(os.getenv("EMBED_MAX_WORKERS", "20"))
EMBED_SUB_BATCH_SIZE = int(os.getenv("EMBED_SUB_BATCH_SIZE", "100"))

# Mapeamento de nomes de modelo OpenRouter -> Ollama para compatibilidade
_MODEL_NAME_MAP = {
    "baai/bge-m3": OLLAMA_EMBED_MODEL,
    "baai/bge-m3:latest": OLLAMA_EMBED_MODEL,
    "openai/text-embedding-3-small": OLLAMA_EMBED_MODEL,
    "openai/text-embedding-3-large": OLLAMA_EMBED_MODEL,
}

# Cache global compartilhado entre todas as instâncias de OllamaEmbedder
_EMBED_CACHE_MAX_SIZE = int(os.getenv("EMBED_CACHE_MAX_SIZE", "50000"))
_global_embedding_cache = _EmbeddingCache(max_size=_EMBED_CACHE_MAX_SIZE)

_embedder_instance: Optional["OllamaEmbedder"] = None
_embedder_lock = threading.Lock()


def get_embedder(model_name: Optional[str] = None) -> "OllamaEmbedder":
    """Retorna singleton do OllamaEmbedder (ou OpenRouterEmbedder).

    O probe do Ollama acontece apenas na primeira chamada.
    Instâncias subsequentes retornam a mesma instância cacheada.
    Thread-safe.

    Args:
        model_name: Nome do modelo de embedding. Se None, usa EMBEDDING_MODEL do env
                    ou OllamaEmbedder default (bge-m3:latest).
    """
    global _embedder_instance
    if _embedder_instance is None:
        with _embedder_lock:
            if _embedder_instance is None:
                # Usa EMBEDDING_MODEL do env se disponível, caso contrário usa default da classe
                effective_model = model_name or os.getenv(
                    "EMBEDDING_MODEL", OLLAMA_EMBED_MODEL
                )
                _embedder_instance = OllamaEmbedder(model_name=effective_model)
    return _embedder_instance


# =============================================================================
# OllamaEmbedder com startup probe + cache + paralelismo
# =============================================================================


class OllamaEmbedder(_EmbedderBase):  # type: ignore[misc]
    """
    Embedder com verificação única de startup e lock de provider.

    Estratégia OTIMIZADA:
        1. No __init__, verifica Ollama UMA vez (timeout 5s)
        2. Se responder, locka em 'ollama' para toda a execução
        3. Se falhar, locka em 'openrouter' para toda a execução
        4. NUNCA tenta o outro provider após o lock

    Otimizações:
        - LRU cache global (hash SHA256, 10k itens)
        - ThreadPoolExecutor (10 workers) para batches grandes
        - Sub-batches de 50 textos por chamada de API

    Compatibilidade com neo4j_graphrag:
        - embed_query(text) -> List[float]
        - embed(texts) -> List[List[float]]

    Exemplo:
        embedder = OllamaEmbedder()
        embedding = embedder.embed_query("texto de exemplo")
    """

    def __init__(
        self,
        model_name: str = OLLAMA_EMBED_MODEL,
        api_key: Optional[str] = None,
        base_url: str | None = None,
        dimension: int = OLLAMA_EMBED_DIMENSIONS,
    ):
        """
        Inicializa o embedder com verificação única de startup.

        Args:
            model_name: Nome do modelo Ollama (ex: 'bge-m3:latest').
            api_key: Chave da API OpenRouter para fallback.
            base_url: URL base do servidor Ollama.
                      Se None, usa OLLAMA_BASE_URL do ambiente.
            dimension: Dimensão dos embeddings gerados (1024 para bge-m3).

        Raises:
            RuntimeError: Se OLLAMA_BASE_URL não estiver configurada.
        """
        self.base_url = (base_url or _get_ollama_base_url()).rstrip("/")
        self.model_name = _MODEL_NAME_MAP.get(model_name.lower(), model_name)
        self._dimension = dimension
        self._embed_url = f"{self.base_url}/api/embed"

        # Configuração OpenRouter para fallback
        self._openrouter_url = f"{OPENROUTER_BASE_URL}/embeddings"
        self._openrouter_api_key = api_key or OPENROUTER_API_KEY
        self._openrouter_model = OPENROUTER_EMBED_MODEL

        # Provider lock: definido UMA vez no startup, nunca mais alterado
        self._locked_provider: Optional[str] = None
        self._last_provider: Optional[str] = None

        # =====================================================================
        # Verificação ÚNICA de startup: Ollama disponível?
        # =====================================================================
        logger.info(
            "🔍 Verificando disponibilidade do Ollama em %s (timeout=%ds)...",
            self.base_url,
            EMBED_TIMEOUT,
        )

        if self._probe_ollama():
            self._locked_provider = "ollama"
            logger.info("✅ Ollama respondendo! Usando Ollama para toda a execução.")
            print(
                f"🦙 OllamaEmbedder: provider LOCKED = ollama ({self.model_name}, {dimension}d)"
            )
        elif self._openrouter_api_key:
            self._locked_provider = "openrouter"
            logger.warning(
                "⚠️  Ollama indisponível. Lockando em OpenRouter para toda a execução."
            )
            print(
                f"🔄 OllamaEmbedder: provider LOCKED = openrouter ({self._openrouter_model}, {dimension}d)"
            )
        else:
            raise RuntimeError(
                "❌ Ollama indisponível e OPENROUTER_API_KEY não configurada. "
                "Nenhum provedor de embedding disponível."
            )

        print(
            f"📊 Cache de embeddings: até {_global_embedding_cache._max_size} itens "
            f"| Workers: {MAX_EMBED_WORKERS} | Sub-batch: {EMBED_SUB_BATCH_SIZE}"
        )

    def _probe_ollama(self) -> bool:
        """
        Verifica se o Ollama está respondendo com uma chamada mínima.

        Returns:
            True se Ollama respondeu com sucesso, False caso contrário.
        """
        try:
            payload = json.dumps(
                {
                    "model": self.model_name,
                    "input": ["test"],
                    "truncate": True,
                }
            ).encode("utf-8")

            req = urllib.request.Request(
                self._embed_url,
                data=payload,
                headers={"Content-Type": _JSON_CONTENT_TYPE},
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=EMBED_TIMEOUT) as response:
                data = json.loads(response.read().decode("utf-8"))
                embeddings = data.get("embeddings", [])
                if embeddings and len(embeddings) > 0:
                    return True
                return False
        except Exception as e:
            logger.warning("Ollama probe falhou: %s", _format_error(e))
            return False

    @property
    def last_provider(self) -> Optional[str]:
        """Retorna o último provedor utilizado: 'ollama' ou 'openrouter'."""
        return self._last_provider

    @property
    def dimension(self) -> int:
        """Retorna as dimensões do embedding."""
        return self._dimension

    @property
    def cache_stats(self) -> Dict[str, int]:
        """Retorna estatísticas do cache global de embeddings."""
        return _global_embedding_cache.stats

    def embed_single(self, text: str) -> List[float]:
        """
        Gera embedding para um único texto.

        Args:
            text: Texto para gerar embedding.

        Returns:
            Lista de floats representando o embedding.

        Raises:
            RuntimeError: Se o provider falhar ou não conseguir gerar embedding.
        """
        embeddings = self.embed_batch([text])
        if not embeddings or embeddings[0] is None:
            raise RuntimeError(
                f"embed_single falhou para texto: provider={self._locked_provider}"
            )
        return embeddings[0]

    def _lookup_cache(
        self, texts: List[str]
    ) -> Tuple[List[Optional[List[float]]], List[int], List[str]]:
        """Consulta o cache LRU para cada texto.

        Returns:
            Tupla (cached_results, uncached_indices, uncached_texts).
        """
        cached_results: List[Optional[List[float]]] = [None] * len(texts)
        uncached_indices: List[int] = []
        uncached_texts: List[str] = []

        for i, text in enumerate(texts):
            cleaned = self._clean_text(text)
            cached = _global_embedding_cache.get(cleaned)
            if cached is not None:
                cached_results[i] = cached
            else:
                uncached_indices.append(i)
                uncached_texts.append(cleaned)

        return cached_results, uncached_indices, uncached_texts

    @staticmethod
    def _split_sub_batches(
        texts: List[str],
    ) -> List[Tuple[int, List[str]]]:
        """Divide lista de textos em sub-batches para processamento."""
        sub_batches: List[Tuple[int, List[str]]] = []
        for start in range(0, len(texts), EMBED_SUB_BATCH_SIZE):
            end = min(start + EMBED_SUB_BATCH_SIZE, len(texts))
            sub_batches.append((start, texts[start:end]))
        return sub_batches

    def _process_single_batch(
        self,
        batch_texts: List[str],
        embed_func,
        results: List[Optional[List[float]]],
    ) -> None:
        """Processa um unico sub-batch diretamente (sem threads)."""
        batch_results = embed_func(batch_texts)
        for j, emb in enumerate(batch_results):
            results[j] = emb

    def _process_parallel_batches(
        self,
        sub_batches: List[Tuple[int, List[str]]],
        embed_func,
        results: List[Optional[List[float]]],
    ) -> None:
        """Processa multiplos sub-batches em paralelo com ThreadPoolExecutor."""
        workers = min(MAX_EMBED_WORKERS, len(sub_batches))
        logger.debug(
            "⚡ Paralelizando %d sub-batches com %d workers...",
            len(sub_batches),
            workers,
        )

        offset_to_size = {off: len(txts) for off, txts in sub_batches}

        with ThreadPoolExecutor(max_workers=workers) as executor:
            future_to_offset: Dict = {}
            for offset, batch_texts in sub_batches:
                future = executor.submit(embed_func, batch_texts)
                future_to_offset[future] = offset

            for future in as_completed(future_to_offset):
                offset = future_to_offset[future]
                try:
                    batch_results = future.result()
                    for j, emb in enumerate(batch_results):
                        results[offset + j] = emb
                except Exception as e:
                    logger.exception(
                        "❌ Sub-batch offset=%d falhou: %s",
                        offset,
                        _format_error(e),
                    )
                    batch_len = offset_to_size.get(offset, EMBED_SUB_BATCH_SIZE)
                    for j in range(batch_len):
                        results[offset + j] = None

    def _process_uncached(
        self,
        uncached_texts: List[str],
    ) -> List[Optional[List[float]]]:
        """Processa textos nao-cacheados via provider lockado.

        Returns:
            Lista de embeddings (pode conter None para falhas).
        """
        embed_func = (
            self._embed_via_ollama
            if self._locked_provider == "ollama"
            else self._embed_via_openrouter
        )

        sub_batches = self._split_sub_batches(uncached_texts)
        logger.debug(
            "🔄 %d texto(s) não-cacheados → %d sub-batch(es) de até %d textos",
            len(uncached_texts),
            len(sub_batches),
            EMBED_SUB_BATCH_SIZE,
        )

        results: List[Optional[List[float]]] = [None] * len(uncached_texts)

        if len(sub_batches) == 1:
            _, batch_texts = sub_batches[0]
            try:
                self._process_single_batch(batch_texts, embed_func, results)
            except Exception as e:
                logger.exception(
                    "❌ Falha no provider '%s': %s",
                    self._locked_provider,
                    _format_error(e),
                )
                raise RuntimeError(
                    f"Provider lockado '{self._locked_provider}' "
                    f"falhou: {_format_error(e)}"
                ) from e
        else:
            self._process_parallel_batches(sub_batches, embed_func, results)

        return results

    @staticmethod
    def _merge_and_cache(
        cached_results: List[Optional[List[float]]],
        uncached_indices: List[int],
        uncached_embeddings: List[Optional[List[float]]],
        uncached_texts: List[str],
    ) -> List[Optional[List[float]]]:
        """Armazena no cache e monta resultado final."""
        for i, idx in enumerate(uncached_indices):
            emb = uncached_embeddings[i]
            if emb is not None:
                _global_embedding_cache.put(uncached_texts[i], emb)
            cached_results[idx] = emb
        return cached_results

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Gera embeddings para uma lista de textos usando o provider lockado.

        Estratégia OTIMIZADA:
            1. Consulta cache LRU para cada texto (hash SHA256)
            2. Para textos não cacheados, divide em sub-batches de 50
            3. Processa sub-batches em paralelo via ThreadPoolExecutor (max 10 workers)
            4. Armazena resultados no cache
            5. Retorna lista completa na ordem original

        Args:
            texts: Lista de textos para gerar embeddings.

        Returns:
            Lista de embeddings (cada embedding é uma lista de floats).

        Raises:
            RuntimeError: Se o provider lockado falhar.
        """
        if not texts:
            return []

        cached_results, uncached_indices, uncached_texts = self._lookup_cache(texts)

        if not uncached_texts:
            logger.debug(
                "🎯 Cache hit 100%%: %d/%d embeddings do cache",
                len(texts),
                len(texts),
            )
            return cached_results  # type: ignore[return-value]

        cache_hit_rate = (len(texts) - len(uncached_texts)) / len(texts) * 100
        logger.debug(
            "📊 Cache: %d hits, %d misses (%.1f%% hit rate)",
            len(texts) - len(uncached_texts),
            len(uncached_texts),
            cache_hit_rate,
        )

        uncached_embeddings = self._process_uncached(uncached_texts)

        results = self._merge_and_cache(
            cached_results, uncached_indices, uncached_embeddings, uncached_texts
        )

        self._last_provider = self._locked_provider
        return results  # type: ignore[return-value]

    @staticmethod
    def _clean_text(text: str) -> str:
        """Normaliza e trunca texto para embedding/cache."""
        if not text or not isinstance(text, str):
            return " "
        if len(text) > EMBED_MAX_CHARS:
            return text[:EMBED_MAX_CHARS]
        return text

    def _embed_via_ollama(self, texts: List[str]) -> List[List[float]]:
        """
        Gera embeddings via API do Ollama.

        Args:
            texts: Lista de textos limpos e truncados.

        Returns:
            Lista de embeddings.

        Raises:
            urllib.error.URLError: Se a API estiver indisponível.
        """
        payload = json.dumps(
            {
                "model": self.model_name,
                "input": texts,
                "truncate": True,
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            self._embed_url,
            data=payload,
            headers={"Content-Type": _JSON_CONTENT_TYPE},
            method="POST",
        )

        logger.debug(
            "🦙 Embedding via Ollama: %d texto(s), model=%s",
            len(texts),
            self.model_name,
        )

        with urllib.request.urlopen(
            req, timeout=max(EMBED_TIMEOUT, len(texts) * 0.5)
        ) as response:
            data = json.loads(response.read().decode("utf-8"))
            embeddings = data.get("embeddings", [])
            if len(embeddings) != len(texts):
                raise RuntimeError(
                    f"Ollama retornou {len(embeddings)} embeddings para {len(texts)} textos"
                )
            logger.debug("✅ Ollama: %d embedding(s) gerados", len(embeddings))
            return embeddings

    def _embed_via_openrouter(self, texts: List[str]) -> List[List[float]]:
        """
        Gera embeddings via API do OpenRouter.

        Args:
            texts: Lista de textos limpos e truncados.

        Returns:
            Lista de embeddings.

        Raises:
            RuntimeError: Se OPENROUTER_API_KEY não estiver configurada.
        """
        if not self._openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY nao configurada.")

        payload = json.dumps(
            {
                "model": self._openrouter_model,
                "input": texts,
                "encoding_format": "float",
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            self._openrouter_url,
            data=payload,
            headers={
                "Content-Type": _JSON_CONTENT_TYPE,
                "Authorization": f"Bearer {self._openrouter_api_key}",
            },
            method="POST",
        )

        logger.debug(
            "🔄 Embedding via OpenRouter: %d texto(s), model=%s",
            len(texts),
            self._openrouter_model,
        )

        with urllib.request.urlopen(
            req, timeout=max(EMBED_TIMEOUT, len(texts) * 0.5)
        ) as response:
            data = json.loads(response.read().decode("utf-8"))
            raw_embeddings = data.get("data", [])
            raw_embeddings.sort(key=lambda x: x.get("index", 0))
            embeddings = [item["embedding"] for item in raw_embeddings]
            if len(embeddings) != len(texts):
                raise RuntimeError(
                    f"OpenRouter retornou {len(embeddings)} embeddings para {len(texts)} textos"
                )
            logger.debug("✅ OpenRouter: %d embedding(s) gerados", len(embeddings))
            return embeddings

    def embed_query(self, text: str) -> List[float]:
        """
        Gera embedding para um texto de consulta (query).

        Método necessário para compatibilidade com o VectorRetriever
        do neo4j_graphrag, que espera um método 'embed_query'.

        Args:
            text: Texto de consulta para embedar.

        Returns:
            Embedding (lista de floats).
        """
        return self.embed_single(text)

    def embed(self, texts: List[str]) -> List[List[float]]:
        """
        Gera embeddings para uma lista de textos.

        Método exigido pela interface Embedder do neo4j_graphrag.

        Args:
            texts: Lista de textos.

        Returns:
            Lista de embeddings.
        """
        return self.embed_batch(texts)


# =============================================================================
# Adapter para a interface Embedder do pacote neo4j-graphrag 1.19.x
# =============================================================================


class PackageEmbedderAdapter:
    """Adapter fino que expoe um embedder do projeto para o pacote oficial.

    O `HybridCypherRetriever` do neo4j-graphrag 1.19.x espera um embedder com
    `embed_query(text) -> list[float]` (e opcionalmente `embed(texts)`). Este
    adapter delega ao embedder de baixo (OllamaEmbedder via `get_embedder`) e
    garante o contrato do pacote sem fallback silencioso: qualquer falha do
    provider propaga erro explícito (spec hybrid-retrieval), preservando 1024d
    (bge-m3) e vetores numericamente identicos ao caminho atual.

    Referencia: https://neo4j.com/docs/neo4j-graphrag-python/current/embeddings/
    """

    def __init__(self, embedder):
        self._embedder = embedder

    @property
    def embedder(self):
        """Embedder de baixo (caminho atual do projeto)."""
        return self._embedder

    def embed_query(self, text: str) -> List[float]:
        """Gera embedding de uma query, delegando ao embedder de baixo.

        Raises:
            RuntimeError: Se o provider falhar ou retornar vetor vazio
                (sem fallback silencioso para outro modelo).
        """
        try:
            vector = self._embedder.embed_query(text)
        except Exception as exc:
            raise RuntimeError(
                f"PackageEmbedderAdapter falhou ao embedar query: {_format_error(exc)}"
            ) from exc
        if not vector:
            raise RuntimeError(
                "PackageEmbedderAdapter: embed_query retornou vetor vazio; "
                "sem fallback silencioso para outro modelo."
            )
        return vector

    def embed(self, texts: List[str]) -> List[List[float]]:
        """Gera embeddings de uma lista de textos (interface do pacote)."""
        try:
            return self._embedder.embed(texts)
        except Exception as exc:
            raise RuntimeError(
                f"PackageEmbedderAdapter falhou ao embedar textos: {_format_error(exc)}"
            ) from exc

    def __repr__(self) -> str:
        return f"PackageEmbedderAdapter({type(self._embedder).__name__})"


# =============================================================================
# Função auxiliar
# =============================================================================


def _format_error(exc: Exception) -> str:
    """Formata uma exceção para logging, extraindo a mensagem relevante."""
    return str(exc) or exc.__class__.__name__


# =============================================================================
# Alias para compatibilidade com código existente
# =============================================================================

# OpenRouterEmbedder mantido como alias para não quebrar imports existentes
OpenRouterEmbedder = OllamaEmbedder
