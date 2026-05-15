"""
Padroes Regex para extrair referencias a outras normas e funcoes auxiliares.
"""

import re
from typing import Set

# =============================================================================
# Padroes Regex para extrair referencias a outras normas
# =============================================================================

# Padrao para identificar tipos de norma (Lei, Decreto, Resolucao, etc.)
NORMA_TYPES = r"(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)"

# Padrao para numero de norma: X.Y/Z ou X.Y ou X/Y
NORMA_NUMBER = r"(\d+(?:\.\d+)?(?:\/\d+)?)"

# Padroes para ALTERA
ALTERA_PATTERNS = [
    re.compile(
        r"altera\s+(?:a\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER, re.IGNORECASE
    ),
    re.compile(
        r"altera\s+(?:o\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER, re.IGNORECASE
    ),
    re.compile(
        r"fica(?:m)?\s*alterada?\s+(?:a\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER,
        re.IGNORECASE,
    ),
    re.compile(
        r"são\s*alteradas\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?"
        + NORMA_TYPES
        + r"\s*"
        + NORMA_NUMBER,
        re.IGNORECASE,
    ),
]

# Padroes para REVOGA
REVOGA_PATTERNS = [
    re.compile(
        r"revoga\s+(?:a\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER, re.IGNORECASE
    ),
    re.compile(
        r"revoga\s+(?:o\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER, re.IGNORECASE
    ),
    re.compile(
        r"revogad[oa]\s+(?:pela\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER,
        re.IGNORECASE,
    ),
    re.compile(
        r"ficam\s*revogadas?\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?"
        + NORMA_TYPES
        + r"\s*"
        + NORMA_NUMBER,
        re.IGNORECASE,
    ),
    re.compile(
        r"revogam[_-]?se\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?"
        + NORMA_TYPES
        + r"\s*"
        + NORMA_NUMBER,
        re.IGNORECASE,
    ),
]

# Padroes para SUPERSEEDS (substituicao tacita)
SUPERSEEDS_PATTERNS = [
    re.compile(
        r"substitui\s+(?:a\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER, re.IGNORECASE
    ),
    re.compile(
        r"substitu[íi]da?\s+(?:pela\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER,
        re.IGNORECASE,
    ),
    re.compile(
        r"dispõe\s+sobre\s+(?:a\s+)?" + NORMA_TYPES + r"\s*" + NORMA_NUMBER,
        re.IGNORECASE,
    ),
]


# =============================================================================
# Funcoes auxiliares de extracao de texto
# =============================================================================


def extract_artigos_from_text(text: str) -> Set[str]:
    """
    Extrai numeros de artigos do texto.

    Args:
        text: Texto para analisar.

    Returns:
        Conjunto de strings com os numeros dos artigos encontrados.
    """
    if not text:
        return set()
    return set(
        match.group(1)
        for match in re.finditer(
            r"(?:artigo|art\.?)\s*[.,]?\s*(\d+)", text, re.IGNORECASE
        )
    )


def extract_norma_references(text: str) -> dict:
    """
    Extrai referencias a outras normas do texto.

    Args:
        text: Texto para analisar.

    Returns:
        Dict com listas de IDs de normas para cada tipo de relacionamento:
        {
            'altera': ['10.261/1968', '12.345/2020'],
            'revoga': ['9.111/2015'],
            'superseeds': []
        }
    """
    if not text:
        return {"altera": [], "revoga": [], "superseeds": []}

    references: dict = {
        "altera": set(),
        "revoga": set(),
        "superseeds": set(),
    }

    for pattern in ALTERA_PATTERNS:
        for match in pattern.finditer(text):
            norma_id = match.group(1)
            if norma_id:
                references["altera"].add(norma_id)

    for pattern in REVOGA_PATTERNS:
        for match in pattern.finditer(text):
            norma_id = match.group(1)
            if norma_id:
                references["revoga"].add(norma_id)

    for pattern in SUPERSEEDS_PATTERNS:
        for match in pattern.finditer(text):
            norma_id = match.group(1)
            if norma_id:
                references["superseeds"].add(norma_id)

    return {
        "altera": list(references["altera"]),
        "revoga": list(references["revoga"]),
        "superseeds": list(references["superseeds"]),
    }
