"""Léxico de busca congelado e busca de formas por campo (tarefa 2.5; regras.md §3 e §9).

O léxico vive em `lexico_busca.json`, com formas enumeradas explicitamente (sem gerador de flexão).
O arquivo é congelado: `LEXICO_SHA256` registra o hash sha256 do arquivo, e a carga recusa qualquer
conteúdo que não bata com ele. Acrescentar verbo ou forma exige reescrever o arquivo, registrar um
novo hash e refazer o congelamento antes do sorteio.

Regras aplicadas:
- formas em minúsculas e sem acentos, validadas pela mesma normalização do texto (`texto.py`);
- casamento por `\\b<forma>\\b` sobre o texto normalizado, **campo a campo** (ementa, `full_text` e cada
  chunk), nunca concatenados;
- dentro de um campo, uma forma mais longa vence a mais curta que começa na mesma posição (`revoga-se`
  não gera também `revoga`);
- verbo com `tipo_sugerido` nulo é só de busca: não produz aresta elegível nem coluna de divergência;
- o par capturado é não ordenado e sem tipo; par com tipo sugerido diferente do tipo da aresta conta
  como capturado com divergência.

A montagem dos pares a partir das janelas de sentença e dos identificadores resolvidos é feita em `tabela.py`
(tarefa 2.2) e `pares.py` (tarefa 2.5). `classificar_capturas` continua recebendo os pares já montados, e os testes
deste módulo usam pares sintéticos; a captura sobre as normas está em `tests/test_normative_cluster_pares.py`.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

from src.normative_cluster.texto import normalizar_texto

ARQUIVO_LEXICO = Path(__file__).with_name("lexico_busca.json")
# sha256 de lexico_busca.json, congelado na tarefa 2.5. Lote 5 (09/11/2026): acrescida a subdivisão por voz
# (ativas, participios, reflexivas) dos lemas de tipo não nulo, conforme regras.md, seção 9 (item J da 2.5).
LEXICO_SHA256 = "54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7"
TIPOS_SUGERIDOS = ("ALTERA", "REVOGA", None)


class LexicoAlterado(ValueError):
    """O conteúdo do léxico não bate com o hash congelado."""


class LexicoInvalido(ValueError):
    """O conteúdo do léxico não segue a estrutura ou a normalização declaradas."""


@dataclass(frozen=True)
class Verbo:
    """Verbo do léxico. As três listas de voz só existem nos lemas de tipo não nulo (regras.md, seção 9)."""

    lema: str
    formas: tuple[str, ...]
    tipo_sugerido: str | None
    ativas: tuple[str, ...] = ()
    participios: tuple[str, ...] = ()
    reflexivas: tuple[str, ...] = ()


@dataclass(frozen=True)
class Lexico:
    versao: int
    data: str
    verbos: tuple[Verbo, ...]
    sha256: str


@dataclass(frozen=True)
class Ocorrencia:
    campo: str
    lema: str
    forma: str
    tipo_sugerido: str | None
    inicio: int
    fim: int


@dataclass(frozen=True)
class ParBusca:
    origem: str
    destino: str
    tipo_sugerido: str | None


def sha256_bytes(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


_CHAVES_BASE = frozenset({"lema", "formas", "tipo_sugerido"})
_CHAVES_VOZ = frozenset({"ativas", "participios", "reflexivas"})


def _chaves_validas(item: dict) -> bool:
    """Lema de tipo não nulo pode trazer a subdivisão por voz; o de tipo nulo traz só as três chaves base."""
    if set(item) == _CHAVES_BASE:
        return True
    return item.get("tipo_sugerido") is not None and set(item) == _CHAVES_BASE | _CHAVES_VOZ


def _subdivisao_por_voz(
    item: dict, lema: str, tipo: str | None, formas: list
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Valida a subdivisão por voz: listas explícitas, disjuntas, e com soma igual a `formas` (regras.md, seção 9)."""
    if tipo is None:
        return (), (), ()
    if not _CHAVES_VOZ <= set(item):
        raise LexicoInvalido(f"{lema}: lema de tipo não nulo exige ativas, participios e reflexivas")
    listas = []
    for chave in ("ativas", "participios", "reflexivas"):
        valor = item[chave]
        if not isinstance(valor, list) or not valor or not all(isinstance(f, str) for f in valor):
            raise LexicoInvalido(f"{lema}: {chave} deve ser lista de textos não vazia")
        listas.append(tuple(valor))
    unidas = [f for lista in listas for f in lista]
    if len(set(unidas)) != len(unidas):
        raise LexicoInvalido(f"{lema}: forma repetida entre ativas, participios e reflexivas")
    if sorted(unidas) != sorted(formas):
        raise LexicoInvalido(f"{lema}: a união das listas de voz deve ser exatamente formas")
    return listas[0], listas[1], listas[2]


