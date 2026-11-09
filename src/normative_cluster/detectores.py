"""Detectores de formas de referência não suportadas (tarefa 2.4; regras.md §5, itens (g) a (m)).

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

Este módulo não importa nada além da biblioteca padrão e de `texto.py`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.normative_cluster.texto import normalizar_texto

CONTADOR_RESOLUCAO = "mencao_resolucao_numerada"
CONTADOR_PORTARIA = "mencao_portaria_numerada"
CONTADOR_DECRETO = "mencao_decreto_numerada"
CONTADOR_LEI_NUMERACAO = "mencao_lei_numeracao_nao_suportada"
CONTADOR_LEI_DOIS_SEPARADORES = "mencao_lei_dois_separadores"
CONTADOR_INSTRUCAO_NORMATIVA = "mencao_instrucao_normativa"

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
