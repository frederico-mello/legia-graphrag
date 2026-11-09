"""Extrator de referências do fluxo normativo (tarefa 2.3; regras.md §4 e §5).

É uma **cópia isolada** de `parse_citations` (`src/evaluation/metrics.py`), e não uma importação. A correção
(c) exige distinguir ano ausente de ano padrão, e o legado perde essa informação em `_norm_year`, que devolve
2000 para ano ausente. O módulo legado não é alterado, e este pacote não importa `src.evaluation` nem `src.enrich`.

Correções aplicadas na cópia (regras.md §5, lista fechada):
- (a) número: o separador de milhar sai da chave (`10.261` e `10261` dão `10261`, por `numero_canonico`);
- (c) ano ausente: `Lei [Complementar] 123` vira referência **sem ano**, não resolvida, e nunca 2000;
- padrão único por ocorrência de Lei ou Lei Complementar, com ano opcional (tarefa 2.3): `Lei Complementar
  nº 123/2023` gera uma referência, e não também a versão sem ano que o legado produz;
- (f): `Instrução Normativa` não resolve, e a menção é contada por `mencao_instrucao_normativa`;
- (l): `Lei 1.234.567/2000` não é reconhecida, e a menção é contada por `mencao_lei_dois_separadores`.

As correções (b), (d) e (e) são de identidade, colisão e fallback, e ficam em `identidade.py` e `auditoria.py`.

Os padrões rodam sobre o texto de `normalizar_texto` (minúsculas, sem acentos, espaços colapsados). A posição
registrada é a da cópia normalizada, como pede regras.md §4, porque a normalização altera comprimentos.

Este módulo extrai e conta. Não monta janela, cardinalidade nem par (tarefa 2.2) e não resolve referência.
Dependências: biblioteca padrão e módulos do próprio pacote.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.normative_cluster.identidade import chave_canonica, numero_canonico
from src.normative_cluster.texto import normalizar_texto

# Número: milhar com um único separador (`10.261`) ou dígitos. O lookahead recusa casar parte de `1.234.567`.
_NUMERO = r"(\d{1,3}\.\d{3}|\d+)(?!\.?\d)"
# Ano de dois ou quatro dígitos depois da barra; ano de quatro dígitos depois de `de`, como no cabeçalho.
_ANO = r"(\d{2,4})(?!\d)"
_ANO4 = r"(\d{4})(?!\d)"

# Lei e Lei Complementar: um padrão por ocorrência, com ano opcional (correção (c)). O `de AAAA` é procurado
# até 40 caracteres e sem atravessar outra ocorrência de `lei`, para não atribuir a um o ano do outro.
_LEI = re.compile(
    r"\blei(?P<complementar>\s*complementar)?\s*(?:n?[ºo.]?\s*)?"
    r"(?P<numero>\d{1,3}\.\d{3}|\d+)(?!\.?\d)"
    r"(?:\s*/\s*(?P<ano_barra>\d{2,4})(?!\d)|(?:(?!\blei\b).){1,40}?\bde\s+(?P<ano_de>\d{4})(?!\d))?"
)

# Demais tipos: formato curto e formato longo de `parse_citations`, sem `lei`, que tem o padrão acima.
# Grupo 1 = número, grupo 2 = ano. Os padrões rodam sobre texto já normalizado (sem acentos, em minúsculas).
_CURTOS = (
    ("resolucao", r"res(?:olu[c]ao)?\.?\s*unesp\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("resolucao", r"res(?:olu[c]ao)?\.?\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("portaria", r"por(?:taria)?\.?\s*unesp\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("portaria", r"por(?:taria)?\.?\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("deliberacao", r"delib(?:eracao)?\.?\s*unesp\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("deliberacao", r"delib(?:eracao)?\.?\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("decreto", r"decreto(?:\s*lei)?\.?\s*" + _NUMERO + r"\s*/\s*" + _ANO),
)
_LONGOS = (
    ("resolucao", r"res(?:olu[c]ao)?\s*(?:unesp\s*)?n[ºo.]?\s*" + _NUMERO + r".{1,40}?de\s+" + _ANO4),
    (
        "portaria",
        r"por(?:taria)?(?:\s+normativa|\s+capes)?\s*(?:unesp\s*)?n[ºo.]?\s*" + _NUMERO + r".{1,40}?de\s+" + _ANO4,
    ),
    ("deliberacao", r"delib(?:eracao)?\s*(?:unesp\s*)?n[ºo.]?\s*" + _NUMERO + r".{1,40}?de\s+" + _ANO4),
)

_PADROES = tuple((tipo, re.compile(padrao)) for tipo, padrao in _CURTOS + _LONGOS)

# Formas não suportadas (regras.md §5): contam e nunca resolvem nem criam referência. Esta tarefa implementa
# os detectores de (l) e (m), que o texto de 2.3 exige; os de (g) a (k) são da tarefa 2.4.
_DETECTORES = (
    ("mencao_lei_dois_separadores", re.compile(r"\blei\s+(?:no\s+)?\d+\.\d+\.\d+(?:\s*/\s*\d{2,4})?\b")),
    (
        "mencao_instrucao_normativa",
        re.compile(r"\binstrucao normativa\s+(?:n(?:\.o|o|[.°])?\s+)?\d+(?:\s*/\s*\d{2,4})?\b"),
    ),
)


@dataclass(frozen=True)
class Referencia:
    """Referência extraída de um campo. `ano` é None quando o texto não traz ano: não tem chave e não resolve."""

    tipo: str
    numero: str
    ano: int | None
    forma: str
    posicao: int

    def chave(self) -> tuple[str, str, int] | None:
        """Tripla canônica `(tipo, número, ano)` da identidade, ou None sem ano (regras.md §4)."""
        return chave_canonica(self.tipo, self.numero, self.ano)


@dataclass(frozen=True)
class MencaoNaoSuportada:
    """Ocorrência de forma não suportada: o contador que a conta, a forma normalizada e a posição."""

    contador: str
    forma: str
    posicao: int


@dataclass(frozen=True)
class Extracao:
    referencias: tuple[Referencia, ...]
    mencoes_nao_suportadas: tuple[MencaoNaoSuportada, ...]


def extrair(texto: str | None) -> Extracao:
    """Referências distintas por `(tipo, número, ano)`, na ordem do texto, e as menções não suportadas."""
    if not isinstance(texto, str) or not texto.strip():
        return Extracao((), ())
    normalizado = normalizar_texto(texto)
    achados = [_de_lei(m) for m in _LEI.finditer(normalizado)]
    for tipo, padrao in _PADROES:
        achados.extend(_de_padrao(tipo, m) for m in padrao.finditer(normalizado))
    achados.sort(key=lambda ref: ref.posicao)
    distintas: dict[tuple[str, str, int | None], Referencia] = {}
    for ref in achados:
        distintas.setdefault((ref.tipo, ref.numero, ref.ano), ref)
    mencoes = sorted(
        (
            MencaoNaoSuportada(contador, m.group(0), m.start())
            for contador, padrao in _DETECTORES
            for m in padrao.finditer(normalizado)
        ),
        key=lambda mencao: mencao.posicao,
    )
    return Extracao(tuple(distintas.values()), tuple(mencoes))


def _ano(bruto: str) -> int:
    """Ano de dois ou quatro dígitos, na janela de 1990 a 2099 do legado. Ano ausente nunca chega aqui."""
    n = int(bruto)
    if n < 100:
        return 2000 + n if n < 90 else 1900 + n
    return n


def _de_lei(m: re.Match[str]) -> Referencia:
    tipo = "lei_complementar" if m.group("complementar") else "lei"
    return _montar(tipo, m.group("numero"), m.group("ano_barra") or m.group("ano_de"), m)


def _de_padrao(tipo: str, m: re.Match[str]) -> Referencia:
    return _montar(tipo, m.group(1), m.group(2), m)


def _montar(tipo: str, numero_bruto: str, ano_bruto: str | None, m: re.Match[str]) -> Referencia:
    return Referencia(
        tipo=tipo,
        numero=numero_canonico(numero_bruto),
        ano=None if ano_bruto is None else _ano(ano_bruto),
        forma=m.group(0),
        posicao=m.start(),
    )
