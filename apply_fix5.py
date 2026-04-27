#!/usr/bin/env python3
"""Script para corrigir os regex patterns em extract_entities."""

# Lê o arquivo original
with open('hybrid_retriever.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Substitui o bloco resolvi_pattern - inclui "ão" para "resolução"
old_resolvi = """    # Pattern para Resolução X (número simples) ou Resolução nº X
    resolvi_pattern = r'\\b(?:resolu[cç]ao)\\s+(?:n[\\u00ba\\u00b0]?\\.?\\s*)?(\\d+)\\b'
    for match in re.finditer(resolvi_pattern, query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")
    
    # Pattern alternativo para 'Resolução 01' com 'resolucao' (sem cedilha)
    resolvi_pattern2 = r'\\b(?:resolucao)\\s+(\\d+)\\b'
    for match in re.finditer(resolvi_pattern2, query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")"""

new_resolvi = """    # Pattern para Resolução X (número simples) ou Resolução nº X
    # Inclui 'resolução', 'resolucao', 'resoluçao', 'resolucão'
    resolvi_pattern = r'\\b(?:resolu[ção]ao|resolucao|resolução|resolucão)\\s+(?:n[\\u00ba\\u00b0]?\\.?\\s*)?(\\d+)\\b'
    for match in re.finditer(resolvi_pattern, query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")"""

content = content.replace(old_resolvi, new_resolvi)

# Escreve o arquivo
with open('hybrid_retriever.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('OK: Arquivo hybrid_retriever.py atualizado com correção de resolução!')
