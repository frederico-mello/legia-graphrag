"""Grafo induzido elegível (tarefa 3.2; regras.md §2, §3 e §5; design.md §5).

Entrada mínima (contrato provisório): registros derivados de relação com os campos de
regras.md §10 que esta tarefa usa: `id_origem`, `id_destino`, `tipo`, `elegivel` (booleano) e
`motivo` (obrigatório quando `elegivel` é falso). A auditoria de elegibilidade (tarefa 2.2) está
pausada por achados abertos do gate, e por isso esta função não deriva arestas do retrato: ela só
constrói o grafo a partir de registros já classificados, e os testes usam fixtures sintéticas.

Regras aplicadas:
- todo nó de `U_corpus` entra no grafo e os isolados são contados **antes** de qualquer exclusão;
- autorrelação é sempre excluída, mesmo quando o registro está marcado como elegível;
- aresta elegível com extremo fora de `U_corpus` fica fora, com motivo, e não entra na contagem;
- A→B e B→A (e pares repetidos, de tipos distintos) viram uma aresta simples e não ponderada; os
  registros originais são preservados e marcados como consolidados;
- `U_cmp` é o conjunto de nós não isolados, isto é, com ao menos uma aresta.

Premissa registrada: o limiar de viabilidade (regras.md §2) conta `arestas_simples`, que é a
contagem do grafo induzido simples. A contagem de registros elegíveis também é exposta, para que a
diferença entre as duas seja auditável.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

DECISAO_INCLUIDA = "incluida"
DECISAO_CONSOLIDADA = "consolidada_em_aresta_existente"
DECISAO_AUTORRELACAO = "autorrelacao_excluida"
DECISAO_NAO_ELEGIVEL = "nao_elegivel"
DECISAO_FORA_DO_UNIVERSO = "extremo_fora_de_u_corpus"


@dataclass(frozen=True)
class GrafoInduzido:
    nos: tuple[str, ...]
    isolados: tuple[str, ...]
    arestas: tuple[tuple[str, str], ...]
    u_cmp: tuple[str, ...]
    registros: tuple[dict[str, Any], ...]
    contagens: dict[str, int]


def _identificador(valor: Any, contexto: str) -> str:
    if not isinstance(valor, str) or not valor:
        raise ValueError(f"{contexto}: identificador deve ser texto não vazio, veio {valor!r}")
    return valor


def construir_grafo_induzido(
    universo_corpus: Iterable[str], registros_relacao: Iterable[Mapping[str, Any]]
) -> GrafoInduzido:
    """Constrói o grafo induzido pelo universo recebido. Chamar de novo com um universo menor recalcula tudo."""
    nos_brutos = [_identificador(i, "universo_corpus") for i in universo_corpus]
    if len(set(nos_brutos)) != len(nos_brutos):
        duplicados = sorted(i for i, n in Counter(nos_brutos).items() if n > 1)
        raise ValueError("universo_corpus com identificadores duplicados: " + ", ".join(duplicados[:5]))
    nos = tuple(sorted(nos_brutos))
    universo = set(nos)

    arestas_vistas: set[tuple[str, str]] = set()
    registros: list[dict[str, Any]] = []
    for indice, original in enumerate(registros_relacao):
        origem = _identificador(original["id_origem"], f"registro {indice}.id_origem")
        destino = _identificador(original["id_destino"], f"registro {indice}.id_destino")
        elegivel = original["elegivel"]
        if not isinstance(elegivel, bool):
            raise ValueError(f"registro {indice}: elegivel deve ser booleano, veio {type(elegivel).__name__}")

        aresta: tuple[str, str] | None = None
        motivo_grafo: str | None = None
        if origem == destino:
            decisao = DECISAO_AUTORRELACAO
            motivo_grafo = "autorrelação não relaciona duas normas distintas"
        elif not elegivel:
            if not original.get("motivo"):
                raise ValueError(f"registro {indice}: relação não elegível sem motivo")
            decisao = DECISAO_NAO_ELEGIVEL
            motivo_grafo = str(original["motivo"])
        elif origem not in universo or destino not in universo:
            fora = destino if origem in universo else origem
            decisao = DECISAO_FORA_DO_UNIVERSO
            motivo_grafo = f"extremo fora de U_corpus: {fora}"
        else:
            aresta = (min(origem, destino), max(origem, destino))
            if aresta in arestas_vistas:
                decisao = DECISAO_CONSOLIDADA
                motivo_grafo = "par já presente como aresta simples"
            else:
                arestas_vistas.add(aresta)
                decisao = DECISAO_INCLUIDA

        registro = dict(original)  # o registro original é preservado; as decisões são campos novos
        registro["decisao"] = decisao
        registro["motivo_grafo"] = motivo_grafo
        registro["aresta"] = list(aresta) if aresta is not None else None
        registros.append(registro)

    arestas = tuple(sorted(arestas_vistas))
    extremos = {no for aresta in arestas for no in aresta}
    isolados = tuple(no for no in nos if no not in extremos)
    u_cmp = tuple(no for no in nos if no in extremos)
    decisoes = Counter(r["decisao"] for r in registros)
    contagens = {
        "nos_corpus": len(nos),
        "isolados_antes_da_exclusao": len(isolados),
        "u_cmp": len(u_cmp),
        "arestas_simples": len(arestas),
        "relacoes_registradas": len(registros),
        "relacoes_incluidas": decisoes[DECISAO_INCLUIDA],
        "relacoes_consolidadas": decisoes[DECISAO_CONSOLIDADA],
        "autorrelacoes_excluidas": decisoes[DECISAO_AUTORRELACAO],
        "nao_elegiveis": decisoes[DECISAO_NAO_ELEGIVEL],
        "extremo_fora_de_u_corpus": decisoes[DECISAO_FORA_DO_UNIVERSO],
    }
    return GrafoInduzido(
        nos=nos,
        isolados=isolados,
        arestas=arestas,
        u_cmp=u_cmp,
        registros=tuple(registros),
        contagens=contagens,
    )
