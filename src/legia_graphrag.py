from __future__ import annotations

import atexit
import logging
import os
import threading
from typing import Dict, Literal, Optional, Sequence, TypedDict

from src.constants import require_env
from src.utils.sanitize import (  # noqa: F401 — re-exported for backwards compat
    FORBIDDEN_PATTERNS,
    MAX_QUERY_LENGTH,
    PROMPT_INJECTION_PATTERNS,
    sanitize_query,
    wrap_query_with_boundaries,
)


class ChatMessage(TypedDict):
    """Formato canónico de mensagem de chat.

    Compatível com LLMMessage do neo4j_graphrag.types.
    """

    role: Literal["system", "user", "assistant"]
    content: str


logger = logging.getLogger(__name__)

# ============================================================================
# Legia GraphRAG - Interface Neo4J + OpenRouter
# Modo exclusivo:
#   - Usa banco Neo4J + OpenRouter API
#   - Requer: NEO4J_URI, NEO4J_PASSWORD, OPENROUTER_API_KEY
# ============================================================================

# Carrega variáveis de ambiente do arquivo .env
try:
    from dotenv import load_dotenv

    _ = load_dotenv()
    print("✅ .env carregado com sucesso")
except ImportError:
    print("⚠️  python-dotenv não instalado - variáveis devem ser carregadas manualmente")

# Constantes
OPENROUTER_API_URL = "https://openrouter.ai/api/v1"

# Configurações
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")
OPENROUTER_API_KEY = require_env("OPENROUTER_API_KEY")
# Índices vetoriais
# Default alinhado ao server real do projeto (índice 'legia', 1024d cosine,
# criado por scripts/force_create_legia_index.py). "chunk_embedding_index"
# foi o nome histórico e NÃO existe no server atual (veja design D3).
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legia")

# Modelo de embeddings (usado tanto na ingestão quanto nas consultas)
# Padrão: "BAAI/bge-m3" (1024 dimensões, suporta dense retrieval multi-lingual)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")

# Dimensões do modelo de embeddings (detectado automaticamente do Neo4J)
# Padrão: 1024 para BAAI/bge-m3
EMBEDDING_DIMENSIONS = 1024

print("🚀 Modo: Neo4J + OpenRouter (exclusivo)")


# ============================================================================
# MODO NEO4J + OPENROUTER
# ============================================================================


# Driver singleton para reutilização de conexões
_driver = None
_lock = threading.Lock()


def setup_neo4j_connection():
    """DEPRECATED: Use get_neo4j_driver() em vez disso.

    Mantido para compatibilidade com código existente.
    """
    import warnings

    warnings.warn(
        "setup_neo4j_connection() está deprecated. Use get_neo4j_driver().",
        DeprecationWarning,
        stacklevel=2,
    )
    return get_neo4j_driver()


def get_neo4j_driver():
    """Retorna driver singleton com pool de conexões configurado.

    Thread-safe (double-checked locking). O pool é reutilizado
    entre chamadas, eliminando o overhead de criar nova conexão
    a cada query.

    Returns:
        Neo4j Driver configurado com pool.

    Raises:
        ImportError: Se neo4j não estiver instalado.
        RuntimeError: Se falhar ao conectar no Neo4j.
    """
    global _driver
    if _driver is None:
        with _lock:
            if _driver is None:  # double-checked locking
                try:
                    from neo4j import GraphDatabase
                except ImportError as e:
                    raise ImportError(
                        "neo4j não instalado. Instale com: pip install neo4j"
                    ) from e
                try:
                    _driver = GraphDatabase.driver(
                        NEO4J_URI,
                        auth=(NEO4J_USER, NEO4J_PASSWORD),
                        max_connection_pool_size=50,
                        connection_acquisition_timeout=30,
                        max_connection_lifetime=3600,
                    )
                    _driver.verify_connectivity()
                    print("✅ Neo4J driver criado com pool de conexões")
                except Exception as e:
                    raise RuntimeError(
                        f"Erro ao conectar Neo4J ({NEO4J_URI}): {e}"
                    ) from e
    return _driver


def close_neo4j_driver():
    """Fecha o driver singleton quando não precisar mais.

    Thread-safe. Deve ser chamado ao encerrar a aplicação
    para liberar conexões corretamente.
    """
    global _driver
    with _lock:
        if _driver:
            _driver.close()
            _driver = None
            print("🔌 Neo4J driver fechado")


