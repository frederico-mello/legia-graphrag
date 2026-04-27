#!/usr/bin/env python3
"""Teste rápido para validar a extração de entidades."""

import sys
import os

# Adiciona o workspace ao path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hybrid_retriever import extract_entities

# Queries de teste baseadas nos formatos reais de documentos legais brasileiros
test_queries = [
    # Formatos com "nº"
    "De acordo com o contexto fornecido (Lei nº 10.261/1968)",
    "De acordo com a Lei nº 9.430/1996",
    "Conforme Decreto nº 4.073/2002",
    
    # Formatos sem "nº"
    "Lei 10.261/1968",
    "Decreto 4.073/2002",
    
    # Artigos
    "Quais são os artigos da Lei nº 9.430/1996?",
    "Artigo 12 da lei",
    "Art. 15 do decreto",
    "Parágrafo 3 do artigo 12",
    "Par. 5 da lei",
    "Alínea a do inciso I",
    "§ 1 do artigo 10",
    
    # Plurais
    "Quais são os artigos 10 e 11?",
    "Parágrafos 3 e 4 do artigo 12",
    
    # Portarias
    "De acordo com a Portaria SVS/CGS nº 200/2020",
    "Portaria SVS/2020",
    "Portaria N° GM/PN 01/2024",
    
    # Resoluções
    "De acordo com a Resolução 01",
    "Resolução nº 02 do conselho",
    "Resolução 15 de 2020",
    "Resolução número 03",
    
    # Temas
    "Pos-graduação em saúde",
    "Estágio em ensino superior",
    "Pesquisa e inovação",
]

print("=" * 80)
print("TESTE DE EXTRAÇÃO DE ENTIDADES")
print("=" * 80)

for query in test_queries:
    entities = extract_entities(query)
    print(f"\nQuery: '{query}'")
    print(f"Entidades: {entities}")

print("\n" + "=" * 80)
print("TESTE COMPLETO")
print("=" * 80)
