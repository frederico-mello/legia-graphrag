"""
Script de teste para buscar informações no opensearch.json
Usa os vetores já existentes para fazer busca por similaridade (cosine similarity)
Com interface Gradio para busca dinâmica
"""
import json
import unicodedata
import numpy as np
from numpy.linalg import norm
from typing import List, Tuple
import gradio as gr


def normalize_text(text: str) -> str:
    """Normaliza texto removendo acentos e convertendo para minúsculas"""
    normalized = unicodedata.normalize('NFD', text)
    ascii_text = ''.join(c for c in normalized if unicodedata.category(c) != 'Mn')
    return ascii_text.lower()


def load_opensearch_data(filepath: str = "opensearch.json") -> List[dict]:
    """Carrega dados do arquivo JSON do OpenSearch"""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    hits = data.get("hits", {}).get("hits", [])
    
    documents = []
    for hit in hits:
        doc = {
            "id": hit["_id"],
            "index": hit["_index"],
            "score": hit["_score"],
            "vector": hit["_source"]["vector"],
            "text": hit["_source"]["text"],
            "metadata": hit["_source"].get("metadata", {})
        }
        documents.append(doc)
    
    return documents


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Calcula similaridade cosseno entre dois vetores"""
    if norm(a) == 0 or norm(b) == 0:
        return 0.0
    return np.dot(a, b) / (norm(a) * norm(b))


def search_documents(documents: List[dict], query: str, top_k: int = 3) -> List[Tuple[dict, float]]:
    """Busca por keywords no texto (normalizado)"""
    if not query or not query.strip():
        return []
    
    query_normalized = normalize_text(query)
    keywords = query_normalized.split()
    
    if not keywords:
        return []
    
    similarities = []
    for doc in documents:
        text_normalized = normalize_text(doc["text"])
        matches = sum(1 for kw in keywords if kw in text_normalized)
        if matches > 0:
            score = matches / len(keywords)
            similarities.append((doc, score))
    
    similarities.sort(key=lambda x: x[1], reverse=True)
    return similarities[:top_k]


def format_results(results: List[Tuple[dict, float]], top_k: int) -> str:
    """Formata os resultados da busca para exibição"""
    if not results:
        return "⚠️ Nenhum resultado encontrado para a consulta."
    
    output = []
    output.append(f"📋 **{len(results)} resultado(s) encontrado(s):**\n")
    
    for i, (doc, score) in enumerate(results[:top_k], 1):
        score_percent = score * 100
        text = doc["text"][:500].replace("\n", " ")
        metadata_str = ""
        if doc.get("metadata"):
            metadata_str = "\n\n**Metadata:** " + str(doc["metadata"])
        
        output.append(f"**{i}. [Documento {doc['id']}]** (score: {score_percent:.1f}%)\n---\n{text}{metadata_str}\n")
    
    return "\n".join(output)


def search(query: str, top_k: int) -> str:
    """Função principal de busca chamada pelo Gradio"""
    documents = load_opensearch_data("opensearch.json")
    results = search_documents(documents, query, top_k=top_k)
    return format_results(results, top_k)


def main():
    """Executa a aplicação Gradio"""
    print("Carregando dados...")
    documents = load_opensearch_data("opensearch.json")
    print(f"✅ Carregados {len(documents)} documentos\n")
    
    print("=" * 60)
    print("🚀 INICIANDO INTERFACE GRADIO")
    print("=" * 60)
    
    with gr.Blocks(title="Legia GraphRAG - Busca Inteligente") as demo:
        gr.Markdown("# 🔍 Legia GraphRAG - Busca Inteligente")
        gr.Markdown("Pesquise informações nos documentos do Legia GraphRAG de forma dinâmica.")
        
        with gr.Row():
            with gr.Column(scale=2):
                search_input = gr.Textbox(
                    label="Consulta",
                    placeholder="Digite sua busca aqui... (ex: pos-graduacao, pesquisa, extensao)",
                    lines=3
                )
                search_button = gr.Button("🔍 Buscar", variant="primary")
                
        top_k_input = gr.Slider(
            minimum=1,
            maximum=10,
            value=3,
            step=1,
            label="Número de resultados"
        )
            
        with gr.Column(scale=1):
            gr.Markdown("""
            ### 💡 Exemplos de buscas:
            - **pos-graduacao** - Cursos de pós-graduação
            - **extensao** - Projetos de extensão
            - **pesquisa** - Grupos de pesquisa
            - **especializacao** - Especialização
            - **curso** - Informações sobre cursos
            """)
        
        output = gr.Textbox(label="Resultados", lines=25)
        
        # Event handlers
        search_button.click(
            fn=lambda q, k: search(q, k),
            inputs=[search_input, top_k_input],
            outputs=output
        )
        search_input.submit(
            fn=lambda q, k: search(q, k),
            inputs=[search_input, top_k_input],
            outputs=output
        )
    
    demo.queue().launch(share=True)


if __name__ == "__main__":
    main()