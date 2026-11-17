"""Entrega sintetica persistida de agrupamentos/comparacao, sem refit TF-IDF.

Historico textual nao e reconferido. Anos indisponiveis, AV pendente e gates
empiricos permanecem; codigo0 certifica somente a entrega validada.
"""
from __future__ import annotations

import copy
import csv
import io
import math
from collections import Counter
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path

import networkx as nx
import numpy as np
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score, silhouette_score

from src.normative_cluster.agrupamento import (
    EntradaAgrupamentoInvalida, ResultadoSelecaoK, amostra_fixa_de_indices, selecionar_k,
)
from src.normative_cluster.caracterizacao import (
    CONFERENCIA_PENDENTE, STATUS_HIPOTESE, caracterizar, estado_resultado_principal, renderizar_relatorio,
)
from src.normative_cluster.comparacao import ParticoesIncompativeis, ResultadoComparacao, comparar_particoes
from src.normative_cluster.comunidades import ResultadoComunidades, classificar_particao, detectar_comunidades
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.diretorio import (
    CaminhoNaoConfinado, escrever_csv_bytes, preparar_destino, serializar_json, sha256_bytes,
)
from src.normative_cluster.leitor_preparacao import ler_preparacao_sintetica
from src.normative_cluster.leitura_local import _json
from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO
from src.normative_cluster.vetorizacao import ResultadoVetorizacao
from src.normative_cluster.versoes import coletar_versoes
from src.normative_cluster.viabilidade_local import _mesmo_schema_valor, _saida, _sobreposicao

PRODUTOS = ('config.json', 'normas_atribuidas.csv', 'contingencia.csv', 'metricas.json',
            'caracterizacao.json', 'resumo.md')
ATRIBUICOES = ('id_norma', 'grupo_textual', 'comunidade')
CONTINGENCIA = ('rotulo_textual', 'rotulo_comunidade', 'contagem')
CHECKS = ('entrada_persistida', 'viabilidade_e_paradas', 'selecao_k', 'comunidades_e_comparacao',
          'produtos_serializados', 'saidas_relidas')
LIMITACOES = ['sintetico_nao_empirico', 'historico_nao_reexecutado', 'nao_avaliacao_humana',
              'nao_autenticacao_origem', 'anos_indisponiveis_sem_retrato_base',
              'textos_e_evidencias_originais_nao_reconferidos', 'caracterizacao_automatica_limitada']
FASE = 'comparacao_sintetica_poszero'
PREAMBULO = '# Resultado sintético — não é resposta empírica do estudo\n'


class ComparacaoOperacionalInconsistente(ValueError):
    """Violacao conhecida da entrega; nunca representa insuficiencia valida."""


@dataclass(frozen=True)
class ResultadoEntrega:
    resumo: dict
    motivos: tuple[str, ...]


def _exigir(condicao, check):
    if not condicao:
        raise ComparacaoOperacionalInconsistente(check)


def _igual(valor, esperado, check):
    _exigir(_mesmo_schema_valor(valor, esperado), check)


def _int(valor):
    return type(valor) is int and valor >= 0


def _numero(valor):
    return type(valor) in (float, int) and math.isfinite(valor)


def _estado(obj):
    _exigir(type(obj.estado) is str and obj.estado in ('ok', 'inconclusivo')
             and (obj.motivo is None if obj.estado == 'ok' else type(obj.motivo) is str and bool(obj.motivo)), 'estado_etapa')


def _dataclass(obj, classe):
    _exigir(type(obj) is classe and set(vars(obj)) == {f.name for f in fields(classe)}, 'schema_etapa')


def _particao(p, ids):
    _exigir(type(p) is dict and set(p) == set(ids) and all(type(i) is str and _int(r) for i, r in p.items()), 'particao_ids')


def _jsonificavel(valor):
    """Tuplas/mapas de rotulos somente para transporte; sem coercoes numericas."""
    if isinstance(valor, tuple):
        return [_jsonificavel(x) for x in valor]
    if isinstance(valor, list):
        return [_jsonificavel(x) for x in valor]
    if isinstance(valor, dict):
        return {str(k): _jsonificavel(v) for k, v in valor.items()}
    return valor


