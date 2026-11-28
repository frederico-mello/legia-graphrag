"""Composição analítica offline do Estágio 1 sobre um L1 validado."""

from __future__ import annotations

from dataclasses import asdict

import numpy as np

from src.normative_cluster.agrupamento import avaliar_viabilidade, selecionar_k
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.caracterizacao import caracterizar, renderizar_relatorio
from src.normative_cluster.comparacao import ParticoesIncompativeis, comparar_particoes
from src.normative_cluster.comunidades import detectar_comunidades
from src.normative_cluster.contrato import canonico
from src.normative_cluster.backup_rq1 import PERFIL as PERFIL_EXPLORATORIO
from src.normative_cluster.entrada_l1 import BASE_D11, EntradaL1
from src.normative_cluster.grafo import construir_grafo_induzido
from src.normative_cluster.pares import consolidar_pares, entradas_da_busca
from src.normative_cluster.preparacao_vetores import serializar_csr
from src.normative_cluster.relacoes import (
    TIPOS_ELEGIVEIS, contagens_da_2_2, derivar_registros, normalizar_direcao_relacoes,
)
from src.normative_cluster.vetorizacao import vetorizar

DECISAO = "2026-11-27"
NULO = {"permutacoes": 1000, "seed": 42, "gerador": "numpy.random.PCG64", "metodo_percentil": "linear"}
AMEACA_EXTRATORES = (
    "A ingestão (src/enrich/patterns.py) e o extrator do estudo (src/normative_cluster/detectores.py) "
    "usam regex sobre o mesmo texto. Erros correlacionados podem inflar a concordância entre extratores. "
    "Uma estimativa de recall exigiria evidência independente. "
    "O contraste entre esparsidade real e artefato de extração fica indeterminado."
)
HISTORICO = {
    "captura": "captura-2026-11-26f",
    "fonte": "docs/ops/README.md, seção 2",
    "reexecutado": False,
    "u_cmp": 74,
    "normas_numericas": 8764,
    "com_relacao_altera_revoga_nao_autorrelativa": 159,
    "percentual_nos_nao_normativos": 66.9,
}


def _concordancia_extratores(normas, relacoes, auditoria, lexico, grafo):
    universo = set(auditoria.u_corpus)
    presentes = {
        tuple(sorted((r["id_origem"], r["id_destino"]))) for r in relacoes
        if r["tipo"] in TIPOS_ELEGIVEIS and r["id_origem"] != r["id_destino"]
        and r["id_origem"] in universo and r["id_destino"] in universo
    }
    # Para encontrar ausências, examinar texto sem usar as relações exportadas como candidatos.
    busca = entradas_da_busca(normas, auditoria.u_corpus, auditoria.indice, lexico)
    pares = consolidar_pares(busca)
    ausentes = {tuple(r["par"]) for r in pares if set(r["par"]) <= universo and tuple(r["par"]) not in presentes}
    intersecao = len(grafo.arestas)
    return {
        "derivado_e_presente": intersecao,
        "derivado_e_ausente": len(ausentes),
        "presente_e_nao_derivado": len(presentes) - intersecao,
        "numerador": intersecao,
        "denominador": len(presentes),
        "concordancia_extratores": intersecao / len(presentes) if presentes else None,
        "fila_relacoes": contagens_da_2_2(grafo.registros),
        "ameaca_validade": AMEACA_EXTRATORES,
    }


def _comparar_u_cmp(ids, selecao, comunidades):
    textual, estrutural = selecao.rotulos_textuais, comunidades.particao
    if set(textual) != set(ids) or set(estrutural) != set(ids):
        raise ParticoesIncompativeis("as duas partições devem cobrir exatamente U_cmp")
    return comparar_particoes(textual, estrutural)


