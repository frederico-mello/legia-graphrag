#!/usr/bin/env python3
"""Aplica correções finais nos padrões regex."""

file_path = "/home/frederico/workspace/legia-graphrag/hybrid_retriever.py"

# Lê o arquivo
with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Fix 1: article_pattern1 - impede captura de 's' ou letras de palavras como 'da'
# Novo padrão: exige número, letra específica (a-df-z) seguida de delimitador, ou numeral romano
old_article = r"    article_pattern1 = r'\\b(?:artigo|art\\.?|par[àa]grafo|par\\.?|alínea|alinea|inciso|§)[s]?\\s*(\\d+|[a-df-z]|[ivxlcdm]+)\\b'"
new_article = r"    article_pattern1 = r'\\b(?:artigo|art\\.?|par[àa]grafo|par\\.?|alínea|alinea|inciso|§)[s]?\\s*(\\d+|[a-df-z](?:\\b|[^a-z])|[ivxlcdm]+)\\b'"

# Fix 2: alt_norm_pattern - muda [A-Z] para [a-z] porque query_lower converte para minúsculas
old_alt = r"    alt_norm_pattern = r'(?:portaria|resolu[cç]ao|instru[cç]ao)\\s+([A-Z]{2,4}/[\d]{4})'"
new_alt = r"    alt_norm_pattern = r'(?:portaria|resolu[cç]ao|instru[cç]ao)\\s+([a-z]{2,4}/[\d]{4})'"

content = content.replace(old_article, new_article)
content = content.replace(old_alt, new_alt)

# Escreve o arquivo
with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

print("Correções finais aplicadas!")
print("1. article_pattern1: agora exige delimitador após letra para evitar capturar 'da'")
print("2. alt_norm_pattern: agora usa [a-z] para funcionar com query_lower")
