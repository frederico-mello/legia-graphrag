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
from legia_graphrag import query_neo4j_graphrag, NEO4J_URI, OPENROUTER_API_KEY

# ============================================================================
# FUNÇÃO DE BUSCA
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
                    label="Número de resultados"
                )
        
        output = gr.Textbox(label="Resultados", lines=25)
        
        search_input.submit(fn=search, inputs=[search_input, top_k_input], outputs=output)
        search_button.click(fn=search, inputs=[search_input, top_k_input], outputs=output)
        
        # Exemplos
        gr.Markdown("### 💡 Exemplos de buscas:")
        examples = gr.Examples(inputs=[search_input, top_k_input], examples=[["pos-graduacao", 3], ["extensao", 3], ["pesquisa", 3], ["especializacao", 3], ["curso", 3]])
    
    demo.queue().launch(share=True)


if __name__ == "__main__":
    main()
