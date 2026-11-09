"""Campos da norma e janelas de sentença (tarefa 2.2, NV1 e B1; tarefa 2.5, montagem dos campos).

Regras (regras.md, seção 3, critério 4):
- a segmentação é feita no **campo original**, antes de normalizar ou colapsar espaços, e nunca sobre campos
  concatenados. Campo é `full_text`; sem ele, cada chunk separado, na ordem declarada (regras.md, seções 6 e 10);
- delimitadores: `!`, `?`, `;`, `\\r\\n`, `\\n`, `\\r` (o par `\\r\\n` conta como uma quebra) e `.`, exceto quando os
  caracteres imediatamente anterior e posterior são **dígitos ASCII** (`10.261`, `1.234.567`);
- uma sequência contígua de delimitadores é **um** limite, e a janela inclui o limite da direita, não o da esquerda;
  sem delimitadores, o campo inteiro é a janela;
- posições: índices de caracteres do campo original, base zero, em `[inicio, fim)`. `campo[inicio:fim]` reproduz
  exatamente o texto da janela. Posições da cópia normalizada **não** são usadas como evidência (N11);
- B1, recusa por forma partida: o ponto do token `n.` (`(?<!\\w)n\\.`, sem distinção de caixa, inclusive em `n.º`) é
  um corte. As duas janelas adjacentes ao limite que contém esse ponto são marcadas `forma_partida`. A recusa
  acontece na tabela de decisão (tabela.py), antes da voz e da cardinalidade.

Premissa registrada: o campo `full_text` ou cada chunk é um campo para a segmentação; a ementa não é campo de
busca (regras.md, seção 6).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping

from src.normative_cluster.contrato import chave_ordem_chunk, normalizar_split

DELIMITADORES_SIMPLES = frozenset("!?;\r\n")
DIGITOS_ASCII = frozenset("0123456789")
# Token `n` isolado seguido de ponto, sem distinção de caixa; `an.` não casa por causa do `\w` antes do `n`.
PONTO_DE_N = re.compile(r"(?i)(?<!\w)n\.")


@dataclass(frozen=True)
class Campo:
    """Campo original de busca: `full_text` ou um chunk. `nome` identifica o campo na proveniência."""

    nome: str
    texto: str


@dataclass(frozen=True)
class Janela:
    """Janela de sentença. `texto` é `campo.texto[inicio:fim]`; `cortes` são os pontos de `n.` que a marcam."""

    campo: str
    indice: int
    inicio: int
    fim: int
    texto: str
    forma_partida: bool
    cortes: tuple[int, ...]


def campos_da_norma(norma: Mapping[str, Any]) -> tuple[Campo, ...]:
    """Campos de busca da norma: `full_text` quando não está vazio; senão, cada chunk com texto, em ordem declarada.

    A ementa não entra. Sem `full_text` e sem chunk com texto, a norma não tem campo (regras.md, seção 6).
    """
    full_text = norma.get("full_text")
    if isinstance(full_text, str) and full_text.strip():
        return (Campo("full_text", full_text),)
    id_norma = str(norma["id_norma"])
    chunks = [c for c in (norma.get("chunks") or []) if isinstance(c.get("texto"), str) and c["texto"].strip()]
    ordenados = sorted(
        chunks,
        key=lambda c: chave_ordem_chunk(id_norma, str(c["chunk_id"]), normalizar_split(c["split"])),
    )
    return tuple(Campo(f"chunk:{c['chunk_id']}", c["texto"]) for c in ordenados)


def eh_delimitador(texto: str, indice: int) -> bool:
    """Delimitador da regra de janela. O `.` só é delimitador quando não está entre dois dígitos ASCII."""
    caractere = texto[indice]
    if caractere in DELIMITADORES_SIMPLES:
        return True
    if caractere == ".":
        anterior = texto[indice - 1] if indice > 0 else ""
        posterior = texto[indice + 1] if indice + 1 < len(texto) else ""
        return not (anterior in DIGITOS_ASCII and posterior in DIGITOS_ASCII)
    return False


def sequencias_de_delimitadores(texto: str) -> list[tuple[int, int]]:
    """Intervalos `[inicio, fim)` de sequências contíguas de delimitadores, em ordem. Cada uma é um limite."""
    marcas = [eh_delimitador(texto, i) for i in range(len(texto))]
    sequencias: list[tuple[int, int]] = []
    i = 0
    while i < len(texto):
        if marcas[i]:
            j = i
            while j < len(texto) and marcas[j]:
                j += 1
            sequencias.append((i, j))
            i = j
        else:
            i += 1
    return sequencias


def janelas_do_campo(campo: Campo) -> tuple[Janela, ...]:
    """Janelas de sentença do campo original, com recusa B1 marcada. Janelas vazias não são produzidas."""
    texto = campo.texto
    n = len(texto)
    sequencias = sequencias_de_delimitadores(texto)
    cortes: dict[int, list[int]] = {}
    for casamento in PONTO_DE_N.finditer(texto):
        ponto = casamento.end() - 1
        limite = next(fim for inicio, fim in sequencias if inicio <= ponto < fim)
        cortes.setdefault(limite, []).append(ponto)
    inicios = [0] + [fim for _, fim in sequencias]
    fins = [fim for _, fim in sequencias] + [n]
    janelas: list[Janela] = []
    for inicio, fim in zip(inicios, fins):
        if inicio >= fim:
            continue
        marcas = tuple(sorted(set(cortes.get(inicio, []) + cortes.get(fim, []))))
        janelas.append(
            Janela(
                campo=campo.nome,
                indice=len(janelas),
                inicio=inicio,
                fim=fim,
                texto=texto[inicio:fim],
                forma_partida=bool(marcas),
                cortes=marcas,
            )
        )
    return tuple(janelas)


def texto_com_delimitadores_trocados(texto: str) -> str:
    """Campo com cada delimitador substituído por espaço, mantendo os pontos entre dígitos (contagem K)."""
    return "".join(" " if eh_delimitador(texto, i) else caractere for i, caractere in enumerate(texto))