# Garante que o driver seja fechado ao encerrar o processo
atexit.register(close_neo4j_driver)


# DEPRECATED: Mantido para compatibilidade.
# Use: from src.config import get_llm
def create_openrouter_llm(model_name: str | None = None, temperature: float = 0.0):
    """Cria um LLM configurado pelo LLM_PROVIDER do .env.

    DEPRECATED: Use get_llm() de src.config em vez disso.
    Mantido apenas para compatibilidade com código legacy.
    Default provider: "openrouter".

    Se model_name não for passado, usa LLM_MODEL do .env.
    """
    from src.config import get_llm, get_llm_config

    provider = get_llm_config().provider

    return get_llm(
        provider=provider, model_name=model_name, temperature=temperature
    )


# Alias para compatibilidade com codigo que ainda referencia setup_openrouter_env
def setup_openrouter_env():
    """DEPRECATED: Use create_openrouter_llm() em vez disso.

    Mantido apenas para compatibilidade. Nao polui mais os.environ.
    """
    import warnings

    warnings.warn(
        "setup_openrouter_env() esta deprecated. Use create_openrouter_llm().",
        DeprecationWarning,
        stacklevel=2,
    )
    if not OPENROUTER_API_KEY:
        raise RuntimeError(
            "OPENROUTER_API_KEY nao configurada. "
            "Defina no .env: OPENROUTER_API_KEY=sk-or-v1-..."
        )


def setup_vector_index(
    driver,
    dimensions: int = EMBEDDING_DIMENSIONS,
    similarity_function: str = "cosine",
    abort_on_mismatch: bool = True,
) -> dict:
    """Cria ou verifica o índice vetorial com parâmetros explícitos.

    Especifica `dimensions=1024` (bge-m3) e `similarity_function='cosine'` —
    sem fallback que adivinha dimensões (bug latente: default 1536 de outro
    modelo). Se o índice já existe, confirma os parâmetros server-side via
    `SHOW INDEXES YIELD name, options`; se divergirem, aborta com mensagem
    clara indicando recriação manual — NUNCA recria automaticamente (design D3).

    Args:
        driver: Driver do Neo4J.
        dimensions: Dimensões do índice (obrigatório, default 1024 bge-m3).
        similarity_function: Função de similaridade (default 'cosine').
        abort_on_mismatch: Se True, levanta RuntimeError quando o índice
            existente diverge do declarado.

    Returns:
        Dict com o resultado da verificação (status, dimensions, similarity).
    """
    from neo4j_graphrag.indexes import create_vector_index

    result = {
        "status": "exists",
        "dimensions": dimensions,
        "similarity_function": similarity_function,
        "action": "verified",
    }

    try:
        with driver.session() as session:
            row = session.run(
                "SHOW INDEXES YIELD name, type, options, state "
                "WHERE name = $index_name AND type = 'VECTOR' "
                "RETURN name, options, state",
                index_name=VECTOR_INDEX_NAME,
            ).single()
    except Exception as exc:
        raise RuntimeError(f"Falha ao consultar índices do Neo4J: {exc}") from exc

    if row is None:
        # Índice não existe: cria com parâmetros explícitos (1024d cosine).
        create_vector_index(
            driver,
            VECTOR_INDEX_NAME,
            label="Chunk",
            embedding_property="embedding",
            dimensions=dimensions,
            similarity_fn=similarity_function,
        )
        result.update(status="created", action="created")
        print(
            f"✅ Índice vetorial '{VECTOR_INDEX_NAME}' criado "
            f"({dimensions} dimensões, {similarity_function})"
        )
        return result

    options = row.get("options") or {}
    index_config = options.get("indexConfig") or {}
    server_dim = index_config.get("vector.dimensions")
    server_sim = (index_config.get("vector.similarity_function") or "").lower()

    result["server_dimensions"] = server_dim
    result["server_similarity"] = server_sim

    if server_dim != dimensions or server_sim != similarity_function:
        msg = (
            f"❌ Índice vetorial '{VECTOR_INDEX_NAME}' diverge do declarado: "
            f"server={server_dim}d/{server_sim}, esperado={dimensions}d/"
            f"{similarity_function}. Recriação manual necessária "
            f"(scripts/force_create_legia_index.py); NÃO recriando automaticamente."
        )
        if abort_on_mismatch:
            raise RuntimeError(msg)
        result.update(status="mismatch")
        print(msg)
        return result
    print(
        f"✅ Índice vetorial '{VECTOR_INDEX_NAME}' verificado: "
        f"{server_dim} dimensões, {server_sim} (state={row.get('state')})"
    )
    return result