def _validar_k(entrada, s):
    if not entrada.viabilidade.viavel:
        _exigir(s is None, 'parada_viabilidade')
        return
    _dataclass(s, ResultadoSelecaoK); _estado(s)
    ids = entrada.ids_comparacao
    parametros = PARAMETROS_DO_ESTUDO['agrupamento']
    ks = list(range(parametros['k_min'], min(parametros['k_teto'], len(ids)-1)+1))
    _exigir(type(s.candidatos) is tuple and len(s.candidatos) == len(ks), 'candidatos')
    indices = amostra_fixa_de_indices(len(ids))
    _igual(s.amostra, {'tamanho': len(indices), 'tamanho_maximo': parametros['silhouette_amostra_max'],
        'metodo': 'lista de identificadores em ordem lexicográfica; acima do máximo, default_rng(42).choice sem reposição',
        'sha256_identificadores': sha256_bytes('\n'.join(ids[i] for i in indices).encode('utf-8'))}, 'amostra')
    validos = []
    for k, c in zip(ks, s.candidatos):
        _exigir(type(c) is dict and set(c) == {'k_pedido', 'k_efetivo', 'tamanhos_grupos', 'silhouette', 'falha'}, 'candidato_schema')
        _exigir(type(c['k_pedido']) is int and c['k_pedido'] == k and _int(c['k_efetivo'])
                 and 1 <= c['k_efetivo'] <= k and type(c['tamanhos_grupos']) is list
                 and all(_int(t) for t in c['tamanhos_grupos']) and sum(c['tamanhos_grupos']) == len(ids)
                 and sum(t > 0 for t in c['tamanhos_grupos']) == c['k_efetivo'], 'candidato_contagens')
        if c['silhouette'] is None:
            _exigir(type(c['falha']) is str and bool(c['falha']), 'candidato_falha')
        else:
            _exigir(type(c['silhouette']) is float and math.isfinite(c['silhouette'])
                     and -1 <= c['silhouette'] <= 1 and c['k_efetivo'] >= 2 and c['falha'] is None, 'silhouette')
            validos.append(c)
    if not validos:
        _igual(s.motivo, 'nenhum candidato de k tem silhouette aplicável; decisão humana', 'selecao_motivo')
        _exigir(s.estado == 'inconclusivo' and s.k_escolhido is None and s.rotulos_textuais == {}, 'selecao_inconclusiva')
        return
    escolhido = min(validos, key=lambda c: (-c['silhouette'], c['k_pedido']))
    _exigir(s.estado == 'ok' and type(s.k_escolhido) is int and s.k_escolhido == escolhido['k_pedido'], 'escolha_k')
    _particao(s.rotulos_textuais, ids)
    rotulos_amostra = [s.rotulos_textuais[ids[i]] for i in indices]
    _exigir(2 <= len(set(rotulos_amostra)) < len(indices), 'amostra_rotulos')
    score = float(silhouette_score(entrada.matriz_comparacao[indices], rotulos_amostra, metric='cosine'))
    _exigir(math.isclose(escolhido['silhouette'], score, rel_tol=0, abs_tol=1e-12), 'silhouette_escolhido')
    tamanhos = Counter(s.rotulos_textuais.values())
    _exigir(len(tamanhos) == escolhido['k_efetivo'] and sorted(tamanhos.values()) == sorted(t for t in escolhido['tamanhos_grupos'] if t), 'k_efetivo')


