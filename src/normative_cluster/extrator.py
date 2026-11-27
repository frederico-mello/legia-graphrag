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
- (l): `Lei 1.234.567/2000` não é reconhecida, e a menção é contada por `mencao_lei_dois_separadores`;
- (o): fronteira de palavra à esquerda em **todos** os padrões de tipo, e Portaria só por extenso. A forma curta
  `por` deixa de ser referência, porque `Revoga o ato, por 10/12 meses.` não é Portaria 10/2012; a menção `por N/AA`
  é contada por `mencao_por_curto_ambiguo` (item (p), `detectores.py`).

As correções (b), (d) e (e) são de identidade, colisão e fallback, e ficam em `identidade.py` e `auditoria.py`.

As referências rodam sobre o texto normalizado **por linha**: `normalizar_texto` em cada linha, com as quebras
(CRLF, LF e CR, regras.md §3) preservadas como quebra de linha. Assim `de AAAA` não cruza quebra de linha, como o `.`
do legado. A posição de cada referência é a dessa cópia por linha. Os detectores de menção rodam sobre
`normalizar_texto` do campo inteiro (regras.md §5), e a posição da menção é a dessa cópia. A janela de evidência usa
índices originais (regras.md §3): a tarefa 2.2 recorta o campo original antes de chamar `extrair`.

Este módulo extrai. Os detectores de formas não suportadas (itens (g) a (m) e (p), tarefas 2.4 e 2.3) estão
em `detectores.py`, e a janela, a cardinalidade e o par são da tarefa 2.2. Não resolve referência.
Dependências: biblioteca padrão e módulos do próprio pacote.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.normative_cluster.detectores import (
    FormaLongaSemAno,
    MencaoNaoSuportada,
    candidatos_forma_longa,
    mencoes_no_campo,
    remanescentes_forma_longa,
)
from src.normative_cluster.identidade import chave_canonica, numero_canonico
from src.normative_cluster.texto import mapa_posicoes_nao_brancas, normalizar_texto

# Número: milhar com um único separador (`10.261`) ou dígitos. O lookahead recusa casar parte de `1.234.567`.
_NUMERO = r"(\d{1,3}\.\d{3}|\d+)(?!\.?\d)"
# Ano de dois ou quatro dígitos depois da barra. Nas formas longas, o `de AAAA` é lido em `_LONGA_ANO`.
_ANO = r"(\d{2,4})(?!\d)"

# Menção de outra norma. Na Lei e na Lei Complementar, o intervalo entre o número e o `de AAAA` (`_ENTRE_LEI`) não
# a atravessa, para não atribuir a uma norma o ano de outra (regras.md §3: menções distintas não se completam).
# Nas formas longas de Resolução, Portaria e Deliberação, o intervalo é examinado por lookahead (`_LONGA_ANO`): a
# menção casa só até o número, e a seguinte não é consumida (revisão do lote 4, B6). Se o intervalo tem outra norma,
# a referência sai sem ano, e não recebe o `de AAAA` dela (B5; regras.md §3 e §4: abster, não atribuir).
# Nenhum intervalo atravessa quebra de linha, como o `.` do legado: `[^\n]` no lugar de `.`.
_OUTRA_NORMA = r"\b(?:lei|decreto|portaria|resolucao|res|deliberacao|delib|instrucao)\b"
_OUTRA_NORMA_RE = re.compile(_OUTRA_NORMA)
_ENTRE_LEI = r"(?:(?!" + _OUTRA_NORMA + r")[^\n]){1,40}?"
_ENTRE_LONGA = r"[^\n]{1,40}?"
# Formas longas: o número casa sozinho, e o intervalo até `de AAAA` fica no lookahead (`tail` é o trecho, `entre` o
# intervalo, `ano` o ano). Sem `de AAAA` no intervalo, não há referência, como no legado.
_LONGA_ANO = r"(?=(?P<tail>(?P<entre>" + _ENTRE_LONGA + r")de\s+(?P<ano>\d{4})(?!\d)))"

# Fronteira de palavra à esquerda (regras.md §5, correção (o)): o tipo não casa dentro de palavra, como em
# `importaria 50/2024`. É aplicada em um único ponto a todos os padrões de tipo: Lei, curtos e longos.
_FRONTEIRA = r"(?<!\w)"

# Lei e Lei Complementar: um padrão por ocorrência, com ano opcional (correção (c)).
_LEI = re.compile(
    _FRONTEIRA + r"lei(?P<complementar>\s*complementar)?\s*(?:n?[ºo.]?\s*)?"
    r"(?P<numero>\d{1,3}\.\d{3}|\d+)(?!\.?\d)"
    r"(?:\s*/\s*(?P<ano_barra>\d{2,4})(?!\d)|" + _ENTRE_LEI + r"\bde\s+(?P<ano_de>\d{4})(?!\d))?"
)

