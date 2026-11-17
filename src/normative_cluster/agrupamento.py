"""Seleção de k por silhouette cosseno (tarefa 3.4; regras.md §2, §6 e §7; design.md §4 e §6).

Entrada mínima (contrato provisório): uma matriz TF-IDF já pronta, com uma linha por identificador
de `U_cmp`, e o número de arestas elegíveis do grafo induzido (tarefa 3.2). A vetorização (3.3)
ainda está pausada, por isso esta função não exclui linha de vetor zero: ela recusa a entrada e
manda a exclusão para a etapa de vetorização.

Regras aplicadas, na ordem:
1. viabilidade antes de qualquer k: `|U_cmp| >= 30` e arestas elegíveis `>= 10`; abaixo disso o
   resultado é inconclusivo e o KMeans não roda;
2. k de 2 a `min(10, n - 1)`, com `KMeans(random_state=42, n_init=10)` ajustado sobre toda a
   população de `U_cmp`, em ordem lexicográfica dos identificadores;
3. silhouette cosseno calculada na amostra fixa: a população inteira quando tem até 2.000
   identificadores; acima disso, `numpy.random.default_rng(42).choice` sobre a lista ordenada, com os
   índices sorteados reordenados, para manter a ordem lexicográfica (premissa registrada);
4. candidato válido: k efetivo `>= 2` e a amostra com entre 2 e `tamanho da amostra - 1` rótulos;
   candidato inválido fica registrado com a falha, sem ser avaliado;
5. escolhe o maior silhouette válido; em empate, o menor k; sem candidato válido, o resultado
   principal é inconclusivo para decisão humana.

Não há parâmetro, leitura ou cálculo de ARI, NMI ou número de comunidades: o k é escolhido só com
critério textual, como manda a spec.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np
from scipy import sparse
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

from src.normative_cluster.diretorio import sha256_bytes
from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO

_AGRUPAMENTO = PARAMETROS_DO_ESTUDO["agrupamento"]
_VIABILIDADE = PARAMETROS_DO_ESTUDO["viabilidade"]

ESTADO_OK = "ok"
ESTADO_INCONCLUSIVO = "inconclusivo"


@dataclass(frozen=True)
class Viabilidade:
    viavel: bool
    motivos: tuple[str, ...]


@dataclass(frozen=True)
class ResultadoSelecaoK:
    estado: str
    motivo: str | None
    k_escolhido: int | None
    rotulos_textuais: dict[str, int]
    candidatos: tuple[dict[str, Any], ...]
    amostra: dict[str, Any] | None


def avaliar_viabilidade(n_u_cmp: int, arestas_elegiveis: int) -> Viabilidade:
    """Limiar de viabilidade de regras.md §2 e §7: `|U_cmp| < 30` ou arestas `< 10` é inconclusivo."""
    motivos = []
    if n_u_cmp < _VIABILIDADE["min_u_cmp"]:
        motivos.append(f"|U_cmp| = {n_u_cmp} abaixo do mínimo de {_VIABILIDADE['min_u_cmp']}")
    if arestas_elegiveis < _VIABILIDADE["min_arestas_elegiveis"]:
        motivos.append(
            f"arestas elegíveis do grafo induzido = {arestas_elegiveis} abaixo do mínimo de {_VIABILIDADE['min_arestas_elegiveis']}"
        )
    return Viabilidade(viavel=not motivos, motivos=tuple(motivos))


def amostra_fixa_de_indices(n: int, tamanho_max: int = _AGRUPAMENTO["silhouette_amostra_max"]) -> list[int]:
    """Índices (na lista já ordenada) da amostra de silhouette. Até `tamanho_max`, a população inteira."""
    if n <= tamanho_max:
        return list(range(n))
    rng = np.random.default_rng(_AGRUPAMENTO["amostra_rng_seed"])
    return sorted(int(i) for i in rng.choice(n, size=tamanho_max, replace=False))


class EntradaAgrupamentoInvalida(ValueError):
    """Recusa conhecida da entrada, compativel com consumidores de ValueError."""


def _validar_entrada(ids: Sequence[str], matriz: Any) -> None:
    if not all(isinstance(i, str) and i for i in ids):
        raise EntradaAgrupamentoInvalida("identificadores devem ser textos não vazios")
    if len(set(ids)) != len(ids):
        raise EntradaAgrupamentoInvalida("identificadores duplicados na matriz de entrada")
    if matriz.shape[0] != len(ids):
        raise EntradaAgrupamentoInvalida(f"matriz com {matriz.shape[0]} linha(s) para {len(ids)} identificador(es)")


def selecionar_k(ids: Sequence[str], matriz: Any, *, arestas_elegiveis: int) -> ResultadoSelecaoK:
    """Escolhe k pelo maior silhouette cosseno válido. `matriz` tem uma linha por identificador, na mesma ordem."""
    _validar_entrada(ids, matriz)
    ordem = sorted(range(len(ids)), key=lambda i: ids[i])
    ids_ordenados = [ids[i] for i in ordem]
    n = len(ids_ordenados)
    X = sparse.csr_matrix(matriz)[ordem]
    normas_quadradas = np.asarray(X.multiply(X).sum(axis=1)).ravel()
    if np.any(normas_quadradas == 0):
        raise EntradaAgrupamentoInvalida(
            "linha de vetor zero na matriz: a exclusão de vetor zero pertence à vetorização (tarefa 3.3), não à seleção de k"
        )

    viabilidade = avaliar_viabilidade(n, arestas_elegiveis)
    if not viabilidade.viavel:
        return ResultadoSelecaoK(
            estado=ESTADO_INCONCLUSIVO,
            motivo="população abaixo do limiar de viabilidade: " + "; ".join(viabilidade.motivos),
            k_escolhido=None,
            rotulos_textuais={},
            candidatos=(),
            amostra=None,
        )

    indices_amostra = amostra_fixa_de_indices(n)
    ids_amostra = [ids_ordenados[i] for i in indices_amostra]
    amostra = {
        "tamanho": len(indices_amostra),
        "tamanho_maximo": _AGRUPAMENTO["silhouette_amostra_max"],
        "metodo": "lista de identificadores em ordem lexicográfica; acima do máximo, default_rng(42).choice sem reposição",
        "sha256_identificadores": sha256_bytes("\n".join(ids_amostra).encode("utf-8")),
    }
    X_amostra = X[indices_amostra]

    candidatos: list[dict[str, Any]] = []
    rotulos_por_k: dict[int, np.ndarray] = {}
    k_maximo = min(_AGRUPAMENTO["k_teto"], n - 1)
    for k in range(_AGRUPAMENTO["k_min"], k_maximo + 1):
        modelo = KMeans(n_clusters=k, random_state=_AGRUPAMENTO["kmeans_random_state"], n_init=_AGRUPAMENTO["kmeans_n_init"])
        rotulos = modelo.fit(X).labels_
        efetivo = len(np.unique(rotulos))
        candidato: dict[str, Any] = {
            "k_pedido": k,
            "k_efetivo": efetivo,
            "tamanhos_grupos": [int(c) for c in np.bincount(rotulos) if c > 0],
            "silhouette": None,
            "falha": None,
        }
        if efetivo < 2:
            candidato["falha"] = "k efetivo menor que 2 no lado textual"
        else:
            rotulos_amostra = rotulos[indices_amostra]
            rotulos_distintos = len(np.unique(rotulos_amostra))
            if rotulos_distintos < 2 or rotulos_distintos >= len(indices_amostra):
                candidato["falha"] = (
                    f"amostra com {rotulos_distintos} rótulo(s), não avaliável: exige de 2 a {len(indices_amostra) - 1}"
                )
            else:
                candidato["silhouette"] = float(silhouette_score(X_amostra, rotulos_amostra, metric="cosine"))
                rotulos_por_k[k] = rotulos
        candidatos.append(candidato)

    validos = [c for c in candidatos if c["silhouette"] is not None]
    if not validos:
        return ResultadoSelecaoK(
            estado=ESTADO_INCONCLUSIVO,
            motivo="nenhum candidato de k tem silhouette aplicável; decisão humana",
            k_escolhido=None,
            rotulos_textuais={},
            candidatos=tuple(candidatos),
            amostra=amostra,
        )

    # candidatos estão em ordem crescente de k; comparação estrita mantém o menor k em empate
    melhor = validos[0]
    for candidato in validos[1:]:
        if candidato["silhouette"] > melhor["silhouette"]:
            melhor = candidato
    k_escolhido = melhor["k_pedido"]
    rotulos_escolhidos = rotulos_por_k[k_escolhido]
    return ResultadoSelecaoK(
        estado=ESTADO_OK,
        motivo=None,
        k_escolhido=k_escolhido,
        rotulos_textuais={ids_ordenados[i]: int(rotulos_escolhidos[i]) for i in range(n)},
        candidatos=tuple(candidatos),
        amostra=amostra,
    )