def _validar_comunidades(entrada, s, c):
    if s is None or s.estado != 'ok':
        _exigir(c is None, 'parada_k')
        return
    _dataclass(c, ResultadoComunidades); _estado(c)
    ids = entrada.ids_comparacao
    _particao(c.particao, ids)
    escolhido = next(x for x in s.candidatos if x['k_pedido'] == s.k_escolhido)
    _igual(c.k_efetivo, escolhido['k_efetivo'], 'comunidades_k')
    _igual(c.k_maximo_testado, max(x['k_pedido'] for x in s.candidatos), 'comunidades_k')
    grafo = nx.Graph(); grafo.add_nodes_from(ids); grafo.add_edges_from(entrada.grafo_poszero.arestas)
    _igual(c.graus, dict(sorted(grafo.degree())), 'graus')
    partes = [set(i for i in ids if c.particao[i] == r) for r in sorted(set(c.particao.values()))]
    componentes = list(nx.connected_components(grafo))
    _igual(c.n_comunidades, len(partes), 'n_comunidades')
    _exigir(type(c.tamanhos) is tuple and all(_int(t) and t > 0 for t in c.tamanhos), 'tipos_tamanhos_comunidades')
    _igual(c.tamanhos, tuple(sorted((len(p) for p in partes), reverse=True)), 'tamanhos_comunidades')
    _igual(c.n_componentes, len(componentes), 'componentes')
    _igual(c.n_componentes_nao_unitarios, sum(len(p) >= 2 for p in componentes), 'componentes')
    _igual(c.isolados_no_corpus, len(entrada.grafo_poszero.isolados), 'isolados')
    _igual(c.coincidencia_com_componentes, {frozenset(p) for p in partes} == {frozenset(p) for p in componentes}, 'coincidencia')
    _igual(c.coincidencia_trivial_por_construcao, len(partes) == c.n_componentes_nao_unitarios, 'trivialidade')
    _igual(c.tratada_como_rejeicao_automatica, False, 'trivialidade')
    _igual(c.tratada_como_concordancia_substantiva, False, 'trivialidade')
    modularidade = float(nx.community.modularity(grafo, partes, weight=None))
    _exigir(type(c.modularidade) is float and math.isfinite(c.modularidade)
             and math.isclose(c.modularidade, modularidade, rel_tol=0, abs_tol=1e-12), 'modularidade')
    causa = (f'número de comunidades ({len(partes)}) maior que o k máximo testado ({c.k_maximo_testado}): '
             'concordância baixa esperada por construção de granularidade (regras.md §7)') if len(partes) > c.k_maximo_testado else None
    _igual(c.causa_granularidade, causa, 'granularidade')
    motivos = classificar_particao(c.particao, c.k_efetivo)
    _igual(c.estado, 'inconclusivo' if motivos else 'ok', 'estado_comunidades')
    _igual(c.motivo, '; '.join(motivos) + '; decisão humana' if motivos else None, 'motivo_comunidades')


def _validar_comparacao(entrada, s, c, r):
    if c is None or c.estado != 'ok':
        _exigir(r is None, 'parada_comunidades')
        return
    _dataclass(r, ResultadoComparacao); _estado(r)
    ids = entrada.ids_comparacao
    _particao(s.rotulos_textuais, ids); _particao(c.particao, ids)
    a = [s.rotulos_textuais[i] for i in ids]; b = [c.particao[i] for i in ids]
    ca, cb = Counter(a), Counter(b)
    for tamanhos in (r.tamanhos_textual, r.tamanhos_comunidades):
        _exigir(type(tamanhos) is dict and all(_int(rotulo) and _int(total) and total > 0
                 for rotulo, total in tamanhos.items()), 'tipos_tamanhos_comparacao')
    _exigir(type(r.contingencia) is tuple, 'tipo_contingencia')
    for linha in r.contingencia:
        _exigir(type(linha) is dict and set(linha) == {'rotulo_textual', 'rotulo_comunidade', 'contagem'}
                 and _int(linha['rotulo_textual']) and _int(linha['rotulo_comunidade'])
                 and _int(linha['contagem']) and linha['contagem'] > 0, 'tipos_contingencia')
    _igual(r.grupos_textual, len(ca), 'grupos_comparacao'); _igual(r.grupos_comunidades, len(cb), 'grupos_comparacao')
    _igual(r.tamanhos_textual, dict(ca), 'tamanhos_comparacao'); _igual(r.tamanhos_comunidades, dict(cb), 'tamanhos_comparacao')
    contagem = Counter(zip(a, b))
    esperado = tuple(dict(rotulo_textual=x, rotulo_comunidade=y, contagem=n)
                     for (x, y), n in sorted(contagem.items(), key=lambda p: (str(p[0][0]), str(p[0][1]))))
    _igual(r.contingencia, esperado, 'contingencia')
    motivos = []
    for nome, valores in (('partição textual', ca), ('partição de comunidades', cb)):
        if len(valores) < 2:
            motivos.append(nome + ': partição com uma única classe')
        elif all(n == 1 for n in valores.values()):
            motivos.append(nome + ': partição com todas as classes unitárias')
    _igual(r.metrica_informativa, not motivos, 'informatividade')
    if motivos:
        _igual(r.estado, 'inconclusivo', 'estado_comparacao'); _igual(r.ari, None, 'ari'); _igual(r.nmi_aritmetico, None, 'nmi')
        _igual(r.motivo, 'métrica não informativa (' + '; '.join(motivos) + '); decisão humana', 'motivo_comparacao')
    else:
        _igual(r.estado, 'ok', 'estado_comparacao')
        for valor, esperado_valor in ((r.ari, adjusted_rand_score(a, b)),
                                      (r.nmi_aritmetico, normalized_mutual_info_score(a, b, average_method='arithmetic'))):
            _exigir(type(valor) is float and math.isfinite(valor) and math.isclose(valor, esperado_valor, rel_tol=0, abs_tol=1e-12), 'metricas')


