"""
Legia GraphRAG - Interface Gradio
Arquivo separado para rodar a interface web do Gradio.
Importa as funções de busca do legia_graphrag.py
"""

import sys
import os
import asyncio

# Adiciona o diretório pai ao path para importar o legia_graphrag
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gradio as gr
from legia_graphrag import query_neo4j_graphrag, query_hybrid_graphrag, NEO4J_URI, OPENROUTER_API_KEY

# ============================================================================
# FUNÇÕES DE BUSCA
# ============================================================================

def search_vector(query: str, top_k: int = 5):
    """
    Função de busca vetorial Neo4J + OpenRouter.
    Realiza busca vetorial no Neo4J e gera resposta com LLM.
    """
    if not query or not query.strip():
        return "⚠️ Por favor, digite uma consulta."
    
    try:
        result = query_neo4j_graphrag(query, top_k)
        return f"💬 Resposta Vector GraphRAG:\n{result}"
    except Exception as e:
        return f"⚠️ Erro na busca Vector:\n{e}\n\nVerifique:\n- Neo4J rodando em {NEO4J_URI}\n- OPENROUTER_API_KEY configurada"


def search_hybrid(query: str, top_k: int = 5, alpha: float = 0.6, beta: float = 0.4):
    """
    Função de busca híbrida (Vector + Graph/Cypher) Neo4J + OpenRouter.
    Combina resultados vetoriais e queries Cypher para contexto enriquecido.
    """
    if not query or not query.strip():
        return "⚠️ Por favor, digite uma consulta."
    
    try:
        result = query_hybrid_graphrag(query, top_k=top_k, alpha=alpha, beta=beta, include_graph_context=True)
        return f"💬 Resposta Hybrid GraphRAG:\n{result}"
    except Exception as e:
        return f"⚠️ Erro na busca Hybrid:\n{e}\n\nVerifique:\n- Neo4J rodando em {NEO4J_URI}\n- OPENROUTER_API_KEY configurada\n- hybrid_retriever.py presente"


# ============================================================================
# INTERFACE GRADIO
# ============================================================================

def main():
    """Executa a aplicação Gradio"""
    print("\n" + "=" * 60)
    print("🚀 LEGIA GRAPHRAG - Interface Gradio")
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
                    label="Número de resultados (top_k)"
                )
        
        # Toggle para modo Vector vs Hybrid
        mode_toggle = gr.Radio(
            choices=["Vector", "Hybrid"],
            value="Vector",
            label="Modo de Busca",
            interactive=True
        )
        
        # Sliders para alpha e beta (pesos do Hybrid)
        with gr.Accordion("⚙️ Configurações Avançadas (Hybrid)", open=False):
            with gr.Row():
                alpha_input = gr.Slider(
                    minimum=0.0,
                    maximum=1.0,
                    value=0.6,
                    step=0.1,
                    label="Alpha (peso Vector)"
                )
                beta_input = gr.Slider(
                    minimum=0.0,
                    maximum=1.0,
                    value=0.4,
                    step=0.1,
                    label="Beta (peso Graph)"
                )
        
        output = gr.Textbox(label="Resultados", lines=25)
        
        # Conecta eventos ao modo correto
        def handle_search(query, top_k, mode, alpha, beta):
            if mode == "Hybrid":
                return search_hybrid(query, top_k, alpha, beta)
            else:
                return search_vector(query, top_k)
        
        search_input.submit(fn=handle_search, inputs=[search_input, top_k_input, mode_toggle, alpha_input, beta_input], outputs=output)
        search_button.click(fn=handle_search, inputs=[search_input, top_k_input, mode_toggle, alpha_input, beta_input], outputs=output)
        
        # Exemplos
        gr.Markdown("### 💡 Exemplos de buscas:")
        examples = gr.Examples(inputs=[search_input], examples=[["pos-graduacao"], ["extensao"], ["pesquisa"], ["especializacao"], ["curso"]])
    
    demo.queue().launch(share=True)


if __name__ == "__main__":
    main()
