"""
Legia GraphRAG - Interface Neo4J + OpenRouter
Modo exclusivo:
  - Usa banco Neo4J + OpenRouter API
  - Requer: NEO4J_URI, NEO4J_PASSWORD, OPENROUTER_API_KEY
"""

# Carrega variáveis de ambiente do arquivo .env
try:
    from dotenv import load_dotenv
    load_dotenv()  # type: ignore[import-never]
    print("✅ .env carregado com sucesso")
except ImportError:
    print("⚠️  python-dotenv não instalado - variáveis devem ser carregadas manualmente")

import os
import asyncio
from typing import List, Tuple, Dict
import gradio as gr

# Configurações
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legia")

# Dimensões do modelo de embeddings (detectado automaticamente do Neo4J)
# Padrão: 1024 para modelos de embedding comuns
EMBEDDING_DIMENSIONS = 1024

# Modo exclusivo: Neo4J + OpenRouter
if not OPENROUTER_API_KEY or not NEO4J_PASSWORD:
    print("⚠️  Aviso: OPENROUTER_API_KEY ou NEO4J_PASSWORD não configurados.")
    print("   O modo Neo4J estará disponível, mas pode falhar sem essas configurações.")
print("🚀 Modo: Neo4J + OpenRouter (exclusivo)")


# ============================================================================
# MODO NEO4J + OPENROUTER
# ============================================================================

def setup_neo4j_connection():
    """Conecta ao Neo4J"""
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("✅ Conectado ao Neo4J")
        return driver
    except ImportError:
        raise ImportError("neo4j não instalado. Instale com: pip install neo4j")
    except Exception as e:
        raise RuntimeError(f"Erro ao conectar Neo4J ({NEO4J_URI}): {e}")


def setup_openrouter_env():
    """Configura variáveis de ambiente para OpenRouter"""
    import os
    # Configura a base URL do OpenRouter para o cliente OpenAI
    # A biblioteca openai >= 1.0 usa OPENAI_BASE_URL ou base_url no construtor
    os.environ["OPENAI_BASE_URL"] = "https://openrouter.ai/api/v1"
    # Garante que a API Key é uma string (evita NoneType)
    # IMPORTANTE: Deve ser definida ANTES de importar/criar o cliente OpenAI
    os.environ["OPENAI_API_KEY"] = OPENROUTER_API_KEY or ""
    print("✅ OpenRouter configurado - base URL:", os.environ.get("OPENAI_BASE_URL", "NÃO DEFINIDA"))


async def setup_vector_index(driver, dimensions: int | None = None):
    """Cria ou verifica índice vetorial no Neo4J.
    
    Args:
        driver: Driver do Neo4J
        dimensions: Dimensões do índice. Se None, usa EMBEDDING_DIMENSIONS (1536) por padrão.
    """
    from neo4j_graphrag.indexes import create_vector_index
    from neo4j import GraphDatabase
    
    # Se dimensões não fornecidas, verifica o índice existente
    if dimensions is None:
        # Verifica se o índice já existe e obtém suas dimensões
        try:
            with driver.session() as session:
                # Tenta verificar o índice existente
                result = session.run("SHOW INDEXES YIELD name, properties WHERE name = $index_name", index_name=VECTOR_INDEX_NAME)
                index_info = result.single()
                if index_info:
                    print(f"ℹ️ Índice '{VECTOR_INDEX_NAME}' já existe - verificando dimensões...")
                else:
                    # Índice não existe, usa dimensões padrão do modelo (1536 para text-embedding-3-small)
                    dimensions = EMBEDDING_DIMENSIONS
        except Exception:
            # Não conseguiu verificar, usa dimensões padrão do modelo
            dimensions = EMBEDDING_DIMENSIONS
        
        # Fallback para EMBEDDING_DIMENSIONS se ainda não definido
        if dimensions is None:
            dimensions = EMBEDDING_DIMENSIONS
    
    try:
        # Verifica se o índice já existe antes de tentar criar
        with driver.session() as session:
            result = session.run("SHOW INDEXES YIELD name WHERE name = $index_name", index_name=VECTOR_INDEX_NAME)
            existing = result.single()
        
        if existing:
            print(f"ℹ️ Índice '{VECTOR_INDEX_NAME}' já existe - pulando criação")
        else:
            # Cria o índice apenas se não existir
            create_vector_index(
                driver, 
                VECTOR_INDEX_NAME, 
                label="Chunk", 
                embedding_property="embedding", 
                dimensions=dimensions,
                similarity_fn="cosine"
            )
            print(f"✅ Índice vetorial '{VECTOR_INDEX_NAME}' criado ({dimensions} dimensões)")
    
    except Exception as e:
        print(f"ℹ️ Índice '{VECTOR_INDEX_NAME}' pode já existir: {e}")