def _vetorizacao_retida(entrada):
    v = entrada.produtos['vetorizacao.json']
    return ResultadoVetorizacao(v['estado'], v['motivo'], entrada.ids_corpus,
        entrada.matriz_corpus if v['fit_executado'] else None, entrada.vocabulario,
        tuple(entrada.produtos['exclusoes_vetorizacao.jsonl']), tuple(tuple(x) for x in v['duplicados']),
        v['origem_texto'], v['parametros_efetivos'])


def _caso(entrada, s, c, r):
    return caracterizar(u_corpus=len(entrada.ids_corpus), u_cmp=len(entrada.ids_comparacao),
        arestas_elegiveis=len(entrada.grafo_poszero.arestas), viabilidade=entrada.viabilidade,
        selecao_k=s, comunidades=c, comparacao=r, vetorizacao=_vetorizacao_retida(entrada),
        registros_grafo=entrada.grafo_poszero.registros, anos={})


def _validar_caso(entrada, s, c, r, caso):
    principal = _principal(entrada, s, c, r)
    n, corpus = len(entrada.ids_comparacao), len(entrada.ids_corpus)
    escolhido = next((x for x in s.candidatos if x['k_pedido'] == s.k_escolhido), None) if s is not None else None
    granularidade = dict(n_comunidades=c.n_comunidades if c else None, n_componentes=c.n_componentes if c else None,
        n_componentes_nao_unitarios=c.n_componentes_nao_unitarios if c else None,
        coincidencia_com_componentes=c.coincidencia_com_componentes if c else None,
        coincidencia_trivial_por_construcao=c.coincidencia_trivial_por_construcao if c else None,
        k_efetivo=escolhido['k_efetivo'] if escolhido else None, k_maximo_testado=c.k_maximo_testado if c else None,
        causa=(c.causa_granularidade or 'não há causa de granularidade declarada') if c and c.n_comunidades else 'não aplicável: sem partição de comunidades')
    metricas = dict(ari=r.ari, nmi_aritmetico=r.nmi_aritmetico, grupos_textual=r.grupos_textual,
                   grupos_comunidades=r.grupos_comunidades, motivo_nao_produzida=None) if principal['estado'] == 'ok' else dict(
        ari=None, nmi_aritmetico=None, grupos_textual=None, grupos_comunidades=None, motivo_nao_produzida=principal['motivo'])
    vinculos = {}
    for registro in entrada.grafo_poszero.registros:
        if registro['aresta'] is None:
            continue
        vinculo = dict(par=registro['aresta'], tipo=registro['tipo'],
                       evidencia=registro['evidencia'] if registro['evidencia'] else 'evidência indisponível',
                       status=STATUS_HIPOTESE, conferencia_humana=CONFERENCIA_PENDENTE)
        for ident in registro['aresta']:
            vinculos.setdefault(ident, []).append(vinculo)
    casos = []
    for ident in sorted(c.particao if c is not None and c.particao else {}):
        termos = 'indisponível'
        if ident in entrada.ids_corpus and entrada.produtos['vetorizacao.json']['fit_executado']:
            linha = entrada.matriz_corpus.getrow(entrada.ids_corpus.index(ident))
            pesos = sorted(((float(p), entrada.vocabulario[j]) for j, p in zip(linha.indices, linha.data) if p > 0),
                           key=lambda x: (-x[0], x[1]))
            termos = [t for _, t in pesos[:5]]
        casos.append(dict(id_norma=ident, comunidade=c.particao[ident],
            grupo_textual=s.rotulos_textuais.get(ident) if s is not None and s.estado == 'ok' else None,
            ano='indisponível', termos=termos,
            vinculos=sorted(vinculos.get(ident, []), key=lambda x: (x['par'], str(x['tipo'])))))
    esperado = dict(universo=dict(u_corpus=corpus, u_cmp=n, arestas_elegiveis=len(entrada.grafo_poszero.arestas),
        cobertura_percentual=round(100*n/corpus, 2) if corpus else None),
        viabilidade=dict(viavel=entrada.viabilidade.viavel, motivos=list(entrada.viabilidade.motivos)),
        granularidade=granularidade, estado_principal=principal, metricas=metricas, casos=casos)
    _igual(caso, esperado, 'caracterizacao_api')


