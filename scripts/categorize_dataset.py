"""Categoriza o dataset `testes-rag.csv` e produz versão anotada.

Categorias (per design D7):
- legislacao  → in_scope=True  (perguntas sobre normas/resoluções/portarias cobertas pelo grafo)
- noticias    → in_scope=False (notícias do site, fora do grafo)
- site        → in_scope=False (informações do portal, fora do grafo)
- wiki        → in_scope=False (wikicrh, fora do grafo)
- outros      → fallback (perguntas sem classificação clara)

Tipo da pergunta (sub-categoria):
- norm_ref    → referência direta a norma (ex: "Res 9/2024")
- tema        → pergunta sobre tema (ex: "estágio na UNESP")
- conceito    → pergunta sobre conceito (ex: "o que é PROFNIT")
- artigo      → pergunta sobre artigo específico (ex: "art. 9 do estatuto")
- procedimento → pergunta processual (ex: "como funciona o credenciamento")
"""
from __future__ import annotations

import argparse
import csv
import logging
import re
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

CATEGORIES = ("legislacao", "noticias", "site", "wiki", "outros")
TIPOS = ("norm_ref", "tema", "conceito", "artigo", "procedimento", "outros")

# Marcadores de seção no CSV (linhas que começam a categoria)
SECTION_MARKERS: list[tuple[str, str]] = [
    ("Perguntas com docs PROGRAD", "legislacao"),
    ("Perguntas com docs PROPG", "legislacao"),
    ("Perguntas sobre estatuto e regimento", "legislacao"),
    ("Perguntas com notícias", "noticias"),
    ("Perguntas com docs SITE", "site"),
    ("Perguntas com docs SITE - PDF", "site"),
    ("Perguntas sobre wikicgp", "wiki"),
    ("Perguntas a serem melhoradas", "outros"),
]

# Heurística: se Embasamento menciona portaria/resolução/decreto, é legislacao
_LEGISLACAO_RE = re.compile(
    r"\b(res|resolução|por|portaria|delib|deliberação|decreto|lei|estatuto|regimento|art\.?)\b",
    re.IGNORECASE,
)
_WIKI_RE = re.compile(r"wikicrh", re.IGNORECASE)
_SITE_RE = re.compile(r"https?://www2\.|portal", re.IGNORECASE)


def categorize(pergunta: str, embasamento: str, source: dict[str, str]) -> dict[str, str]:
    """Atribui categoria (legislacao/noticias/site/wiki/outros) e tipo."""
    pergunta_l = (pergunta or "").lower()
    embasamento_l = (embasamento or "").lower()
    full_l = pergunta_l + " " + embasamento_l + " " + str(source)

    if _WIKI_RE.search(full_l):
        cat = "wiki"
    elif _SITE_RE.search(full_l) and not _LEGISLACAO_RE.search(embasamento_l):
        cat = "site"
    elif not embasamento.strip() or embasamento.strip() in {"-", "n/a"}:
        cat = "outros"
    elif _LEGISLACAO_RE.search(embasamento):
        cat = "legislacao"
    else:
        cat = "outros"

    tipo = _tipify(pergunta, embasamento)
    in_scope = cat == "legislacao"

    return {
        "categoria": cat,
        "tipo": tipo,
        "in_scope": "true" if in_scope else "false",
    }


def _tipify(pergunta: str, embasamento: str) -> str:
    """Sub-classifica a pergunta."""
    p = (pergunta or "").lower()
    e = (embasamento or "").lower()
    if re.search(r"\bart(?:igo)?\.?\s*\d+|\bart\.?\s*\d+\b", p):
        return "artigo"
    if re.search(r"\b(lei|resolução|res |portaria|por |decreto|delib|estatuto|regimento)\b", p):
        return "norm_ref"
    if re.search(r"\b(o que é|o que significa|defina|conceito de)\b", p):
        return "conceito"
    if re.search(r"\b(como|qual o procedimento|qual o prazo|como funciona|como fazer)\b", p):
        return "procedimento"
    if re.search(r"\b(quais?|sobre|tema|área)\b", p):
        return "tema"
    return "outros"


def annotate_csv(
    input_path: Path,
    output_path: Path,
) -> dict[str, Any]:
    """Lê o CSV, categoriza, e escreve versão anotada."""
    stats: dict[str, Any] = {"total": 0, "in_scope": 0, "by_category": {}, "by_type": {}}
    with input_path.open("r", encoding="utf-8") as f_in, output_path.open(
        "w", encoding="utf-8", newline=""
    ) as f_out:
        reader = csv.DictReader(f_in)
        fieldnames = list(reader.fieldnames or []) + ["categoria", "tipo", "in_scope"]
        writer = csv.DictWriter(f_out, fieldnames=fieldnames)
        writer.writeheader()
        for row in reader:
            cat = categorize(row.get("Pergunta", ""), row.get("Embasamento", ""), row)
            row.update(cat)
            writer.writerow(row)
            stats["total"] += 1
            if row["in_scope"] == "true":
                stats["in_scope"] += 1
            stats["by_category"][row["categoria"]] = (
                stats["by_category"].get(row["categoria"], 0) + 1
            )
            stats["by_type"][row["tipo"]] = stats["by_type"].get(row["tipo"], 0) + 1
    return stats


def main() -> int:
    p = argparse.ArgumentParser(description="Categoriza o dataset de avaliação.")
    p.add_argument("--input", default="data/raw/testes-rag.csv")
    p.add_argument("--output", default="data/raw/testes-rag-annotated.csv")
    args = p.parse_args()
    stats = annotate_csv(Path(args.input), Path(args.output))
    print(f"📊 Dataset anotado: {args.output}")
    print(f"   Total: {stats['total']} | In-scope (legislacao): {stats['in_scope']}")
    print("   Por categoria:", stats["by_category"])
    print("   Por tipo:", stats["by_type"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
