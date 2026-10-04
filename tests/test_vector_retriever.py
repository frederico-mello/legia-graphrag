"""Teste de integração do VectorRetriever com neo4j-graphrag.

Justificativa do skip (fase APPLY da change add-reranker-fallback): este
módulo abria conexão com Neo4J real e executava busca vetorial no import,
o que quebrava a coleta do suite inteiro em ambiente sem infraestrutura.
Ele depende de rede/serviços externos (Neo4J autenticado + Ollama para
embeddings), portanto fica marcado como skip em vez de deixar o suite
vermelho. Para executar com a infra de pé, desmarque o skip e rode:

    python -m pytest tests/test_vector_retriever.py -v -s
"""

import pytest

pytestmark = pytest.mark.skip(
    reason=(
        "teste de integração: requer Neo4J autenticado e Ollama em rede local "
        "(sem infra disponível o suite não pode ficar vermelho)"
    )
)


def test_vector_retriever_search():
    """Busca vetorial de amostra no índice real (executa só com infra de pé)."""
    from dotenv import load_dotenv
    from neo4j_graphrag.retrievers import VectorRetriever

    from src.embedder import get_embedder
    from src.legia_graphrag import get_neo4j_driver, VECTOR_INDEX_NAME

    load_dotenv()

    # Usa o embedder configurado do projeto (compativel com o indice Neo4j)
    embedder = get_embedder()

    # Conecta ao Neo4J (usa singleton com pool gerenciado pela aplicação)
    driver = get_neo4j_driver()

    # Inicializa o retriever com o índice correto
    retriever = VectorRetriever(driver, VECTOR_INDEX_NAME, embedder)

    # Teste: busca vetorial usando query_text (síncrono, não async)
    result = retriever.search(query_text="O que é legia", top_k=5)

    assert result is not None
    for r in result:
        assert getattr(r, "node", None) is not None