def ler_lexico(dados: bytes, *, sha256_esperado: str | None = None) -> Lexico:
    """Valida hash (quando informado) e estrutura. Qualquer divergência para o fluxo com erro nomeado."""
    digest = sha256_bytes(dados)
    if sha256_esperado is not None and digest != sha256_esperado:
        raise LexicoAlterado(f"léxico alterado: sha256 {digest} difere do congelado {sha256_esperado}")
    try:
        bruto = json.loads(dados.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise LexicoInvalido(f"léxico não é JSON válido: {erro}") from erro
    if not isinstance(bruto, dict) or set(bruto) != {"versao", "data", "verbos"}:
        raise LexicoInvalido("léxico deve ter exatamente as chaves versao, data e verbos")
    if not isinstance(bruto["verbos"], list) or not bruto["verbos"]:
        raise LexicoInvalido("lista de verbos vazia")

    verbos: list[Verbo] = []
    lemas: set[str] = set()
    formas_globais: set[str] = set()
    for indice, item in enumerate(bruto["verbos"]):
        if not isinstance(item, dict) or not _chaves_validas(item):
            raise LexicoInvalido(f"verbo {indice}: chaves devem ser lema, formas e tipo_sugerido")
        lema, formas, tipo = item["lema"], item["formas"], item["tipo_sugerido"]
        if not isinstance(lema, str) or not lema or normalizar_texto(lema) != lema:
            raise LexicoInvalido(f"verbo {indice}: lema deve estar em minúsculas e sem acentos")
        if lema in lemas:
            raise LexicoInvalido(f"lema repetido: {lema}")
        lemas.add(lema)
        if tipo not in TIPOS_SUGERIDOS:
            raise LexicoInvalido(f"{lema}: tipo_sugerido inválido: {tipo!r}")
        if not isinstance(formas, list) or not formas:
            raise LexicoInvalido(f"{lema}: formas deve ser lista não vazia")
        for forma in formas:
            if not isinstance(forma, str) or not forma or normalizar_texto(forma) != forma:
                raise LexicoInvalido(f"{lema}: forma {forma!r} deve estar em minúsculas e sem acentos")
            if forma in formas_globais:
                raise LexicoInvalido(f"forma {forma!r} declarada em mais de um lugar do léxico")
            formas_globais.add(forma)
        if len(set(formas)) != len(formas):
            raise LexicoInvalido(f"{lema}: forma repetida dentro do verbo")
        ativas, participios, reflexivas = _subdivisao_por_voz(item, lema, tipo, formas)
        verbos.append(
            Verbo(
                lema=lema,
                formas=tuple(formas),
                tipo_sugerido=tipo,
                ativas=ativas,
                participios=participios,
                reflexivas=reflexivas,
            )
        )
    return Lexico(versao=int(bruto["versao"]), data=str(bruto["data"]), verbos=tuple(verbos), sha256=digest)


def carregar_lexico(caminho: Path = ARQUIVO_LEXICO) -> Lexico:
    """Carrega o léxico versionado e recusa qualquer alteração em relação ao hash congelado."""
    return ler_lexico(Path(caminho).read_bytes(), sha256_esperado=LEXICO_SHA256)


def buscar_formas(campos: Mapping[str, str], lexico: Lexico) -> tuple[Ocorrencia, ...]:
    """Ocorrências de formas do léxico, aplicadas a cada campo separadamente (regras.md §9).

    `inicio` e `fim` indexam o texto **normalizado** do campo (N11, lote 5): não são evidência nem posição no original.
    A evidência de par é recortada da janela original (`janelas.py`), e a posição dela é do campo original.
    """
    pares = sorted(
        ((forma, verbo) for verbo in lexico.verbos for forma in verbo.formas),
        key=lambda par: (-len(par[0]), par[0]),
    )
    padroes = [(re.compile(r"\b" + re.escape(forma) + r"\b"), forma, verbo) for forma, verbo in pares]
    ocorrencias: list[Ocorrencia] = []
    for campo in sorted(campos):
        texto = campos[campo]
        if not isinstance(texto, str) or not texto.strip():
            continue
        normalizado = normalizar_texto(texto)
        ocupados: list[tuple[int, int]] = []
        achados: list[Ocorrencia] = []
        for padrao, forma, verbo in padroes:
            for casamento in padrao.finditer(normalizado):
                inicio, fim = casamento.span()
                if any(inicio < f and i < fim for i, f in ocupados):
                    continue
                ocupados.append((inicio, fim))
                achados.append(Ocorrencia(campo, verbo.lema, forma, verbo.tipo_sugerido, inicio, fim))
        ocorrencias.extend(sorted(achados, key=lambda o: o.inicio))
    return tuple(ocorrencias)


def par_nao_ordenado(origem: str, destino: str) -> tuple[str, str]:
    return tuple(sorted((origem, destino)))  # type: ignore[return-value]


def classificar_capturas(pares: Iterable[ParBusca], arestas: Iterable[tuple[str, str, str]]) -> dict:
    """Separa os pares da busca em capturados (presentes nas arestas elegíveis) e não capturados.

    `arestas` são (origem, destino, tipo) já elegíveis. Autorrelação na busca é descartada e contada.
    Divergência de tipo só existe quando o verbo tem `tipo_sugerido`; verbo só de busca não a produz.
    """
    tipos_por_par: dict[tuple[str, str], set[str]] = {}
    for origem, destino, tipo in arestas:
        if origem == destino:
            raise ValueError("autorrelação não é aresta elegível (regras.md §3)")
        tipos_por_par.setdefault(par_nao_ordenado(origem, destino), set()).add(tipo)

    capturados: list[dict] = []
    nao_capturados: list[dict] = []
    autorrelacoes = 0
    for par_busca in pares:
        if par_busca.tipo_sugerido not in TIPOS_SUGERIDOS:
            raise ValueError(f"tipo_sugerido inválido na busca: {par_busca.tipo_sugerido!r}")
        if par_busca.origem == par_busca.destino:
            autorrelacoes += 1
            continue
        par = par_nao_ordenado(par_busca.origem, par_busca.destino)
        if par in tipos_por_par:
            tipos = tipos_por_par[par]
            divergencia = None if par_busca.tipo_sugerido is None else par_busca.tipo_sugerido not in tipos
            capturados.append({
                "par": list(par),
                "tipo_sugerido": par_busca.tipo_sugerido,
                "tipos_aresta": sorted(tipos),
                "divergencia_tipo": divergencia,
            })
        else:
            nao_capturados.append({"par": list(par), "tipo_sugerido": par_busca.tipo_sugerido, "divergencia_tipo": None})
    return {
        "capturados": sorted(capturados, key=lambda r: r["par"]),
        "nao_capturados": sorted(nao_capturados, key=lambda r: r["par"]),
        "autorrelacoes_descartadas": autorrelacoes,
    }
