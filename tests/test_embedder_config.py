"""
Testes para a configuracao de dimensao do embedder.

Valida que OLLAMA_EMBED_DIMENSIONS respeita a variavel de ambiente
e que _MODEL_NAME_MAP usa OLLAMA_EMBED_MODEL como alvo dos aliases.
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch


class TestEmbedderDimensions(unittest.TestCase):
    """Testes para OLLAMA_EMBED_DIMENSIONS configuravel via env."""

    def setUp(self):
        # Garante que dotenv e neo4j_graphrag estao mockados antes do import
        self._mock_dotenv = MagicMock()
        self._mock_neo4j = MagicMock()
        sys.modules["dotenv"] = self._mock_dotenv
        sys.modules["neo4j_graphrag"] = self._mock_neo4j
        sys.modules["neo4j_graphrag.embeddings"] = self._mock_neo4j
        # Remove cached embedder module to force fresh import
        sys.modules.pop("src.embedder", None)

    def tearDown(self):
        sys.modules.pop("src.embedder", None)
        sys.modules.pop("dotenv", None)
        sys.modules.pop("neo4j_graphrag", None)
        sys.modules.pop("neo4j_graphrag.embeddings", None)

    # ------------------------------------------------------------------
    # OLLAMA_EMBED_DIMENSIONS
    # ------------------------------------------------------------------

    def test_default_dimension_is_1024(self):
        """Sem OLLAMA_EMBED_DIMENSIONS no env, o default deve ser 1024."""
        with patch.dict(os.environ, {}, clear=True):
            import src.embedder

        self.assertEqual(
            src.embedder.OLLAMA_EMBED_DIMENSIONS,
            1024,
            "Default OLLAMA_EMBED_DIMENSIONS deve ser 1024",
        )

    def test_custom_dimension_from_env(self):
        """OLLAMA_EMBED_DIMENSIONS deve respeitar a variavel de ambiente."""
        with patch.dict(os.environ, {"OLLAMA_EMBED_DIMENSIONS": "768"}):
            import src.embedder

        self.assertEqual(
            src.embedder.OLLAMA_EMBED_DIMENSIONS,
            768,
            "OLLAMA_EMBED_DIMENSIONS deve ler do env",
        )

    def test_invalid_dimension_raises_value_error(self):
        """Valor nao-numerico em OLLAMA_EMBED_DIMENSIONS deve levantar ValueError na importacao."""
        with patch.dict(os.environ, {"OLLAMA_EMBED_DIMENSIONS": "abc"}):
            with self.assertRaises(ValueError):
                # int(...) roda no import do modulo; o import precisa estar DENTRO do patch
                import src.embedder  # noqa: F401

    # ------------------------------------------------------------------
    # _MODEL_NAME_MAP
    # ------------------------------------------------------------------

    def test_model_map_uses_ollama_embed_model_value(self):
        """_MODEL_NAME_MAP deve apontar os aliases para OLLAMA_EMBED_MODEL."""
        custom_model = "custom-model:v1"
        with patch.dict(os.environ, {"OLLAMA_EMBED_MODEL": custom_model}):
            import src.embedder

        mapping = src.embedder._MODEL_NAME_MAP
        # Todos os aliases OpenRouter devem mapear para o modelo customizado
        for alias in mapping:
            self.assertEqual(
                mapping[alias],
                custom_model,
                f"Alias '{alias}' deve mapear para OLLAMA_EMBED_MODEL='{custom_model}'",
            )

    def test_model_map_falls_back_to_default_ollama_embed_model(self):
        """Sem OLLAMA_EMBED_MODEL no env, usa 'bge-m3:latest'."""
        with patch.dict(os.environ, {}, clear=True):
            import src.embedder

        self.assertEqual(
            src.embedder.OLLAMA_EMBED_MODEL,
            "bge-m3:latest",
            "Default OLLAMA_EMBED_MODEL deve ser bge-m3:latest",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
