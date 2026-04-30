"""
Embedder canônico do projeto Legia GraphRAG.
Usa Ollama local com modelo bge-m3:latest como padrão.

Redireciona TODAS as chamadas de embedding para o Ollama local.
Substitui o antigo openrouter_embedder.py.

Compatibilidade:
    - OpenRouterEmbedder mantido como alias de OllamaEmbedder
    - Interface compatível com neo4j_graphrag (embed_query, embed)
    - Mapeamento automático de nomes de modelo OpenRouter -> Ollama

Reference: https://docs.ollama.com/api/embed
"""

import json
import logging
import os
import urllib.error
import urllib.request
from typing import List, Optional, TYPE_CHECKING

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
# Configuração padrão do Ollama
# =============================================================================

_OLLAMA_URL = os.getenv("OLLAMA_BASE_URL")
if not _OLLAMA_URL:
    raise RuntimeError(
        "OLLAMA_BASE_URL nao configurada. "
        "Defina no .env: OLLAMA_BASE_URL=http://localhost:11434"
    )
OLLAMA_BASE_URL = _OLLAMA_URL
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "bge-m3:latest")
OLLAMA_EMBED_DIMENSIONS = 1024  # bge-m3 produz embeddings de 1024 dimensões
EMBED_MAX_CHARS = 8000  # Limite seguro de caracteres por chunk para o Ollama

# Mapeamento de nomes de modelo OpenRouter -> Ollama para compatibilidade
_MODEL_NAME_MAP = {
    "baai/bge-m3": "bge-m3:latest",
    "baai/bge-m3:latest": "bge-m3:latest",
    "openai/text-embedding-3-small": "bge-m3:latest",
    "openai/text-embedding-3-large": "bge-m3:latest",
}


class OllamaEmbedder(_EmbedderBase):  # type: ignore[misc]
    """
    Embedder que usa a API de embeddings do Ollama.

    Usa o endpoint /api/embed do Ollama com o modelo bge-m3:latest.
    Os embeddings gerados têm 1024 dimensões e são L2-normalizados.

    Compatibilidade com neo4j_graphrag:
        - embed_query(text) -> List[float]
        - embed(texts) -> List[List[float]]

    Exemplo:
        embedder = OllamaEmbedder()
        # ou com nome de modelo OpenRouter (mapeado automaticamente):
        embedder = OllamaEmbedder(model_name="BAAI/bge-m3")
        embedding = embedder.embed_query("texto de exemplo")
    """

    def __init__(
        self,
        model_name: str = OLLAMA_EMBED_MODEL,
        api_key: Optional[str] = None,
        base_url: str = OLLAMA_BASE_URL,
        dimension: int = OLLAMA_EMBED_DIMENSIONS,
    ):
        """
        Inicializa o embedder Ollama.

        Args:
            model_name: Nome do modelo Ollama (ex: 'bge-m3:latest').
                        Nomes do OpenRouter como 'BAAI/bge-m3' são mapeados
                        automaticamente para o equivalente Ollama.
            api_key: Ignorado. Mantido para compatibilidade com a API antiga
                     do OpenRouter. Ollama não requer API key.
            base_url: URL base do servidor Ollama.
            dimension: Dimensão dos embeddings gerados (1024 para bge-m3).
        """
        self.base_url = base_url.rstrip("/")
        # Mapeia nomes de modelo conhecidos do OpenRouter para Ollama
        self.model_name = _MODEL_NAME_MAP.get(model_name.lower(), model_name)
        self._dimension = dimension
        self._embed_url = f"{self.base_url}/api/embed"

        logger.info(
            "OllamaEmbedder configurado: model=%s, dimensions=%d, server=%s",
            self.model_name, dimension, base_url,
        )
        print(f"\U0001f9e0 OllamaEmbedder configurado: "
              f"model={self.model_name}, dimensions={dimension}, server={base_url}")

    @property
    def dimension(self) -> int:
        """Retorna as dimensões do embedding."""
        return self._dimension

    def embed_single(self, text: str) -> List[float]:
        """
        Gera embedding para um único texto.

        Args:
            text: Texto para gerar embedding.

        Returns:
            Lista de floats representando o embedding.
        """
        embeddings = self.embed_batch([text])
        return embeddings[0] if embeddings else []

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Gera embeddings para uma lista de textos em uma única chamada à API.

        Args:
            texts: Lista de textos para gerar embeddings.

        Returns:
            Lista de embeddings (cada embedding é uma lista de floats).

        Raises:
            urllib.error.URLError: Se a API do Ollama estiver indisponível.
            json.JSONDecodeError: Se a resposta do Ollama for inválida.
        """
        if not texts:
            return []

        # Trunca textos muito longos para evitar erros na API
        cleaned_texts = []
        for text in texts:
            if not text or not isinstance(text, str):
                cleaned_texts.append(" ")
            elif len(text) > EMBED_MAX_CHARS:
                cleaned_texts.append(text[:EMBED_MAX_CHARS])
            else:
                cleaned_texts.append(text)

        payload = json.dumps({
            "model": self.model_name,
            "input": cleaned_texts,
            "truncate": True,
        }).encode("utf-8")

        req = urllib.request.Request(
            self._embed_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                data = json.loads(response.read().decode("utf-8"))
                embeddings = data.get("embeddings", [])
                return embeddings
        except urllib.error.URLError as e:
            logger.error("Erro ao chamar Ollama embed API: %s", e)
            raise
        except json.JSONDecodeError as e:
            logger.error("Erro ao decodificar resposta do Ollama: %s", e)
            raise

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
# Alias para compatibilidade com código existente
# =============================================================================

# OpenRouterEmbedder mantido como alias para não quebrar imports existentes
OpenRouterEmbedder = OllamaEmbedder
