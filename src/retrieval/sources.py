"""
Fontes de busca disponíveis no Legia GraphRAG.

Enum que define as fontes de dados onde a busca pode ser realizada.
Cada fonte possui estratégias de retrieval específicas.
"""

from enum import Enum


class SearchSource(str, Enum):
    """Fontes de busca disponíveis."""

    LEGISLATION = "legislacao"
    NEWS = "noticias"

    # TODO: Reabilitar quando houver dados de site
    # SITE = "site"

    @classmethod
    def default(cls) -> "SearchSource":
        """Retorna a fonte padrão (Legislação)."""
        return cls.LEGISLATION

    @classmethod
    def choices(cls) -> list[str]:
        """Retorna lista de escolhas para UI (labels)."""
        return [source.value for source in cls]

    @classmethod
    def from_string(cls, value: str) -> "SearchSource":
        """Converte string para SearchSource."""
        value_lower = value.lower().strip()
        for source in cls:
            if source.value == value_lower:
                return source
        # Fallback: tenta match parcial
        if "legis" in value_lower:
            return cls.LEGISLATION
        if "noticia" in value_lower or "news" in value_lower:
            return cls.NEWS
        return cls.default()

    def label(self) -> str:
        """Retorna label amigável para UI."""
        labels = {
            self.LEGISLATION: "Legislação",
            self.NEWS: "Notícias",
        }
        return labels.get(self, self.value)

    def description(self) -> str:
        """Retorna descrição da fonte."""
        descriptions = {
            self.LEGISLATION: "Busca em normas, artigos e regulamentos",
            self.NEWS: "Busca em notícias e comunicados",
        }
        return descriptions.get(self, "")

    def vector_index_name(self) -> str | None:
        """Retorna o nome do índice vetorial para esta fonte.

        Returns:
            Nome do índice ou None se não usar índice vetorial.
        """
        from src.legia_graphrag import VECTOR_INDEX_NAME

        indexes = {
            self.LEGISLATION: VECTOR_INDEX_NAME,
            self.NEWS: "news_chunks",
        }
        return indexes.get(self)

    def use_graph(self) -> bool:
        """Retorna True se a fonte deve usar busca por grafo."""
        return self == self.LEGISLATION
