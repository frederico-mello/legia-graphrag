"""Métricas de avaliação: parser de citações, normalização, recall/precision/F1.

Estratégia:
1. Parser regex hierárquico reconhece tipos de norma canônicos.
2. Normalização converte para tupla (tipo, número, ano) canônica.
3. Comparação com ground truth via set operations.

Tipos reconhecidos:
    Res / Resolução  (ex: "Res 9/2024", "Resolução Unesp 9/2024")
    Por / Portaria   (ex: "Portaria 50/2024", "Por 50/24")
    Delib / Deliberação
    Decreto          (ex: "Decreto 12345/2020")
    Lei              (ex: "Lei 10.261/1968", "Lei Complementar X/YY")
    Estatuto         (sem número; match por substring no título)
    Regimento        (sem número; match por substring no título)
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable

CANONICAL_TYPES = (
    "resolucao",
    "portaria",
    "deliberacao",
    "decreto",
    "lei",
    "lei_complementar",
)

# Formato CURTO: "Res 9/2024", "Por 50/24", "Delib 12/2023"
_TYPE_PATTERNS: list[tuple[str, str, int]] = [
    # (canonical_type, regex, year_group_index)
    ("resolucao", r"(?:res(?:olu[cç][ãa]o)?\.?)\s*unesp\s*(\d+)\s*/\s*(\d{2,4})", 2),
    ("resolucao", r"(?:res(?:olu[cç][ãa]o)?\.?)\s*(\d+)\s*/\s*(\d{2,4})", 2),
    ("portaria", r"(?:por(?:taria)?\.?)\s*unesp\s*(\d+)\s*/\s*(\d{2,4})", 2),
    ("portaria", r"(?:por(?:taria)?\.?)\s*(\d+)\s*/\s*(\d{2,4})", 2),
    ("deliberacao", r"(?:delib(?:era[cç][ãa]o)?\.?)\s*unesp\s*(\d+)\s*/\s*(\d{2,4})", 2),
    ("deliberacao", r"(?:delib(?:era[cç][ãa]o)?\.?)\s*(\d+)\s*/\s*(\d{2,4})", 2),
    ("decreto", r"(?:decreto(?:\s*lei)?\.?)\s*(\d+(?:\.\d+)?)\s*/\s*(\d{2,4})", 2),
    ("lei_complementar", r"lei\s*complementar\s*(?:n?[ºo.]?\s*)?(\d+)\s*/\s*(\d{2,4})", 2),
    ("lei_complementar", r"lei\s*complementar\s*(?:n?[ºo.]?\s*)?(\d+)", -1),
    ("lei", r"lei\s*(?:n?[ºo.]?\s*)?(\d+(?:\.\d+)?)\s*/\s*(\d{2,4})", 2),
]

# Formato LONGO: "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982"
# Usado em headers de chunks. Normalização NFKD aplicada antes (remove acentos).
# year_group_index = 2 (sempre segundo grupo)
_LONG_TYPE_PATTERNS: list[tuple[str, str]] = [
    # (canonical_type, regex) — todos assumem 2 grupos (numero, ano)
    ("resolucao", r"res(?:olu[c]ao)?\s*(?:unesp\s*)?n[ºo.]?\s*(\d+).{1,40}?de\s+(\d{4})"),
    # Portaria: cobre "PORTARIA UNESP Nº", "PORTARIA NORMATIVA Nº", "PORTARIA CAPES Nº"
    ("portaria", r"por(?:taria)?(?:\s+normativa|\s+capes)?\s*(?:unesp\s*)?n[ºo.]?\s*(\d+(?:\.\d+)?).{1,40}?de\s+(\d{4})"),
    ("deliberacao", r"delib(?:eracao)?\s*(?:unesp\s*)?n[ºo.]?\s*(\d+).{1,40}?de\s+(\d{4})"),
    ("lei", r"lei\s*(?:n[ºo.]?\s*)?(\d+(?:\.\d+)?).{1,40}?de\s+(\d{4})"),
]

# Pattern usado para citar lista após uma primeira citação (CSV Embasamento)
# Ex: "Res 132/24, 72/22, 55/21, 69/20" — depois do Res, números soltos com /
_INHERIT_PATTERNS: list[tuple[str, str]] = [
    ("resolucao", r"(\d+)\s*/\s*(\d{2,4})"),
    ("portaria", r"(\d+)\s*/\s*(\d{2,4})"),
]

_ESTATUTO_KEYWORDS = ("estatuto",)
_REGIMENTO_KEYWORDS = ("regimento geral", "regimento da unesp", "regimento unesp")


def _norm_year(y: str) -> int:
    """Converte ano 2-4 dígitos para 4 dígitos (window 1990-2099)."""
    n = int(y)
    if n < 100:
        return 2000 + n if n < 90 else 1900 + n
    if n < 1900 or n > 2099:
        return n
    return n


@dataclass(frozen=True)
class Citation:
    """Citação de norma normalizada."""

    tipo: str       # canônico (resolucao, portaria, ...)
    numero: str     # string para preservar sufixos (sem zero-padding na chave)
    ano: int        # 4 dígitos

    def key(self) -> tuple[str, str, int]:
        # Normaliza zero-padding na chave: "09" e "9" são a mesma norma
        num_normalized = self.numero.lstrip("0") or "0"
        return (self.tipo, num_normalized, self.ano)

    def display(self) -> str:
        tipo_pretty = {
            "resolucao": "Resolução",
            "portaria": "Portaria",
            "deliberacao": "Deliberação",
            "decreto": "Decreto",
            "lei": "Lei",
            "lei_complementar": "Lei Complementar",
        }.get(self.tipo, self.tipo)
        return f"{tipo_pretty} {self.numero}/{self.ano}"


def _norm_text(t: str) -> str:
    """Lowercase + remoção de acentos para matching de Estatuto/Regimento."""
    text = unicodedata.normalize("NFKD", t)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def parse_citations(text: str) -> list[Citation]:
    """Extrai e normaliza todas as citações canônicas de um texto.

    Suporta formato curto ("Res 9/2024") e formato longo
    ("RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982"). Para o formato
    longo, normalização NFKD remove acentos antes do regex.

    Citações implícitas (e.g. "a Lei X", "a Resolução") são ignoradas
    por design — só citações com número/ano explícitos contam.
    """
    if not text:
        return []
    out: list[Citation] = []
    seen: set[tuple[str, str, int]] = set()
    # Formato curto (sem normalização de acentos — funciona em ambos)
    for canonical_type, pattern, year_idx in _TYPE_PATTERNS:
        for m in re.finditer(pattern, text, flags=re.IGNORECASE):
            num = m.group(1)
            if year_idx == -1 or year_idx > len(m.groups()) or m.group(year_idx) is None:
                year = "0"
            else:
                year = m.group(year_idx)
            ano = _norm_year(year)
            cit = Citation(tipo=canonical_type, numero=num.strip(), ano=ano)
            k = cit.key()
            if k not in seen:
                seen.add(k)
                out.append(cit)
    # Formato longo (com normalização NFKD)
    norm = _norm_text(text)
    for canonical_type, pattern in _LONG_TYPE_PATTERNS:
        for m in re.finditer(pattern, norm, flags=re.IGNORECASE):
            num, year = m.group(1), m.group(2)
            ano = _norm_year(year)
            cit = Citation(tipo=canonical_type, numero=num.strip(), ano=ano)
            k = cit.key()
            if k not in seen:
                seen.add(k)
                out.append(cit)
    # Deduplicação final por chave normalizada (lida com zero-padding)
    final_out: list[Citation] = []
    final_seen: set[tuple[str, str, int]] = set()
    for cit in out:
        k = cit.key()
        if k not in final_seen:
            final_seen.add(k)
            final_out.append(cit)
    return final_out


def _find_doc_titles(text: str) -> tuple[bool, bool]:
    """Detecta menções a Estatuto e Regimento (sem número/ano)."""
    norm = _norm_text(text)
    has_estatuto = any(kw in norm for kw in _ESTATUTO_KEYWORDS)
    has_regimento = any(kw in norm for kw in _REGIMENTO_KEYWORDS)
    return has_estatuto, has_regimento


def parse_citations_with_documents(text: str) -> list[Citation]:
    """Estende parse_citations() incluindo marcadores Estatuto/Regimento.

    Representados como Citation com tipo especial:
        tipo="estatuto", numero="*", ano=0
        tipo="regimento", numero="*", ano=0
    """
    out = parse_citations(text)
    has_estatuto, has_regimento = _find_doc_titles(text)
    if has_estatuto:
        out.append(Citation(tipo="estatuto", numero="*", ano=0))
    if has_regimento:
        out.append(Citation(tipo="regimento", numero="*", ano=0))
    return out


def parse_ground_truth(embasamento: str) -> list[Citation]:
    """Parser específico para a coluna `Embasamento` do CSV de ground truth.

    Aceita separadores como vírgula, ponto-e-vírgula, "e", e variações
    de espaçamento. Detecta "herança de tipo" — quando o primeiro item tem
    prefixo (Res/Por/...), itens subsequentes sem prefixo herdam o tipo.

    Exemplo: "Res 132/24, 72/22, 55/21, 69/20" → 4 citações do tipo Resolução.

    Retorna lista deduplicada de citações.
    """
    if not embasamento or not embasamento.strip():
        return []
    parts = re.split(r"[,;]|\be\b", embasamento, flags=re.IGNORECASE)
    out: list[Citation] = []
    seen: set[tuple[str, str, int]] = set()

    inherited_type: str | None = None
    for raw in parts:
        part = raw.strip()
        if not part:
            continue

        cits_here = parse_citations_with_documents(part)
        if cits_here:
            # O primeiro item da part pode definir o tipo herdado
            # quando vem com prefixo explícito
            explicit_type = _detect_explicit_type(part)
            if explicit_type:
                inherited_type = explicit_type
            # Adiciona todas as citações encontradas
            for cit in cits_here:
                k = cit.key()
                if k not in seen:
                    seen.add(k)
                    out.append(cit)
        else:
            # Sem citação canônica — pode ser continuação do tipo herdado
            # Ex: ", 72/22" após "Res 132/24"
            if inherited_type:
                for _t, p in _INHERIT_PATTERNS:
                    if _t != inherited_type:
                        continue
                    for m in re.finditer(p, part, flags=re.IGNORECASE):
                        num = m.group(1)
                        year = m.group(2) if m.lastindex and m.lastindex >= 2 else "0"
                        ano = _norm_year(year)
                        cit = Citation(tipo=inherited_type, numero=num.strip(), ano=ano)
                        k = cit.key()
                        if k not in seen:
                            seen.add(k)
                            out.append(cit)
    return out


def _detect_explicit_type(part: str) -> str | None:
    """Detecta o tipo canônico explícito em um fragmento (primeiro match)."""
    lowered = part.lower().lstrip()
    for canonical_type, pattern, _ in _TYPE_PATTERNS:
        if re.match(pattern, lowered, flags=re.IGNORECASE):
            return canonical_type
    return None


def citation_sets_match(
    retrieved: Iterable[Citation | tuple[str, str, int]],
    expected: Iterable[Citation | tuple[str, str, int]],
) -> dict[str, set[tuple[str, str, int]]]:
    """Compara dois conjuntos de citações e retorna os subconjuntos.

    Aceita Citation objects ou tuplas (tipo, numero, ano) já no formato canônico.

    Returns:
        {
            "tp": retrieved ∩ expected,
            "fp": retrieved - expected,
            "fn": expected - retrieved,
        }
    """
    def _to_key(c: Citation | tuple[str, str, int]) -> tuple[str, str, int]:
        if isinstance(c, Citation):
            return c.key()
        return c

    r = {_to_key(c) for c in retrieved}
    e = {_to_key(c) for c in expected}
    return {
        "tp": r & e,
        "fp": r - e,
        "fn": e - r,
    }


def compute_metrics(matches: dict[str, set]) -> dict[str, float | int]:
    """Calcula precision, recall e F1 a partir de {tp, fp, fn}."""
    tp, fp, fn = len(matches["tp"]), len(matches["fp"]), len(matches["fn"])
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def evaluate_citations(
    answer: str,
    ground_truth: str,
    context_text: str = "",
) -> dict[str, Any]:
    """Pipeline completo: extrai, normaliza, compara e calcula métricas.

    Considera o conjunto de normas citadas na **resposta** (primário) e
    opcionalmente expande com as citadas no contexto recuperado (mais
    permissivo — recompensa retrieval correto, mesmo que LLM não citou).

    Returns:
        {
            "answer_citations": [...Citation],
            "context_citations": [...Citation],
            "ground_truth_citations": [...Citation],
            "from_answer": {tp, fp, fn, precision, recall, f1},
            "from_context": {...},
            "from_union": {...},
        }
    """
    answer_cits = parse_citations_with_documents(answer or "")
    context_cits = parse_citations_with_documents(context_text or "")
    gt_cits = parse_ground_truth(ground_truth or "")

    union = list({c.key(): c for c in (answer_cits + context_cits)}.values())

    return {
        "answer_citations": [c.display() for c in answer_cits],
        "context_citations": [c.display() for c in context_cits],
        "ground_truth_citations": [c.display() for c in gt_cits],
        "from_answer": compute_metrics(citation_sets_match(answer_cits, gt_cits)),
        "from_context": compute_metrics(citation_sets_match(context_cits, gt_cits)),
        "from_union": compute_metrics(citation_sets_match(union, gt_cits)),
    }


__all__ = [
    "CANONICAL_TYPES",
    "Citation",
    "compute_metrics",
    "citation_sets_match",
    "evaluate_citations",
    "parse_citations",
    "parse_citations_with_documents",
    "parse_ground_truth",
]
