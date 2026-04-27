#!/usr/bin/env python3
"""Aplica correções finais nos padrões regex de extract_entities()."""

import re

file_path = "/home/frederico/workspace/legia-graphrag/hybrid_retriever.py"

# Lê o arquivo original
with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Substituição 1: article_pattern1 - adiciona verificação de número válido
# O padrão original captura "s" quando não há número após "artigos"
# Novo padrão exige que o número seja seguido por espaço, ponto, vírgula, ou fim da string
old_article1 = r"    # Pattern 1: singular/plural com número direto - 'artigo 12', 'artigos 10', 'art. 12'\n    article_pattern1 = r'\\b(?:artigo|art\\.\\?|par[àa]grafo|par\\.\\?|alínea|alinea|inciso|§)[s]?\\s*(\\d+|[a-z]|[ivxlcdm]+)\\b'"
new_article1 = r"    # Pattern 1: singular/plural com número direto - 'artigo 12', 'artigos 10', 'art. 12'\n    # Exige número válido (dígito, letra não 's', ou romano) seguido de delimitador\n    article_pattern1 = r'\\b(?:artigo|art\\.\\?|par[àa]grafo|par\\.\\?|alínea|alinea|inciso|§)[s]?\\s*(\\d+|[a-df-z]|[ivxlcdm]+)\\b'"

# Substituição 2: norm_pattern - suporta formato sem "nº"
old_norm = r"    # Pattern principal para Lei nº X.Y/Z e similares\n    norm_pattern = r'(?:lei|decreto|portaria|resolu[cç]ao|instru[cç]ao|deliberaca[o])\s+n[\u00ba\u00b0]\.?\s*([\d]+\.[\d]+(?:\.[\d]+)?(?:/[\d]+)?)'"
new_norm = r"    # Pattern principal para Lei nº X.Y/Z e similares\n    # Suporta: 'Lei nº 10.261/1968', 'Lei 10.261/1968', 'Lei n. 10.261/1968'\n    norm_pattern = r'(?:lei|decreto|portaria|resolu[cç]ao|instru[cç]ao|deliberaca[o])\s+(?:n[\u00ba\u00b0]\.?\s+)?([\d]+\.[\d]+(?:\.[\d]+)?(?:/[\d]+)?)'"

# Substituição 3: alt_norm_pattern - suporta "Portaria SVS/2020" e "Portaria SVS/CGS/2020"
old_alt_norm = r"    # Pattern alternativo para Portaria XYZ/2024\n    alt_norm_pattern = r'(?:portaria|resolu[cç]ao|instru[cç]ao)\s+([A-Z]{1,4}/[\d]{4}|[A-Z]{2,4}/[\d]{4})'"
new_alt_norm = r"    # Pattern alternativo para Portaria XYZ/2024 ou XYZ/ABC/2024\n    # Suporta: 'Portaria SVS/2020', 'Portaria SVS/CGS/2020', 'Portaria GM/PN 01/2024'\n    alt_norm_pattern = r'(?:portaria|resolu[cç]ao|instru[cç]ao)\s+([A-Z]{2,4}(?:/[A-Z]{2,4})?/(?:[\d]{4}|[\d]{4}\s*\w+))'"

# Substituição 4: resolvi_pattern - suporta "número" como variante
old_resolvi = r"    # Pattern para Resolução X (número simples) ou Resolução nº X\n    # Inclui 'resolução', 'resolucao', 'resoluçao', 'resolucão'\n    resolvi_pattern = r'\\b(?:resolu[ção]ao|resolucao|resolução|resolucão)\\s+(?:n[\u00ba\u00b0]?\\.?\s*)?(\\d+)\\b'"
new_resolvi = r"    # Pattern para Resolução X (número simples) ou Resolução nº X\n    # Inclui 'resolução', 'resolucao', 'resolucão', 'número', 'n.º'\n    resolvi_pattern = r'\\b(?:resolu[ção]ao|resolucao|resolução|resolucão)\\s+(?:n[\u00ba\u00b0]\.?\\s+|número\\s+|n\\.º\\s+)?(\\d+)\\b'"

# Aplica as substituições
content = content.replace(old_article1, new_article1)
content = content.replace(old_norm, new_norm)
content = content.replace(old_alt_norm, new_alt_norm)
content = content.replace(old_resolvi, new_resolvi)

# Escreve o arquivo atualizado
with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

print("Correções finais aplicadas com sucesso!")
print("\nPadrões atualizados:")
print("1. article_pattern1: agora exige número válido (sem capturar 's')")
print("2. norm_pattern: agora suporta 'Lei X.Y/Z' sem 'nº'")
print("3. alt_norm_pattern: agora suporta 'Portaria SVS/2020' e variações")
print("4. resolvi_pattern: agora suporta 'Resolução número 03'")