def _principal(entrada, s, c, r):
    estado, motivo = estado_resultado_principal(entrada.viabilidade, s, c, r)
    return dict(estado=estado, motivo=motivo)


def _disponibilidade(entrada, s, c, r):
    particoes = s is not None and s.estado == 'ok' and c is not None and c.particao is not None
    motivo = _principal(entrada, s, c, r)['motivo']
    return dict(normas_atribuidas=dict(disponivel=particoes, motivo=None if particoes else motivo),
                contingencia=dict(disponivel=r is not None, motivo=None if r is not None else motivo))


def _metricas(entrada, s, c, r):
    return dict(schema_version='1', sintetico=True, ambiente='sintetico', snapshot_id=entrada.snapshot_id,
        fase=FASE, estado_principal=_principal(entrada, s, c, r), estado_comparacao=r.estado if r is not None else 'nao_executada',
        populacao=dict(ids=list(entrada.ids_comparacao), n=len(entrada.ids_comparacao), u_corpus_n=len(entrada.ids_corpus),
            arestas_simples=len(entrada.grafo_poszero.arestas), cobertura_percentual=100*len(entrada.ids_comparacao)/len(entrada.ids_corpus) if entrada.ids_corpus else None),
        parametros={k: copy.deepcopy(PARAMETROS_DO_ESTUDO[k]) for k in ('agrupamento', 'grafo')},
        selecao_k=_jsonificavel(asdict(s)) if s is not None else None,
        comunidades=_jsonificavel(asdict(c)) if c is not None else None,
        comparacao=_jsonificavel(asdict(r)) if r is not None else None,
        disponibilidade_produtos=_disponibilidade(entrada, s, c, r), resultado_empirico='nao_executado', limitacoes=list(LIMITACOES))


def _caracterizacao(entrada, caso):
    return dict(schema_version='1', sintetico=True, ambiente='sintetico', snapshot_id=entrada.snapshot_id, fase=FASE,
        escopo='automatico_limitado_sem_retrato_base', disponibilidade_fontes=dict(anos='indisponiveis',
            textos_originais='indisponiveis', evidencias='historicas_nao_reconferidas'), resultado=caso, limitacoes=list(LIMITACOES))


def _relatorio(caso, estado_comparacao):
    estado = caso['estado_principal']
    return (PREAMBULO + f"\nExecução da entrega: concluída; resultado principal: {estado['estado']}; comparação: {estado_comparacao}.\n"
        'Código 0 não implica comparação informativa ou estudo concluído.\n'
        'Anos e textos originais indisponíveis; evidências históricas não reconferidas.\n'
        'Caracterização automática limitada; hipótese automática, AV e conferência humana pendentes.\n'
        + (f"Motivo: {estado['motivo']}\n" if estado['motivo'] else '') + '\n' + renderizar_relatorio(caso))


def _projetar(entrada, s, c, r, caso, instante, exec_id):
    disp = _disponibilidade(entrada, s, c, r)
    atribuicoes = [[i, s.rotulos_textuais[i], c.particao[i]] for i in entrada.ids_comparacao] if disp['normas_atribuidas']['disponivel'] else []
    contingencia = [[x[k] for k in CONTINGENCIA] for x in r.contingencia] if r is not None else []
    return copy.deepcopy({
        'config.json': dict(schema_version='1', operacao='comparar-agrupamentos', ambiente='sintetico', sintetico=True,
                            exec_id=exec_id, data_utc=instante),
        'normas_atribuidas.csv': escrever_csv_bytes(ATRIBUICOES, atribuicoes),
        'contingencia.csv': escrever_csv_bytes(CONTINGENCIA, contingencia),
        'metricas.json': _metricas(entrada, s, c, r),
        'caracterizacao.json': _caracterizacao(entrada, caso),
        'resumo.md': _relatorio(caso, r.estado if r is not None else 'nao_executada').encode('utf-8'),
    })


