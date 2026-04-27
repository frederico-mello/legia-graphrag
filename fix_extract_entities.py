"""Script para corrigir os regex patterns em extract_entities."""

# Lê o arquivo original
with open('hybrid_retriever.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Define o novo bloco de código para substituir
old_block = '''    # Padrão para artigos: "artigo X", "art. X", "parágrafo X", "par. X"
    article_pattern = r'(?:artigo|art\\.?|parágrafo|par\\.?|inciso|alínea)\\s*(?:\\s*[.,]?\\s*)?(?:\\s*(\\d+)[^\\d\\s,]{0,10})?'
    for match in re.finditer(article_pattern, query_lower):
        if match.group(1):
            entities.append(f"artigo:{match.group(1)}")
    
    # Padrão para números de normas: "norma X", "decreto X", "portaria X"
    norm_pattern = r'(?:norma|decreto|portaria|resolu[cç]ao|instru[cç]ao|lei|deliberaca[o]|resolvi)[\\s,:\\-]+(\\d{4,8})[\\s,:\\-]*(?:/\\s*(\\d{4}))?'
    for match in re.finditer(norm_pattern, query_lower):
        base = match.group(1)
        year = match.group(2)
        if year:
            entities.append(f"norma:{base}/{year}")
        else:
            entities.append(f"norma:{base}")'''

new_block = '''    # Padrão para artigos: "artigo X", "art. X", "parágrafo X", "par. X", "alínea a", "inciso I", "§ X"
    # Suporta: "artigo 12", "art. 12", "parágrafo 3", "par. 3", "alínea a", "inciso I", "§ 3"
    article_pattern = r'(?:artigo|art\\.?|par[àa]grafo|par\\.?|alínea|alinea|inciso|§)\\s*[.,]?\\s*(\\d+|[a-z]|[ivxlcdm]+)'
    for match in re.finditer(article_pattern, query_lower):
        if match.group(1):
            entities.append(f"artigo:{match.group(1)}")
    
    # Padrão para números de normas: "Lei 10.261/1968", "Lei nº 10.261/1968", "Decreto n. 4.073/2002"
    # Suporta formatos comuns do direito brasileiro:
    # - "Lei X.Y/Z"
    # - "Lei nº X.Y/Z"
    # - "Lei n. X.Y/Z"
    # - "Decreto nº X.Y/Z"
    # - "Portaria n. O-XXXX/AAAA"
    # - "Resolução X"
    # - "Portaria XYZ/AAAA"
    
    # Pattern principal para "Lei nº X.Y/Z" e similares
    # Captura "Lei nº 10.261/1968" ou "Lei 10.261/1968"
    norm_pattern = r'(?:lei|decreto|portaria|resolu[cç]ao|instru[cç]ao|deliberaca[o])\\s+n[\\u00ba\\u00b0]\\.?\\s*([\\d]+\\.[\\d]+(?:\\.[\\d]+)?(?:/[\\d]+)?)'
    for match in re.finditer(norm_pattern, query_lower):
        if match.group(1):
            # Parse "10.261/1968" or "10.261"
            parts = match.group(1).split('/')
            if len(parts) == 2:
                entities.append(f"norma:{parts[0]}/{parts[1]}")
            else:
                entities.append(f"norma:{parts[0]}")
    
    # Pattern alternativo para "Portaria XYZ/2024" ou "Resolução X"
    alt_norm_pattern = r'(?:portaria|resolu[cç]ao|instru[cç]ao)\\s+([A-Z]{1,4}/[\\d]{4}|[A-Z]{2,4}/[\\d]{4})'
    for match in re.finditer(alt_norm_pattern, query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")
    
    # Pattern para "Resolução X" (número simples)
    resolvi_pattern = r'(?:resolu[cç]ao)\\s+n[\\u00ba\\u00b0]?\\.?\\s*(\\d+)'
    for match in re.finditer(resolvi_pattern, query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")'''

# Verifica se o bloco antigo existe
if old_block in content:
    content = content.replace(old_block, new_block)
    print("OK: Substituição realizada com sucesso!")
    
    # Escreve o arquivo modificado
    with open('hybrid_retriever.py', 'w', encoding='utf-8') as f:
        f.write(content)
else:
    print("ERRO: Bloco antigo não encontrado no arquivo!")
    print("Conteúdo atual das linhas 51-65:")
    lines = content.split('\n')
    for i, line in enumerate(lines[50:65], start=51):
        print(f"{i}: {line}")
