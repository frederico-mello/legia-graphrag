"""Testes para o LLMFactory — registro e criação de provedores."""

import os
import unittest
from unittest.mock import patch, MagicMock
from src.llm_factory import LLMFactory, DEFAULT_BASE_URLS


class TestLLMFactoryProviders(unittest.TestCase):
    """Valida o registro de provedores no LLMFactory."""

    def test_supported_providers_inclui_inception(self):
        """LLMFactory deve listar 'inception' como provedor suportado."""
        providers = LLMFactory.supported_providers()
        self.assertIn(
            "inception",
            providers,
            f"'inception' nao encontrado em supported_providers(): {providers}",
        )

    def test_default_base_url_inception(self):
        """DEFAULT_BASE_URLS deve conter a URL da API Inception."""
        self.assertIn(
            "inception",
            DEFAULT_BASE_URLS,
            "DEFAULT_BASE_URLS deve conter 'inception'",
        )
        self.assertEqual(
            DEFAULT_BASE_URLS["inception"],
            "https://api.inceptionlabs.ai/v1",
        )

    def test_supported_providers_inclui_maritaca(self):
        """LLMFactory deve listar 'maritaca' como provedor suportado."""
        providers = LLMFactory.supported_providers()
        self.assertIn(
            "maritaca",
            providers,
            f"'maritaca' nao encontrado em supported_providers(): {providers}",
        )

    def test_default_base_url_maritaca(self):
        """DEFAULT_BASE_URLS deve conter a URL da API Maritaca."""
        self.assertIn(
            "maritaca",
            DEFAULT_BASE_URLS,
            "DEFAULT_BASE_URLS deve conter 'maritaca'",
        )
        self.assertEqual(
            DEFAULT_BASE_URLS["maritaca"],
            "https://chat.maritaca.ai/api/v1",
        )


class TestLLMFactoryBuildInitKwargs(unittest.TestCase):
    """Valida _build_init_kwargs diretamente (sem instanciar LLM real)."""

    def test_inception_kwargs_possui_chaves_essenciais(self):
        """_build_init_kwargs para inception deve conter model_name, api_key, base_url e model_params."""
        kwargs = LLMFactory._build_init_kwargs(
            provider="inception",
            model_name="mercury-2",
            temperature=0.0,
            api_key="test-key",
            base_url="https://api.inceptionlabs.ai/v1",
            max_tokens=4096,
        )
        self.assertIn("model_name", kwargs)
        self.assertIn("api_key", kwargs)
        self.assertIn("base_url", kwargs)
        self.assertIn("model_params", kwargs)
        self.assertEqual(kwargs["model_name"], "mercury-2")
        self.assertEqual(kwargs["api_key"], "test-key")
        self.assertEqual(kwargs["base_url"], "https://api.inceptionlabs.ai/v1")
        self.assertEqual(
            kwargs["model_params"], {"temperature": 0.0, "max_tokens": 4096}
        )

    def test_inception_vs_openrouter_kwargs_nucleo_comum(self):
        """Inception e openrouter compartilham o nucleo de kwargs.

        Inception (DirectLLM) carrega ainda a chave extra `rate_limit_handler`,
        slot reservado aos provedores de API compativel — diferenca intencional.
        """
        inception = LLMFactory._build_init_kwargs(
            provider="inception",
            model_name="m1",
            temperature=0.0,
            api_key="k",
            base_url="https://api.inceptionlabs.ai/v1",
            max_tokens=4096,
        )
        openrouter = LLMFactory._build_init_kwargs(
            provider="openrouter",
            model_name="m1",
            temperature=0.0,
            api_key="k",
            base_url="https://openrouter.ai/api/v1",
            max_tokens=4096,
        )
        self.assertEqual(
            set(inception.keys()) - {"rate_limit_handler"},
            set(openrouter.keys()),
        )
        self.assertIsNone(inception["rate_limit_handler"])

    def test_maritaca_kwargs_possui_chaves_essenciais(self):
        """_build_init_kwargs para maritaca deve conter model_name, api_key, base_url e model_params."""
        kwargs = LLMFactory._build_init_kwargs(
            provider="maritaca",
            model_name="sabia-4",
            temperature=0.0,
            api_key="test-key",
            base_url="https://chat.maritaca.ai/api/v1",
            max_tokens=4096,
        )
        self.assertIn("model_name", kwargs)
        self.assertIn("api_key", kwargs)
        self.assertIn("base_url", kwargs)
        self.assertIn("model_params", kwargs)
        self.assertEqual(kwargs["model_name"], "sabia-4")
        self.assertEqual(kwargs["api_key"], "test-key")
        self.assertEqual(kwargs["base_url"], "https://chat.maritaca.ai/api/v1")
        self.assertEqual(
            kwargs["model_params"], {"temperature": 0.0, "max_tokens": 4096}
        )


