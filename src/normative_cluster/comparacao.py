"""Comparação entre partições: ARI e NMI aritmético (tarefa 3.6; regras.md §2 e §7; design.md §6).

Entrada: dois mapas identificador → rótulo sobre o **mesmo** conjunto de identificadores de `U_cmp`
(partição textual e partição de comunidades). O alinhamento é feito por identificador, nunca pela
ordem de apresentação; conjuntos diferentes são rejeitados com `ValueError`.

Classificação feita **antes** do cálculo: uma partição sem classe ou com uma única classe, ou com
todas as classes unitárias, torna a métrica não informativa. Nesse caso nenhum ARI nem NMI é
produzido (`None`), o motivo é registrado e o estado do resultado principal é `inconclusivo`
(regras.md §7, decisão D5). A classificação vem antes porque o scikit-learn 1.8.0 devolve ARI = 1,0 e
NMI = 1,0 para partições constantes, o que seria concordância aparente.

O NMI é o aritmético (`average_method="arithmetic"`) e vem acompanhado do número de grupos de cada
partição, porque ele infla com muitas classes unitárias.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Hashable, Mapping

from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

ESTADO_OK = "ok"
ESTADO_INCONCLUSIVO = "inconclusivo"


@dataclass(frozen=True)
class ResultadoComparacao:
    estado: str
    motivo: str | None
    metrica_informativa: bool
    ari: float | None
    nmi_aritmetico: float | None
    grupos_textual: int
    grupos_comunidades: int
    tamanhos_textual: dict[Hashable, int]
    tamanhos_comunidades: dict[Hashable, int]
    contingencia: tuple[dict[str, Any], ...]


def _motivo_nao_informativa(rotulos: list[Hashable]) -> str | None:
    if not rotulos:
        return "partição vazia"
    contagem = Counter(rotulos)
    if len(contagem) < 2:
        return "partição com uma única classe"
    if all(tamanho == 1 for tamanho in contagem.values()):
        return "partição com todas as classes unitárias"
    return None


class ParticoesIncompativeis(ValueError):
    """Conjuntos de IDs diferentes; nao e falha inesperada da metrica."""


def comparar_particoes(
    particao_textual: Mapping[str, Hashable], particao_comunidades: Mapping[str, Hashable]
) -> ResultadoComparacao:
    so_textual = set(particao_textual) - set(particao_comunidades)
    so_comunidades = set(particao_comunidades) - set(particao_textual)
    if so_textual or so_comunidades:
        raise ParticoesIncompativeis(
            "conjuntos de identificadores diferentes: "
            f"{len(so_textual)} só na partição textual, {len(so_comunidades)} só na de comunidades"
        )

    ids = sorted(particao_textual)
    rotulos_textual = [particao_textual[i] for i in ids]
    rotulos_comunidades = [particao_comunidades[i] for i in ids]
    tamanhos_textual = dict(Counter(rotulos_textual))
    tamanhos_comunidades = dict(Counter(rotulos_comunidades))
    contingencia = tuple(
        sorted(
            (
                {"rotulo_textual": a, "rotulo_comunidade": b, "contagem": total}
                for (a, b), total in Counter(zip(rotulos_textual, rotulos_comunidades)).items()
            ),
            key=lambda linha: (str(linha["rotulo_textual"]), str(linha["rotulo_comunidade"])),
        )
    )
    base = {
        "grupos_textual": len(tamanhos_textual),
        "grupos_comunidades": len(tamanhos_comunidades),
        "tamanhos_textual": tamanhos_textual,
        "tamanhos_comunidades": tamanhos_comunidades,
        "contingencia": contingencia,
    }

    motivos = []
    for rotulo_motivo, rotulos in (("partição textual", rotulos_textual), ("partição de comunidades", rotulos_comunidades)):
        motivo = _motivo_nao_informativa(rotulos)
        if motivo:
            motivos.append(f"{rotulo_motivo}: {motivo}")
    if motivos:
        return ResultadoComparacao(
            estado=ESTADO_INCONCLUSIVO,
            motivo="métrica não informativa (" + "; ".join(motivos) + "); decisão humana",
            metrica_informativa=False,
            ari=None,
            nmi_aritmetico=None,
            **base,
        )

    return ResultadoComparacao(
        estado=ESTADO_OK,
        motivo=None,
        metrica_informativa=True,
        ari=float(adjusted_rand_score(rotulos_textual, rotulos_comunidades)),
        nmi_aritmetico=float(normalized_mutual_info_score(rotulos_textual, rotulos_comunidades, average_method="arithmetic")),
        **base,
    )
