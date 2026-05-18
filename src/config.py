"""
Configuração centralizada para LLM e Embeddings do Legia GraphRAG.

Permite trocar provedores apenas alterando variáveis de ambiente,
sem precisar mexer no código.

Uso:
    from src.config import get_llm, get_embeddings

    llm = get_llm()           # LLM configurado pelo env
    embedder = get_embeddings()  # Embeddings configurado pelo env
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any


def _get_env(key: str, default: str | None = None) -> str | None:
    """Lê variável de ambiente, retorna None se não existir."""
    return os.getenv(key, default)


@dataclass
class LLMConfig:
    """Configuração do LLM via variáveis de ambiente."""

    provider: str = "openrouter"
    model_name: str = "qwen/qwen3.6-plus"
    temperature: float = 0.0
    api_key: str | None = None
    base_url: str | None = None
    max_tokens: int = 4096

    @classmethod
    def from_env(cls) -> "LLMConfig":
        """Cria config lendo do ambiente."""
        return cls(
            provider=_get_env("LLM_PROVIDER", "openrouter"),
            model_name=_get_env("LLM_MODEL_NAME", "qwen/qwen3.6-plus"),
            temperature=float(_get_env("LLM_TEMPERATURE", "0.0") or "0.0"),
            api_key=_get_env("LLM_API_KEY"),
            base_url=_get_env("LLM_BASE_URL"),
            max_tokens=int(_get_env("LLM_MAX_TOKENS", "4096") or "4096"),
        )


@dataclass
class EmbeddingsConfig:
    """Configuração de Embeddings via variáveis de ambiente."""

    provider: str = "ollama"
    model_name: str = "bge-m3:latest"
    base_url: str = "http://localhost:11434"
    api_key: str | None = None
    dimension: int = 1024
    batch_size: int = 50
    timeout: int = 60

    @classmethod
    def from_env(cls) -> "EmbeddingsConfig":
        """Cria config lendo do ambiente."""
        return cls(
            provider=_get_env("EMBED_PROVIDER", "ollama"),
            model_name=_get_env("EMBED_MODEL_NAME", "bge-m3:latest"),
            base_url=_get_env("EMBED_BASE_URL", "http://localhost:11434"),
            api_key=_get_env("EMBED_API_KEY"),
            dimension=int(_get_env("EMBED_DIMENSION", "1024") or "1024"),
            batch_size=int(_get_env("EMBED_BATCH_SIZE", "50") or "50"),
            timeout=int(_get_env("EMBED_TIMEOUT", "60") or "60"),
        )


# =============================================================================
# URLs padrão por provider
# =============================================================================

DEFAULT_BASE_URLS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "ollama": "http://localhost:11434",
}

DEFAULT_LLM_MODELS = {
    "openrouter": "qwen/qwen3.6-plus",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-sonnet-4-20250514",
    "ollama": "llama3.2:latest",
}

DEFAULT_EMBED_MODELS = {
    "ollama": "bge-m3:latest",
    "openrouter": "BAAI/bge-m3",
}


# =============================================================================
# Factories com cache
# =============================================================================


@lru_cache(maxsize=1)
def get_llm_config() -> LLMConfig:
    """Retorna configuração do LLM (cacheado) - lê do ambiente."""
    return LLMConfig.from_env()


@lru_cache(maxsize=1)
def get_embeddings_config() -> EmbeddingsConfig:
    """Retorna configuração de embeddings (cacheado) - lê do ambiente."""
    return EmbeddingsConfig.from_env()


@lru_cache(maxsize=1)
def get_llm(**override_kwargs: Any) -> Any:
    """Cria instância do LLM abstrato baseado na configuração.

    Args:
        **override_kwargs: Parâmetros que sobrescrevem a config do env.
                           Útil para testes ou casos especiais.

    Returns:
        Instância de BaseChatModel (LangChain-compatible).
    """
    config = get_llm_config()

    # Merge overrides
    provider = override_kwargs.pop("provider", config.provider)
    model_name = override_kwargs.pop("model_name", config.model_name)
    temperature = override_kwargs.pop("temperature", config.temperature)
    api_key = override_kwargs.pop("api_key", config.api_key)
    base_url = override_kwargs.pop("base_url", config.base_url)
    max_tokens = override_kwargs.pop("max_tokens", config.max_tokens)

    # Detecta API key do env se não especificada
    if api_key is None:
        if provider == "openrouter":
            api_key = os.getenv("OPENROUTER_API_KEY")
        elif provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY")
        elif provider == "anthropic":
            api_key = os.getenv("ANTHROPIC_API_KEY")

    # Detecta base_url se não especificada
    if base_url is None:
        base_url = DEFAULT_BASE_URLS.get(provider)

    # Importa o factory correto
    from src.llm_factory import LLMFactory

    return LLMFactory.create(
        provider=provider,
        model_name=model_name,
        temperature=temperature,
        api_key=api_key,
        base_url=base_url,
        max_tokens=max_tokens,
        **override_kwargs,
    )


@lru_cache(maxsize=1)
def get_embeddings(**override_kwargs: Any) -> Any:
    """Cria instância do Embeddings abstrato baseado na configuração.

    Args:
        **override_kwargs: Parâmetros que sobrescrevem a config do env.
                           Útil para testes ou casos especiais.

    Returns:
        Instância de BaseEmbeddings (LangChain-compatible).
    """
    config = get_embeddings_config()

    # Merge overrides
    provider = override_kwargs.pop("provider", config.provider)
    model_name = override_kwargs.pop("model_name", config.model_name)
    base_url = override_kwargs.pop("base_url", config.base_url)
    api_key = override_kwargs.pop("api_key", config.api_key)
    dimension = override_kwargs.pop("dimension", config.dimension)
    batch_size = override_kwargs.pop("batch_size", config.batch_size)
    timeout = override_kwargs.pop("timeout", config.timeout)

    # Detecta API key do env se não especificada
    if api_key is None and provider == "openrouter":
        api_key = os.getenv("OPENROUTER_API_KEY")

    # Importa o factory correto
    from src.embeddings_factory import EmbeddingsFactory

    return EmbeddingsFactory.create(
        provider=provider,
        model_name=model_name,
        base_url=base_url,
        api_key=api_key,
        dimension=dimension,
        batch_size=batch_size,
        timeout=timeout,
        **override_kwargs,
    )


def clear_caches() -> None:
    """Limpa todos os caches de LLM e Embeddings.

    Útil para reload de configuração em tempo de execução.
    """
    get_llm.cache_clear()
    get_embeddings.cache_clear()
    get_llm_config.cache_clear()
    get_embeddings_config.cache_clear()
