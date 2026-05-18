"""
Legia GraphRAG - Interface Gradio
Arquivo separado para rodar a interface web do Gradio.
Importa as funções de busca do legia_graphrag.py
"""

import os
import sys

# Adiciona o diretório pai ao path para importar o legia_graphrag
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv

from src.ui import build_ui

load_dotenv()

# Configuracao de autenticacao do Gradio
GRADIO_USER = os.getenv("GRADIO_USER", "")
GRADIO_PASSWORD = os.getenv("GRADIO_PASSWORD", "")


def main():
    """Executa a aplicação Gradio"""
    print("\n" + "=" * 60)
    print("🚀 LEGIA GRAPHRAG - Interface Gradio")
    print("=" * 60)
    print("⚠️  Verifique as credenciais:\n")

    # Configura autenticacao se credenciais foram fornecidas
    auth = None
    if GRADIO_USER and GRADIO_PASSWORD:
        auth = (GRADIO_USER, GRADIO_PASSWORD)
        print("🔒 Autenticacao Gradio ativada")
    else:
        print(
            "⚠️  Gradio sem autenticacao — configure GRADIO_USER e GRADIO_PASSWORD no .env"
        )

    demo = build_ui()
    demo.queue().launch(share=False, server_name="127.0.0.1", auth=auth)


if __name__ == "__main__":
    main()