async def ingest_legislacao(neo4j_driver, texto_normas: List[str], metadados: List[Dict]):
    """Ingestão de normas no Neo4J + OpenRouter"""
    from neo4j_graphrag.llm import OpenAILLM
    from neo4j_graphrag.experimental.pipeline.kg_builder import SimpleKGPipeline
    from sentence_transformers_embedder import SentenceTransformerEmbedder
    
    SCHEMA = {
        "node_types": ["Norma", "Artigo", "Tema", "Orgao"],
        "relationship_types": ["HAS_ARTIGO", "REGULAMENTA", "ALTERA", "REVOGA", "APLICA_A"],
        "patterns": [
            ("Tema", "REGULAMENTA", "Norma"),
            ("Norma", "HAS_ARTIGO", "Artigo"),
            ("Norma", "ALTERA", "Norma"),
            ("Norma", "REVOGA", "Norma")
        ]
    }
    
    llm = OpenAILLM(
        model_name="stepfun/step-3.5-flash",
        model_params={"temperature": 0.1},
        api_key=OPENROUTER_API_KEY,
        base_url="https://openrouter.ai/api/v1"
    )
    # Usa Sentence Transformers para gerar embeddings compatíveis com o índice existente (1024 dimensões)
    embedder = SentenceTransformerEmbedder(model_name="mixedbread-ai/mxbai-embed-large-v1")
    
    kg_builder = SimpleKGPipeline(
        llm=llm, driver=neo4j_driver, embedder=embedder, schema=SCHEMA
    )
    
    for i, texto in enumerate(texto_normas):
        norma_id = metadados[i]["id_norma"]
        print(f"📄 Processando norma {norma_id}")
        texto_completo = f"""
        ID: {norma_id}
        Tipo: {metadados[i]['tipo']}
        Data: {metadados[i]['data']}
        Órgão: {metadados[i]['orgao']}
        Texto: {texto}
        """
        await kg_builder.run_async(text=texto_completo)