async def ingest_legislacao(
    neo4j_driver, texto_normas: list[str], metadados: list[dict]
):
    """Ingestão de normas no Neo4J + OpenRouter"""
    from neo4j_graphrag.experimental.pipeline.kg_builder import SimpleKGPipeline

    from src.embedder import get_embedder

    SCHEMA = {
        "node_types": ["Norma", "Artigo", "Tema", "Orgao"],
        "relationship_types": [
            "HAS_ARTIGO",
            "REGULAMENTA",
            "ALTERA",
            "REVOGA",
            "APLICA_A",
        ],
        "patterns": [
            ("Tema", "REGULAMENTA", "Norma"),
            ("Norma", "HAS_ARTIGO", "Artigo"),
            ("Norma", "ALTERA", "Norma"),
            ("Norma", "REVOGA", "Norma"),
        ],
    }

    llm = create_openrouter_llm(temperature=0.1)
    embedder = get_embedder(model_name=EMBEDDING_MODEL)

    kg_builder = SimpleKGPipeline(
        llm=llm, driver=neo4j_driver, embedder=embedder, schema=SCHEMA
    )

    for i, texto in enumerate(texto_normas):
        norma_id = metadados[i]["id_norma"]
        print(f"📄 Processando norma {norma_id}")
        texto_completo = f"""
        ID: {norma_id}
        Tipo: {metadados[i]["tipo"]}
        Data: {metadados[i]["data"]}
        Órgão: {metadados[i]["orgao"]}
        Texto: {texto}
        """
        await kg_builder.run_async(text=texto_completo)


# ============================================================================
# Funções auxiliares para query_neo4j_graphrag (redução de complexidade)
# ============================================================================


def get_node_properties_dict(node):
    """Converte um node para um dict de propriedades.

    Args:
        node: Node do Neo4J (pode ser dict, objeto com items/keys, etc.)

    Returns:
        Dict com as propriedades do node, ou dict vazio em caso de erro.
    """
    try:
        if hasattr(node, "items"):
            return dict(node.items())
        if hasattr(node, "keys"):
            return {k: node[k] for k in node}
        return {k: node[k] for k in node}
    except Exception:
        return {}


def extract_text_from_node(node):
    """Extrai texto de um node, tentando múltiplos campos e fallbacks.

    Args:
        node: Node do Neo4J para extrair texto.

    Returns:
        String com o texto extraído, ou None se não conseguir extrair.
    """
    text_fields = [
        "text",
        "content",
        "body",
        "chunk",
        "full_text",
        "paragraph",
        "page_content",
    ]
    ignore_fields = {"embedding", "id_norma", "tipo", "data", "orgao", "label"}

    # Tenta campos conhecidos em ordem de prioridade
    result = try_field_priority(node, text_fields)
    if result:
        return result

    # Tenta getattr para objetos
    result = try_object_attr(node, text_fields)
    if result:
        return result

    # Itera sobre todas as propriedades do node
    return try_any_property(node, ignore_fields)


def try_field_priority(node, fields):
    """Tenta extrair texto de campos conhecidos em ordem de prioridade."""
    for attr in fields:
        val = extract_single_field(node, attr)
        if is_valid_text(val):
            return str(val).strip()
    return None


def try_object_attr(node, fields):
    """Tenta extrair texto usando getattr para objetos."""
    for attr in fields:
        val = getattr(node, attr, None)
        if is_valid_text(val):
            return str(val).strip()
    return None


def extract_single_field(node, attr):
    """Extrai um único campo de um node (dict ou objeto)."""
    try:
        if isinstance(node, dict) or (
            hasattr(node, "keys") and not isinstance(node, str)
        ):
            return node[attr] if isinstance(node, dict) else node.get(attr)
    except Exception as e:
        logger.debug(f"Falha ao extrair campo '{attr}': {e}")
    return None


def is_valid_text(val):
    """Verifica se um valor é um texto válido não vazio."""
    return val and str(val).strip() and len(str(val).strip()) > 10


def try_any_property(node, ignore_fields):
    """Itera sobre todas as propriedades como fallback."""
    props = get_node_properties_dict(node)
    for key, val in props.items():
        if key in ignore_fields:
            continue
        if isinstance(val, (list, dict)):
            continue
        if is_valid_text(val):
            return str(val).strip()
    return None


