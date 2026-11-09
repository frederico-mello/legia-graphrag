"""Normalização e seleção do texto da norma (regras.md §4, §6 e §9; tarefas 2.1, 2.5 e 3.3).

Uma única regra de normalização serve ao léxico de busca, à leitura do cabeçalho e à vetorização,
para que todas as etapas casem as mesmas formas: minúsculas, remoção de acentos por NFKD, espaços
colapsados e pontuação preservada como separador (regras.md §6).

Seleção do texto (regras.md §6): `full_text` quando não está vazio; senão, a concatenação dos chunks
na ordem declarada (`split` inteiro e índice do id, pela regra de `contrato.chave_ordem_chunk`),
marcada como origem `chunks`. Sem um nem outro, a norma não tem texto utilizável.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Mapping

from src.normative_cluster.contrato import chave_ordem_chunk, normalizar_split

_ESPACOS = re.compile(r"\s+")


def normalizar_texto(texto: str) -> str:
    """Minúsculas, sem acentos (NFKD), espaços colapsados e nas extremidades removidos."""
    if not isinstance(texto, str):
        raise TypeError(f"texto deve ser str, veio {type(texto).__name__}")
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    sem_acentos = "".join(caractere for caractere in decomposto if not unicodedata.combining(caractere))
    return _ESPACOS.sub(" ", sem_acentos).strip()


def mapa_posicoes_nao_brancas(copia_linha: str, copia_campo: str) -> dict[int, int]:
    """Mapa, nos caracteres não brancos, da cópia normalizada por linha para a cópia do campo (regras.md, seção 5).

    As duas cópias vêm do mesmo texto. A normalização por linha mantém as quebras como `\\n` e não une linhas; a do
    campo transforma cada quebra em espaço. Assim as posições de espaço mudam, mas a quantidade e a ordem dos caracteres
    não brancos são as mesmas: o k-ésimo caractere não branco de uma cópia corresponde ao k-ésimo da outra. Espaços
    não entram no mapa.
    """
    origem = [i for i, caractere in enumerate(copia_linha) if not caractere.isspace()]
    destino = [i for i, caractere in enumerate(copia_campo) if not caractere.isspace()]
    if len(origem) != len(destino):
        raise ValueError("cópias normalizadas com quantidades diferentes de caracteres não brancos")
    return dict(zip(origem, destino))


def selecionar_texto(norma: Mapping[str, Any]) -> tuple[str | None, str | None]:
    """(texto, origem) da norma. Origem é `full_text` ou `chunks`; `(None, None)` quando não há texto utilizável."""
    full_text = norma.get("full_text")
    if isinstance(full_text, str) and full_text.strip():
        return full_text, "full_text"
    id_norma = str(norma["id_norma"])
    chunks = [c for c in (norma.get("chunks") or []) if isinstance(c.get("texto"), str) and c["texto"].strip()]
    if not chunks:
        return None, None
    ordenados = sorted(
        chunks,
        key=lambda c: chave_ordem_chunk(id_norma, str(c["chunk_id"]), normalizar_split(c["split"])),
    )
    return " ".join(c["texto"] for c in ordenados), "chunks"


def texto_igual_a_ementa(texto: str, ementa: Any) -> bool:
    """Comparação após remoção de espaços nas extremidades (regras.md §6, decisão D13)."""
    return isinstance(ementa, str) and texto.strip() == ementa.strip()
