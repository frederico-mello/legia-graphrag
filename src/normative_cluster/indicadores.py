"""Indicadores de auditoria sobre quadros julgados (tarefa 2.9, parte [S]; regras.md, seções 8 e 9).

Só calcula com referência humana aplicável: sem julgamento com avaliador e escopo lido, recusa. Denominador é
o de itens julgados com `escopo_lido` preenchido; item sem julgamento ou sem escopo fica fora e é contado à parte.
Incerteza: intervalo de Wilson de 95% para proporção simples, por quadro e por estrato. Estratos são reportados
separadamente, sem inferência global, e nenhuma estimativa vale para o corpus: todo indicador tem
`escopo_estimativa = "quadro"`. A inspeção dirigida (autorrelações) é descritiva e não vira taxa geral; a busca
por verbos é amostra de omissões e não gabarito de recall global.

Esta parte é sintética: os julgamentos reais dependem da tarefa 2.8, e o cálculo sobre os quadros reais também.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Sequence

Z_95 = 1.959963984540054
METODO_INCERTEZA = "intervalo de Wilson de 95% para proporção simples, por quadro e por estrato (regras.md, seção 9)"
ESCOPO_ESTIMATIVA = "quadro"
DECISOES = ("confirmada", "duvidosa", "nao_confirmada")
ESCOPOS_LIDOS = ("trecho", "documento_inteiro")

# tipo de quadro -> (natureza declarada, unidade do quadro)
TIPOS_QUADRO = {
    "autorrelacoes": ("inspecao_dirigida", "relação autorrelativa"),
    "relacoes_estratificadas": ("amostra_estratificada", "relação"),
    "documentos_independentes": ("amostra_independente", "documento"),
    "pares_capturados": ("quadro_de_busca_capturado", "par não ordenado"),
    "pares_nao_capturados": ("quadro_de_busca_nao_capturado", "par não ordenado"),
}
LIMITACAO_DIRIGIDA = "inspeção dirigida: proporção descritiva do quadro, não taxa geral e sem intervalo"
LIMITACOES_DE_BUSCA = (
    "amostra de omissões da busca por verbos: não é gabarito de recall global",
    "a proporção do quadro não é recuperação do corpus",
)
LIMITACAO_AVALIADOR_UNICO = "avaliador único também autor das decisões; sem concordância entre avaliadores"


class ReferenciaHumanaAusente(ValueError):
    """Não há julgamento com avaliador e escopo lido para o quadro. O indicador não é calculado."""


class JulgamentoInvalido(ValueError):
    """Valor fora do conjunto fechado de decisão ou de escopo lido. A entrada é recusada."""


@dataclass(frozen=True)
class Julgamento:
    """Julgamento de um item do quadro. `decisao` None significa item sem julgamento registrado."""

    item_id: str
    decisao: str | None
    escopo_lido: str | None = None
    avaliador: str | None = None
    estrato: str | None = None


@dataclass(frozen=True)
class Indicador:
    quadro: str
    tipo_quadro: str
    natureza: str
    unidade: str
    estrato: str | None
    populacao: int
    sem_julgamento: int
    sem_escopo: int
    numerador: int
    denominador: int
    proporcao: float
    ic95: tuple[float, float] | None
    metodo: str
    escopo_estimativa: str
    pesos: str
    limitacoes: tuple[str, ...]


def wilson(k: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Intervalo de Wilson para `k` sucessos em `n` julgamentos. Recusa `n` não positivo e `k` fora de [0, n]."""
    if n <= 0:
        raise ValueError("intervalo de Wilson exige n positivo")
    if not 0 <= k <= n:
        raise ValueError("intervalo de Wilson exige 0 <= k <= n")
    p = k / n
    z2 = z * z
    centro = (p + z2 / (2 * n)) / (1 + z2 / n)
    meio = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return (max(0.0, centro - meio), min(1.0, centro + meio))


def indicador(
    quadro: str,
    tipo_quadro: str,
    julgamentos: Sequence[Julgamento],
    populacao: int,
    estrato: str | None = None,
) -> Indicador:
    """Indicador de um quadro (ou de um estrato dele). Recusa sem referência humana aplicável."""
    if tipo_quadro not in TIPOS_QUADRO:
        raise ValueError(f"tipo de quadro desconhecido: {tipo_quadro!r}")
    natureza, unidade = TIPOS_QUADRO[tipo_quadro]
    sem_julgamento = 0
    sem_escopo = 0
    aplicaveis: list[Julgamento] = []
    for j in julgamentos:
        if j.decisao is None:
            sem_julgamento += 1
            continue
        if j.decisao not in DECISOES:
            raise JulgamentoInvalido(f"{j.item_id}: decisão fora do conjunto fechado: {j.decisao!r}")
        if j.escopo_lido is None:
            sem_escopo += 1
            continue
        if j.escopo_lido not in ESCOPOS_LIDOS:
            raise JulgamentoInvalido(f"{j.item_id}: escopo_lido fora do conjunto fechado: {j.escopo_lido!r}")
        if not j.avaliador:
            raise ReferenciaHumanaAusente(f"{quadro}: item julgado sem avaliador registrado")
        aplicaveis.append(j)
    if len(julgamentos) > populacao:
        raise ValueError(f"{quadro}: julgamentos ({len(julgamentos)}) excedem a população do quadro ({populacao})")
    n = len(aplicaveis)
    if n == 0:
        raise ReferenciaHumanaAusente(f"{quadro}: sem julgamento com escopo lido; referência humana não aplicável")
    k = sum(1 for j in aplicaveis if j.decisao == "confirmada")
    limitacoes = [LIMITACAO_AVALIADOR_UNICO]
    if natureza == "inspecao_dirigida":
        ic = None
        limitacoes.append(LIMITACAO_DIRIGIDA)
    else:
        ic = wilson(k, n)
    if natureza.startswith("quadro_de_busca"):
        limitacoes.extend(LIMITACOES_DE_BUSCA)
    return Indicador(
        quadro=quadro,
        tipo_quadro=tipo_quadro,
        natureza=natureza,
        unidade=unidade,
        estrato=estrato,
        populacao=populacao,
        sem_julgamento=sem_julgamento,
        sem_escopo=sem_escopo,
        numerador=k,
        denominador=n,
        proporcao=k / n,
        ic95=ic,
        metodo=METODO_INCERTEZA,
        escopo_estimativa=ESCOPO_ESTIMATIVA,
        pesos="não aplicável: sem inferência global; cada estrato é reportado separadamente (regras.md, seção 9)",
        limitacoes=tuple(limitacoes),
    )


def indicadores_por_estrato(
    quadro: str,
    tipo_quadro: str,
    julgamentos: Sequence[Julgamento],
    populacoes_por_estrato: Mapping[str, int],
) -> dict[str, Indicador]:
    """Um indicador por estrato, sem agregado global. Item sem estrato declarado, ou fora dos estratos, é recusado."""
    if not populacoes_por_estrato:
        raise ValueError(f"{quadro}: estratos não declarados")
    por_estrato: dict[str, list[Julgamento]] = {nome: [] for nome in populacoes_por_estrato}
    for j in julgamentos:
        if j.estrato not in por_estrato:
            raise ValueError(f"{quadro}: item {j.item_id} fora dos estratos declarados: {j.estrato!r}")
        por_estrato[j.estrato].append(j)
    return {
        nome: indicador(quadro, tipo_quadro, por_estrato[nome], populacoes_por_estrato[nome], estrato=nome)
        for nome in populacoes_por_estrato
    }
