"""Verificação do léxico de busca contra a tabela da seção 9 da cópia congelada (tarefa 2.5, etapa (ii)).

Critério de `regras.md`, seção 1 (etapa (ii)): o arquivo é verificado por **conteúdo**, campo a campo, e
não por bytes. O conjunto de lemas deve ser igual ao da tabela da seção 9; para cada lema, `formas` deve ser
a lista declarada, na mesma ordem; `tipo_sugerido` deve ser o da tabela, com `nulo` correspondendo a `null`;
somente nos lemas de tipo não nulo, a subdivisão por voz (`ativas`, `participios`, `reflexivas`) reproduz as
listas da seção 9, com soma igual a `formas`; nos lemas de tipo nulo, os três campos estão ausentes. Os campos
`versao` (inteiro positivo) e `data` são registrados como metadados, sem valor esperado fixado.

A tabela é lida da **cópia congelada ativa**, que a guarda (`congelamento.py`) valida por
hash antes de qualquer uso; o documento vivo não é lido. Divergência recusa a execução.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from src.normative_cluster.diretorio import sha256_bytes
from src.normative_cluster.lexico import ARQUIVO_LEXICO, LEXICO_SHA256

TITULO_SECAO_9 = "## 9. "
CHAVES_VOZ = ("ativas", "participios", "reflexivas")
CHAVES_LEXICO = frozenset({"versao", "data", "verbos"})
CHAVES_VERBO_BASE = frozenset({"lema", "formas", "tipo_sugerido"})
TIPOS_TABELA = {"ALTERA": "ALTERA", "REVOGA": "REVOGA", "nulo": None}
_ROTULO_VOZ = {"ativas": "ativas", "particípios": "participios", "reflexivas": "reflexivas"}


class TabelaSecao9Invalida(ValueError):
    """A seção 9 de `regras.md` não pôde ser lida com a forma esperada. A verificação falha fechada."""


class LexicoDivergente(ValueError):
    """O arquivo do léxico diverge da seção 9 da v1. `divergencias` lista cada motivo, sem valores de segredo."""

    def __init__(self, divergencias: list[str]) -> None:
        self.divergencias = list(divergencias)
        super().__init__("léxico diverge da seção 9 da v1: " + "; ".join(self.divergencias))


@dataclass(frozen=True)
class VerboEsperado:
    lema: str
    formas: tuple[str, ...]
    tipo: str | None
    ativas: tuple[str, ...] = ()
    participios: tuple[str, ...] = ()
    reflexivas: tuple[str, ...] = ()


@dataclass(frozen=True)
class RelatorioLexico:
    sha256: str
    versao: int
    data: str
    lemas: int


def _secao_9(regras_md: str) -> list[str]:
    linhas = regras_md.split("\n")
    inicios = [i for i, l in enumerate(linhas) if l.startswith(TITULO_SECAO_9)]
    if len(inicios) != 1:
        raise TabelaSecao9Invalida(f"seção 9 deve aparecer uma vez em regras.md, encontradas {len(inicios)}")
    inicio = inicios[0]
    fim = next((i for i in range(inicio + 1, len(linhas)) if linhas[i].startswith("## ")), len(linhas))
    return linhas[inicio:fim]


def tabela_secao9(regras_md: str) -> tuple[VerboEsperado, ...]:
    """Lê a tabela de conteúdo e as listas de voz da seção 9. Qualquer formato inesperado levanta erro."""
    secao = _secao_9(regras_md)
    linhas_tabela = [l for l in secao if l.startswith("| `") and not l.startswith("| `lema`")]
    if not linhas_tabela:
        raise TabelaSecao9Invalida("seção 9 sem linhas da tabela de conteúdo")

    base: dict[str, tuple[tuple[str, ...], str | None]] = {}
    ordem: list[str] = []
    for linha in linhas_tabela:
        colunas = [c.strip() for c in linha.strip().strip("|").split("|")]
        if len(colunas) != 3:
            raise TabelaSecao9Invalida(f"linha da tabela com {len(colunas)} colunas: {linha[:60]!r}")
        lema = re.findall(r"`([^`]+)`", colunas[0])
        if len(lema) != 1:
            raise TabelaSecao9Invalida(f"lema ilegível na tabela: {colunas[0][:60]!r}")
        formas = tuple(re.findall(r"`([^`]+)`", colunas[1]))
        tipos = re.findall(r"`([^`]+)`", colunas[2])
        if len(tipos) != 1 or tipos[0] not in TIPOS_TABELA:
            raise TabelaSecao9Invalida(f"tipo ilegível para {lema[0]}: {colunas[2][:40]!r}")
        if not formas:
            raise TabelaSecao9Invalida(f"{lema[0]} sem formas na tabela")
        if lema[0] in base:
            raise TabelaSecao9Invalida(f"lema repetido na tabela: {lema[0]}")
        base[lema[0]] = (formas, TIPOS_TABELA[tipos[0]])
        ordem.append(lema[0])

    dono: dict[str, str] = {}
    for lema, (formas, _tipo) in base.items():
        for forma in formas:
            if forma in dono:
                raise TabelaSecao9Invalida(f"forma {forma!r} aparece em {dono[forma]} e {lema}")
            dono[forma] = lema

    voz: dict[str, dict[str, list[str]]] = {lema: {} for lema in ordem}
    for linha in secao:
        m = re.search(r"\*\*(ativas|particípios|reflexivas)\*\*:\s*(.+)$", linha)
        if not m:
            continue
        chave = _ROTULO_VOZ[m.group(1)]
        for forma in re.findall(r"`([^`]+)`", m.group(2)):
            lema = dono.get(forma)
            if lema is None:
                raise TabelaSecao9Invalida(f"forma de voz {forma!r} fora das formas da tabela")
            voz[lema].setdefault(chave, []).append(forma)

    esperados = []
    for lema in ordem:
        formas, tipo = base[lema]
        if tipo is None:
            if voz[lema]:
                raise TabelaSecao9Invalida(f"{lema} é de tipo nulo e não pode ter subdivisão por voz na seção 9")
            esperados.append(VerboEsperado(lema, formas, None))
            continue
        if set(voz[lema]) != set(CHAVES_VOZ):
            raise TabelaSecao9Invalida(f"{lema} de tipo não nulo sem as três listas de voz na seção 9")
        listas = {chave: tuple(voz[lema][chave]) for chave in CHAVES_VOZ}
        unidas = [f for chave in CHAVES_VOZ for f in listas[chave]]
        if sorted(unidas) != sorted(formas):
            raise TabelaSecao9Invalida(f"{lema}: a soma das listas de voz não é igual às formas da tabela")
        esperados.append(VerboEsperado(lema, formas, tipo, listas["ativas"], listas["participios"], listas["reflexivas"]))
    return tuple(esperados)


def _verbos_do_arquivo(bruto: Any, divergencias: list[str]) -> dict[str, dict]:
    if not isinstance(bruto, dict) or set(bruto) != CHAVES_LEXICO:
        divergencias.append("o arquivo deve ter exatamente as chaves versao, data e verbos")
        return {}
    verbos = bruto["verbos"]
    if not isinstance(verbos, list):
        divergencias.append("verbos deve ser uma lista")
        return {}
    por_lema: dict[str, dict] = {}
    for item in verbos:
        lema = item.get("lema") if isinstance(item, dict) else None
        if not isinstance(lema, str):
            divergencias.append("verbo sem lema textual")
            continue
        if lema in por_lema:
            divergencias.append(f"lema repetido no arquivo: {lema}")
            continue
        por_lema[lema] = item
    return por_lema


def _comparar_verbo(esperado: VerboEsperado, item: dict, divergencias: list[str]) -> None:
    lema = esperado.lema
    chaves_esperadas = set(CHAVES_VERBO_BASE) | (set() if esperado.tipo is None else set(CHAVES_VOZ))
    extras = sorted(set(item) - chaves_esperadas)
    if extras:
        divergencias.append(f"{lema}: campos fora do esperado para o tipo: {', '.join(extras)}")
    if item.get("formas") != list(esperado.formas):
        divergencias.append(f"{lema}: formas diferem da seção 9 (conteúdo ou ordem)")
    tipo = item.get("tipo_sugerido")
    if tipo != esperado.tipo:
        divergencias.append(
            f"{lema}: tipo_sugerido esperado {esperado.tipo if esperado.tipo is not None else 'null (nulo da tabela)'}, "
            f"encontrado {tipo!r}"
        )
    if esperado.tipo is None:
        if any(chave in item for chave in CHAVES_VOZ):
            divergencias.append(f"{lema}: lema de tipo nulo não pode trazer subdivisão por voz")
        return
    for chave, esperada in (("ativas", esperado.ativas), ("participios", esperado.participios), ("reflexivas", esperado.reflexivas)):
        if item.get(chave) != list(esperada):
            divergencias.append(f"{lema}: subdivisão {chave} diverge da seção 9")


def verificar_lexico(dados: bytes, regras_md: str) -> RelatorioLexico:
    """Compara o conteúdo do léxico com a seção 9 de `regras_md`. Levanta LexicoDivergente com todos os motivos."""
    digest = sha256_bytes(dados)
    try:
        bruto = json.loads(dados.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise LexicoDivergente(["o arquivo não é JSON válido em UTF-8"]) from None
    esperados = tabela_secao9(regras_md)
    divergencias: list[str] = []
    por_lema = _verbos_do_arquivo(bruto, divergencias)

    versao = bruto.get("versao") if isinstance(bruto, dict) else None
    if not (isinstance(versao, int) and not isinstance(versao, bool) and versao > 0):
        divergencias.append("versao deve ser inteiro positivo")
    data = bruto.get("data") if isinstance(bruto, dict) else None
    if not isinstance(data, str):
        divergencias.append("data deve ser texto (metadado, sem valor esperado)")

    lemas_esperados = {e.lema for e in esperados}
    for faltando in sorted(lemas_esperados - set(por_lema)):
        divergencias.append(f"lema ausente no arquivo: {faltando}")
    for extra in sorted(set(por_lema) - lemas_esperados):
        divergencias.append(f"lema extra no arquivo, fora da seção 9: {extra}")
    for esperado in esperados:
        if esperado.lema in por_lema:
            _comparar_verbo(esperado, por_lema[esperado.lema], divergencias)

    if divergencias:
        raise LexicoDivergente(divergencias)
    return RelatorioLexico(sha256=digest, versao=versao, data=data, lemas=len(esperados))


def bloco_lexico(dados: bytes, regras_md: str, *, versao_regras: str = "v1") -> dict:
    """Bloco `lexico` do manifesto (etapa (ii)): o hash do arquivo verificado passa a ser o congelado.

    Recusa também quando o conteúdo confere, mas o sha256 do arquivo difere de `LEXICO_SHA256` (N2). A substituição
    não é automática: regenera-se o arquivo a partir da seção 9 da cópia congelada e registra-se a decisão e o novo
    hash, antes de qualquer sorteio (regras.md, seção 1). Sem esse registro, a recusa vale.
    """
    if versao_regras not in ("v1", "v2"):
        raise LexicoDivergente(["versao documental nao suportada"])
    relatorio = verificar_lexico(dados, regras_md)
    if relatorio.sha256 != LEXICO_SHA256:
        raise LexicoDivergente(
            [f"sha256 do arquivo {relatorio.sha256} difere do léxico congelado {LEXICO_SHA256}; a substituição exige "
             "regenerar a partir da seção 9 da cópia congelada e registrar a decisão e o novo hash (regras.md, seção 1)"]
        )
    return {
        "arquivo": ARQUIVO_LEXICO.name,
        "etapa": "(ii)",
        "verificado_contra": f"regras.md, seção 9, {versao_regras}",
        "sha256": relatorio.sha256,
        "sha256_constante_lexico": LEXICO_SHA256,
        "versao": relatorio.versao,
        "data": relatorio.data,
        "lemas": relatorio.lemas,
        "validado": True,
    }

