"""
Embedder customizado usando Sentence Transformers.
Compatível com o índice vetorial existente (1024 dimensões).
"""

from typing import List, Optional, TYPE_CHECKING
import numpy as np

try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    print("⚠️  sentence-transformers não instalado - embedder local será usado")

# Importa a classe base Embedder do neo4j_graphrag para compatibilidade de tipos
if TYPE_CHECKING:
    from neo4j_graphrag.embeddings import Embedder as _EmbedderBase
else:
    try:
        from neo4j_graphrag.embeddings import Embedder as _EmbedderBase
    except ImportError:
        _EmbedderBase = object  # type: ignore[no-redef]


class SentenceTransformerEmbedder(_EmbedderBase):  # type: ignore[misc]
    """
    Embedder customizado que usa Sentence Transformers para gerar embeddings.
    
    Este embedder é compatível com o índice vetorial existente no Neo4J
    que tem 1024 dimensões.
    """
    
    def __init__(self, model_name: str = "mixedbread-ai/mxbai-embed-large-v1"):
        """
        Inicializa o embedder com o modelo especificado.
        
        Args:
            model_name: Nome do modelo Sentence Transformers a ser usado.
                       Padrão: "mixedbread-ai/mxbai-embed-large-v1" (1024 dimensões)
        """
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            raise ImportError(
                "sentence-transformers não instalado. "
                "Instale com: pip install sentence-transformers"
            )
        
        self.model_name = model_name
        print(f"🧠 Carregando modelo: {model_name}")
        self.model = SentenceTransformer(model_name)
        dim = self.model.get_embedding_dimension()
        self.dimensions = dim if dim is not None else 1024
        print(f"✅ Modelo carregado - {self.dimensions} dimensões")
    
    def embed(self, texts: List[str]) -> List[List[float]]:
        """
        Gera embeddings para uma lista de textos.
        
        Args:
            texts: Lista de textos para embedar.
            
        Returns:
            Lista de embeddings (listas de floats).
        """
        embeddings = self.model.encode(texts, convert_to_numpy=True)
        return embeddings.tolist()
    
    def embed_single(self, text: str) -> List[float]:
        """
        Gera embedding para um único texto.
        
        Args:
            text: Texto para embedar.
            
        Returns:
            Embedding (lista de floats).
        """
        embedding = self.model.encode(text, convert_to_numpy=True)
        return embedding.tolist()
    
    def embed_query(self, text: str) -> List[float]:
        """
        Gera embedding para um texto de consulta (query).
        
        Este método é necessário para compatibilidade com o VectorRetriever
        do neo4j_graphrag, que espera um método 'embed_query'.
        
        Args:
            text: Texto de consulta para embedar.
            
        Returns:
            Embedding (lista de floats).
        """
        return self.embed_single(text)
    
    @property
    def dimension(self) -> int:
        """Retorna as dimensões do modelo."""
        return self.dimensions


# ============================================================================
# Funções de conveniência
# ============================================================================

def create_embedder(model_name: str = "mixedbread-ai/mxbai-embed-large-v1") -> SentenceTransformerEmbedder:
    """
    Cria um embedder Sentence Transformers.
    
    Args:
        model_name: Nome do modelo a ser usado.
        
    Returns:
        Instância de SentenceTransformerEmbedder.
    """
    return SentenceTransformerEmbedder(model_name)
