"""Detectores de formas de referência não suportadas (tarefa 2.4; regras.md §5, itens (g) a (m) e (p)).

Os detectores **contam** ocorrências e **nunca** resolvem referência nem criam aresta. São usados de duas formas:
- contagem por campo, na auditoria (parte [D6] da 2.1), reportada como limitação;
- F7(A) (regras.md §3): a menção que casa com um detector entra na cardinalidade da janela como não resolvida,
  deduplicada pela forma normalizada, para bloquear pares sem atribuir identidade.

Regras aplicadas:
- os padrões rodam sobre o texto normalizado (`texto.normalizar_texto`): minúsculas, sem acentos, `º` vira `o`,
  e `°` permanece; por isso `n.º` aparece como `n.o` e `nº` como `no`;
- a contagem é de **ocorrências**, não de normas distintas;
- a lista é fechada: `Resolução UNESP nº 9/2024` e variantes com órgão interposto não casam com (g) e continuam
  sem resolução e fora da cardinalidade, como limitação; o plural `as Leis 3/2000` também não casa.

Posição: `MencaoNaoSuportada.posicao` indexa o texto **normalizado** do campo (o que os padrões veem), e não o
texto original, porque a normalização NFKD altera comprimentos. A auditoria exige contagem por campo e forma,
não posição no original (regras.md, seção 5). Quem precisa do trecho original recorta a janela de evidência,
que usa índices originais (tarefa 2.2).

Detector residual (n), decisão F1 (regras.md, seção 5): `FormaLongaSemAno` e as funções abaixo contam a forma longa
numerada sem ano que o extrator não reconheceu. Não resolvem, não criam par e não entram em `DETECTORES`, para não
alterar os detectores (g) a (m). A comparação com os reconhecimentos do extrator é feita em `extrator.py`, na cópia
normalizada por linha ou na do campo, conforme o chamador.

Este módulo importa só a biblioteca padrão, `texto.py` e `identidade.numero_canonico` (sem ciclo com o extrator).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from src.normative_cluster.identidade import numero_canonico
from src.normative_cluster.texto import normalizar_texto

CONTADOR_RESOLUCAO = "mencao_resolucao_numerada"
CONTADOR_PORTARIA = "mencao_portaria_numerada"
CONTADOR_DECRETO = "mencao_decreto_numerada"
CONTADOR_LEI_NUMERACAO = "mencao_lei_numeracao_nao_suportada"
CONTADOR_LEI_DOIS_SEPARADORES = "mencao_lei_dois_separadores"
CONTADOR_INSTRUCAO_NORMATIVA = "mencao_instrucao_normativa"
CONTADOR_FORMA_LONGA_SEM_ANO = "mencao_forma_longa_sem_ano"
CONTADOR_POR_CURTO_AMBIGUO = "mencao_por_curto_ambiguo"

# Ordem fixa: a contagem por campo e a lista de menções seguem esta ordem na reprodução do relatório.
DETECTORES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (CONTADOR_RESOLUCAO, re.compile(r"\bresolucao\s+n(?:\.o|o|[.°])?\s+\d+(?:\.\d+)*\s*/\s*\d{2,4}\b")),
    (CONTADOR_PORTARIA, re.compile(r"\bportaria\s+n(?:\.o|o|[.°])?\s+\d+(?:\.\d+)*\s*/\s*\d{2,4}\b")),
    (CONTADOR_DECRETO, re.compile(r"\bdecreto\s+n(?:\.o|o|[.°])?\s+\d+(?:\.\d+)*\s*/\s*\d{2,4}\b")),
    # (j) e (k) compartilham o detector: `n.º` e `n°` com número de milhar e barra.
    (CONTADOR_LEI_NUMERACAO, re.compile(r"\blei\s+n(?:\.o|°)\s+\d+(?:\.\d+)*\s*/\s*\d{2,4}\b")),
    (CONTADOR_LEI_DOIS_SEPARADORES, re.compile(r"\blei\s+(?:no\s+)?\d+\.\d+\.\d+(?:\s*/\s*\d{2,4})?\b")),
    (
        CONTADOR_INSTRUCAO_NORMATIVA,
        re.compile(r"\binstrucao normativa\s+(?:n(?:\.o|o|[.°])?\s+)?\d+(?:\s*/\s*\d{2,4})?\b"),
    ),
    # (p), correção (o): a forma curta `por` não é mais referência, e `por N/AA` é contada aqui, sem resolver.
    (CONTADOR_POR_CURTO_AMBIGUO, re.compile(r"\bpor\s+\d+(?:\.\d+)*\s*/\s*\d{2,4}\b")),
)


@dataclass(frozen=True)
class MencaoNaoSuportada:
    """Ocorrência de forma não suportada: o contador que a conta, a forma normalizada e a posição normalizada."""

    contador: str
    forma: str
    posicao: int

    def chave_bruta(self) -> tuple[str, str]:
        """Chave de deduplicação da menção na cardinalidade (F7(A)): contador e forma normalizada."""
        return (self.contador, self.forma)


# Detector residual (n), regras.md, seção 5: tipo por extenso, marcador opcional e número, sem barra depois e
# sem prefixo de número maior. Roda na cópia normalizada por linha (janela) ou na do campo; não usa `de AAAA`.
_FORMA_LONGA_SEM_ANO = re.compile(
    r"\b(?P<tipo>resolucao|portaria|deliberacao|decreto)\b\s+(?:n(?:\.o|o|[.°])?\s+)?"
    r"(?P<numero>\d+(?:\.\d+)*)\b(?!\.\d)(?!\s*/)"
)


@dataclass(frozen=True)
class FormaLongaSemAno:
    """Candidato de (n): tipo, número normalizado pela seção 4, forma e posição na cópia examinada.

    Na cardinalidade, entra como `(tipo, número, null)`, não resolvido (F7(A)).
    """

    tipo: str
    numero: str
    forma: str
    posicao: int
    contador: str = CONTADOR_FORMA_LONGA_SEM_ANO

    def chave_bruta(self) -> tuple[str, str, None]:
        """Chave bruta `(tipo, número, null)` da cardinalidade F7(A)."""
        return (self.tipo, self.numero, None)


def candidatos_forma_longa(copia: str) -> tuple[FormaLongaSemAno, ...]:
    """Candidatos de (n) na cópia normalizada indicada, sem filtro por ocorrência."""
    return tuple(
        FormaLongaSemAno(m.group("tipo"), numero_canonico(m.group("numero")), m.group(0), m.start())
        for m in _FORMA_LONGA_SEM_ANO.finditer(copia)
    )


def remanescentes_forma_longa(
    candidatos: tuple[FormaLongaSemAno, ...], reconhecidos: Iterable[tuple[str, str, int]]
) -> tuple[FormaLongaSemAno, ...]:
    """Filtro por ocorrência (regras.md, seção 5): descarta o candidato que o extrator já reconheceu.

    É a mesma ocorrência quando o reconhecimento tem o mesmo início do token de tipo, o mesmo tipo e o mesmo número
    normalizado, com ou sem ano. `reconhecidos` são triplas `(tipo, número, início)` na **mesma** cópia dos
    candidatos.
    Reconhecimentos sem ano não apagam outra ocorrência, porque a comparação inclui o início.
    """
    ocorridos = {(tipo, numero, inicio) for tipo, numero, inicio in reconhecidos}
    return tuple(
        candidato
        for candidato in candidatos
        if (candidato.tipo, candidato.numero, candidato.posicao) not in ocorridos
    )


def mencoes_no_campo(texto: str) -> tuple[MencaoNaoSuportada, ...]:
    """Ocorrências de todos os detectores sobre o texto normalizado do campo, em ordem de posição."""
    if not isinstance(texto, str) or not texto.strip():
        return ()
    normalizado = normalizar_texto(texto)
    achados = [
        MencaoNaoSuportada(contador, casamento.group(0), casamento.start())
        for contador, padrao in DETECTORES
        for casamento in padrao.finditer(normalizado)
    ]
    return tuple(sorted(achados, key=lambda mencao: (mencao.posicao, mencao.contador)))
