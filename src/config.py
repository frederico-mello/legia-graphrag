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
from dataclasses import dataclass
from functools import lru_cache
from typing import Any


def _get_env(key: str, default: str = "") -> str:
    """Lê variável de ambiente. Retorna default se a variável não existir.

    Diferente de os.getenv, garante que variáveis definidas mas vazias
    também retornem default.
    """
    value = os.getenv(key)
    if value is None or value == "":
        return default
    return value


def _get_env_float(key: str, default: float) -> float:
    """Lê variável de ambiente como float. Retorna default em caso de erro."""
    raw = _get_env(key, "")
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _get_env_int(key: str, default: int) -> int:
    """Lê variável de ambiente como int. Retorna default em caso de erro."""
    raw = _get_env(key, "")
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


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
        defaults = cls()  # usa os defaults da dataclass
        return cls(
            provider=_get_env("LLM_PROVIDER", defaults.provider),
            model_name=_get_env("LLM_MODEL", defaults.model_name),
            temperature=_get_env_float("LLM_TEMPERATURE", defaults.temperature),
            api_key=_get_env("LLM_API_KEY", "") or None,
            base_url=_get_env("LLM_BASE_URL", "") or None,
            max_tokens=_get_env_int("LLM_MAX_TOKENS", defaults.max_tokens),
        )


def get_keyword_llm_config() -> LLMConfig:
    """Retorna configuração do LLM para geração de keywords.

    Lê KEYWORD_LLM_MODEL do env, com fallback para LLM_MODEL.
    Útil para usar um modelo mais barato/rápido apenas para keywords.
    """
    config = get_llm_config()
    keyword_model = _get_env("KEYWORD_LLM_MODEL", "")
    if keyword_model:
        return LLMConfig(
            provider=config.provider,
            model_name=keyword_model,
            temperature=config.temperature,
            api_key=config.api_key,
            base_url=config.base_url,
            max_tokens=config.max_tokens,
        )
    return config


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
        defaults = cls()  # usa os defaults da dataclass
        return cls(
            provider=_get_env("EMBED_PROVIDER", defaults.provider),
            model_name=_get_env("EMBED_MODEL_NAME", defaults.model_name),
            base_url=_get_env("EMBED_BASE_URL", defaults.base_url),
            api_key=_get_env("EMBED_API_KEY", "") or None,
            dimension=_get_env_int("EMBED_DIMENSION", defaults.dimension),
            batch_size=_get_env_int("EMBED_BATCH_SIZE", defaults.batch_size),
            timeout=_get_env_int("EMBED_TIMEOUT", defaults.timeout),
        )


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


@lru_cache(maxsize=8)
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
        elif provider == "inception":
            api_key = os.getenv("INCEPTION_API_KEY")
        elif provider == "maritaca":
            api_key = os.getenv("MARITACA_API_KEY")
        elif provider == "anthropic":
            api_key = os.getenv("ANTHROPIC_API_KEY")

    # Detecta base_url se não especificada
    if base_url is None:
        from src.llm_factory import DEFAULT_BASE_URLS as LLM_BASE_URLS

        base_url = LLM_BASE_URLS.get(provider)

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


@lru_cache(maxsize=8)
def get_keyword_llm(**override_kwargs: Any) -> Any:
    """Cria instância do LLM para geração de keywords.

    Usa KEYWORD_LLM_MODEL do env (ou fallback para LLM_MODEL).
    Modelo rápido/barato recomendado (ex: gemini-2.0-flash, qwen3.6-plus).

    Args:
        **override_kwargs: Parâmetros que sobrescrevem a config do env.

    Returns:
        Instância de BaseChatModel (LangChain-compatible).
    """
    keyword_config = get_keyword_llm_config()

    provider = override_kwargs.pop("provider", keyword_config.provider)
    model_name = override_kwargs.pop("model_name", keyword_config.model_name)
    temperature = override_kwargs.pop("temperature", keyword_config.temperature)
    api_key = override_kwargs.pop("api_key", keyword_config.api_key)
    base_url = override_kwargs.pop("base_url", keyword_config.base_url)
    max_tokens = override_kwargs.pop("max_tokens", keyword_config.max_tokens)

    if api_key is None and provider == "openrouter":
        api_key = os.getenv("OPENROUTER_API_KEY")

    if base_url is None:
        from src.llm_factory import DEFAULT_BASE_URLS as LLM_BASE_URLS

        base_url = LLM_BASE_URLS.get(provider)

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


@lru_cache(maxsize=8)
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
