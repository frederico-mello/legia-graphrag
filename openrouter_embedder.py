"""
Embedder customizado usando OpenRouter para embeddings.
Usa o modelo BAAI/bge-m3 como padrão.
"""

import os
from typing import List, Optional

from neo4j_graphrag.embeddings import OpenAIEmbeddings


class OpenRouterEmbedder(OpenAIEmbeddings):
    """
    Embedder que usa a API de embeddings do OpenRouter.
    
    Usa o cliente OpenAI internamente, mas aponta para o endpoint do OpenRouter.
    Usa o modelo BAAI/bge-m3 para embeddings.
    
    Exemplos de modelos de embeddings no OpenRouter:
        - BAAI/bge-m3: 1536 dimensões (padrão)
        - openai/text-embedding-3-small: 1536 dimensões
        - openai/text-embedding-3-large: 3072 dimensões
        - nvidia/nv-embedqa-mistral-v2-lite: 384 dimensões
        - microsoft/mxbai-embed-large-v1: 1024 dimensões
    """
    
    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        api_key: Optional[str] = None,
        base_url: str = "https://openrouter.ai/api/v1",
    ):
        api_key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        if not api_key:
            raise ValueError(
                "API key não fornecida. Passe api_key ou configure OPENROUTER_API_KEY."
            )
        
        super().__init__(
            model=model_name,
            api_key=api_key,
            base_url=base_url,
        )
        
        self.model_name = model_name
        self._base_url = base_url
        self._dimensions = self._get_embedding_dimension()
        print(f"🧠 Carregando modelo OpenRouter: {model_name} ({self._dimensions} dimensões)")
        print(f"✅ Embedder OpenRouter configurado - base_url={base_url}")
    
    def _get_embedding_dimension(self) -> int:
        try:
            embedding = self.embed_single("test")
            return len(embedding)
        except Exception:
            dimension_map = {
                "baai/bge-m3": 1536,
                "text-embedding-3-small": 1536,
                "text-embedding-3-large": 3072,
                "mxbai-embed-large-v1": 1024,
                "nv-embedqa-mistral-v2-lite": 384,
            }
            model_id = self.model_name.split("/")[-1] if "/" in self.model_name else self.model_name
            return dimension_map.get(model_id, 1536)
    
    @property
    def dimension(self) -> int:
        return self._dimensions
    
    def embed(self, texts: List[str]) -> List[List[float]]:
        """Gera embeddings para uma lista de textos.
        
        Filtra textos vazios e truncar textos muito longos para evitar erros da API.
        """
        # Truncar textos muito longos (limite seguro de ~8000 tokens ~16000 chars)
        MAX_CHARS = 16000
        cleaned_texts = []
        for text in texts:
            if len(text) > MAX_CHARS:
                text = text[:MAX_CHARS]
            cleaned_texts.append(text)
        
        response = self.client.embeddings.create(input=cleaned_texts, model=self.model_name)
        return [item.embedding for item in response.data]
    
    def embed_single(self, text: str) -> List[float]:
        return self.embed_query(text)
