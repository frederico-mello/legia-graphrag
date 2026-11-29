"""Composição analítica offline do Estágio 1 sobre um L1 validado."""

from __future__ import annotations

from dataclasses import asdict

import numpy as np

from src.normative_cluster.agrupamento import avaliar_viabilidade, selecionar_k
from src.normative_cluster.analises_rivais import (
    ESTADO_INDETERMINADO, LIMIAR_FRAC_ESTRATOS, classificar_evidencia, consistencia_temporal, estratos_tipo_decada,
    leitura_h12, resumo_dos_estratos, secoes_h11, secoes_h12,
)
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.caracterizacao import caracterizar, renderizar_relatorio
from src.normative_cluster.comparacao import ParticoesIncompativeis, comparar_particoes
from src.normative_cluster.comunidades import detectar_comunidades
from src.normative_cluster.contrato import canonico
from src.normative_cluster.backup_rq1 import PERFIL as PERFIL_EXPLORATORIO
from src.normative_cluster.entrada_l1 import BASE_D11, EntradaL1
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.grafo import construir_grafo_induzido
from src.normative_cluster.mascara import contagens_da_mascara, mascarar_normas, referencia_mascara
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
    linhas_ausentes = [r for r in pares if set(r["par"]) <= universo and tuple(r["par"]) not in presentes]
    ausentes = {tuple(r["par"]) for r in linhas_ausentes}
    intersecao = len(grafo.arestas)
    return busca, linhas_ausentes, {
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


def _distribuicao_nula(rotulos_por_id, particao, estratos=None):
    """Pares (ARI, NMI) de 1.000 permutações dos rótulos textuais, seed 42, com a partição de comunidades fixa.

    Sem `estratos`, a permutação é sobre todos os IDs em ordem estável (nulo simples). Com `estratos`, os rótulos só
    trocam dentro do próprio estrato, percorridos em ordem de chave; estrato unitário fica fixo e não consome o
    gerador. Nos dois casos os tamanhos dos grupos e o conjunto de IDs são preservados.
    """
    ids = sorted(rotulos_por_id)
    rotulos = [rotulos_por_id[i] for i in ids]
    grupos = None
    if estratos is not None:
        posicoes_por_estrato = {}
        for posicao, ident in enumerate(ids):
            posicoes_por_estrato.setdefault(estratos[ident], []).append(posicao)
        grupos = [posicoes for _, posicoes in sorted(posicoes_por_estrato.items()) if len(posicoes) >= 2]
    rng = np.random.Generator(np.random.PCG64(NULO["seed"]))
    pares = []
    for _ in range(NULO["permutacoes"]):
        if grupos is None:
            permutados = rng.permutation(rotulos).tolist()
        else:
            permutados = list(rotulos)
            for posicoes in grupos:
                sorteio = rng.permutation([rotulos[p] for p in posicoes]).tolist()
                for posicao, rotulo in zip(posicoes, sorteio, strict=True):
                    permutados[posicao] = rotulo
        resultado = comparar_particoes(dict(zip(ids, permutados, strict=True)), particao)
        pares.append((resultado.ari, resultado.nmi_aritmetico))
    return pares


def _resumo_nulo(pares, comparacao):
    resumo = {}
    for coluna, nome in enumerate(("ari", "nmi_aritmetico")):
        observado = getattr(comparacao, nome)
        inferior, mediana, superior = np.percentile(
            [par[coluna] for par in pares], [2.5, 50, 97.5], method=NULO["metodo_percentil"],
        ).tolist()
        posicao = "abaixo" if observado < inferior else "acima" if observado > superior else "dentro"
        resumo[nome] = {"P2,5": inferior, "P50": mediana, "P97,5": superior,
                        "observado": observado, "posicao_observada": posicao}
    return resumo


def _bloco_nulo(pares, comparacao):
    return {**NULO, "versao_gerador": np.__version__, "resumo": _resumo_nulo(pares, comparacao),
            "colunas": ["ari", "nmi_aritmetico"], "distribuicao": pares}


def _nulo_permutado(selecao, comunidades, comparacao, principal):
    if principal["estado"] != "ok":
        return {"estado": principal["estado"], "motivo": principal["motivo"]}
    pares = _distribuicao_nula(selecao.rotulos_textuais, comunidades.particao)
    return {
        "estado": "ok", **_bloco_nulo(pares, comparacao),
        "frac_comunidades_tam2": comunidades.tamanhos.count(2) / len(comunidades.tamanhos),
    }


def _nulo_estratificado(selecao, comunidades, comparacao, principal, registros_auditoria):
    """Rival (e): nulo com permutação só dentro de estratos tipo × década, sobre o mesmo U_cmp (tarefa 8.2)."""
    if principal["estado"] != "ok":
        return {"estado": principal["estado"], "motivo": principal["motivo"]}
    estratos = estratos_tipo_decada(registros_auditoria, sorted(selecao.rotulos_textuais))
    resumo = resumo_dos_estratos(estratos)
    fracao = resumo["frac_estratos_permutaveis"]
    if fracao < LIMIAR_FRAC_ESTRATOS:
        return {
            "estado": ESTADO_INDETERMINADO,
            "motivo": ("menos de 50% das normas de U_cmp em estratos de tamanho ≥ 2 "
                       f"(frac_estratos_permutaveis = {fracao})"),
            **resumo,
        }
    pares = _distribuicao_nula(selecao.rotulos_textuais, comunidades.particao, estratos)
    return {"estado": "ok", "motivo": None, **_bloco_nulo(pares, comparacao), **resumo}


def _vetorizacao_mascarada(normas_corpus, busca, grafo, arestas, comunidades, principal):
    """Rival (d): TF-IDF + k-means sobre o texto mascarado, no mesmo U_cmp e com a mesma partição (tarefa 8.1)."""
    base = {"mascara": referencia_mascara()}
    if principal["estado"] != "ok":
        return {**base, "estado": principal["estado"], "motivo": principal["motivo"]}
    documentos, remocoes = mascarar_normas(normas_corpus, busca)
    v = vetorizar(documentos)
    linhas = {ident: linha for linha, ident in enumerate(v.ids)}
    sem_vetor = [ident for ident in grafo.u_cmp if ident not in linhas]
    base.update({
        "aplicacao": {"contagens": contagens_da_mascara(remocoes), "documentos": remocoes},
        "exclusoes_pos_mascara": list(v.excluidos),
        "u_cmp": list(grafo.u_cmp),
        "u_cmp_sem_vetor": sem_vetor,
        "particao_comunidades_sha256": sha256_bytes(serializar_json(comunidades.particao)),
        "parametros_tfidf": v.parametros,
        "vocabulario_n": len(v.vocabulario),
        "vocabulario_sha256": sha256_bytes(serializar_json(list(v.vocabulario))),
    })
    if sem_vetor:
        return {**base, "estado": ESTADO_INDETERMINADO,
                "motivo": "norma de U_cmp sem vetor após a máscara: o mesmo U_cmp não pode ser mantido"}
    matriz = v.matriz[[linhas[ident] for ident in grafo.u_cmp]]
    selecao = selecionar_k(grafo.u_cmp, matriz, arestas_elegiveis=arestas)
    base["selecao_k"] = asdict(selecao)
    if selecao.estado != "ok":
        return {**base, "estado": ESTADO_INDETERMINADO, "motivo": f"D5 não satisfeito após a máscara: {selecao.motivo}"}
    comparacao = _comparar_u_cmp(grafo.u_cmp, selecao, comunidades)
    base["comparacao"] = asdict(comparacao)
    if comparacao.estado != "ok":
        return {**base, "estado": ESTADO_INDETERMINADO, "motivo": f"D5 não satisfeito após a máscara: {comparacao.motivo}"}
    pares = _distribuicao_nula(selecao.rotulos_textuais, comunidades.particao)
    return {**base, "estado": "ok", "motivo": None, "nulo": _bloco_nulo(pares, comparacao)}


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
    busca, linhas_ausentes, h11 = _concordancia_extratores(normas, relacoes, aud, entrada.lexico, grafo_inicial)
    normas_corpus = [norma for norma in normas if norma["id_norma"] in corpus]
    v = vetorizar(normas_corpus)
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
    anos = {r["id_norma"]: r["ano"] for r in aud.registros}
    caso = caracterizar(
        u_corpus=len(corpus), u_cmp=n_cmp, arestas_elegiveis=arestas,
        viabilidade=viabilidade, selecao_k=selecao, comunidades=comunidades, comparacao=comparacao,
        vetorizacao=v, registros_grafo=grafo.registros, anos=anos,
    )
    principal = caso["estado_principal"]
    nulo = _nulo_permutado(selecao, comunidades, comparacao, principal)
    estratificado = _nulo_estratificado(selecao, comunidades, comparacao, principal, aud.registros)
    mascarada = _vetorizacao_mascarada(normas_corpus, busca, grafo, arestas, comunidades, principal)
    leitura = leitura_h12(nulo, mascarada, estratificado)
    evidencia = classificar_evidencia(linhas_ausentes, h11["denominador"])
    temporal = consistencia_temporal(grafo.registros, evidencia, anos)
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
        + secoes_h11(evidencia, temporal) + "\n"
        + renderizar_relatorio(caso, apos_metricas=secoes_h12(leitura, mascarada, estratificado))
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
        "nulo_permutacao.json": nulo,
        "nulo_estratificado.json": estratificado,
        "vetorizacao_mascarada.json": mascarada,
        "leitura_h12.json": leitura,
        "evidencia_bilateral.json": evidencia,
        "consistencia_temporal.json": temporal,
        "caracterizacao.json": {**caso, "historico_frente_b": HISTORICO, "unidade": "norma"},
        "relatorio.md": relatorio.encode("utf-8"),
    }
