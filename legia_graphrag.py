import asyncio
import os
from typing import List, Dict
from neo4j import GraphDatabase
from neo4j_graphrag.embeddings import OpenAIEmbeddings
from neo4j_graphrag.llm import OpenAILLM
from neo4j_graphrag.experimental.pipeline.kg_builder import SimpleKGPipeline
from neo4j_graphrag.retrievers import VectorRetriever
from neo4j_graphrag.generation import GraphRAG
from neo4j_graphrag.indexes import create_vector_index

# Configurações (ajuste suas URLs/chaves)
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "legislacao_unesp_index")

if not NEO4J_PASSWORD:
    raise ValueError("NEO4J_PASSWORD environment variable is not set. Set it with: export NEO4J_PASSWORD=your_password")

# Schema jurídico da UNESP (simplificado)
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

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

async def setup_neo4j():
    """Cria índice vetorial no Neo4j"""
    create_vector_index(
        driver, 
        VECTOR_INDEX_NAME, 
        label="Chunk", 
        embedding_property="embedding", 
        dimensions=1536,
        similarity_fn="cosine"
    )
    print("✅ Índice vetorial criado")

async def ingest_legislacao(texto_normas: List[str], metadados: List[Dict]):
    """Ingestão: vetor DB + GraphRAG Neo4j"""
    
    # LLM e embedder com OpenRouter
    llm = OpenAILLM(
        model_name="anthropic/claude-3.5-sonnet",
        api_base="https://openrouter.ai/api/v1",
        model_params={"temperature": 0.1}
    )
    embedder = OpenAIEmbeddings(
        model="openai/text-embedding-3-large",
        api_base="https://openrouter.ai/api/v1"
    )
    
    kg_builder = SimpleKGPipeline(
        llm=llm, driver=driver, embedder=embedder, schema=SCHEMA
    )
    
    # 1) Extrai grafo (KG) das normas
    for i, texto in enumerate(texto_normas):
        norma_id = metadados[i]["id_norma"]
        print(f"📄 Processando norma {norma_id}")
        
        # Inclui metadados no texto para extração precisa
        texto_completo = f"""
        ID: {norma_id}
        Tipo: {metadados[i]['tipo']}
        Data: {metadados[i]['data']}
        Órgão: {metadados[i]['orgao']}
        Texto: {texto}
        """
        
        await kg_builder.run_async(text=texto_completo)
    
    # 2) Chunking + embeddings → armazena chunks no Neo4j com vector index
    # (Aqui você adapta sua lógica atual de chunking)
    for i, texto in enumerate(texto_normas):
        chunks = chunk_text(texto, chunk_size=1000)  # Sua função atual
        for chunk_idx, chunk_texto in enumerate(chunks):
            chunk_id = f"{metadados[i]['id_norma']}_art_{chunk_idx}"
            
            # Embedding do chunk
            embedding = embedder.embed_query(chunk_texto)
            
            # Armazena chunk no Neo4j (linkado ao grafo via id_norma)
            with driver.session() as session:
                session.run("""
                    MERGE (c:Chunk {id: $chunk_id})
                    SET c.texto = $texto, 
                        c.embedding = $embedding,
                        c.norma_id = $norma_id,
                        c.tipo = $tipo
                """, chunk_id=chunk_id, texto=chunk_texto, 
                    embedding=embedding, norma_id=metadados[i]["id_norma"],
                    tipo=metadados[i]["tipo"])

def chunk_text(texto: str, chunk_size: int = 1000) -> List[str]:
    """Chunking simples - adapte sua lógica atual"""
    return [texto[i:i+chunk_size] for i in range(0, len(texto), chunk_size)]

async def query_graphrag(pergunta: str, top_k: int = 5):
    """Query híbrida: Grafo + Vetor"""
    
    llm = OpenAILLM(model_name="anthropic/claude-3.5-sonnet",
                   api_base="https://openrouter.ai/api/v1")
    embedder = OpenAIEmbeddings(api_base="https://openrouter.ai/api/v1")
    
    retriever = VectorRetriever(driver, VECTOR_INDEX_NAME, embedder)
    rag = GraphRAG(retriever=retriever, llm=llm)
    
    response = rag.search(pergunta, retriever_config={"top_k": top_k})
    return response.answer

async def load_legislacao_unesp() -> tuple[List[str], List[Dict]]:
    """Carrega normas da UNESP do seu sistema atual"""
    
    # OPÇÃO 1: Se você tem JSON/CSV exportado do vetor DB
    import pandas as pd
    
    # Exemplo: arquivo exportado do seu vetor DB
    df = pd.read_json("legislacao_unesp_export.json")  # ou CSV
    normas = df["texto_completo"].tolist()
    metadados = df[["id_norma", "tipo", "data", "orgao"]].to_dict("records")
    
    # OPÇÃO 2: Direto do seu vetor DB (exemplo Qdrant/PGVector)
    # from qdrant_client import QdrantClient
    # qdrant = QdrantClient(host="localhost", port=6333)
    # points = qdrant.scroll(collection_name="legislacao_unesp", limit=1000)
    # normas = [p.payload["texto"] for p in points[0]]
    # metadados = [p.payload for p in points[0]]
    
    # OPÇÃO 3: De diretório com PDFs/DOCs da UNESP
    # from pathlib import Path
    # normas = []
    # metadados = []
    # for pdf in Path("normas_unesp/").glob("*.pdf"):
    #     texto = extract_pdf(pdf)  # sua função atual
    #     normas.append(texto)
    #     metadados.append({"id_norma": pdf.stem, "tipo": "pdf"})
    
    # OPÇÃO 4: De Postgres (seu vetor DB)
    # import psycopg2
    # conn = psycopg2.connect(...)
    # cur = conn.cursor()
    # cur.execute("SELECT texto, id_norma, tipo FROM legislacao")
    # rows = cur.fetchall()
    # normas = [row[0] for row in rows]
    # metadados = [{"id_norma": row[1], "tipo": row[2]} for row in rows]
    
    return normas, metadados

async def main():
    await setup_neo4j()
    
    normas, metadados = await load_legislacao_unesp()
    print(f"📊 Carregando {len(normas)} normas da UNESP")
    
    await ingest_legislacao(normas, metadados)
    
    resposta = await query_graphrag("Normas sobre estágio UNESP")
    print("💬", resposta)


if __name__ == "__main__":
    asyncio.run(main())