class TestLLMFactoryCreate(unittest.TestCase):
    """Valida que LLMFactory.create instancia a classe correta por provedor."""

    @patch("src.llm_factory.DirectLLM")
    def test_create_inception_passa_kwargs_corretos(self, mock_direct_llm):
        """Inception usa DirectLLM (local) com model_name, api_key e base_url corretos.

        O OpenAILLM do neo4j_graphrag e incompativel com openai > 2.20; por isso
        inception/maritaca usam a classe local DirectLLM.
        """
        mock_instance = MagicMock()
        mock_direct_llm.return_value = mock_instance

        result = LLMFactory.create(
            provider="inception",
            model_name="mercury-2",
            temperature=0.0,
            api_key="test-key-123",
            base_url="https://api.inceptionlabs.ai/v1",
            max_tokens=4096,
        )

        mock_direct_llm.assert_called_once_with(
            model_name="mercury-2",
            model_params={"temperature": 0.0, "max_tokens": 4096},
            api_key="test-key-123",
            base_url="https://api.inceptionlabs.ai/v1",
            rate_limit_handler=None,
        )
        self.assertIs(result, mock_instance)


class TestGetLLMInceptionKey(unittest.TestCase):
    """Valida a deteccao automatica de INCEPTION_API_KEY em config.get_llm."""

    def setUp(self):
        # Limpa cache do get_llm para cada teste (cacheado por lru_cache)
        from src.config import get_llm

        get_llm.cache_clear()
        self._orig_inception_key = os.environ.pop("INCEPTION_API_KEY", None)

    def tearDown(self):
        if self._orig_inception_key is not None:
            os.environ["INCEPTION_API_KEY"] = self._orig_inception_key

    @patch.dict(os.environ, {"INCEPTION_API_KEY": "env-key-456"}, clear=True)
    @patch("src.llm_factory.LLMFactory.create")
    def test_get_llm_detecta_inception_key_do_env(self, mock_create):
        """get_llm(provider='inception') sem api_key deve ler INCEPTION_API_KEY."""
        mock_create.return_value = MagicMock()

        from src.config import get_llm

        get_llm(provider="inception", model_name="mercury-2")

        _call_kwargs = mock_create.call_args[1]
        self.assertEqual(_call_kwargs["api_key"], "env-key-456")

    @patch.dict(os.environ, {"INCEPTION_API_KEY": "env-key-456"}, clear=True)
    @patch("src.llm_factory.LLMFactory.create")
    def test_get_llm_api_key_explicita_sobresai_env(self, mock_create):
        """api_key explicita passada para get_llm() deve sobresair INCEPTION_API_KEY."""
        mock_create.return_value = MagicMock()

        from src.config import get_llm

        get_llm(provider="inception", model_name="mercury-2", api_key="explicit-key")

        _call_kwargs = mock_create.call_args[1]
        self.assertEqual(_call_kwargs["api_key"], "explicit-key")

    @patch.dict(os.environ, {}, clear=True)
    @patch("src.llm_factory.LLMFactory.create")
    def test_get_llm_sem_inception_key_env(self, mock_create):
        """Quando INCEPTION_API_KEY nao esta no ambiente, get_llm passa api_key=None."""
        mock_create.return_value = MagicMock()

        from src.config import get_llm

        get_llm(provider="inception", model_name="mercury-2")

        _call_kwargs = mock_create.call_args[1]
        self.assertIsNone(_call_kwargs["api_key"])


class TestGetLLMMaritacaKey(unittest.TestCase):
    """Valida a deteccao automatica de MARITACA_API_KEY em config.get_llm."""

    def setUp(self):
        from src.config import get_llm

        get_llm.cache_clear()
        self._orig_maritaca_key = os.environ.pop("MARITACA_API_KEY", None)

    def tearDown(self):
        if self._orig_maritaca_key is not None:
            os.environ["MARITACA_API_KEY"] = self._orig_maritaca_key

    @patch.dict(os.environ, {"MARITACA_API_KEY": "env-key-789"}, clear=True)
    @patch("src.llm_factory.LLMFactory.create")
    def test_get_llm_detecta_maritaca_key_do_env(self, mock_create):
        """get_llm(provider='maritaca') sem api_key deve ler MARITACA_API_KEY."""
        mock_create.return_value = MagicMock()

        from src.config import get_llm

        get_llm(provider="maritaca", model_name="sabia-4")

        _call_kwargs = mock_create.call_args[1]
        self.assertEqual(_call_kwargs["api_key"], "env-key-789")

    @patch.dict(os.environ, {"MARITACA_API_KEY": "env-key-789"}, clear=True)
    @patch("src.llm_factory.LLMFactory.create")
    def test_get_llm_api_key_explicita_sobresai_env_maritaca(self, mock_create):
        """api_key explicita passada para get_llm() deve sobresair MARITACA_API_KEY."""
        mock_create.return_value = MagicMock()

        from src.config import get_llm

        get_llm(provider="maritaca", model_name="sabia-4", api_key="explicit-key")

        _call_kwargs = mock_create.call_args[1]
        self.assertEqual(_call_kwargs["api_key"], "explicit-key")

    @patch.dict(os.environ, {}, clear=True)
    @patch("src.llm_factory.LLMFactory.create")
    def test_get_llm_sem_maritaca_key_env(self, mock_create):
        """Quando MARITACA_API_KEY nao esta no ambiente, get_llm passa api_key=None."""
        mock_create.return_value = MagicMock()

        from src.config import get_llm

        get_llm(provider="maritaca", model_name="sabia-4")

        _call_kwargs = mock_create.call_args[1]
        self.assertIsNone(_call_kwargs["api_key"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