def format_context_items(retriever_result):
    """Formata os itens do retriever_result para exibição.

    Args:
        retriever_result: Iterable de resultados do retriever.

    Returns:
        Tuple de (lista de strings formatadas, lista de debug).
    """
    formatted_chunks = []
    debug_info = []

    for i, r_item in enumerate(retriever_result, 1):
        node = _extract_node_from_item(r_item)
        texto = _process_node_text(node)

        if texto:
            formatted_chunks.append(f"{i}. {texto}")
        else:
            formatted_chunks.append(f"{i}. [Não foi possível extrair texto do chunk]")
            if node:
                props = get_node_properties_dict(node)
                debug_info.append(
                    f"[DEBUG] Propriedades do chunk {i}: {list(props.keys())}"
                )

    return formatted_chunks, debug_info


def _extract_node_from_item(r_item):
    """Extrai o node de um item do retriever_result."""
    if isinstance(r_item, (tuple, list)) and len(r_item) > 0:
        return r_item[0]
    if not isinstance(r_item, (tuple, list)) and hasattr(r_item, "node"):
        return r_item.node
    return None


# Alias para compatibilidade com codigo existente
_wrap_query_with_boundaries = wrap_query_with_boundaries


def _normalize_search_sources(search_sources):
    """Normaliza search_sources para uma lista de SearchSource."""
    from src.retrieval.sources import SearchSource

    if search_sources is None:
        return [SearchSource.default()]
    if isinstance(search_sources, SearchSource):
        return [search_sources]
    if isinstance(search_sources, str):
        return [SearchSource.from_string(search_sources)]
    if isinstance(search_sources, list):
        return [
            SearchSource.from_string(s) if isinstance(s, str) else s
            for s in search_sources
        ]
    return [SearchSource.default()]


def _generate_keyword_context(pergunta, llm, chat_history):
    """Gera contexto de keywords via LLM. Retorna string vazia em caso de erro."""
    try:
        from src.retrieval.keywords import KeywordGenerator

        generator = KeywordGenerator(llm=llm)
        chat_history_dicts = (
            [{"role": m["role"], "content": m["content"]} for m in chat_history]
            if chat_history
            else None
        )
        kw_result = generator.generate(pergunta, chat_history=chat_history_dicts)
        kw_parts = []
        if kw_result.get("keywords"):
            kw_parts.append(f"   Keywords: {', '.join(kw_result['keywords'])}\n")
        if kw_result.get("concepts"):
            kw_parts.append(f"   Conceitos: {', '.join(kw_result['concepts'])}\n")
        if kw_parts:
            return "🔑 **Palavras-chave utilizadas:**\n" + "".join(kw_parts) + "\n"
        return ""
    except Exception as e:
        logger.debug("Erro ao gerar keywords: %s", e)
        return ""


def _process_node_text(node):
    """Processa o texto de um node, com limitação de tamanho."""
    if not node:
        return None

    texto = extract_text_from_node(node)

    # Último fallback: tenta converter o node para string
    if not texto or not texto.strip():
        texto = str(node)

    # Limita o tamanho do texto
    if texto and len(texto) > 2000:
        texto = texto[:2000] + "..."

    return texto