# Demais tipos, formato curto de `parse_citations`, sem `lei` (que tem o padrão acima). Formato longo: `_LONGOS`.
# Grupo 1 = número, grupo 2 = ano. Os padrões rodam sobre texto já normalizado (sem acentos, em minúsculas).
_CURTOS = (
    ("resolucao", r"res(?:olu[c]ao)?\.?\s*unesp\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("resolucao", r"res(?:olu[c]ao)?\.?\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("portaria", r"portaria\.?\s*unesp\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("portaria", r"portaria\.?\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("deliberacao", r"delib(?:eracao)?\.?\s*unesp\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("deliberacao", r"delib(?:eracao)?\.?\s*" + _NUMERO + r"\s*/\s*" + _ANO),
    ("decreto", r"decreto(?:\s*lei)?\.?\s*" + _NUMERO + r"\s*/\s*" + _ANO),
)
_LONGOS = (
    ("resolucao", r"res(?:olu[c]ao)?\s*(?:unesp\s*)?n[ºo.]?\s*" + _NUMERO + _LONGA_ANO),
    (
        "portaria",
        r"portaria(?:\s+normativa|\s+capes)?\s*(?:unesp\s*)?n[ºo.]?\s*" + _NUMERO + _LONGA_ANO,
    ),
    ("deliberacao", r"delib(?:eracao)?\s*(?:unesp\s*)?n[ºo.]?\s*" + _NUMERO + _LONGA_ANO),
)

_PADROES = tuple((tipo, re.compile(_FRONTEIRA + padrao)) for tipo, padrao in _CURTOS)
_PADROES_LONGOS = tuple((tipo, re.compile(_FRONTEIRA + padrao)) for tipo, padrao in _LONGOS)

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
class Extracao:
    """Resultado da extração. `referencias` são as distintas; `reconhecidas` são todos os reconhecimentos, antes da
    deduplicação, na cópia normalizada por linha (F1, detector (n): a comparação de ocorrência usa esta lista).
    """

    referencias: tuple[Referencia, ...]
    mencoes_nao_suportadas: tuple[MencaoNaoSuportada, ...]
    reconhecidas: tuple[Referencia, ...] = ()


_QUEBRA = re.compile(r"\r\n|\r|\n")


def _normalizar_por_linha(texto: str) -> str:
    """`normalizar_texto` em cada linha, com as quebras (CRLF, LF e CR) preservadas (regras.md §3).

    Com a normalização do campo inteiro, a quebra virava espaço, e o `de AAAA` cruzava linhas (o legado não cruza).
    """
    return "\n".join(normalizar_texto(linha) for linha in _QUEBRA.split(texto))


def extrair(texto: str | None) -> Extracao:
    """Referências distintas por `(tipo, número, ano)`, na ordem do texto, e as menções não suportadas."""
    if not isinstance(texto, str) or not texto.strip():
        return Extracao((), ())
    normalizado = _normalizar_por_linha(texto)
    achados = [_de_lei(m) for m in _LEI.finditer(normalizado)]
    for tipo, padrao in _PADROES:
        achados.extend(_de_padrao(tipo, m) for m in padrao.finditer(normalizado))
    for tipo, padrao in _PADROES_LONGOS:
        achados.extend(_de_longa(tipo, m) for m in padrao.finditer(normalizado))
    achados.sort(key=lambda ref: ref.posicao)
    distintas: dict[tuple[str, str, int | None], Referencia] = {}
    for ref in achados:
        distintas.setdefault((ref.tipo, ref.numero, ref.ano), ref)
    # Detectores sobre normalizar_texto do campo inteiro (regras.md §5): a quebra de linha vira espaço. Por linha,
    # `Instrução\nNormativa` não casava o espaço literal de (m) (revisão do lote 4, B4). Lote 5: os detectores
    # vivem em `detectores.py`, com os itens (g) a (m) da tarefa 2.4.
    return Extracao(tuple(distintas.values()), mencoes_no_campo(texto), tuple(achados))


def formas_longas_sem_ano_da_janela(
    texto: str | None, extracao: Extracao | None = None
) -> tuple[FormaLongaSemAno, ...]:
    """Detector (n) na cópia normalizada por linha da janela, o sistema de coordenadas da extração (seção 3).

    `extracao` pode ser passada para evitar nova extração; os reconhecimentos e os candidatos ficam na mesma cópia.
    """
    if not isinstance(texto, str) or not texto.strip():
        return ()
    if extracao is None:
        extracao = extrair(texto)
    reconhecidos = [(r.tipo, r.numero, r.posicao) for r in extracao.reconhecidas]
    return remanescentes_forma_longa(candidatos_forma_longa(_normalizar_por_linha(texto)), reconhecidos)


def formas_longas_sem_ano_do_campo(texto: str | None) -> tuple[FormaLongaSemAno, ...]:
    """Contagem por campo do detector (n): candidatos na cópia normalizada do campo (regras.md, seção 5).

    Os reconhecimentos do extrator estão na cópia por linha; são traduzidos para a cópia do campo pelo mapa de
    posições antes da comparação de ocorrência. Só os remanescentes contam em `mencao_forma_longa_sem_ano`.
    """
    if not isinstance(texto, str) or not texto.strip():
        return ()
    por_linha = _normalizar_por_linha(texto)
    do_campo = normalizar_texto(texto)
    mapa = mapa_posicoes_nao_brancas(por_linha, do_campo)
    reconhecidos = [(r.tipo, r.numero, mapa[r.posicao]) for r in extrair(texto).reconhecidas]
    return remanescentes_forma_longa(candidatos_forma_longa(do_campo), reconhecidos)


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


def _de_longa(tipo: str, m: re.Match[str]) -> Referencia:
    """Forma longa. Com outra norma no intervalo, a referência sai sem ano (B5): o `de AAAA` não é desta menção.

    A forma inclui o intervalo e o `de AAAA` só quando o ano é atribuído, como no legado.
    """
    numero = numero_canonico(m.group(1))
    if _OUTRA_NORMA_RE.search(m.group("entre")):
        return Referencia(tipo=tipo, numero=numero, ano=None, forma=m.group(0), posicao=m.start())
    return Referencia(
        tipo=tipo, numero=numero, ano=_ano(m.group("ano")), forma=m.group(0) + m.group("tail"), posicao=m.start()
    )


def _montar(tipo: str, numero_bruto: str, ano_bruto: str | None, m: re.Match[str]) -> Referencia:
    return Referencia(
        tipo=tipo,
        numero=numero_canonico(numero_bruto),
        ano=None if ano_bruto is None else _ano(ano_bruto),
        forma=m.group(0),
        posicao=m.start(),
    )
