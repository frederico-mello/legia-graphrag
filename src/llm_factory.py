"""Factory para criação de LLMs abstratos no Legia GraphRAG.

Suporta múltiplos provedores: OpenRouter, OpenAI, Anthropic, Ollama.
Trocar de provedor é só mudar a configuração, sem alterar o código.

Uso:
    from src.llm_factory import LLMFactory

    # OpenRouter
    llm = LLMFactory.create(provider="openrouter")

    # OpenAI
    llm = LLMFactory.create(provider="openai")

    # Anthropic
    llm = LLMFactory.create(provider="anthropic")

    # Ollama (local)
    llm = LLMFactory.create(provider="ollama")
"""

from __future__ import annotations

from typing import Any


class LLMFactoryError(ValueError):
    """Erro específico do LLMFactory."""

    pass


# URLs padrão por provider (fallback apenas se não houver no .env)
DEFAULT_BASE_URLS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "inception": "https://api.inceptionlabs.ai/v1",
    "maritaca": "https://chat.maritaca.ai/api/v1",
    "anthropic": "https://api.anthropic.com",
    "ollama": "http://localhost:11434",
}


def _get_env(key: str, default: str = "") -> str:
    """Lê variável do ambiente, retorna default se não existir."""
    import os

    return os.environ.get(key, default)


class DirectLLM:
    """Minimal LLM wrapper for direct OpenAI-compatible API calls.

    Bypasses neo4j_graphrag's OpenAILLM which is incompatible with
    newer OpenAI SDK versions (> 2.20). Used for providers like
    Inception that expose an OpenAI-compatible endpoint.
    """

    def __init__(
        self,
        model_name: str = "mercury-2",
        api_key: str | None = None,
        base_url: str | None = None,
        **kwargs: Any,
    ):
        from openai import OpenAI

        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model_name

    def invoke(self, messages: Any) -> Any:
        """LangChain-compatible invoke (sync)."""
        from openai.types.chat import ChatCompletionMessage

        msgs = self._to_messages(messages)

        resp = self.client.chat.completions.create(
            model=self.model,
            messages=msgs,
            temperature=0.0,
            max_tokens=4096,
        )
        choice = resp.choices[0]
        msg = choice.message
        return ChatCompletionMessage(
            role=msg.role, content=msg.content
        )

    async def ainvoke(self, messages: Any) -> Any:
        """LangChain-compatible invoke (async)."""
        from openai.types.chat import ChatCompletionMessage
        import asyncio

        msgs = self._to_messages(messages)

        resp = await asyncio.to_thread(
            self.client.chat.completions.create,
            model=self.model,
            messages=msgs,
            temperature=0.0,
            max_tokens=4096,
        )
        choice = resp.choices[0]
        msg = choice.message
        return ChatCompletionMessage(
            role=msg.role, content=msg.content
        )

    def _to_messages(self, messages: Any) -> list[dict]:
        """Converts various message formats to OpenAI-format dict list."""
        if isinstance(messages, str):
            return [{"role": "user", "content": messages}]
        elif isinstance(messages, list):
            return [
                (
                    {"role": m.type, "content": m.content}
                    if hasattr(m, "type")
                    else m
                )
                for m in messages
            ]
        else:
            return [{"role": "user", "content": str(messages)}]

class LLMFactory:
    """Factory para criar instâncias de LLM.

    Usa neo4j_graphrag.llm internamente, que já suporta OpenRouter,
    OpenAI, Anthropic e Ollama nativamente.
    """

    # Registry de provedores -> classes do neo4j_graphrag.llm
    _PROVIDERS: dict[str, str] = {
        "openrouter": "OpenAILLM",
        "openai": "OpenAILLM",
        "inception": "DirectLLM",
        "maritaca": "DirectLLM",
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
            model_name: Nome do modelo. Se None, lê LLM_MODEL do .env.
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

        # Lê config do .env
        if model_name is None:
            model_name = _get_env("LLM_MODEL")

        if not model_name:
            raise LLMFactoryError(
                f"Modelo não especificado para provedor '{provider}'."
                f" Defina LLM_MODEL no .env."
            )

        # Base URL default
        if base_url is None:
            env_base_url_key = f"{provider.upper()}_BASE_URL"
            base_url = _get_env(env_base_url_key) or DEFAULT_BASE_URLS.get(provider)

        # Importa a classe correta do neo4j_graphrag.llm ou local
        llm_class_name = cls._PROVIDERS[provider]
        if llm_class_name == "DirectLLM":
            # DirectLLM é definida localmente, não no neo4j_graphrag
            llm_class = DirectLLM
        else:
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
                "base_url": base_url,
                **kwargs,
            }

        elif provider == "inception":
            return {
                "model_name": model_name,
                "model_params": {"temperature": temperature, "max_tokens": max_tokens},
                "api_key": api_key,
                "base_url": base_url,
                "rate_limit_handler": None,
                **kwargs,
            }

        elif provider == "maritaca":
            return {
                "model_name": model_name,
                "model_params": {"temperature": temperature, "max_tokens": max_tokens},
                "api_key": api_key,
                "base_url": base_url,
                "rate_limit_handler": None,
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