async def query_neo4j_graphrag(pergunta: str, top_k: int = 5):
    """Query no Neo4J + OpenRouter"""
    from neo4j_graphrag.retrievers import VectorRetriever
    from neo4j_graphrag.generation import GraphRAG
    from neo4j_graphrag.generation.prompts import RagTemplate
    from neo4j_graphrag.llm import OpenAILLM
    from neo4j_graphrag.embeddings import OpenAIEmbeddings
    from sentence_transformers_embedder import SentenceTransformerEmbedder
    
    # Configura OpenRouter via variáveis de ambiente (OPENAI_API_BASE é usado pelo cliente OpenAI internamente)
    setup_openrouter_env()
    
    llm = OpenAILLM(
        model_name="google/gemma-4-31b-it",
        api_key=OPENROUTER_API_KEY,
        base_url="https://openrouter.ai/api/v1"
    )
    # Usa Sentence Transformers para gerar embeddings compatíveis com o índice existente (1024 dimensões)
    embedder = SentenceTransformerEmbedder(model_name="mixedbread-ai/mxbai-embed-large-v1")
    
    
    # Usa template padrão do GraphRAG (não customiza para evitar erro 'question')
    driver = setup_neo4j_connection()
    retriever = VectorRetriever(driver, VECTOR_INDEX_NAME, embedder)
    rag = GraphRAG(retriever=retriever, llm=llm)
    
    # Busca com return_context=True para obter contexto e examples
    result = rag.search(query_text=pergunta, retriever_config={"top_k": top_k}, return_context=True)
    
    # Monta resposta completa com Context e Examples
    resposta_completa = result.answer
    
    # Adiciona contexto se disponível (usa retriever_result quando return_context=True)
    # Note: retriever_result é um iterable onde cada item é um tuple (node, distance, score)
    if hasattr(result, 'retriever_result') and result.retriever_result:
        resposta_completa += "\n\n📋 **Contexto recuperado:**\n"
        try:
            for i, r_item in enumerate(result.retriever_result, 1):
                # Cada item é um tuple (node, distance, score) ou objeto similar
                # Tenta extrair o node
                node = None
                
                # Tenta como tuple (node, distance, score) primeiro
                if isinstance(r_item, (tuple, list)) and len(r_item) > 0:
                    node = r_item[0]
                # Tenta como objeto com atributo .node
                elif hasattr(r_item, 'node'):
                    node = r_item.node
                
                # Extrai o texto do chunk do node
                texto = None
                if node:
                    # Tenta extrair o texto do chunk
                    # O SimpleKGPipeline armazena o texto na propriedade 'text'
                    
                    # 1. Tenta acessar diretamente como dict (node do Neo4j suporta node['key'])
                    if isinstance(node, dict) or (hasattr(node, 'keys') and not isinstance(node, str)):
                        try:
                            # Tenta 'text' primeiro (propriedade padrão do SimpleKGPipeline)
                            if 'text' in node:
                                val = node['text']  # type: ignore[index]
                                if val and str(val).strip():
                                    texto = str(val).strip()
                                    print(f"[DEBUG] Encontrado texto em 'text': {len(texto)} chars")
                        except Exception:
                            pass
                    
                    # 2. Tenta como objeto com getattr
                    if not texto:
                        for attr in ['text', 'content', 'body', 'chunk', 'full_text', 'paragraph', 'page_content']:
                            try:
                                val = getattr(node, attr, None)
                                if val and str(val).strip():
                                    texto = str(val).strip()
                                    print(f"[DEBUG] Encontrado texto em '{attr}': {len(texto)} chars")
                                    break
                            except Exception:
                                continue
                    
                    # 3. Tenta acessar via get() se disponível
                    if not texto and hasattr(node, 'get'):
                        for key in ['text', 'content', 'body', 'chunk', 'full_text']:
                            try:
                                val = node.get(key)  # type: ignore[union-attribute]
                                if val and str(val).strip():
                                    texto = str(val).strip()
                                    print(f"[DEBUG] Encontrado texto via get('{key}'): {len(texto)} chars")
                                    break
                            except Exception:
                                continue
                    
                    # 4. Itera sobre todas as propriedades do node
                    if not texto:
                        try:
                            # Tenta converter para dict
                            if hasattr(node, 'items'):
                                props = dict(node.items())  # type: ignore[union-attribute]
                            elif hasattr(node, 'keys'):
                                props = {k: node[k] for k in node.keys()}  # type: ignore[union-attribute]
                            else:
                                props = {k: node[k] for k in node}  # type: ignore[index]
                            
                            # Filtra e encontra o primeiro campo com texto válido
                            for key, val in props.items():
                                if key in ['embedding', 'id_norma', 'tipo', 'data', 'orgao', 'label']:
                                    continue
                                if isinstance(val, (list, dict)):
                                    continue
                                if val and str(val).strip() and len(str(val).strip()) > 10:
                                    texto = str(val).strip()
                                    print(f"[DEBUG] Encontrado texto em '{key}': {len(texto)} chars")
                                    break
                        except Exception:
                            pass
                    
                    # Debug: mostra as propriedades do node se não conseguiu extrair
                    if not texto or not texto.strip():
                        try:
                            if hasattr(node, 'items'):
                                props = dict(node.items())  # type: ignore[union-attribute]
                            elif hasattr(node, 'keys'):
                                props = {k: node[k] for k in node.keys()}  # type: ignore[union-attribute]
                            else:
                                props = {k: node[k] for k in node}  # type: ignore[index]
                            resposta_completa += f"\n⚠️ [DEBUG] Propriedades do node: {list(props.keys())}"
                            # Mostra valores de cada propriedade
                            for k, v in props.items():
                                if isinstance(v, (list, dict)):
                                    resposta_completa += f"\n  - {k}: <{type(v).__name__} ({len(v)})>"
                                else:
                                    resposta_completa += f"\n  - {k}: {str(v)[:100]}"
                        except Exception:
                            pass
                    
                    # Último fallback: tenta converter o node para string
                    if not texto or not texto.strip():
                        texto = str(node)
                
                # Limita o tamanho do texto para não sobrecarregar a resposta
                if texto and len(texto) > 2000:
                    texto = texto[:2000] + "..."
                
                if texto:
                    resposta_completa += f"\n{i}. {texto}"
                else:
                    resposta_completa += f"\n{i}. [Não foi possível extrair texto do chunk]"
        except Exception as e:
            resposta_completa += f"\n\n⚠️ [DEBUG] Erro ao processar retriever_result: {e}"
    
    # Adiciona debug info para troubleshooting
    if not hasattr(result, 'retriever_result') or not result.retriever_result:
        resposta_completa += "\n\n⚠️ [DEBUG] Contexto não disponível no resultado."
    
    return resposta_completa


