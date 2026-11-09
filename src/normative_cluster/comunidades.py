"""Comunidades sobre o grafo induzido (tarefa 3.5, parte [S]; regras.md §2, §5 e §7; design.md §5).

Louvain e modularidade rodam sobre `U_cmp` (normas com ao menos uma aresta elegível), porque comparação
e modularidade são calculadas só sobre `U_cmp` (regras.md §2). Parâmetros fixos de `parametros.py`:
`louvain_communities(seed=42, resolution=1.0, weight=None)`, e `weight=None` também na modularidade.

Regras aplicadas:
- grafo sem arestas (`m == 0`): a guarda roda **antes** da biblioteca; modularidade é `None`, a
  partição não é calculada e o resultado é inconclusivo. No networkx 3.6.1 a modularidade de um grafo
  sem arestas lança `ZeroDivisionError`, e a guarda evita essa chamada;
- partição degenerada (uma comunidade; todas unitárias; ou k efetivo menor que 2 no lado textual)
  deixa o resultado principal inconclusivo, conforme D5. Esta função não produz ARI nem NMI: a
  comparação (3.6) recusa a partição degenerada com a mesma classificação;
- coincidência com componentes é reportada lado a lado com o número de comunidades e de componentes.
  Quando o número de comunidades iguala o de componentes não unitários, a coincidência é marcada como
  trivial por construção. Nunca é tratada como rejeição automática nem como concordância substantiva;
- a causa de granularidade é declarada quando o número de comunidades excede o k máximo testado.

Premissa registrada: a marcação de trivialidade segue a regra literal de regras.md §7 (igualdade de
números). A igualdade entre os conjuntos de comunidades e de componentes é reportada à parte.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Mapping

import networkx as nx
from networkx.algorithms import community as nxc

from src.normative_cluster.grafo import GrafoInduzido
from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO

_GRAFO = PARAMETROS_DO_ESTUDO["grafo"]

ESTADO_OK = "ok"
ESTADO_INCONCLUSIVO = "inconclusivo"
MOTIVO_SEM_ARESTAS = "grafo sem arestas: modularidade ausente (None) e partição não calculada"
MOTIVO_PARTICAO_VAZIA = "partição vazia"
MOTIVO_UMA_COMUNIDADE = "partição com uma única comunidade"
MOTIVO_TODAS_UNITARIAS = "partição com todas as comunidades unitárias"
MOTIVO_K_EFETIVO = "k efetivo menor que 2 no lado textual"


@dataclass(frozen=True)
class ResultadoComunidades:
    estado: str
    motivo: str | None
    particao: dict[str, int] | None
    n_comunidades: int
    tamanhos: tuple[int, ...]
    modularidade: float | None
    graus: dict[str, int]
    n_componentes: int
    n_componentes_nao_unitarios: int
    coincidencia_com_componentes: bool | None
    coincidencia_trivial_por_construcao: bool | None
    causa_granularidade: str | None
    k_efetivo: int | None
    k_maximo_testado: int
    isolados_no_corpus: int
    tratada_como_rejeicao_automatica: bool = False
    tratada_como_concordancia_substantiva: bool = False


def classificar_particao(particao: Mapping[str, int], k_efetivo: int | None = None) -> list[str]:
    """Predicados de degenerescência de regras.md §7. Lista vazia quando a partição é avaliável."""
    motivos: list[str] = []
    if k_efetivo is not None and k_efetivo < 2:
        motivos.append(MOTIVO_K_EFETIVO)
    if not particao:
        motivos.append(MOTIVO_PARTICAO_VAZIA)
        return motivos
    contagem = Counter(particao.values())
    if len(contagem) == 1:
        motivos.append(MOTIVO_UMA_COMUNIDADE)
    elif all(tamanho == 1 for tamanho in contagem.values()):
        motivos.append(MOTIVO_TODAS_UNITARIAS)
    return motivos


def detectar_comunidades(grafo: GrafoInduzido, *, k_efetivo: int | None, k_maximo_testado: int) -> ResultadoComunidades:
    """Louvain sobre U_cmp, com modularidade, componentes, coincidência e causa de granularidade."""
    nos = sorted(grafo.u_cmp)
    G = nx.Graph()
    G.add_nodes_from(nos)
    G.add_edges_from(sorted(grafo.arestas))
    graus = {no: int(grau) for no, grau in sorted(G.degree())}
    componentes = [sorted(c) for c in nx.connected_components(G)]
    nao_unitarios = sum(1 for c in componentes if len(c) >= 2)
    isolados = len(grafo.isolados)

    if G.number_of_edges() == 0:
        # Guarda antes da biblioteca: modularidade de grafo sem arestas lança ZeroDivisionError.
        return ResultadoComunidades(
            estado=ESTADO_INCONCLUSIVO,
            motivo=MOTIVO_SEM_ARESTAS,
            particao=None,
            n_comunidades=0,
            tamanhos=(),
            modularidade=None,
            graus=graus,
            n_componentes=len(componentes),
            n_componentes_nao_unitarios=nao_unitarios,
            coincidencia_com_componentes=None,
            coincidencia_trivial_por_construcao=None,
            causa_granularidade=None,
            k_efetivo=k_efetivo,
            k_maximo_testado=k_maximo_testado,
            isolados_no_corpus=isolados,
        )

    comunidades = nxc.louvain_communities(
        G, seed=_GRAFO["louvain_seed"], resolution=_GRAFO["louvain_resolution"], weight=_GRAFO["weight"]
    )
    ordenadas = sorted((sorted(c) for c in comunidades), key=lambda c: c[0])
    particao = {no: indice for indice, comunidade in enumerate(ordenadas) for no in comunidade}
    modularidade = float(nxc.modularity(G, ordenadas, weight=_GRAFO["weight"]))

    coincide = {frozenset(c) for c in ordenadas} == {frozenset(c) for c in componentes}
    trivial = len(ordenadas) == nao_unitarios
    causa = None
    if len(ordenadas) > k_maximo_testado:
        causa = (
            f"número de comunidades ({len(ordenadas)}) maior que o k máximo testado ({k_maximo_testado}): "
            "concordância baixa esperada por construção de granularidade (regras.md §7)"
        )
    motivos = classificar_particao(particao, k_efetivo)
    estado = ESTADO_INCONCLUSIVO if motivos else ESTADO_OK
    return ResultadoComunidades(
        estado=estado,
        motivo=("; ".join(motivos) + "; decisão humana") if motivos else None,
        particao=particao,
        n_comunidades=len(ordenadas),
        tamanhos=tuple(sorted((len(c) for c in ordenadas), reverse=True)),
        modularidade=modularidade,
        graus=graus,
        n_componentes=len(componentes),
        n_componentes_nao_unitarios=nao_unitarios,
        coincidencia_com_componentes=coincide,
        coincidencia_trivial_por_construcao=trivial,
        causa_granularidade=causa,
        k_efetivo=k_efetivo,
        k_maximo_testado=k_maximo_testado,
        isolados_no_corpus=isolados,
    )
