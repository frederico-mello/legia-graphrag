"""Identidade da norma pelo cabeçalho do chunk 0 (tarefa 2.1, parte [S]; regras.md §4).

Gramática declarada, sem interpretação do implementador:
- janela: a menor entre as 3 primeiras linhas não vazias e os 500 primeiros caracteres do chunk 0;
- forma: `<TIPO> [ÓRGÃO] [Nº|N°|N.º] <NÚMERO>` na mesma linha, com TIPO da lista fechada da chave
  canônica, comparado em minúsculas e sem acentos; ÓRGÃO (`unesp` ou `universidade estadual paulista`)
  é opcional, registrado e fora da chave;
- número: dígitos com separador de milhar opcional (`10.261` e `10261` dão `10261`);
- ano: primeiro número de 4 dígitos depois do número, na mesma linha; em `<N>/<AAAA>`, o ano é `AAAA`;
- ano ausente: identidade incompleta, nunca convertida em ano padrão.

Este módulo não lê o campo `data`: ele é só corroboração e é comparado na auditoria.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.normative_cluster.texto import normalizar_texto

JANELA_LINHAS = 3
JANELA_CARACTERES = 500
TIPOS_CANONICOS = {
    "lei": "lei",
    "lei complementar": "lei_complementar",
    "decreto": "decreto",
    "deliberacao": "deliberacao",
    "resolucao": "resolucao",
    "portaria": "portaria",
    "instrucao normativa": "instrucao_normativa",
}
PREFIXOS_NAO_NORMA = ("not-", "pag-", "grad-")
CLASSE_NUMERICO = "numerico"
CLASSE_NAO_CANONICO = "nao_canonico"

STATUS_COMPLETO = "completo"
STATUS_ANO_AUSENTE = "incompleto_ano_ausente"
STATUS_NAO_RECONHECIVEL = "nao_reconhecivel"

# Após normalizar_texto, `Nº`, `N°` e `N.º` viram `no`, `no` ou `n.o`; o `°` é tratado antes.
_CABECALHO = re.compile(
    r"\b(?P<tipo>lei complementar|instrucao normativa|lei|decreto|deliberacao|resolucao|portaria)\b"
    r"(?P<orgao>[ \t]+(?:universidade estadual paulista|unesp)\b)?"
    r"[ \t]*(?:n\.?o\.?[ \t]*)?"
    r"(?P<numero>\d{1,3}(?:\.\d{3})+|\d+)"
    r"(?:/(?P<ano_barra>\d{4}))?(?!\d)"
)
_ANO = re.compile(r"(?<!\d)(\d{4})(?!\d)")


@dataclass(frozen=True)
class Cabecalho:
    status: str
    tipo: str | None
    numero: str | None
    ano: int | None
    orgao_token: str | None
    trecho: str | None
    janela: str


def janela_do_cabecalho(texto: str) -> str:
    """Menor entre as 3 primeiras linhas não vazias e os 500 primeiros caracteres (regras.md §4)."""
    linhas = [linha for linha in texto.splitlines() if linha.strip()][:JANELA_LINHAS]
    por_linhas = "\n".join(linhas)
    por_caracteres = texto[:JANELA_CARACTERES]
    return por_linhas if len(por_linhas) <= len(por_caracteres) else por_caracteres


def numero_canonico(bruto: str) -> str:
    """Remove separador de milhar e zeros à esquerda não significativos (`10.261` e `09` viram `10261` e `9`)."""
    return str(int(bruto.replace(".", "")))


def ler_cabecalho(texto_chunk0: str | None) -> Cabecalho:
    """Lê a identidade pela gramática. Sem texto ou sem forma reconhecível, o status é `nao_reconhecivel`."""
    if not isinstance(texto_chunk0, str) or not texto_chunk0.strip():
        return Cabecalho(STATUS_NAO_RECONHECIVEL, None, None, None, None, None, "")
    janela = janela_do_cabecalho(texto_chunk0)
    # `°` não tem decomposição NFKD; trocá-lo por `º` faz a normalização produzir `o`.
    normalizada = "\n".join(normalizar_texto(linha.replace("°", "º")) for linha in janela.splitlines() if linha.strip())
    casamento = _CABECALHO.search(normalizada)
    if casamento is None:
        return Cabecalho(STATUS_NAO_RECONHECIVEL, None, None, None, None, None, janela)

    tipo = TIPOS_CANONICOS[casamento.group("tipo")]
    numero = numero_canonico(casamento.group("numero"))
    orgao = casamento.group("orgao")
    orgao_token = orgao.strip() if orgao else None
    if casamento.group("ano_barra"):
        ano_texto = casamento.group("ano_barra")
    else:
        fim_da_linha = normalizada.find("\n", casamento.end())
        resto = normalizada[casamento.end(): fim_da_linha if fim_da_linha != -1 else len(normalizada)]
        achado = _ANO.search(resto)
        ano_texto = achado.group(1) if achado else None
    trecho = casamento.group(0).strip()
    if ano_texto is None:
        return Cabecalho(STATUS_ANO_AUSENTE, tipo, numero, None, orgao_token, trecho, janela)
    return Cabecalho(STATUS_COMPLETO, tipo, numero, int(ano_texto), orgao_token, trecho, janela)


def chave_canonica(tipo: str | None, numero: str | None, ano: int | None) -> tuple[str, str, int] | None:
    """Tripla `(tipo, número, ano)`. Ano ausente não tem chave: nunca vira 2000 (regras.md §4)."""
    if tipo is None or numero is None or ano is None:
        return None
    return (tipo, numero, int(ano))


def classificar_id(id_norma: Any) -> str:
    """`numerico`, `not-`, `pag-`, `grad-` ou `nao_canonico` (regras.md §2 e §4, decisão D11)."""
    if not isinstance(id_norma, str) or not id_norma:
        return CLASSE_NAO_CANONICO
    for prefixo in PREFIXOS_NAO_NORMA:
        if id_norma.startswith(prefixo):
            return prefixo
    if re.fullmatch(r"\d+", id_norma):
        return CLASSE_NUMERICO
    return CLASSE_NAO_CANONICO
