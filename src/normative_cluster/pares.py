"""Captura de pares, consolidação por par não ordenado e quadros (tarefa 2.5; regras.md, seção 9).

Fluxo: para cada norma da busca e cada campo original (`janelas.campos_da_norma`), a tabela (`tabela.avaliar_campo`)
produz uma entrada por `(janela, tipo)` com forma candidata. As entradas recusadas (`forma_partida` ou motivo da
tabela) ficam auditáveis e **não** viram par. As que produzem par são consolidadas por par não ordenado:
- uma linha por par distinto; as janelas que sustentam o par são atributos da linha, e o mesmo par em janelas
  diferentes conta uma vez;
- entradas de tipos diferentes para o mesmo par geram uma linha `tipo_multiplo`, com os tipos preservados, e a
  coluna de divergência registra os tipos em conflito;
- capturado é o par presente nas arestas elegíveis, com qualquer tipo; uma aresta cujo tipo não está entre os tipos
  do par fica registrada como não sustentada por ele. Par ausente das arestas vai para não capturados.

A busca é amostra de omissões, não medida de recuperação global (regras.md, seção 9). Não há estimativa de
proporção aqui: intervalo de Wilson e estratos são da etapa de indicadores.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from src.normative_cluster.janelas import campos_da_norma
from src.normative_cluster.lexico import Lexico, par_nao_ordenado
from src.normative_cluster.relacoes import METODO, REGRA_RESOLUCAO, REVISAO_PENDENTE, VERSAO_REGRAS
from src.normative_cluster.tabela import DESFECHO_PAR, Entrada, avaliar_campo

# Proveniência dos candidatos da busca: mesma forma de registro das relações (regras.md, seção 10).
FONTE_BUSCA = "busca_campo_a_campo_lexico_v1"


def entradas_da_busca(
    normas: Iterable[Mapping[str, Any]],
    ids: Iterable[str],
    indice: Mapping[tuple, tuple[str, ...]],
    lexico: Lexico,
) -> list[dict[str, Any]]:
    """Entradas `(janela, tipo)` de todas as normas indicadas, em ordem de id, campo e janela. Inclui recusadas."""
    por_id = {str(n["id_norma"]): n for n in normas}
    registros: list[dict[str, Any]] = []
    for n_id in sorted(ids):
        for campo in campos_da_norma(por_id[n_id]):
            for entrada in avaliar_campo(n_id, campo, indice, lexico).entradas:
                registros.append(_registro_da_entrada(n_id, entrada))
    return registros


def _registro_da_entrada(n_id: str, entrada: Entrada) -> dict[str, Any]:
    return {
        "norma": n_id,
        "campo": entrada.campo,
        "inicio": entrada.inicio,
        "fim": entrada.fim,
        "trecho": entrada.trecho,
        "tipo": entrada.tipo,
        "formas": list(entrada.formas),
        "voz": entrada.voz,
        "cardinalidade": len(entrada.itens),
        "desfecho": entrada.desfecho,
        "motivo": entrada.motivo,
        "par": list(entrada.par) if entrada.par else None,
    }


def consolidar_pares(registros: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Uma linha por par não ordenado, com as janelas que o sustentam. Só entradas de desfecho `par` entram."""
    agrupados: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for registro in registros:
        if registro["desfecho"] != DESFECHO_PAR or registro["par"] is None:
            continue
        origem, destino = registro["par"]
        if origem == destino:
            continue
        agrupados.setdefault(par_nao_ordenado(origem, destino), []).append(dict(registro))
    linhas: list[dict[str, Any]] = []
    for par, janelas in sorted(agrupados.items()):
        tipos = sorted({j["tipo"] for j in janelas})
        janelas.sort(key=lambda j: (j["norma"], j["campo"], j["inicio"], j["tipo"]))
        linhas.append(
            {
                "par": list(par),
                "tipos": tipos,
                "tipo_multiplo": len(tipos) > 1,
                "janelas": janelas,
                "direcoes": sorted({f"{j['par'][0]}>{j['par'][1]}" for j in janelas}),
                "fonte": FONTE_BUSCA,
                "metodo": METODO,
                "versao": VERSAO_REGRAS,
                "regra_resolucao": REGRA_RESOLUCAO,
                "revisao": REVISAO_PENDENTE,
                "motivo": None,
            }
        )
    return linhas


def classificar_quadros(
    linhas: Iterable[Mapping[str, Any]], arestas: Iterable[tuple[str, str, str]]
) -> dict[str, Any]:
    """Separa as linhas consolidadas em capturados e não capturados, pelas arestas elegíveis `(origem, destino, tipo)`.

    O denominador de cada quadro é o número de linhas (pares) do próprio quadro.
    """
    tipos_por_par: dict[tuple[str, str], set[str]] = {}
    for origem, destino, tipo in arestas:
        if origem == destino:
            raise ValueError("autorrelação não é aresta elegível (regras.md, seção 3)")
        tipos_por_par.setdefault(par_nao_ordenado(origem, destino), set()).add(tipo)

    capturados: list[dict[str, Any]] = []
    nao_capturados: list[dict[str, Any]] = []
    for linha in linhas:
        par = tuple(linha["par"])
        tipos_entrada = set(linha["tipos"])
        if par not in tipos_por_par:
            nao_capturados.append(dict(linha))
            continue
        tipos_aresta = tipos_por_par[par]
        divergencia: dict[str, Any] | None = None
        if linha["tipo_multiplo"]:
            divergencia = {"tipos_em_conflito": sorted(tipos_entrada)}
        elif tipos_aresta != tipos_entrada:
            divergencia = {"tipo_da_aresta_difere": sorted(tipos_aresta), "tipo_da_entrada": sorted(tipos_entrada)}
        capturados.append(
            {
                **dict(linha),
                "tipos_aresta": sorted(tipos_aresta),
                "arestas_sustentadas": sorted(tipos_aresta & tipos_entrada),
                "arestas_nao_sustentadas": sorted(tipos_aresta - tipos_entrada),
                "divergencia": divergencia,
            }
        )
    return {
        "capturados": capturados,
        "nao_capturados": nao_capturados,
        "denominador_capturados": len(capturados),
        "denominador_nao_capturados": len(nao_capturados),
    }
