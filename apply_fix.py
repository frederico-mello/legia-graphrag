#!/usr/bin/env python3
"""Script para corrigir os regex patterns em extract_entities."""

# Lê o arquivo original
with open('hybrid_retriever.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Substitui as linhas 51-65 (índices 50-64)
new_lines = lines[:50]  # Linhas antes da seção (0-49 = linhas 1-50)
new_lines.extend([
    '    # Padrão para artigos: artigo X, art. X, parágrafo X, par. X, alínea a, inciso I, § X\n',
    '    # Suporta: artigo 12, art. 12, parágrafo 3, par. 3, alínea a, inciso I, § 3\n',
    "    article_pattern = r'(?:artigo|art\\.?|par[àa]grafo|par\\.?|alínea|alinea|inciso|§)\\s*[.,]?\\s*(\\d+|[a-z]|[ivxlcdm]+)'\n",
    '    for match in re.finditer(article_pattern, query_lower):\n',
    '        if match.group(1):\n',
    '            entities.append(f"artigo:{match.group(1)}")\n',
    '\n',
    '    # Padrão para números de normas: Lei X.Y/Z, Lei nº X.Y/Z, Decreto n. X.Y/Z\n',
    '    # Suporta formatos comuns do direito brasileiro:\n',
    '    # - Lei X.Y/Z\n',
    '    # - Lei nº X.Y/Z\n',
    '    # - Lei n. X.Y/Z\n',
    '    # - Decreto nº X.Y/Z\n',
    '\n',
    '    # Pattern principal para Lei nº X.Y/Z e similares\n',
    "    norm_pattern = r'(?:lei|decreto|portaria|resolu[cç]ao|instru[cç]ao|deliberaca[o])\\s+n[\\u00ba\\u00b0]\\.?\\s*([\\d]+\\.[\\d]+(?:\\.[\\d]+)?(?:/[\\d]+)?)'\n",
    '    for match in re.finditer(norm_pattern, query_lower):\n',
    '        if match.group(1):\n',
    '            # Parse 10.261/1968 or 10.261\n',
    "            parts = match.group(1).split('/')\n",
    '            if len(parts) == 2:\n',
    '                entities.append(f"norma:{parts[0]}/{parts[1]}")\n',
    '            else:\n',
    '                entities.append(f"norma:{parts[0]}")\n',
    '\n',
    '    # Pattern alternativo para Portaria XYZ/2024\n',
    "    alt_norm_pattern = r'(?:portaria|resolu[cç]ao|instru[cç]ao)\\s+([A-Z]{1,4}/[\\d]{4}|[A-Z]{2,4}/[\\d]{4})'\n",
    '    for match in re.finditer(alt_norm_pattern, query_lower):\n',
    '        if match.group(1):\n',
    '            entities.append(f"norma:{match.group(1)}")\n',
    '\n',
    '    # Pattern para Resolução X (número simples)\n',
    "    resolvi_pattern = r'(?:resolu[cç]ao)\\s+n[\\u00ba\\u00b0]?\\.?\\s*(\\d+)'\n",
    '    for match in re.finditer(resolvi_pattern, query_lower):\n',
    '        if match.group(1):\n',
    '            entities.append(f"norma:{match.group(1)}")\n',
])
new_lines.extend(lines[65:])  # Linhas após a seção (índice 65 = linha 66)

# Escreve o arquivo
with open('hybrid_retriever.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print('OK: Arquivo hybrid_retriever.py atualizado com sucesso!')