def query_neo4j_graphrag(
    pergunta: str,
    top_k: int = 10,
    chat_history: list[ChatMessage] | None = None,
    search_sources: list | None = None,
) -> tuple[str, str]:
    """Query no Neo4J + OpenRouter

    Args:
        pergunta: O problema para buscar no GraphRAG.
        top_k: Número de resultados a retornar.
        chat_history: Histórico da conversa no formato
            [{"role": "user"|"assistant", "content": ...}, ...].
            Opcional. Se fornecido, mantém o contexto da conversa.
        search_sources: Lista de fontes de busca (legislacao, noticias).
            Se None, usa o padrão (legislacao).

    Returns:
        String com a resposta formatada.
    """
    from neo4j_graphrag.generation import GraphRAG
    from neo4j_graphrag.retrievers import VectorRetriever
    from neo4j_graphrag.types import LLMMessage

    from src.embedder import get_embedder

    sources = _normalize_search_sources(search_sources)

    # Usa a primeira fonte para determinar o índice (multi-fontes em versão futura)
    primary_source = sources[0]
    vector_index = primary_source.vector_index_name() or VECTOR_INDEX_NAME

    # Sanitiza a query do usuario
    pergunta = sanitize_query(pergunta)
    # Envolve com delimitadores anti-prompt-injection
    pergunta_segura = _wrap_query_with_boundaries(pergunta)

    llm = create_openrouter_llm()
    embedder = get_embedder(model_name=EMBEDDING_MODEL)

    driver = get_neo4j_driver()
    retriever = VectorRetriever(driver, vector_index, embedder)
    rag = GraphRAG(retriever=retriever, llm=llm)

    # Converte chat_history para LLMMessage
    message_history: list[LLMMessage] | None = (
        [LLMMessage(role=m["role"], content=m["content"]) for m in chat_history]
        if chat_history
        else None
    )

    result = rag.search(
        query_text=pergunta_segura,
        retriever_config={"top_k": top_k},
        return_context=True,
        message_history=message_history,
    )

    resposta_completa = result.answer

    # Gera keywords via LLM e exibe no topo
    context_raw = _generate_keyword_context(pergunta, llm, chat_history)

    if hasattr(result, "retriever_result") and result.retriever_result:
        context_raw += "\n\n📋 **Contexto recuperado:**\n"
        chunks, debug_info = format_context_items(result.retriever_result)
        context_raw += "\n".join(chunks)
        if debug_info:
            context_raw += "\n" + "\n".join(debug_info)
    else:
        context_raw += "\n\n⚠️ [DEBUG] Contexto não disponível no resultado."

    return resposta_completa, context_raw


# ============================================================================
# HYBRID GRAPH RAG - Função principal para busca híbrida (Vector + Graph)
# ============================================================================


def query_hybrid_graphrag(
    pergunta: str,
    top_k: int = 10,
    alpha: float = 0.6,
    beta: float = 0.4,
    include_graph_context: bool = True,
    chat_history: list[ChatMessage] | None = None,
    search_sources: list | None = None,
) -> tuple[str, str, dict]:
    """Query híbrido no Neo4J + OpenRouter combinando Vector e Graph (Cypher) retrieval.

    Esta função executa tanto busca vetorial quanto queries Cypher no grafo,
    combina os resultados com pesos ajustáveis e envia o contexto enriquecido
    para o LLM gerar uma resposta.

    Args:
        pergunta: O problema para buscar no Hybrid GraphRAG.
        top_k: Número de resultados a retornar.
        alpha: Peso da busca vetorial (0.0 a 1.0). Padrão: 0.6
        beta: Peso da busca graph (0.0 a 1.0). Padrão: 0.4
        include_graph_context: Se True, inclui contexto do grafo na resposta.
        chat_history: Histórico da conversa no formato
            [{"role": "user"|"assistant", "content": ...}, ...].
            Opcional. Se fornecido, mantém o contexto da conversa.
        search_sources: Lista de fontes de busca (legislacao, noticias).
            Se None, usa o padrão (legislacao).

    Returns:
        Tuple (resposta, context_raw, graph_metadata). graph_metadata
        e o dict com metricas em tempo real (entities, tools, norms,
        densidade do subgrafo).
    """
    from src.embedder import get_embedder
    from src.retrieval.pipeline import create_hybrid_pipeline, run_hybrid_pipeline

    sources = _normalize_search_sources(search_sources)

    # Usa a primeira fonte para determinar o índice (multi-fontes em versão futura)
    primary_source = sources[0]
    vector_index = primary_source.vector_index_name() or VECTOR_INDEX_NAME

    # Cria instâncias (mesma lógica do código original)
    llm = create_openrouter_llm()
    embedder = get_embedder(model_name=EMBEDDING_MODEL)
    driver = get_neo4j_driver()

    # Coerce ChatMessage → dict for pipeline compatibility
    chat_history_dicts: Optional[Sequence[Dict[str, str]]] = (
        [{"role": msg["role"], "content": msg["content"]} for msg in chat_history]
        if chat_history
        else None
    )

    # Cria e executa pipeline LCEL
    pipeline = create_hybrid_pipeline(
        driver=driver,
        embedder=embedder,
        llm=llm,
        vector_index_name=vector_index,
        top_k=top_k,
        alpha=alpha,
        beta=beta,
        include_graph_context=include_graph_context,
        search_sources=sources,
        chat_history=chat_history_dicts,
    )

    resposta, context_raw, graph_metadata = run_hybrid_pipeline(
        pipeline, pergunta, chat_history_dicts
    )

    return resposta, context_raw, graph_metadata


# ============================================================================
# GRAPH GRAPH RAG - Função principal para busca puramente por grafo
# ============================================================================


