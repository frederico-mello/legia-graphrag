"""
Factory para criação de Embeddings abstratos no Legia GraphRAG.

Suporta múltiplos provedores: Ollama, OpenRouter, Fake (para testes).
Trocar de provedor é só mudar a configuração, sem alterar o código.

Uso:
    from src.embeddings_factory import EmbeddingsFactory

    # Ollama (padrão - local)
    embedder = EmbeddingsFactory.create(provider="ollama", model_name="bge-m3:latest")

    # OpenRouter (cloud)
    embedder = EmbeddingsFactory.create(provider="openrouter", model_name="BAAI/bge-m3")

    # Fake (para testes)
    embedder = EmbeddingsFactory.create(provider="fake")
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from langchain.embeddings.base import BaseEmbeddings


class EmbeddingsFactoryError(ValueError):
    """Erro específico do EmbeddingsFactory."""

    pass


class EmbeddingsFactory:
    """Factory para criar instâncias de Embeddings abstratas.

    Cada provedor tem características específicas que são abstraídas
    pela interface comum do LangChain.
    """

    # Registry de provedores disponíveis
    PROVIDERS: dict[str, type] = {}

    @classmethod
    def register_provider(cls, name: str, embeddings_class: type) -> None:
        """Registra um novo provedor de embeddings.

        Args:
            name: Nome do provedor (ex: 'ollama', 'openrouter').
            embeddings_class: Classe de embeddings (subclass de BaseEmbeddings).
        """
        cls.PROVIDERS[name] = embeddings_class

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
    ) -> "BaseEmbeddings":
        """Cria uma instância de embeddings baseada no provedor.

        Args:
            provider: Nome do provedor (ollama, openrouter, fake).
            model_name: Nome do modelo. Se None, usa o default do provedor.
            base_url: URL base da API. Se None, usa o default do provedor.
            api_key: API key para provedores que exigem (OpenRouter).
            dimension: Dimensão esperada dos embeddings.
            batch_size: Tamanho do batch para embed_batch().
            timeout: Timeout em segundos para chamadas.
            **kwargs: Parâmetros adicionais para o construtor.

        Returns:
            Instância de BaseEmbeddings.

        Raises:
            EmbeddingsFactoryError: Se o provedor não for suportado ou a criação falhar.
        """
        # Normaliza nome do provedor
        provider = provider.lower().strip()

        # Detecta classe de embeddings
        embeddings_class = cls.PROVIDERS.get(provider)

        if embeddings_class is None:
            raise EmbeddingsFactoryError(
                f"Provedor '{provider}' não suportado.\n"
                f"Provedores disponíveis: {list(cls.PROVIDERS.keys())}\n"
                f"Registre um novo com EmbeddingsFactory.register_provider('{provider}', SuaClasse)"
            )

        # Prepara kwargs para o construtor específico
        init_kwargs = cls._build_init_kwargs(
            provider=provider,
            model_name=model_name,
            base_url=base_url,
            api_key=api_key,
            dimension=dimension,
            batch_size=batch_size,
            timeout=timeout,
            **kwargs,
        )

        try:
            return embeddings_class(**init_kwargs)
        except Exception as e:
            raise EmbeddingsFactoryError(
                f"Falha ao criar embedder {provider}/{model_name}: {e}"
            ) from e

    @classmethod
    def _build_init_kwargs(
        cls,
        provider: str,
        model_name: str | None,
        base_url: str | None,
        api_key: str | None,
        dimension: int,
        batch_size: int,
        timeout: int,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Constrói kwargs específicos para cada provedor."""
        if provider == "ollama":
            # LangChain OllamaEmbeddings
            return {
                "model": model_name or "bge-m3:latest",
                "base_url": base_url or "http://localhost:11434",
                **kwargs,
            }

        elif provider == "openrouter":
            # LangChain OpenAIEmbeddings (mesma API que OpenRouter usa)
            return {
                "model": model_name or "BAAI/bge-m3",
                "openai_api_key": api_key,
                "openai_api_base": f"{base_url}/embeddings" if base_url else None,
                "dimensions": dimension,
                **kwargs,
            }

        elif provider == "fake":
            # LangChain FakeEmbeddings (para testes)
            return {
                "model_name": model_name or "fake-embedder",
                "dimension": dimension,
                **kwargs,
            }

        else:
            # Provedor genérico - passa direto
            return {
                "model_name": model_name,
                "base_url": base_url,
                "api_key": api_key,
                **kwargs,
            }

    @classmethod
    def supported_providers(cls) -> list[str]:
        """Retorna lista de provedores suportados."""
        return list(cls.PROVIDERS.keys())


# =============================================================================
# Registro automático de provedores LangChain nativos
# =============================================================================


def _register_langchain_providers() -> None:
    """Registra provedores LangChain disponíveis."""
    try:
        from langchain.embeddings.ollama import OllamaEmbeddings

        EmbeddingsFactory.register_provider("ollama", OllamaEmbeddings)
    except ImportError:
        pass

    try:
        from langchain.embeddings.openai import OpenAIEmbeddings

        # OpenRouter usa a mesma API da OpenAI
        EmbeddingsFactory.register_provider("openrouter", OpenAIEmbeddings)
    except ImportError:
        pass

    try:
        from langchain.embeddings.fake import FakeEmbeddings

        EmbeddingsFactory.register_provider("fake", FakeEmbeddings)
    except ImportError:
        pass


# Registra ao importar
_register_langchain_providers()
