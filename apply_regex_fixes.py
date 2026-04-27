#!/usr/bin/env python3
"""Aplica correções nos padrões regex de extract_entities()."""

file_path = "/home/frederico/workspace/legia-graphrag/hybrid_retriever.py"

# Lê o arquivo
with open(file_path, "r", encoding="utf-8") as f:
    lines = f.readlines()

# Aplica as correções
updated = False
new_lines = []
for i, line in enumerate(lines):
    # Fix 1: article_pattern1 - muda [a-z] para [a-df-z] para não capturar 's'
    if "article_pattern1 = r'\\b(?:artigo|art" in line and "[a-z]" in line:
        line = line.replace("[a-z]", "[a-df-z]")
        print(f"Fix 1 applied at line {i+1}: article_pattern1")
        updated = True
    
    # Fix 2: norm_pattern - adiciona (?:n[\u00ba\u00b0]\.?\s+)? como opcional
    elif "norm_pattern = r'(?:lei|decreto" in line:
        # Troca \s+n[\u00ba\u00b0]\.?\s* por \s+(?:n[\u00ba\u00b0]\.?\s+)?
        line = line.replace(
            r"\s+n[\u00ba\u00b0]\.?\s*",
            r"\s+(?:n[\u00ba\u00b0]\.?\s+)?"
        )
        print(f"Fix 2 applied at line {i+1}: norm_pattern")
        updated = True
    
    # Fix 3: alt_norm_pattern - suporta Portaria XYZ/2024
    elif "alt_norm_pattern = r'(?:portaria|resolu" in line:
        # Troca ([A-Z]{1,4}/[\d]{4}|[A-Z]{2,4}/[\d]{4}) por ([A-Z]{2,4}/[\d]{4})
        line = line.replace(
            r"([A-Z]{1,4}/[\d]{4}|[A-Z]{2,4}/[\d]{4})",
            r"([A-Z]{2,4}/[\d]{4})"
        )
        print(f"Fix 3 applied at line {i+1}: alt_norm_pattern")
        updated = True
    
    # Fix 4: resolvi_pattern - suporta "número" como variante
    elif "resolvi_pattern = r'\\b(?:resolu" in line:
        # Troca (?:n[\u00ba\u00b0]?\.?\s*)? por (?:n[\u00ba\u00b0]\.?\s+|número\s+)?
        line = line.replace(
            r"(?:n[\u00ba\u00b0]?\.?\s*)?",
            r"(?:n[\u00ba\u00b0]\.?\s+|número\s+)?"
        )
        print(f"Fix 4 applied at line {i+1}: resolvi_pattern")
        updated = True
    
    new_lines.append(line)

# Escreve o arquivo atualizado
with open(file_path, "w", encoding="utf-8") as f:
    f.writelines(new_lines)

if updated:
    print("\n✅ Todas as correções foram aplicadas com sucesso!")
else:
    print("\n❌ Nenhuma correção foi aplicada. Verifique o arquivo.")