def _validar_produtos(produtos, entrada, s, c, r, caso, instante, exec_id):
    _exigir(type(produtos) is dict and tuple(produtos) == PRODUTOS, 'produtos')
    _igual(produtos['config.json'], dict(schema_version='1', operacao='comparar-agrupamentos', ambiente='sintetico',
        sintetico=True, exec_id=exec_id, data_utc=instante), 'config')
    # Valores de transporte referenciados aos objetos de API ja reconciliados, nao a outros produtos.
    estado, motivo = estado_resultado_principal(entrada.viabilidade, s, c, r)
    particoes = s is not None and s.estado == 'ok' and c is not None and c.particao is not None
    esperadas = dict(schema_version='1', sintetico=True, ambiente='sintetico', snapshot_id=entrada.snapshot_id,
        fase=FASE, estado_principal=dict(estado=estado, motivo=motivo),
        estado_comparacao=r.estado if r is not None else 'nao_executada',
        populacao=dict(ids=list(entrada.ids_comparacao), n=len(entrada.ids_comparacao), u_corpus_n=len(entrada.ids_corpus),
            arestas_simples=len(entrada.grafo_poszero.arestas),
            cobertura_percentual=100*len(entrada.ids_comparacao)/len(entrada.ids_corpus) if entrada.ids_corpus else None),
        parametros={k: PARAMETROS_DO_ESTUDO[k] for k in ('agrupamento', 'grafo')},
        selecao_k=_jsonificavel(asdict(s)) if s is not None else None,
        comunidades=_jsonificavel(asdict(c)) if c is not None else None,
        comparacao=_jsonificavel(asdict(r)) if r is not None else None,
        disponibilidade_produtos=dict(normas_atribuidas=dict(disponivel=particoes, motivo=None if particoes else motivo),
            contingencia=dict(disponivel=r is not None, motivo=None if r is not None else motivo)),
        resultado_empirico='nao_executado', limitacoes=list(LIMITACOES))
    _igual(produtos['metricas.json'], esperadas, 'projecao_metricas')
    _igual(produtos['caracterizacao.json'], dict(schema_version='1', sintetico=True, ambiente='sintetico',
        snapshot_id=entrada.snapshot_id, fase=FASE, escopo='automatico_limitado_sem_retrato_base',
        disponibilidade_fontes=dict(anos='indisponiveis', textos_originais='indisponiveis', evidencias='historicas_nao_reconferidas'),
        resultado=caso, limitacoes=list(LIMITACOES)), 'projecao_caracterizacao')
    disp = _disponibilidade(entrada, s, c, r)
    atribuicoes = [[i, s.rotulos_textuais[i], c.particao[i]] for i in entrada.ids_comparacao] if disp['normas_atribuidas']['disponivel'] else []
    linhas = [[x[k] for k in CONTINGENCIA] for x in r.contingencia] if r is not None else []
    for nome, cabecalho, dados in (('normas_atribuidas.csv', ATRIBUICOES, atribuicoes), ('contingencia.csv', CONTINGENCIA, linhas)):
        _igual(produtos[nome], escrever_csv_bytes(cabecalho, dados), 'projecao_csv')
        try:
            leitor = csv.DictReader(io.StringIO(produtos[nome].decode('utf-8'), newline=''), strict=True)
            _exigir(leitor.fieldnames == list(cabecalho) and len(list(leitor)) == len(dados), 'csv')
        except (UnicodeDecodeError, csv.Error):
            raise ComparacaoOperacionalInconsistente('csv') from None
    _igual(produtos['resumo.md'], _relatorio(caso, r.estado if r is not None else 'nao_executada').encode('utf-8'), 'projecao_resumo')