# ============================================================================
# INTERFACE GRADIO
# ============================================================================

def search(query: str, top_k: int = 5):
    """
    Função principal de busca Neo4J + OpenRouter.
    Realiza busca vetorial no Neo4J e gera resposta com LLM.
    """
    if not query or not query.strip():
        return "⚠️ Por favor, digite uma consulta."
    
    try:
        result = asyncio.run(query_neo4j_graphrag(query, top_k))
        return f"💬 Resposta Neo4J + OpenRouter:\n{result}"
    except Exception as e:
        return f"⚠️ Erro na busca Neo4J:\n{e}\n\nVerifique:\n- Neo4J rodando em {NEO4J_URI}\n- OPENROUTER_API_KEY configurada"


def main():
    """Executa a aplicação Gradio"""
    print("\n" + "=" * 60)
    print("🚀 LEGIA GRAPHRAG - Modo: Neo4J + OpenRouter")
    print("=" * 60)
    print("⚠️  Verifique as credenciais:\n")
    
    with gr.Blocks(title="Legia GraphRAG - Busca Inteligente") as demo:
        gr.Markdown("# 🔍 Legia GraphRAG - Busca Inteligente")
        gr.Markdown("🔗 **Modo: Neo4J + OpenRouter (exclusivo)**\n\n⚠️ Configure as variáveis de ambiente:\n- `NEO4J_URI` (ex: `neo4j://localhost:7687`)\n- `NEO4J_PASSWORD`\n- `OPENROUTER_API_KEY`")
        
        with gr.Row():
            with gr.Column(scale=2):
                search_input = gr.Textbox(
                    label="Consulta",
                    placeholder="Digite sua busca aqui... (ex: pos-graduacao, pesquisa, extensao)",
                    lines=3
                )
                search_button = gr.Button("🔍 Buscar", variant="primary")
            
            with gr.Column(scale=1):
                top_k_input = gr.Slider(
                    minimum=1,
                    maximum=10,
                    value=3,
                    step=1,
                    label="Número de resultados"
                )
        
        output = gr.Textbox(label="Resultados", lines=25)
        
        search_input.submit(fn=search, inputs=[search_input, top_k_input], outputs=output)
        search_button.click(fn=search, inputs=[search_input, top_k_input], outputs=output)
        
        # Exemplos
        gr.Markdown("### 💡 Exemplos de buscas:")
        examples = gr.Examples(inputs=[search_input, top_k_input], examples=[["pos-graduacao", 3], ["extensao", 3], ["pesquisa", 3], ["especializacao", 3], ["curso", 3]])
    
    demo.queue().launch(share=True)


async def main_neo4j():
    """Main para modo Neo4J (async)"""
    driver = setup_neo4j_connection()
    await setup_vector_index(driver)
    
    # Ingestão
    # await ingest_legislacao(driver, normas, metadados)
    
    # Query
    resposta = await query_neo4j_graphrag("Normas sobre estágio UNESP")
    print("💬", resposta)


if __name__ == "__main__":
    main()
