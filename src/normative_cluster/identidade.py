"""Identidade da norma pelo cabeçalho do chunk 0 (tarefa 2.1, parte [S]; regras.md §4).

Gramática declarada, sem interpretação do implementador:
- janela: o prefixo do chunk 0 que termina na 3ª linha não vazia ou nos 500 primeiros caracteres, o
  que vier antes; a janela nunca passa de 500 caracteres, mesmo com linhas vazias antes do cabeçalho;
- forma: `<TIPO> [ÓRGÃO] [Nº|N°|N.º] <NÚMERO>` **no início de uma linha** da janela, depois de espaços,
  com TIPO da lista fechada da chave canônica, comparado em minúsculas e sem acentos; uma forma no meio
  de uma citação ("Regulamenta a Lei nº 8.666") não é cabeçalho. ÓRGÃO (`unesp` ou `universidade
  estadual paulista`) é opcional, registrado e fora da chave;
- número: dígitos com separador de milhar opcional (`10.261` e `10261` dão `10261`);
- ano: primeiro número de 4 dígitos depois do número, na mesma linha; em `<N>/<AAAA>`, o ano é `AAAA`;
- ano ausente: identidade incompleta, nunca convertida em ano padrão.

Premissa registrada (tarefa 2.1): a ancoragem é no início de linha, e não só no início do texto, porque
o cabeçalho pode vir depois de uma linha de preâmbulo dentro da janela. Prefixos de formatação (marcas
markdown, numeração) não são tolerados e caem em "não reconhecível"; essa frequência é conferida nas
contagens sobre a base [D6].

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

# Usada com `match` sobre uma linha já normalizada: a ancoragem é o início da linha.
# Após normalizar_texto, `Nº`, `N°` e `N.º` viram `no`, `no` ou `n.o`; o `°` é tratado antes.
_CABECALHO = re.compile(
    r"(?P<tipo>lei complementar|instrucao normativa|lei|decreto|deliberacao|resolucao|portaria)\b"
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
    """Prefixo do texto até o fim da 3ª linha não vazia ou até 500 caracteres, o que vier antes (regras.md §4)."""
    nao_vazias = 0
    fim = 0
    for linha in texto[:JANELA_CARACTERES].splitlines(keepends=True):
        fim += len(linha)
        if linha.strip():
            nao_vazias += 1
            if nao_vazias == JANELA_LINHAS:
                break
    return texto[:fim]


def _primeiro_cabecalho(janela: str) -> tuple[re.Match[str], str] | None:
    """Primeira linha da janela em que a forma casa desde o início. Devolve o casamento e a linha normalizada."""
    for linha_bruta in janela.splitlines():
        # `°` não tem decomposição NFKD; trocá-lo por `º` faz a normalização produzir `o`.
        linha = normalizar_texto(linha_bruta.replace("°", "º"))
        casamento = _CABECALHO.match(linha)
        if casamento is not None:
            return casamento, linha
    return None


def numero_canonico(bruto: str) -> str:
    """Remove separador de milhar e zeros à esquerda não significativos (`10.261` e `09` viram `10261` e `9`)."""
    return str(int(bruto.replace(".", "")))


def ler_cabecalho(texto_chunk0: str | None) -> Cabecalho:
    """Lê a identidade pela gramática. Sem texto ou sem forma reconhecível, o status é `nao_reconhecivel`."""
    if not isinstance(texto_chunk0, str) or not texto_chunk0.strip():
        return Cabecalho(STATUS_NAO_RECONHECIVEL, None, None, None, None, None, "")
    janela = janela_do_cabecalho(texto_chunk0)
    achado = _primeiro_cabecalho(janela)
    if achado is None:
        return Cabecalho(STATUS_NAO_RECONHECIVEL, None, None, None, None, None, janela)
    casamento, linha = achado

    tipo = TIPOS_CANONICOS[casamento.group("tipo")]
    numero = numero_canonico(casamento.group("numero"))
    orgao = casamento.group("orgao")
    orgao_token = orgao.strip() if orgao else None
    if casamento.group("ano_barra"):
        ano_texto = casamento.group("ano_barra")
    else:
        achado_ano = _ANO.search(linha[casamento.end():])
        ano_texto = achado_ano.group(1) if achado_ano else None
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