def comparar_preparacao(preparacao: Path, raiz: Path, exec_id: str, *, agora=None) -> ResultadoEntrega:
    agora = agora or datetime.now(timezone.utc)
    if agora.tzinfo is None:
        raise ValueError('instante exige fuso')
    agora = agora.astimezone(timezone.utc); instante = agora.strftime('%Y-%m-%dT%H:%M:%SZ')
    congelamento = bloco_congelamento()
    try:
        destino = preparar_destino(Path(raiz), exec_id)
    except PermissionError:
        raise CaminhoNaoConfinado('permissao de validacao da saida recusada') from None
    entrada = ler_preparacao_sintetica(Path(preparacao)); _sobreposicao(Path(preparacao), destino)
    checks = []
    def ok(i):
        checks.append(dict(id=f'G{i}', nome=CHECKS[i-1], resultado='ok', detalhe='conferencia local concluida'))
    ok(1)
    s = c = r = None
    ok(2)
    try:
        if entrada.viabilidade.viavel:
            s = selecionar_k(entrada.ids_comparacao, entrada.matriz_comparacao, arestas_elegiveis=len(entrada.grafo_poszero.arestas))
        _validar_k(entrada, s); ok(3)
        if s is not None and s.estado == 'ok':
            escolhido = next(x for x in s.candidatos if x['k_pedido'] == s.k_escolhido)
            c = detectar_comunidades(entrada.grafo_poszero, k_efetivo=escolhido['k_efetivo'], k_maximo_testado=max(x['k_pedido'] for x in s.candidatos))
        _validar_comunidades(entrada, s, c)
        if c is not None and c.estado == 'ok':
            r = comparar_particoes(s.rotulos_textuais, c.particao)
        _validar_comparacao(entrada, s, c, r); ok(4)
    except (EntradaAgrupamentoInvalida, ParticoesIncompativeis):
        raise ComparacaoOperacionalInconsistente('entrada_analitica') from None
    # Reter os resultados antes da projecao para impedir mutacao compartilhada de objetos esperados.
    s, c, r = copy.deepcopy((s, c, r))
    caso = _caso(entrada, s, c, r)
    _validar_caso(entrada, s, c, r, caso)
    produtos = _projetar(entrada, s, c, r, copy.deepcopy(caso), instante, exec_id)
    _validar_produtos(produtos, entrada, s, c, r, caso, instante, exec_id)
    conteudos = {n: v if isinstance(v, bytes) else serializar_json(v) for n, v in produtos.items()}
    arquivos = {}
    for n, b in conteudos.items():
        qtd = len(list(csv.DictReader(io.StringIO(b.decode('utf-8'), newline='')))) if n.endswith('.csv') else 1
        arquivos[n] = dict(sha256=sha256_bytes(b), bytes=len(b), registros=qtd,
                           unidade_quantidade='linha_csv' if n.endswith('.csv') else 'documento_markdown' if n.endswith('.md') else 'objeto_json')
    ok(5)
    origem = dict(snapshot_id=entrada.snapshot_id, manifesto_preparacao_sha256=sha256_bytes(entrada._bytes['manifest.json']),
        arquivos={n: {k: entrada.manifesto['arquivos'][n][k] for k in ('sha256', 'bytes', 'registros', 'unidade_quantidade')}
                  for n in entrada.produtos})
    with _saida(Path(raiz), exec_id, agora) as d:
        d.detalhes_falha.update(operacao='comparar-agrupamentos', ambiente='sintetico', sintetico=True,
                              congelamento=congelamento, entrada=origem, verificacoes=checks)
        _sobreposicao(Path(preparacao), d.temporario)
        for n, b in conteudos.items():
            d.escrever(n, b)
        relidos = {}
        for n, b in conteudos.items():
            dados = d.ler(n)
            _exigir(dados == b and len(dados) == arquivos[n]['bytes'] and sha256_bytes(dados) == arquivos[n]['sha256'], 'integridade_saida')
            relidos[n] = _json(dados) if n.endswith('.json') else dados
        _validar_produtos(relidos, entrada, s, c, r, caso, instante, exec_id); ok(6)
        scan = d.relatorio_varredura()
        manifesto = dict(schema_version='1', operacao='comparar-agrupamentos', estado='concluido', data_utc=instante,
            ambiente='sintetico', sintetico=True, snapshot_id=entrada.snapshot_id, versoes=coletar_versoes(),
            congelamento=congelamento, entrada=origem, parametros={k: copy.deepcopy(PARAMETROS_DO_ESTUDO[k]) for k in ('agrupamento', 'grafo')},
            arquivos=arquivos, verificacoes=checks, varredura_credenciais={**scan, 'escopo_final': 'manifesto varrido em concluir antes da publicacao'},
            limitacoes=list(LIMITACOES))
        d.concluir(manifesto)
    estado = _principal(entrada, s, c, r)
    return ResultadoEntrega(dict(estado='concluido', operacao='comparar-agrupamentos', ambiente='sintetico', sintetico=True,
        snapshot_id=entrada.snapshot_id, fase=FASE, estado_principal=estado, resultado_empirico='nao_executado', destino=str(destino)),
        (estado['motivo'],) if estado['motivo'] else ())