def _nulo_permutado(selecao, comunidades, comparacao, principal):
    if principal["estado"] != "ok":
        return {"estado": principal["estado"], "motivo": principal["motivo"]}
    ids = sorted(selecao.rotulos_textuais)
    rotulos = [selecao.rotulos_textuais[i] for i in ids]
    rng = np.random.Generator(np.random.PCG64(NULO["seed"]))
    pares = []
    for _ in range(NULO["permutacoes"]):
        permutados = dict(zip(ids, rng.permutation(rotulos).tolist(), strict=True))
        resultado = comparar_particoes(permutados, comunidades.particao)
        pares.append((resultado.ari, resultado.nmi_aritmetico))
    resumo = {}
    for coluna, nome in enumerate(("ari", "nmi_aritmetico")):
        observado = getattr(comparacao, nome)
        inferior, mediana, superior = np.percentile(
            [par[coluna] for par in pares], [2.5, 50, 97.5], method=NULO["metodo_percentil"],
        ).tolist()
        posicao = "abaixo" if observado < inferior else "acima" if observado > superior else "dentro"
        resumo[nome] = {"P2,5": inferior, "P50": mediana, "P97,5": superior,
                        "observado": observado, "posicao_observada": posicao}
    return {
        "estado": "ok", **NULO, "versao_gerador": np.__version__, "resumo": resumo,
        "colunas": ["ari", "nmi_aritmetico"], "distribuicao": pares,
        "frac_comunidades_tam2": comunidades.tamanhos.count(2) / len(comunidades.tamanhos),
    }


