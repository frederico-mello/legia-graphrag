"""
Factory para criação de Embeddings abstratos no Legia GraphRAG.

Suporta múltiplos provedores: Ollama, OpenRouter, Fake (para testes).
Trocar de provedor é só mudar a configuração, sem alterar o código.

Uso:
    from src.embeddings_factory import EmbeddingsFactory

    # Ollama (padrão - local, com cache LRU e ThreadPool)
    embedder = EmbeddingsFactory.create(provider="ollama", model_name="bge-m3:latest")

    # OpenRouter (cloud, com cache LRU e ThreadPool)
    embedder = EmbeddingsFactory.create(provider="openrouter", model_name="BAAI/bge-m3")

    # Fake (para testes, embeddings determinísticos)
    embedder = EmbeddingsFactory.create(provider="fake")
"""

from __future__ import annotations

from typing import Any


class EmbeddingsFactoryError(ValueError):
    """Erro específico do EmbeddingsFactory."""

    pass


class EmbeddingsFactory:
    """Factory para criar instâncias de Embeddings.

    Usa o OllamaEmbedder do src/embedder.py como backend primário,
    que já provê cache LRU, ThreadPoolExecutor e fallback
    automático Ollama -> OpenRouter.
    """

    @classmethod
    def create(
        cls,
        provider: str = "ollama",
        model_name: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        dimension: int = 1024,
        batch_size: int = 50,
        timeout: int = 60,
        **kwargs: Any,
    ) -> Any:
        """Cria uma instância de embeddings baseada no provedor.

        Args:
            provider: Nome do provedor (ollama, openrouter, fake).
            model_name: Nome do modelo. Se None, usa o default.
            base_url: URL base da API. Se None, usa o default.
            api_key: API key para provedores que exigem (OpenRouter).
            dimension: Dimensão esperada dos embeddings.
            batch_size: Tamanho do batch para embed_batch().
            timeout: Timeout em segundos para chamadas.
            **kwargs: Parâmetros adicionais.

        Returns:
            Instância com interface embed_query(text) e embed(texts).

        Raises:
            EmbeddingsFactoryError: Se o provedor não for suportado.
        """
        provider = provider.lower().strip()

        if provider in ("ollama", "openrouter"):
            # Usa o OllamaEmbedder otimizado do projeto
            # que já faz probe automático no __init__ e locka no provider
            try:
                from src.embedder import OllamaEmbedder

                init_kwargs: dict[str, Any] = {}
                if model_name:
                    init_kwargs["model_name"] = model_name
                if base_url:
                    init_kwargs["base_url"] = base_url
                if api_key:
                    init_kwargs["api_key"] = api_key
                init_kwargs.update(kwargs)

                return OllamaEmbedder(**init_kwargs)
            except ImportError as e:
                raise EmbeddingsFactoryError(f"src.embedder não disponível: {e}") from e

        elif provider == "fake":
            # Fake embedder para testes
            return _FakeEmbedder(dimension=dimension)

        else:
            raise EmbeddingsFactoryError(
                f"Provedor '{provider}' não suportado.\n"
                f"Provedores disponíveis: ollama, openrouter, fake"
            )

    @classmethod
    def supported_providers(cls) -> list[str]:
        """Retorna lista de provedores suportados."""
        return ["ollama", "openrouter", "fake"]


class _FakeEmbedder:
    """Embedder falso para testes.

    Gera embeddings determinísticos baseados no hash SHA256 do texto.
    Compatível com a interface esperada pelo neo4j_graphrag
    (métodos embed_query e embed).
    """

    def __init__(self, dimension: int = 1024):
        self._dimension = dimension

    def embed_query(self, text: str) -> list[float]:
        """Gera embedding determinístico para uma query."""
        return self.embed([text])[0]

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Gera embeddings determinísticos para uma lista de textos."""
        import hashlib

        embeddings = []
        for text in texts:
            h = hashlib.sha256(text.encode("utf-8")).digest()
            # Normaliza bytes para range [-1, 1]
            vec = []
            for i in range(self._dimension):
                byte_val = h[i % len(h)]
                normalized = (byte_val / 127.5) - 1.0
                vec.append(normalized)
            embeddings.append(vec)
        return embeddings
