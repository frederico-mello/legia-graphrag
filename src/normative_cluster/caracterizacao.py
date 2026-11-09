"""Caracterização e casos rastreáveis (tarefa 3.7; regras.md §2, §3, §7 e §8; design.md §3 e §7).

Reúne os resultados das etapas anteriores em um relatório com ordem fixa: universo e viabilidade,
**causa de granularidade**, métricas e casos. A causa é declarada antes de qualquer valor de ARI ou
NMI, para que a leitura "baixa concordância" não seja tomada como achado substantivo (regras.md §7).

Regras aplicadas:
- cada vínculo é **hipótese automática**: a evidência vem da mesma extração e resolução que gerou a
  aresta (regras.md §3). A conferência humana aparece como `pendente` até os julgamentos da 2.8;
- campo ausente aparece como `indisponível` (ano, termos ou evidência). Nada é preenchido por inferência;
- métrica não produzida aparece com o motivo, nunca como zero (regras.md §6).

Os termos de cada norma são os de maior peso TF-IDF na sua linha da matriz (empate por ordem do termo).
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from src.normative_cluster.agrupamento import ResultadoSelecaoK, Viabilidade
from src.normative_cluster.comparacao import ResultadoComparacao
from src.normative_cluster.comunidades import ResultadoComunidades
from src.normative_cluster.vetorizacao import ResultadoVetorizacao

INDISPONIVEL = "indisponível"
EVIDENCIA_INDISPONIVEL = "evidência indisponível"
STATUS_HIPOTESE = "hipótese automática (mesma extração e resolução da aresta)"
CONFERENCIA_PENDENTE = "pendente (julgamento humano da tarefa 2.8)"
TERMOS_POR_NORMA = 5


def estado_resultado_principal(
    viabilidade: Viabilidade,
    selecao_k: ResultadoSelecaoK | None,
    comunidades: ResultadoComunidades | None,
    comparacao: ResultadoComparacao | None,
) -> tuple[str, str | None]:
    """Estado do resultado principal. Qualquer etapa inconclusiva torna o principal inconclusivo (D5)."""
    if not viabilidade.viavel:
        return "inconclusivo", "; ".join(viabilidade.motivos)
    if selecao_k is None or selecao_k.estado != "ok":
        return "inconclusivo", selecao_k.motivo if selecao_k else "seleção de k não executada"
    if comunidades is None or comunidades.estado != "ok":
        return "inconclusivo", comunidades.motivo if comunidades else "comunidades não calculadas"
    if comparacao is None or comparacao.estado != "ok":
        return "inconclusivo", comparacao.motivo if comparacao else "comparação não calculada"
    return "ok", None


def termos_principais(vetorizacao: ResultadoVetorizacao, id_norma: str, n: int = TERMOS_POR_NORMA) -> list[str] | None:
    """Termos de maior peso TF-IDF da linha da norma. `None` quando a norma não está na matriz."""
    if vetorizacao is None or vetorizacao.matriz is None or id_norma not in vetorizacao.ids:
        return None
    linha = vetorizacao.matriz.getrow(vetorizacao.ids.index(id_norma))
    pares = [(float(peso), vetorizacao.vocabulario[indice]) for indice, peso in zip(linha.indices, linha.data) if peso > 0]
    pares.sort(key=lambda p: (-p[0], p[1]))
    return [termo for _, termo in pares[:n]]


def caracterizar(
    *,
    u_corpus: int,
    u_cmp: int,
    arestas_elegiveis: int,
    viabilidade: Viabilidade,
    selecao_k: ResultadoSelecaoK | None,
    comunidades: ResultadoComunidades | None,
    comparacao: ResultadoComparacao | None,
    vetorizacao: ResultadoVetorizacao | None,
    registros_grafo: Sequence[Mapping[str, Any]],
    anos: Mapping[str, int | None],
) -> dict[str, Any]:
    estado, motivo = estado_resultado_principal(viabilidade, selecao_k, comunidades, comparacao)
    cobertura = round(100.0 * u_cmp / u_corpus, 2) if u_corpus else None
    if comunidades is not None and comunidades.n_comunidades:
        causa = comunidades.causa_granularidade or "não há causa de granularidade declarada"
    else:
        causa = "não aplicável: sem partição de comunidades"

    if comparacao is not None and comparacao.estado == "ok":
        metricas = {"ari": comparacao.ari, "nmi_aritmetico": comparacao.nmi_aritmetico, "motivo_nao_produzida": None}
    else:
        metricas = {
            "ari": None,
            "nmi_aritmetico": None,
            "motivo_nao_produzida": comparacao.motivo if comparacao else "comparação não executada",
        }

    rotulos_textuais = selecao_k.rotulos_textuais if selecao_k is not None and selecao_k.estado == "ok" else {}
    particao = comunidades.particao if comunidades is not None and comunidades.particao else {}
    vinculos_por_norma: dict[str, list[dict[str, Any]]] = {}
    for registro in registros_grafo:
        aresta = registro.get("aresta")
        if not aresta:
            continue
        origem, destino = aresta
        vinculo = {
            "par": [origem, destino],
            "tipo": registro.get("tipo"),
            "evidencia": registro.get("evidencia") or EVIDENCIA_INDISPONIVEL,
            "status": STATUS_HIPOTESE,
            "conferencia_humana": CONFERENCIA_PENDENTE,
        }
        for id_norma in (origem, destino):
            vinculos_por_norma.setdefault(id_norma, []).append(vinculo)

    casos = []
    for id_norma in sorted(particao):
        ano = anos.get(id_norma)
        termos = termos_principais(vetorizacao, id_norma) if vetorizacao is not None else None
        casos.append({
            "id_norma": id_norma,
            "comunidade": particao[id_norma],
            "grupo_textual": rotulos_textuais.get(id_norma),
            "ano": ano if ano is not None else INDISPONIVEL,
            "termos": termos if termos is not None else INDISPONIVEL,
            "vinculos": sorted(vinculos_por_norma.get(id_norma, []), key=lambda v: (v["par"], str(v["tipo"]))),
        })

    return {
        "universo": {
            "u_corpus": u_corpus,
            "u_cmp": u_cmp,
            "arestas_elegiveis": arestas_elegiveis,
            "cobertura_percentual": cobertura,
        },
        "viabilidade": {"viavel": viabilidade.viavel, "motivos": list(viabilidade.motivos)},
        "granularidade": {
            "n_comunidades": comunidades.n_comunidades if comunidades else None,
            "n_componentes": comunidades.n_componentes if comunidades else None,
            "k_efetivo": selecao_k.k_escolhido if selecao_k is not None else None,
            "k_maximo_testado": comunidades.k_maximo_testado if comunidades else None,
            "causa": causa,
        },
        "estado_principal": {"estado": estado, "motivo": motivo},
        "metricas": metricas,
        "casos": casos,
    }


def _formatar(valor: Any) -> str:
    if valor is None:
        return INDISPONIVEL
    if isinstance(valor, float):
        return f"{valor:.4f}"
    return str(valor)


def renderizar_relatorio(caracterizacao: Mapping[str, Any]) -> str:
    """Relatório em markdown, com as seções na ordem fixa: universo, granularidade, métricas e casos."""
    u = caracterizacao["universo"]
    g = caracterizacao["granularidade"]
    m = caracterizacao["metricas"]
    linhas = [
        "## Universo e viabilidade",
        f"- |U_corpus| = {u['u_corpus']}; |U_cmp| = {u['u_cmp']}; arestas elegíveis = {u['arestas_elegiveis']}",
        f"- cobertura |U_cmp| / |U_corpus| = {_formatar(u['cobertura_percentual'])}%",
        f"- viabilidade: {'atendida' if caracterizacao['viabilidade']['viavel'] else '; '.join(caracterizacao['viabilidade']['motivos'])}",
        "",
        "## Causa de granularidade",
        f"- comunidades = {_formatar(g['n_comunidades'])}; componentes = {_formatar(g['n_componentes'])}; "
        f"k efetivo = {_formatar(g['k_efetivo'])}; k máximo testado = {_formatar(g['k_maximo_testado'])}",
        f"- causa: {g['causa']}",
        "",
        "## Métricas",
        f"- estado do resultado principal: {caracterizacao['estado_principal']['estado']}"
        + (f" ({caracterizacao['estado_principal']['motivo']})" if caracterizacao["estado_principal"]["motivo"] else ""),
        f"- ARI = {_formatar(m['ari'])}; NMI aritmético = {_formatar(m['nmi_aritmetico'])}",
    ]
    if m["motivo_nao_produzida"]:
        linhas.append(f"- ARI e NMI não produzidos: {m['motivo_nao_produzida']}")
    linhas += ["", "## Casos rastreáveis"]
    for caso in caracterizacao["casos"]:
        linhas.append(
            f"- {caso['id_norma']} | comunidade {caso['comunidade']} | grupo textual {_formatar(caso['grupo_textual'])} "
            f"| ano {_formatar(caso['ano'])} | termos: {', '.join(caso['termos']) if isinstance(caso['termos'], list) and caso['termos'] else _formatar(caso['termos'])}"
        )
        for vinculo in caso["vinculos"]:
            linhas.append(
                f"  - vínculo {vinculo['par'][0]}–{vinculo['par'][1]} ({vinculo['tipo']}) | evidência: {vinculo['evidencia']} "
                f"| {vinculo['status']}; conferência humana: {vinculo['conferencia_humana']}"
            )
    return "\n".join(linhas) + "\n"
