"""Smoke test do retrieval híbrido pós-rebuild."""
import sys
sys.path.insert(0, r"C:\Users\Frederico\workspace\legia-graphrag")

from src.legia_graphrag import query_hybrid_graphrag, query_graph_graphrag

pergunta = "O que é PROFNIT?"

print("=" * 60)
print(f"PERGUNTA: {pergunta}")
print("=" * 60)

print("\n--- HYBRID (alpha=0.6, beta=0.4) ---")
resposta, contexto, _metadata = query_hybrid_graphrag(pergunta, top_k=5, alpha=0.6, beta=0.4)
print("RESPOSTA:")
print(resposta[:500] if resposta else "(vazia)")
print("\nCONTEXTO (primeiros 600 chars):")
print(contexto[:600] if contexto else "(vazio)")

print("\n\n--- GRAPH (alpha=0.0, beta=1.0) ---")
resposta, contexto, _metadata = query_graph_graphrag(pergunta, top_k=5)
print("RESPOSTA:")
print(resposta[:500] if resposta else "(vazia)")
print("\nCONTEXTO (primeiros 600 chars):")
print(contexto[:600] if contexto else "(vazio)")
