"""
Factory para criação de LLMs abstratos no Legia GraphRAG.

Suporta múltiplos provedores: OpenRouter, OpenAI, Anthropic, Ollama.
Trocar de provedor é só mudar a configuração, sem alterar o código.

Uso:
    from src.llm_factory import LLMFactory

    # OpenRouter (padrão)
    llm = LLMFactory.create(provider="openrouter", model_name="qwen/qwen3.6-plus")

    # OpenAI
    llm = LLMFactory.create(provider="openai", model_name="gpt-4o-mini")

    # Anthropic
    llm = LLMFactory.create(provider="anthropic", model_name="claude-3-5-sonnet-20241022")

    # Ollama (local)
    llm = LLMFactory.create(provider="ollama", model_name="llama3.2:latest")
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    pass


class LLMFactoryError(ValueError):
    """Erro específico do LLMFactory."""

    pass


# URLs padrão por provider
DEFAULT_BASE_URLS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
    "ollama": "http://localhost:11434",
}

# Modelos padrão por provider
DEFAULT_MODELS = {
    "openrouter": "qwen/qwen3.6-plus",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-sonnet-20241022",
    "ollama": "llama3.2:latest",
}


class LLMFactory:
    """Factory para criar instâncias de LLM.

    Usa neo4j_graphrag.llm internamente, que já suporta OpenRouter,
    OpenAI, Anthropic e Ollama nativamente.
    """

    # Registry de provedores -> classes do neo4j_graphrag.llm
    _PROVIDERS: dict[str, str] = {
        "openrouter": "OpenAILLM",
        "openai": "AzureOpenAILLM",  # Requer AZURE config ou usa OpenAILLM
        "anthropic": "AnthropicLLM",
        "ollama": "OllamaLLM",
    }

    @classmethod
    def create(
        cls,
        provider: str = "openrouter",
        model_name: str | None = None,
        temperature: float = 0.0,
        api_key: str | None = None,
        base_url: str | None = None,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> Any:
        """Cria uma instância de LLM baseada no provedor.

        Args:
            provider: Nome do provedor (openrouter, openai, anthropic, ollama).
            model_name: Nome do modelo. Se None, usa o default do provedor.
            temperature: Temperatura do modelo (0 = determinístico).
            api_key: API key do provedor.
            base_url: URL base da API. Se None, usa o default do provedor.
            max_tokens: Máximo de tokens na resposta.
            **kwargs: Parâmetros adicionais para o construtor do LLM.

        Returns:
            Instância de LLM (subclass de LLMInterface do neo4j_graphrag).

        Raises:
            LLMFactoryError: Se o provedor não for suportado ou a criação falhar.
        """
        # Normaliza nome do provedor
        provider = provider.lower().strip()

        if provider not in cls._PROVIDERS:
            raise LLMFactoryError(
                f"Provedor '{provider}' não suportado.\n"
                f"Provedores disponíveis: {list(cls._PROVIDERS.keys())}"
            )

        # Model name default
        if model_name is None:
            model_name = DEFAULT_MODELS.get(provider, "")

        # Base URL default
        if base_url is None:
            base_url = DEFAULT_BASE_URLS.get(provider)

        # Importa a classe correta do neo4j_graphrag.llm
        llm_class_name = cls._PROVIDERS[provider]
        try:
            from neo4j_graphrag import llm as neo4j_llm

            llm_class = getattr(neo4j_llm, llm_class_name)
        except (ImportError, AttributeError) as e:
            raise LLMFactoryError(
                f"Não foi possível carregar {llm_class_name} do neo4j_graphrag: {e}"
            ) from e

        # Prepara kwargs para o construtor específico
        init_kwargs = cls._build_init_kwargs(
            provider=provider,
            model_name=model_name,
            temperature=temperature,
            api_key=api_key,
            base_url=base_url,
            max_tokens=max_tokens,
            **kwargs,
        )

        try:
            return llm_class(**init_kwargs)
        except Exception as e:
            raise LLMFactoryError(
                f"Falha ao criar LLM {provider}/{model_name}: {e}"
            ) from e

    @classmethod
    def _build_init_kwargs(
        cls,
        provider: str,
        model_name: str,
        temperature: float,
        api_key: str | None,
        base_url: str | None,
        max_tokens: int,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Constrói kwargs específicos para cada provedor."""
        if provider == "openrouter":
            return {
                "model_name": model_name,
                "model_params": {"temperature": temperature, "max_tokens": max_tokens},
                "api_key": api_key,
                "base_url": base_url,
                **kwargs,
            }

        elif provider == "openai":
            return {
                "model_name": model_name,
                "model_params": {"temperature": temperature, "max_tokens": max_tokens},
                "api_key": api_key,
                **kwargs,
            }

        elif provider == "anthropic":
            return {
                "model_name": model_name,
                "model_params": {"temperature": temperature, "max_tokens": max_tokens},
                "api_key": api_key,
                **kwargs,
            }

        elif provider == "ollama":
            return {
                "model_name": model_name,
                "model_params": {"temperature": temperature},
                "base_url": base_url,
                **kwargs,
            }

        else:
            return {
                "model_name": model_name,
                "model_params": {"temperature": temperature},
                **kwargs,
            }

    @classmethod
    def supported_providers(cls) -> list[str]:
        """Retorna lista de provedores suportados."""
        return list(cls._PROVIDERS.keys())