def query_graph_graphrag(
    pergunta: str,
    top_k: int = 10,
    chat_history: list[ChatMessage] | None = None,
    search_sources: list | None = None,
) -> tuple[str, str, dict]:
    """Query puramente por grafo no Neo4J + OpenRouter (sem busca vetorial).

    Esta função executa apenas queries Cypher no grafo, sem busca vetorial,
    e envia o contexto enriquecido para o LLM gerar uma resposta.

    Args:
        pergunta: O problema para buscar no GraphRAG.
        top_k: Número de resultados a retornar.
        chat_history: Histórico da conversa no formato
            [{"role": "user"|"assistant", "content": ...}, ...].
            Opcional. Se fornecido, mantém o contexto da conversa.
        search_sources: Lista de fontes de busca (legislacao, noticias).
            Se None, usa o padrão (legislacao).

    Returns:
        Tuple (resposta, context_raw, graph_metadata). graph_metadata
        e o dict com metricas em tempo real (entities, tools, norms,
        densidade do subgrafo).
    """
    from src.retrieval.pipeline import create_graph_pipeline, run_graph_pipeline

    sources = _normalize_search_sources(search_sources)

    llm = create_openrouter_llm()
    driver = get_neo4j_driver()

    # Coerce ChatMessage → dict for pipeline compatibility
    chat_history_dicts: Optional[Sequence[Dict[str, str]]] = (
        [{"role": msg["role"], "content": msg["content"]} for msg in chat_history]  # type: ignore[literal-required]
        if chat_history
        else None
    )

    pipeline = create_graph_pipeline(
        driver=driver,
        llm=llm,
        top_k=top_k,
        include_graph_context=True,
        search_sources=sources,
        chat_history=chat_history_dicts,
    )

    resposta, context_raw, graph_metadata = run_graph_pipeline(
        pipeline, pergunta, chat_history_dicts
    )

    return resposta, context_raw, graph_metadata


def main_hybrid():
    """Main para modo Hybrid GraphRAG (Vector + Graph)"""
    print("\n🚀 Executando Hybrid GraphRAG...")

    # Query de teste
    resposta, _, _ = query_hybrid_graphrag(
        pergunta="Quais normas regulamentam estágio na UNESP?",
        top_k=5,
        alpha=0.6,
        beta=0.4,
        include_graph_context=True,
    )

    print("💬 Resposta Hybrid GraphRAG:")
    print(resposta)


if __name__ == "__main__":
    print("\n📌 Executando modo Hybrid GraphRAG...")
    main_hybrid()

    print("\n📌 Executando modo Graph GraphRAG...")
    resposta_graph, _, _ = query_graph_graphrag("Normas sobre estágio UNESP", top_k=5)
    print("💬 Resposta Graph GraphRAG:")
    print(resposta_graph)


# =============================================================================
# LANGGRAPH AGENT - Query with multi-step reasoning
# =============================================================================


def query_with_agent(
    pergunta: str,
    top_k: int = 10,
    chat_history: list[ChatMessage] | None = None,
    alpha: float = 0.6,
    beta: float = 0.4,
) -> tuple[str, str]:
    """Query using the LangGraph-based retrieval agent.

    This function provides multi-step reasoning with:
    - Automatic query classification
    - Iterative refinement if initial retrieval is insufficient
    - Answer validation

    Args:
        pergunta: O problema para buscar.
        top_k: Número de resultados a retornar.
        chat_history: Histórico da conversa (não usado na v1).
        alpha: Peso da busca vetorial (0.0 a 1.0).
        beta: Peso da busca graph (0.0 a 1.0).

    Returns:
        Tuple de (resposta, contexto).
    """
    from src.embedder import get_embedder
    from src.retrieval.agent import run_retrieval_agent

    # Sanitiza a query do usuario
    pergunta = sanitize_query(pergunta)

    driver = get_neo4j_driver()
    embedder = get_embedder(model_name=EMBEDDING_MODEL)

    result = run_retrieval_agent(
        query=pergunta,
        driver=driver,
        embedder=embedder,
        vector_index_name=VECTOR_INDEX_NAME,
        max_attempts=3,
        top_k=top_k,
        alpha=alpha,
        beta=beta,
    )

    resposta = result.get("answer", "")
    context = result.get("context", "")
    confidence = result.get("confidence", 0.0)

    if confidence < 0.3:
        context += f"\n\n⚠️ Confiança baixa ({confidence:.2f}) na resposta."

    return resposta, context
