"""Caracterização e casos rastreáveis (tarefa 3.7; regras.md §2, §3, §7 e §8; design.md §3 e §7).

Reúne os resultados das etapas anteriores em um relatório com ordem fixa: universo e viabilidade,
**causa de granularidade**, métricas e casos. A causa é declarada antes de qualquer valor de ARI ou
NMI, para que a leitura "baixa concordância" não seja tomada como achado substantivo (regras.md §7).

Regras aplicadas:
- ARI e NMI só são produzidos quando o resultado principal é `ok`, ou seja, quando viabilidade, seleção
  de k, comunidades e comparação são todas `ok`. Em qualquer outro caso, os dois são `None` e o motivo
  é o do resultado principal (regras.md §7, decisão D5). Nunca há métrica parcial reportada como principal;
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
PADRAO_SELECAO_K = "seleção de k não executada"
PADRAO_COMUNIDADES = "comunidades não calculadas"
PADRAO_COMPARACAO = "comparação não calculada"


def _motivo(etapa: Any, padrao: str) -> str:
    """Motivo da etapa inconclusiva. Nunca vazio: uma etapa sem motivo recebe o padrão, não some do relatório."""
    return (etapa.motivo if etapa is not None else None) or padrao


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
        return "inconclusivo", _motivo(selecao_k, PADRAO_SELECAO_K)
    if comunidades is None or comunidades.estado != "ok":
        return "inconclusivo", _motivo(comunidades, PADRAO_COMUNIDADES)
    if comparacao is None or comparacao.estado != "ok":
        return "inconclusivo", _motivo(comparacao, PADRAO_COMPARACAO)
    return "ok", None


def termos_principais(vetorizacao: ResultadoVetorizacao, id_norma: str, n: int = TERMOS_POR_NORMA) -> list[str] | None:
    """Termos de maior peso TF-IDF da linha da norma. `None` quando a norma não está na matriz."""
    if vetorizacao is None or vetorizacao.matriz is None or id_norma not in vetorizacao.ids:
        return None
    linha = vetorizacao.matriz.getrow(vetorizacao.ids.index(id_norma))
    pares = [(float(peso), vetorizacao.vocabulario[indice]) for indice, peso in zip(linha.indices, linha.data) if peso > 0]
    pares.sort(key=lambda p: (-p[0], p[1]))
    return [termo for _, termo in pares[:n]]


def _k_efetivo_escolhido(selecao_k: ResultadoSelecaoK | None) -> int | None:
    """k efetivo do candidato escolhido. O k pedido pode ter virado menos grupos no lado textual (N2)."""
    if selecao_k is None or selecao_k.k_escolhido is None:
        return None
    for candidato in selecao_k.candidatos:
        if candidato.get("k_pedido") == selecao_k.k_escolhido:
            return candidato.get("k_efetivo")
    return None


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

    if estado == "ok":
        metricas = {
            "ari": comparacao.ari,
            "nmi_aritmetico": comparacao.nmi_aritmetico,
            "grupos_textual": comparacao.grupos_textual,
            "grupos_comunidades": comparacao.grupos_comunidades,
            "motivo_nao_produzida": None,
        }
    else:
        metricas = {
            "ari": None,
            "nmi_aritmetico": None,
            "grupos_textual": None,
            "grupos_comunidades": None,
            "motivo_nao_produzida": motivo,
        }

    rotulos_textuais = selecao_k.rotulos_textuais if selecao_k is not None and selecao_k.estado == "ok" else {}
    particao = comunidades.particao if comunidades is not None and comunidades.particao else {}
    vinculos_por_norma: dict[str, list[dict[str, Any]]] = {}
    for registro in registros_grafo:
        aresta = registro.get("aresta")
        if not aresta:
            continue
        origem, destino = aresta
        evidencia = registro.get("evidencia")
        vinculo = {
            "par": [origem, destino],
            "tipo": registro.get("tipo"),
            "evidencia": evidencia if evidencia else EVIDENCIA_INDISPONIVEL,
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
            "n_componentes_nao_unitarios": comunidades.n_componentes_nao_unitarios if comunidades else None,
            "coincidencia_com_componentes": comunidades.coincidencia_com_componentes if comunidades else None,
            "coincidencia_trivial_por_construcao": comunidades.coincidencia_trivial_por_construcao if comunidades else None,
            "k_efetivo": _k_efetivo_escolhido(selecao_k),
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


def _sim_nao(valor: bool | None) -> str:
    if valor is None:
        return INDISPONIVEL
    return "sim" if valor else "não"


def _texto_evidencia(evidencia: Any) -> str:
    """Evidência em texto legível: os campos do mapa em ordem, sem repr de dicionário (N3)."""
    if isinstance(evidencia, Mapping):
        partes = [f"{campo}: {valor}" for campo, valor in sorted(evidencia.items(), key=lambda kv: str(kv[0])) if valor not in (None, "")]
        return "; ".join(partes) if partes else EVIDENCIA_INDISPONIVEL
    return _formatar(evidencia)


def renderizar_relatorio(caracterizacao: Mapping[str, Any], *, apos_metricas: str = "") -> str:
    """Relatório em markdown, com as seções na ordem fixa: universo, granularidade, métricas e casos.

    `apos_metricas` é um bloco markdown já pronto, inserido entre as métricas e os casos (leitura por rival).
    """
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
        f"- comunidades = {_formatar(g['n_comunidades'])}; componentes = {_formatar(g['n_componentes'])} "
        f"(não unitários = {_formatar(g['n_componentes_nao_unitarios'])}); "
        f"k efetivo = {_formatar(g['k_efetivo'])}; k máximo testado = {_formatar(g['k_maximo_testado'])}",
        f"- coincidência com componentes: {_sim_nao(g['coincidencia_com_componentes'])}; "
        f"trivial por construção (números de comunidades e de componentes não unitários iguais): "
        f"{_sim_nao(g['coincidencia_trivial_por_construcao'])}",
        f"- causa: {g['causa']}",
        "",
        "## Métricas",
        f"- estado do resultado principal: {caracterizacao['estado_principal']['estado']}"
        + (f" ({caracterizacao['estado_principal']['motivo']})" if caracterizacao["estado_principal"]["motivo"] else ""),
        f"- ARI = {_formatar(m['ari'])}; NMI aritmético = {_formatar(m['nmi_aritmetico'])} "
        f"(grupos: textual = {_formatar(m['grupos_textual'])}; comunidades = {_formatar(m['grupos_comunidades'])})",
    ]
    if m["motivo_nao_produzida"]:
        linhas.append(f"- ARI e NMI não produzidos: {m['motivo_nao_produzida']}")
    if apos_metricas:
        linhas += ["", apos_metricas.rstrip("\n")]
    linhas += ["", "## Casos rastreáveis"]
    for caso in caracterizacao["casos"]:
        linhas.append(
            f"- {caso['id_norma']} | comunidade {caso['comunidade']} | grupo textual {_formatar(caso['grupo_textual'])} "
            f"| ano {_formatar(caso['ano'])} | termos: {', '.join(caso['termos']) if isinstance(caso['termos'], list) and caso['termos'] else _formatar(caso['termos'])}"
        )
        for vinculo in caso["vinculos"]:
            linhas.append(
                f"  - vínculo {vinculo['par'][0]}–{vinculo['par'][1]} ({vinculo['tipo']}) | evidência: {_texto_evidencia(vinculo['evidencia'])} "
                f"| {vinculo['status']}; conferência humana: {vinculo['conferencia_humana']}"
            )
    return "\n".join(linhas) + "\n"