def analisar_l1(entrada: EntradaL1) -> dict:
    normas = entrada.registros.normas
    relacoes = sorted(entrada.registros.relacoes_normativas, key=canonico)
    aud = auditar_normas(normas)
    if not all(aud.verificacoes.values()):
        raise ValueError("contagens da auditoria divergentes")
    corpus = set(aud.u_corpus)
    normalizadas, normalizacao = normalizar_direcao_relacoes(normas, aud, relacoes, entrada.lexico)
    registros = derivar_registros(normas, aud, normalizadas, entrada.lexico)
    grafo_inicial = construir_grafo_induzido(aud.u_corpus, registros)
    h11 = _concordancia_extratores(normas, relacoes, aud, entrada.lexico, grafo_inicial)
    v = vetorizar([norma for norma in normas if norma["id_norma"] in corpus])
    grafo = construir_grafo_induzido(v.ids, registros)
    posicoes = {ident: linha for linha, ident in enumerate(v.ids)}
    matriz_cmp = None if v.matriz is None else v.matriz[[posicoes[i] for i in grafo.u_cmp]]

    n_cmp, arestas = len(grafo.u_cmp), len(grafo.arestas)
    viabilidade = avaliar_viabilidade(n_cmp, arestas)
    selecao = selecionar_k(grafo.u_cmp, matriz_cmp, arestas_elegiveis=arestas) if viabilidade.viavel else None
    candidatos = selecao.candidatos if selecao else ()
    k_efetivo = next((c["k_efetivo"] for c in candidatos if c["k_pedido"] == selecao.k_escolhido), None)
    comunidades = detectar_comunidades(
        grafo, k_efetivo=k_efetivo, k_maximo_testado=max((c["k_pedido"] for c in candidatos), default=0),
    )
    comparacao = None
    if selecao and selecao.estado == "ok" and comunidades.estado == "ok":
        comparacao = _comparar_u_cmp(grafo.u_cmp, selecao, comunidades)
    caso = caracterizar(
        u_corpus=len(corpus), u_cmp=n_cmp, arestas_elegiveis=arestas,
        viabilidade=viabilidade, selecao_k=selecao, comunidades=comunidades, comparacao=comparacao,
        vetorizacao=v, registros_grafo=grafo.registros, anos={r["id_norma"]: r["ano"] for r in aud.registros},
    )
    universo = {
        "unidade": "norma", "base_numerica_referencia_n": BASE_D11, "base_numerica_n": len(entrada.base_numerica),
        "base_numerica": entrada.base_numerica, "u_corpus": aud.u_corpus, "u_cmp_pre_zero": grafo_inicial.u_cmp,
        "u_corpus_pos_zero": v.ids, "u_cmp": grafo.u_cmp,
        "cobertura": {"numerador": n_cmp, "denominador": len(corpus),
                      "valor": n_cmp / len(corpus) if corpus else None},
    }
    registros_auditoria = []
    for registro in aud.registros:
        saida = dict(registro)
        saida["orgao_no_cabecalho"] = saida.pop("orgao_token")
        registros_auditoria.append(saida)
    excluidos = [r for r in registros_auditoria if r["motivos_exclusao"]]
    perfil = entrada.proveniencia["perfil"]
    exploratorio = perfil == PERFIL_EXPLORATORIO
    if exploratorio:
        del universo["base_numerica_referencia_n"]
        universo["base_d11_derivada"] = entrada.proveniencia["base_d11"]
    historico = (
        f"A captura {HISTORICO['captura']} da Frente B registrou U_cmp = {HISTORICO['u_cmp']} "
        f"e 159 de {BASE_D11} normas numéricas com ALTERA/REVOGA não autorrelativa, "
        f"conforme {HISTORICO['fonte']}. Esses valores são contexto histórico sem reexecução.\n"
    )
    base = ("Base D11 derivada do backup de conveniência. Ensaio exploratório independente de D3. "
            "Resultados descritivos deste retrato, sem uso confirmatório.\n\n" if exploratorio
            else f"Referência D11: {BASE_D11}.\n\n")
    relatorio = (
        f"# Estágio 1 — estrutura das normas ({perfil})\n\n"
        f"Unidade de análise: norma. Base numérica do pacote: {len(entrada.base_numerica)}. "
        f"{base}"
        f"{historico}\n"
        f"Decisão de {DECISAO}. OQ 7: não. A ablação #456 pertence a retrieval. "
        "A OQ 3 reserva a avaliação das 54 perguntas ao contrato de retrieval.\n\n"
        "Os vínculos são hipóteses automáticas, pendentes de conferência humana.\n\n"
        f"## Concordância entre extratores\n\n{AMEACA_EXTRATORES}\n\n"
        f"Concordância: {h11['numerador']}/{h11['denominador']} "
        f"({h11['concordancia_extratores'] if h11['denominador'] else 'indefinida'}).\n\n"
        + renderizar_relatorio(caso)
    )
    return {
        "auditoria.json": {
            "registros": registros_auditoria, "composicao_prefixo": aud.composicao_prefixo,
            "condicoes": aud.contagens_condicoes, "colisoes": aud.colisoes,
            "total_entrada": len(normas), "u_corpus_n": len(corpus), "excluidos_n": len(excluidos),
            "exclusoes_por_motivo": aud.exclusoes_por_motivo, "verificacoes": aud.verificacoes,
        },
        "universos.json": universo,
        "exclusoes.json": {"auditoria": excluidos, "vetorizacao": v.excluidos, "isolados_pos_zero": grafo.isolados},
        "grafo.json": {"nos": grafo.nos, "arestas": grafo.arestas, "isolados": grafo.isolados,
                       "contagens_pre_zero": grafo_inicial.contagens, "contagens": grafo.contagens,
                       "direcionado": False, "ponderado": False},
        "relacoes.jsonl": grafo.registros,
        "normalizacao_direcao.json": normalizacao,
        "concordancia_extratores.json": h11,
        "vetores.json": {
            "ids_candidatos_fit": aud.u_corpus, "linhas_fit": posicoes, "parametros": v.parametros,
            "vocabulario": v.vocabulario, "origem_texto": v.origem_texto, "estado": v.estado, "motivo": v.motivo,
            "corpus_csr": serializar_csr(v.matriz, v.matriz is not None),
            "comparacao_csr": serializar_csr(matriz_cmp, matriz_cmp is not None),
            "linhas_comparacao": {ident: linha for linha, ident in enumerate(grafo.u_cmp)},
        },
        "particoes.json": {"selecao_k": asdict(selecao) if selecao else None, "comunidades": asdict(comunidades)},
        "metricas.json": {"estado_principal": caso["estado_principal"], **caso["metricas"],
                          "modularidade": comunidades.modularidade,
                          "comparacao": asdict(comparacao) if comparacao else None},
        "nulo_permutacao.json": _nulo_permutado(selecao, comunidades, comparacao, caso["estado_principal"]),
        "caracterizacao.json": {**caso, "historico_frente_b": HISTORICO, "unidade": "norma"},
        "relatorio.md": relatorio.encode("utf-8"),
    }
