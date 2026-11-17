"""Grafo induzido elegível (tarefa 3.2; regras.md §2, §3, §5 e §10; design.md §5).

Entrada: registros derivados da tarefa 2.2 (regras.md §10). A 3.2 lê `id_origem`, `id_destino`, `tipo`,
`decisao_de_uso` e `motivo`. Os demais campos do registro são preservados; `decisao_de_uso` não é alterado.

Regras aplicadas:
- todo nó de `U_corpus` entra no grafo, e os isolados são contados **antes** de qualquer exclusão;
- o grafo é simples, não direcionado e não ponderado: A→B e B→A, e tipos distintos sobre o mesmo par, viram
  **uma** aresta; os registros originais são preservados;
- cada registro recebe `situacao_no_grafo_induzido`, do vocabulário fechado de cinco valores, pela regra fixa de
  atribuição de regras.md §10: vale a primeira situação que casa, nesta ordem: autorrelação, não elegível, extremo
  fora de `U_corpus`, consolidada, incluída;
- entre os registros que entram (`decisao_de_uso` = `entra_no_grafo_induzido`) de um mesmo par não ordenado, o de
  menor (`id_origem`, `id_destino`, `tipo`) recebe `incluida`, e os demais `consolidada_em_aresta_existente`; em
  duplicatas exatas, decide o índice de entrada. O resultado não depende da ordem de percurso;
- entrada inconsistente aborta o lote (fail-closed) com diagnóstico, sem excluir nem corrigir o registro;
- `U_cmp` é o conjunto de nós não isolados, isto é, com ao menos uma aresta do grafo induzido.

Recusas da 3.2 (fail-closed): autorrelação com `decisao_de_uso` diferente de `nao_elegivel` ou com `motivo` fora de
`MOTIVOS_DE_AUTORRELACAO_ADMITIDOS`; presença de `situacao_no_grafo_induzido` na entrada. Além dessas, recusam-se
valores fora dos conjuntos de `decisao_de_uso`, `tipo` vazio e `nao_elegivel` sem `motivo`: sem eles a situação não
é atribuível, e as duas últimas são guardas que a 2.2 já aplica na origem.

Premissas declaradas:
- A unidade do limiar de viabilidade (regras.md §2) é a **aresta simples** (`arestas_simples`). A contagem de
  registros que entram (`registros_que_entram`) é informativa e fica exposta à parte.
- Registro `elegivel_fora_do_grafo_induzido`, decidido pela 2.2, resulta em `extremo_fora_de_u_corpus`, mesmo que o
  universo recebido contenha as duas extremidades: a 3.2 não reabre a elegibilidade decidida pela 2.2.
- Registro `entra_no_grafo_induzido` com extremidade fora do universo recebido resulta em
  `extremo_fora_de_u_corpus`. Isso permite recalcular o grafo com um universo menor.
- `aresta` é preenchida também nos registros consolidados: a caracterização usa cada registro para o seu vínculo.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

# Vocabulário da situação no grafo induzido (regras.md §10): conjunto fechado de cinco valores.
SITUACAO_INCLUIDA = "incluida"
SITUACAO_CONSOLIDADA = "consolidada_em_aresta_existente"
SITUACAO_AUTORRELACAO = "autorrelacao_excluida"
SITUACAO_NAO_ELEGIVEL = "nao_elegivel"
SITUACAO_EXTREMO_FORA = "extremo_fora_de_u_corpus"
VOCABULARIO_SITUACAO = (
    SITUACAO_INCLUIDA,
    SITUACAO_CONSOLIDADA,
    SITUACAO_AUTORRELACAO,
    SITUACAO_NAO_ELEGIVEL,
    SITUACAO_EXTREMO_FORA,
)

# `decisao_de_uso` da 2.2 (regras.md §10). Espelham `relacoes.DECISAO_*`; um teste garante a igualdade.
DECISAO_ENTRA = "entra_no_grafo_induzido"
DECISAO_FORA = "elegivel_fora_do_grafo_induzido"
DECISAO_NAO_ELEGIVEL = "nao_elegivel"
DECISOES_2_2 = (DECISAO_ENTRA, DECISAO_FORA, DECISAO_NAO_ELEGIVEL)

# Motivos admitidos numa autorrelação: o da própria autorrelação e os dos critérios 1 e 2, que a precedem na ordem
# de avaliação (regras.md §10). Qualquer outro motivo numa autorrelação é entrada inconsistente.
MOTIVOS_DE_AUTORRELACAO_ADMITIDOS = ("tipo_nao_elegivel", "extremo_fora_do_universo", "autorrelacao")

_MOTIVO_AUTORRELACAO = "autorrelação não relaciona duas normas distintas"
_MOTIVO_CONSOLIDADA = "par já presente como aresta simples"


@dataclass(frozen=True)
class GrafoInduzido:
    nos: tuple[str, ...]
    isolados: tuple[str, ...]
    arestas: tuple[tuple[str, str], ...]
    u_cmp: tuple[str, ...]
    registros: tuple[dict[str, Any], ...]
    contagens: dict[str, int]


@dataclass(frozen=True)
class _Entrada:
    """Campos da 2.2 que a 3.2 usa, já validados, com o índice do registro no lote e o registro original."""

    indice: int
    original: Mapping[str, Any]
    origem: str
    destino: str
    tipo: str
    decisao: str
    motivo: str | None

    @property
    def par(self) -> tuple[str, str]:
        """Par não ordenado, em ordem de texto: a chave da aresta simples."""
        return (self.origem, self.destino) if self.origem <= self.destino else (self.destino, self.origem)


class ContratoGrafoInvalido(ValueError):
    """Recusa conhecida da entrada 3.2; preserva consumidores de ValueError."""


def _texto_obrigatorio(valor: Any, contexto: str) -> str:
    if not isinstance(valor, str) or not valor:
        raise ContratoGrafoInvalido(f"{contexto}: deve ser texto não vazio, veio {valor!r}")
    return valor


def _nos_do_universo(universo_corpus: Iterable[str]) -> tuple[str, ...]:
    brutos = [_texto_obrigatorio(i, "universo_corpus") for i in universo_corpus]
    if len(set(brutos)) != len(brutos):
        duplicados = sorted(i for i, n in Counter(brutos).items() if n > 1)
        raise ContratoGrafoInvalido("universo_corpus com identificadores duplicados: " + ", ".join(duplicados[:5]))
    return tuple(sorted(brutos))


def _validar_entrada(indice: int, original: Mapping[str, Any]) -> _Entrada:
    """Recusa fail-closed sobre os campos de entrada da 2.2. Não atribui situação."""
    if "situacao_no_grafo_induzido" in original:
        raise ContratoGrafoInvalido(
            f"registro {indice}: 'situacao_no_grafo_induzido' não pertence ao registro da 2.2; é atribuída pela 3.2"
        )
    origem = _texto_obrigatorio(original.get("id_origem"), f"registro {indice}.id_origem")
    destino = _texto_obrigatorio(original.get("id_destino"), f"registro {indice}.id_destino")
    tipo = _texto_obrigatorio(original.get("tipo"), f"registro {indice}.tipo")
    decisao = original.get("decisao_de_uso")
    motivo = original.get("motivo")
    if decisao not in DECISOES_2_2:
        raise ContratoGrafoInvalido(f"registro {indice}: decisao_de_uso fora do conjunto da 2.2: {decisao!r}")
    rotulo = f"registro {indice} ({origem}->{destino})"
    if origem == destino:
        if decisao != DECISAO_NAO_ELEGIVEL:
            raise ContratoGrafoInvalido(f"{rotulo}: autorrelação com decisao_de_uso {decisao!r}; a 2.2 só admite nao_elegivel")
        if motivo not in MOTIVOS_DE_AUTORRELACAO_ADMITIDOS:
            raise ContratoGrafoInvalido(
                f"{rotulo}: autorrelação com motivo {motivo!r}; admitidos: "
                + ", ".join(MOTIVOS_DE_AUTORRELACAO_ADMITIDOS)
            )
    elif decisao == DECISAO_NAO_ELEGIVEL and not motivo:
        raise ContratoGrafoInvalido(f"{rotulo}: relação não elegível sem motivo")
    return _Entrada(indice, original, origem, destino, tipo, decisao, motivo)


def _situacao_previa(entrada: _Entrada, universo: frozenset[str]) -> tuple[str, str | None] | None:
    """Regra fixa de atribuição antes do desempate. Retorna (situação, motivo_grafo), ou None para candidato a aresta."""
    if entrada.origem == entrada.destino:
        return SITUACAO_AUTORRELACAO, _MOTIVO_AUTORRELACAO
    if entrada.decisao == DECISAO_NAO_ELEGIVEL:
        return SITUACAO_NAO_ELEGIVEL, str(entrada.motivo)
    fora = [no for no in (entrada.origem, entrada.destino) if no not in universo]
    if fora:
        return SITUACAO_EXTREMO_FORA, "extremo fora de U_corpus: " + ", ".join(fora)
    if entrada.decisao == DECISAO_FORA:
        return SITUACAO_EXTREMO_FORA, "2.2 classificou como elegivel_fora_do_grafo_induzido"
    return None


def _desempatar(candidatos: Iterable[_Entrada]) -> dict[int, str]:
    """Situação `incluida` ou `consolidada_em_aresta_existente` de cada candidato, por índice de entrada.

    Dentro de cada par não ordenado, o representante é o de menor (origem, destino, tipo, índice). O índice só decide
    entre duplicatas exatas, cujos registros são indistinguíveis no grafo.
    """
    grupos: dict[tuple[str, str], list[_Entrada]] = {}
    for candidato in candidatos:
        grupos.setdefault(candidato.par, []).append(candidato)
    situacoes: dict[int, str] = {}
    for grupo in grupos.values():
        representante, *demais = sorted(grupo, key=lambda e: (e.origem, e.destino, e.tipo, e.indice))
        situacoes[representante.indice] = SITUACAO_INCLUIDA
        for entrada in demais:
            situacoes[entrada.indice] = SITUACAO_CONSOLIDADA
    return situacoes


def construir_grafo_induzido(
    universo_corpus: Iterable[str], registros_relacao: Iterable[Mapping[str, Any]]
) -> GrafoInduzido:
    """Constrói o grafo induzido pelo universo recebido. Chamar de novo com um universo menor recalcula tudo."""
    nos = _nos_do_universo(universo_corpus)
    universo = frozenset(nos)
    entradas = [_validar_entrada(indice, original) for indice, original in enumerate(registros_relacao)]

    previas: dict[int, tuple[str, str | None]] = {}
    candidatos: list[_Entrada] = []
    for entrada in entradas:
        previa = _situacao_previa(entrada, universo)
        if previa is None:
            candidatos.append(entrada)
        else:
            previas[entrada.indice] = previa
    desempate = _desempatar(candidatos)

    arestas = tuple(sorted({entrada.par for entrada in candidatos}))
    registros: list[dict[str, Any]] = []
    for entrada in entradas:
        if entrada.indice in desempate:
            situacao = desempate[entrada.indice]
            aresta: list[str] | None = list(entrada.par)
            motivo_grafo = _MOTIVO_CONSOLIDADA if situacao == SITUACAO_CONSOLIDADA else None
        else:
            situacao, motivo_grafo = previas[entrada.indice]
            aresta = None
        registro = dict(entrada.original)  # o registro original é preservado; a 3.2 acrescenta campos
        registro["situacao_no_grafo_induzido"] = situacao
        registro["aresta"] = aresta
        registro["motivo_grafo"] = motivo_grafo
        registros.append(registro)

    extremos = {no for aresta in arestas for no in aresta}
    isolados = tuple(no for no in nos if no not in extremos)
    u_cmp = tuple(no for no in nos if no in extremos)
    situacoes = Counter(r["situacao_no_grafo_induzido"] for r in registros)
    contagens = {
        "nos_corpus": len(nos),
        "isolados_antes_da_exclusao": len(isolados),
        "u_cmp": len(u_cmp),
        "arestas_simples": len(arestas),
        "registros_que_entram": sum(1 for e in entradas if e.decisao == DECISAO_ENTRA),
        "relacoes_registradas": len(entradas),
        "relacoes_incluidas": situacoes[SITUACAO_INCLUIDA],
        "relacoes_consolidadas": situacoes[SITUACAO_CONSOLIDADA],
        "autorrelacoes_excluidas": situacoes[SITUACAO_AUTORRELACAO],
        "nao_elegiveis": situacoes[SITUACAO_NAO_ELEGIVEL],
        "extremo_fora_de_u_corpus": situacoes[SITUACAO_EXTREMO_FORA],
    }
    return GrafoInduzido(
        nos=nos,
        isolados=isolados,
        arestas=arestas,
        u_cmp=u_cmp,
        registros=tuple(registros),
        contagens=contagens,
    )
