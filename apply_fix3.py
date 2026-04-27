#!/usr/bin/env python3
"""Script para corrigir os regex patterns em extract_entities."""

# Lê o arquivo original
with open('hybrid_retriever.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Substitui o bloco article_pattern - usa negative lookahead para evitar matching em plurais sem número
old_article = """    # Padrão para artigos: artigo X, art. X, parágrafo X, par. X, alínea a, inciso I, § X
    # Suporta: artigo 12, art. 12, parágrafo 3, par. 3, alínea a, inciso I, § 3
    # Usa \\b para evitar matching em palavras como 'artigos', 'parágrafos' (plural sem número)
    article_pattern = r'\\b(?:artigo|art\\.?|par[àa]grafo|par\\.?|alínea|alinea|inciso|§)\\s*[.,]?\\s*(\\d+|[a-z]|[ivxlcdm]+)\\b'
    for match in re.finditer(article_pattern, query_lower):
        if match.group(1):
            entities.append(f"artigo:{match.group(1)}")"""

new_article = """    # Padrão para artigos: artigo X, art. X, parágrafo X, par. X, alínea a, inciso I, § X
    # Suporta: artigo 12, art. 12, parágrafo 3, par. 3, alínea a, inciso I, § 3
    # Usa (?![a-z]) para evitar matching em plurais como 'artigos', 'parágrafos' sem número
    article_pattern = r'\\b(?:artigo|art\\.?|par[àa]grafo|par\\.?|alínea|alinea|inciso|§)(?![a-z])\\s*[.,]?\\s*(\\d+|[a-z]|[ivxlcdm]+)\\b'
    for match in re.finditer(article_pattern, query_lower):
        if match.group(1):
            entities.append(f"artigo:{match.group(1)}")"""

content = content.replace(old_article, new_article)

# Substitui o bloco resolvi_pattern - pattern mais simples e direto
old_resolvi = """    # Pattern para Resolução X (número simples) ou Resolução nº X
    resolvi_pattern = r'\\b(?:resolu[cç]ao)\\s+n[\\u00ba\\u00b0]?\\.?\\s*(\\d+)|(?:\\b(?:resolu[cç]ao)\\s+(\\d+)\\b)'
    for match in re.finditer(resolvi_pattern, query_lower):
        if match.group(1) or match.group(2):
            num = match.group(1) if match.group(1) else match.group(2)
            entities.append(f"norma:{num}")"""

new_resolvi = """    # Pattern para Resolução X (número simples) ou Resolução nº X
    resolvi_pattern = r'\\b(?:resolu[cç]ao)\\s+(?:n[\\u00ba\\u00b0]?\\.?\\s*)?(\\d+)\\b'
    for match in re.finditer(resolvi_pattern, query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")"""

content = content.replace(old_resolvi, new_resolvi)

# Escreve o arquivo
with open('hybrid_retriever.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('OK: Arquivo hybrid_retriever.py atualizado com correções finais!')
