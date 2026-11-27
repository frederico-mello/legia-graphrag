"""Produto sintetico pos-zero para consumo alinhado futuro, sem agrupamentos.

CSRJSON usa copias ordenadas; nao altera a matriz da API. Entrada confiavel,
sem teto RAM/disco ou garantias de fsync/concorrencia hostil.
"""
from __future__ import annotations

import copy
from collections import Counter, defaultdict
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy import sparse

from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.contrato import serializar_jsonl
from src.normative_cluster.diretorio import CaminhoNaoConfinado, preparar_destino, serializar_json, sha256_bytes
from src.normative_cluster.grafo import ContratoGrafoInvalido, construir_grafo_induzido
from src.normative_cluster.leitura_local import _json, ler_retrato_sintetico
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO
from src.normative_cluster.relacoes import ContratoDerivadoInvalido, derivar_registros, violacoes_do_contrato
from src.normative_cluster.stopwords import conteudo_stopwords_efetivas
from src.normative_cluster.texto import normalizar_texto, selecionar_texto, texto_igual_a_ementa
from src.normative_cluster.vetorizacao import (
    construir_vetorizador, vetorizar, MOTIVO_TEXTO_VAZIO, MOTIVO_TEXTO_IGUAL_EMENTA, MOTIVO_VETOR_ZERO,
)
from src.normative_cluster.versoes import coletar_versoes
from src.normative_cluster.viabilidade_local import ViabilidadeInconsistente, _diagnostico, _mesmo_schema_valor, _saida, _sobreposicao, _validar_grafo

PRODUTOS = ('config.json', 'universos.json', 'exclusoes_vetorizacao.jsonl', 'vetorizacao.json',
            'vocabulario.json', 'matriz_corpus.json', 'matriz_comparacao.json', 'grafo_poszero.json',
            'viabilidade_poszero.json', 'stopwords_efetivas.txt')
CHECKS = ('entrada_local', 'contrato_derivado', 'universos_iniciais', 'vetorizacao_corpus',
          'grafo_poszero', 'alinhamento_e_viabilidade', 'produtos_serializados', 'saidas_relidas')
LIMITACOES = ['historico_nao_reexecutado', 'nao_avaliacao_humana', 'nao_autenticacao_origem',
              'sintetico_local_confiavel_sem_teto_ram', 'agrupamentos_comparacao_nao_executados']


class VetoresInconsistentes(ValueError):
    """Violacao conhecida do produto, sem dados da fonte no diagnostico."""


@dataclass(frozen=True)
class ResultadoVetores:
    resumo: dict
    motivos: tuple[str, ...]


def _exigir(condicao, check):
    if not condicao:
        raise VetoresInconsistentes(check)


def _copia_csr(matriz):
    _exigir(sparse.isspmatrix_csr(matriz) and matriz.dtype == np.dtype('float64'), 'formato_api')
    copia = matriz.copy()
    copia.sort_indices()
    return copia


def serializar_csr(matriz, aprendida):
    if matriz is None:
        _exigir(not aprendida, 'matriz_ausente')
        return dict(schema_version='1', formato='csr', dtype='float64', shape=[0, 0],
                    data=[], indices=[], indptr=[0], matriz_aprendida=False)
    m = _copia_csr(matriz)
    return dict(schema_version='1', formato='csr', dtype='float64', shape=list(m.shape),
                data=m.data.tolist(), indices=m.indices.tolist(), indptr=m.indptr.tolist(), matriz_aprendida=aprendida)


def ler_csr(objeto):
    chaves = {'schema_version', 'formato', 'dtype', 'shape', 'data', 'indices', 'indptr', 'matriz_aprendida'}
    _exigir(type(objeto) is dict and set(objeto) == chaves, 'schema_csr')
    _exigir(objeto['schema_version'] == '1' and objeto['formato'] == 'csr' and objeto['dtype'] == 'float64'
             and type(objeto['matriz_aprendida']) is bool, 'schema_csr')
    shape, data, indices, indptr = (objeto[k] for k in ('shape', 'data', 'indices', 'indptr'))
    _exigir(type(shape) is list and len(shape) == 2 and all(type(i) is int and i >= 0 for i in shape), 'shape_csr')
    _exigir(all(type(a) is list for a in (data, indices, indptr))
             and all(type(x) is float and np.isfinite(x) and x > 0 for x in data)
             and all(type(x) is int and 0 <= x < shape[1] for x in indices)
             and all(type(x) is int and x >= 0 for x in indptr), 'arrays_csr')
    _exigir(len(data) == len(indices) and len(indptr) == shape[0]+1 and indptr[0] == 0
             and indptr[-1] == len(data) and all(a <= b for a,b in zip(indptr, indptr[1:])), 'indptr_csr')
    for a,b in zip(indptr, indptr[1:]):
        _exigir(all(x < y for x,y in zip(indices[a:b], indices[a+1:b])), 'indices_csr')
    if not objeto['matriz_aprendida']:
        _exigir(shape == [0,0] and not data and indptr == [0], 'convencao_vazia')
    m = sparse.csr_matrix((np.array(data, dtype=np.float64), np.array(indices, dtype=np.int64),
                           np.array(indptr, dtype=np.int64)), shape=tuple(shape))
    m.check_format(full_check=True)
    _exigir(np.allclose(m.multiply(m).sum(axis=1).A1, 1, rtol=0, atol=1e-12), 'norma_l2')
    return m


def _validar_vetorizacao(normas, v):
    """Analyzer e dados recebidos conferem exclusoes/vocabulario, sem segundo fit."""
    analisador = construir_vetorizador()
    params = analisador.get_params()
    efetivos = {k: params[k] for k in ('token_pattern', 'min_df', 'max_df', 'norm', 'sublinear_tf', 'use_idf')}
    efetivos.update(ngram_range=list(params['ngram_range']), stopwords_quantidade=len(params['stop_words']))
    _exigir(_mesmo_schema_valor(v.parametros, efetivos) and params['dtype'] == np.float64, 'parametros_efetivos')
    analisar = analisador.build_analyzer()
    ids, excluidos, termos, origens, textos = [], [], set(), {}, defaultdict(list)
    frequencias = {}
    for n in sorted(normas, key=lambda n:n['id_norma']):
        i = n['id_norma']; texto, origem = selecionar_texto(n)
        if texto is None:
            excluidos.append({'id_norma':i, 'motivo':MOTIVO_TEXTO_VAZIO}); continue
        if texto_igual_a_ementa(texto, n.get('ementa')):
            excluidos.append({'id_norma':i, 'motivo':MOTIVO_TEXTO_IGUAL_EMENTA}); continue
        origens[i] = origem or ''
        tokens = analisar(normalizar_texto(texto))
        if not tokens:
            excluidos.append({'id_norma':i, 'motivo':MOTIVO_VETOR_ZERO}); continue
        ids.append(i); termos.update(tokens); textos[normalizar_texto(texto)].append(i)
        frequencias[i] = Counter(tokens)
    duplicados = tuple(tuple(sorted(vs)) for _,vs in sorted(textos.items()) if len(vs)>1)
    _exigir(v.ids == tuple(ids) and v.excluidos == tuple(sorted(excluidos, key=lambda e:(e['id_norma'],e['motivo'])))
             and v.vocabulario == tuple(sorted(termos)) and v.duplicados == duplicados, 'vetorizacao_ids')
    _exigir(v.origem_texto == ( {i:origens[i] for i in ids} if ids else origens), 'origem_texto')
    if ids:
        _exigir(v.estado == 'ok' and v.motivo is None and v.matriz is not None
                 and v.matriz.shape == (len(ids),len(termos)), 'matriz_api')
        m = ler_csr(serializar_csr(v.matriz, True))
        _exigir(params['smooth_idf'] is True and params['binary'] is False, 'parametros_idf')
        df = Counter(t for contagem in frequencias.values() for t in contagem)
        vocab = {t:i for i,t in enumerate(sorted(termos))}
        for linha, ident in enumerate(ids):
            pesos = {vocab[t]: count * (math.log((1 + len(ids)) / (1 + df[t])) + 1)
                     for t,count in frequencias[ident].items()}
            norma = math.sqrt(sum(x*x for x in pesos.values()))
            a,b = m.indptr[linha:linha+2]
            cols = sorted(pesos)
            _exigir(m.indices[a:b].tolist() == cols and np.allclose(m.data[a:b],
                     [pesos[c]/norma for c in cols], rtol=0, atol=1e-12), 'pesos_idf')
    else:
        _exigir(v.estado == 'inconclusivo' and v.matriz is None and v.motivo ==
                 'vocabulário vazio: nenhum texto restou com termo após stopwords e tokens de 2+ caracteres', 'vazio_api')


def _universo(g):
    return dict(u_corpus=list(g.nos), u_cmp=list(g.u_cmp), isolados=list(g.isolados))


def _projetar(entrada, inicial, final, v, corpus, comparacao, instante, exec_id):
    aprendida = bool(v.ids)
    via = _diagnostico(entrada.snapshot_id, final)
    via['fase'] = 'apos_vetores_zero'
    via['universos_poszero'] = via.pop('universos_preliminares')
    via['bloqueios'] = ['agrupamentos_comparacao_nao_executados', 'execucao_empirica_nao_autorizada']
    return copy.deepcopy({
        'config.json':dict(schema_version='1',operacao='preparar-vetores',ambiente='sintetico',sintetico=True,exec_id=exec_id,data_utc=instante),
        'universos.json':dict(schema_version='1',snapshot_id=entrada.snapshot_id,inicial=_universo(inicial),poszero=_universo(final),
                              ids_matriz_corpus=list(v.ids),ids_matriz_comparacao=list(final.u_cmp)),
        'exclusoes_vetorizacao.jsonl':list(v.excluidos),
        'vetorizacao.json':dict(schema_version='1',sintetico=True,ambiente='sintetico',snapshot_id=entrada.snapshot_id,
            fase='apos_vetores_zero',estado=v.estado,motivo=v.motivo,parametros_declarados=copy.deepcopy(PARAMETROS_DO_ESTUDO['vetorizacao']),
            parametros_efetivos=v.parametros,dtype_efetivo='float64' if aprendida else None,
            populacao_fit='u_corpus_inicial_sobrevivente_analyzer',n_corpus_inicial=len(inicial.nos),n_idf_efetivo=len(v.ids),
            fit_executado=aprendida,ajustes=1 if aprendida else 0,refit=False,origem_texto=v.origem_texto,duplicados=[list(x) for x in v.duplicados]),
        'vocabulario.json':dict(schema_version='1',termos=list(v.vocabulario)),
        'matriz_corpus.json':serializar_csr(corpus,aprendida),
        'matriz_comparacao.json':serializar_csr(comparacao,aprendida),
        'grafo_poszero.json':dict(schema_version='1',nos=list(final.nos),isolados=list(final.isolados),u_cmp=list(final.u_cmp),
            arestas=[list(a) for a in final.arestas],registros=list(final.registros),contagens=final.contagens),
        'viabilidade_poszero.json':via,
        'stopwords_efetivas.txt':conteudo_stopwords_efetivas(),
    })


def _validar_produtos(produtos, entrada, inicial, final, v, corpus, comparacao, instante, exec_id):
    _exigir(type(produtos) is dict and tuple(produtos) == PRODUTOS, 'produtos')
    def conferir(nome, esperado):
        _exigir(_mesmo_schema_valor(produtos[nome], esperado), 'projecao_' + nome)
    conferir('config.json', dict(schema_version='1',operacao='preparar-vetores',ambiente='sintetico',sintetico=True,
                                exec_id=exec_id,data_utc=instante))
    conferir('universos.json',dict(schema_version='1',snapshot_id=entrada.snapshot_id,inicial=_universo(inicial),
        poszero=_universo(final),ids_matriz_corpus=list(v.ids),ids_matriz_comparacao=list(final.u_cmp)))
    conferir('exclusoes_vetorizacao.jsonl',list(v.excluidos))
    conferir('vetorizacao.json',dict(schema_version='1',sintetico=True,ambiente='sintetico',snapshot_id=entrada.snapshot_id,
        fase='apos_vetores_zero',estado=v.estado,motivo=v.motivo,parametros_declarados=PARAMETROS_DO_ESTUDO['vetorizacao'],
        parametros_efetivos=v.parametros,dtype_efetivo='float64' if v.ids else None,
        populacao_fit='u_corpus_inicial_sobrevivente_analyzer',n_corpus_inicial=len(inicial.nos),n_idf_efetivo=len(v.ids),
        fit_executado=bool(v.ids),ajustes=1 if v.ids else 0,refit=False,origem_texto=v.origem_texto,
        duplicados=[list(x) for x in v.duplicados]))
    conferir('vocabulario.json',dict(schema_version='1',termos=list(v.vocabulario)))
    for nome, matriz in (('matriz_corpus.json',corpus),('matriz_comparacao.json',comparacao)):
        m = ler_csr(produtos[nome])
        referencia = sparse.csr_matrix((0,0),dtype=np.float64) if matriz is None else matriz
        _exigir(produtos[nome]['matriz_aprendida'] is bool(v.ids) and m.shape == referencia.shape
                 and np.array_equal(m.data,referencia.data) and np.array_equal(m.indices,referencia.indices)
                 and np.array_equal(m.indptr,referencia.indptr), 'csr_roundtrip')
    conferir('grafo_poszero.json',dict(schema_version='1',nos=list(final.nos),isolados=list(final.isolados),
        u_cmp=list(final.u_cmp),arestas=[list(a) for a in final.arestas],registros=list(final.registros),contagens=final.contagens))
    limites=PARAMETROS_DO_ESTUDO['viabilidade']; motivos=[]
    if len(final.u_cmp)<limites['min_u_cmp']:
        motivos.append(f"|U_cmp| = {len(final.u_cmp)} abaixo do mínimo de {limites['min_u_cmp']}")
    if len(final.arestas)<limites['min_arestas_elegiveis']:
        motivos.append(f"arestas elegíveis do grafo induzido = {len(final.arestas)} abaixo do mínimo de {limites['min_arestas_elegiveis']}")
    conferir('viabilidade_poszero.json',dict(schema_version='1',sintetico=True,ambiente='sintetico',snapshot_id=entrada.snapshot_id,
        fase='apos_vetores_zero',estado='inconclusivo' if motivos else 'limiar_atendido',viavel=not motivos,motivos=motivos,
        limiares=dict(limites),unidades=dict(arestas='aresta_simples_induzida',registros='informativa'),
        universos_poszero=_universo(final),arestas=[list(a) for a in final.arestas],contagens=final.contagens,
        cobertura=dict(numerador=len(final.u_cmp),denominador=len(final.nos),
                       percentual=100*len(final.u_cmp)/len(final.nos) if final.nos else None),
        resultado_principal='nao_executado',decisao_humana_necessaria=bool(motivos),
        bloqueios=['agrupamentos_comparacao_nao_executados','execucao_empirica_nao_autorizada']))
    conferir('stopwords_efetivas.txt',conteudo_stopwords_efetivas())
    if corpus is not None:
        _exigir(corpus.shape == (len(v.ids),len(v.vocabulario)), 'shape_corpus')
        pos={i:p for p,i in enumerate(v.ids)}
        esperado=corpus[[pos[i] for i in final.u_cmp]].copy(); esperado.sort_indices()
        _exigir(comparacao.shape==esperado.shape and np.array_equal(comparacao.data,esperado.data)
                 and np.array_equal(comparacao.indices,esperado.indices) and np.array_equal(comparacao.indptr,esperado.indptr),'slice')


def preparar_vetores(retrato: Path, raiz: Path, exec_id: str, *, agora=None) -> ResultadoVetores:
    agora = agora or datetime.now(timezone.utc)
    if agora.tzinfo is None: raise ValueError('instante exige fuso')
    agora = agora.astimezone(timezone.utc); instante = agora.strftime('%Y-%m-%dT%H:%M:%SZ')
    congelamento = bloco_congelamento()
    try: destino = preparar_destino(Path(raiz),exec_id)
    except PermissionError: raise CaminhoNaoConfinado('permissao de validacao da saida recusada') from None
    entrada = ler_retrato_sintetico(Path(retrato)); _sobreposicao(Path(retrato),destino)
    checks = []
    def ok(i): checks.append(dict(id=f'T{i}',nome=CHECKS[i-1],resultado='ok',detalhe='conferencia local concluida'))
    ok(1)
    aud = auditar_normas(entrada.normas)
    _exigir(bool(aud.verificacoes) and all(aud.verificacoes.values()),'auditoria')
    try:
        registros = derivar_registros(entrada.normas,aud,entrada.relacoes_normativas,carregar_lexico())
        _exigir(all(not violacoes_do_contrato(r) for r in registros),'contrato_derivado')
        originais = copy.deepcopy(registros)
        ok(2)
        inicial = construir_grafo_induzido(aud.u_corpus,registros); _validar_grafo(aud.u_corpus,registros,inicial)
        fixado = tuple(aud.u_corpus); ok(3)
        normas = tuple(n for n in entrada.normas if n['id_norma'] in fixado)
        v = vetorizar(normas); _validar_vetorizacao(normas,v); ok(4)
        sobreviventes = tuple(i for i in fixado if i not in {e['id_norma'] for e in v.excluidos})
        _exigir(sobreviventes == v.ids and registros == originais,'exclusoes')
        final = construir_grafo_induzido(sobreviventes,registros); _validar_grafo(sobreviventes,originais,final); ok(5)
    except (ContratoDerivadoInvalido,ContratoGrafoInvalido,ViabilidadeInconsistente):
        raise VetoresInconsistentes('contrato_derivado_grafo') from None
    corpus = _copia_csr(v.matriz) if v.matriz is not None else None
    posicoes = {i:p for p,i in enumerate(v.ids)}
    comparacao = _copia_csr(corpus[[posicoes[i] for i in final.u_cmp]]) if corpus is not None else None
    _exigir(registros == originais,'registros_preservados'); ok(6)
    produtos = _projetar(entrada,inicial,final,v,corpus,comparacao,instante,exec_id)
    _validar_produtos(produtos,entrada,inicial,final,v,corpus,comparacao,instante,exec_id)
    stop = produtos['stopwords_efetivas.txt']
    _exigir(sha256_bytes(stop)==congelamento['stopwords_efetivas']['sha256']
             and len(stop.splitlines())==congelamento['stopwords_efetivas']['quantidade'],'stopwords')
    conteudos = {n:(x if isinstance(x,bytes) else serializar_jsonl(x) if n.endswith('.jsonl') else serializar_json(x)) for n,x in produtos.items()}
    arquivos = {}
    for n,b in conteudos.items():
        unidade = 'registro_exclusao' if n.endswith('.jsonl') else 'linha_stopword' if n.endswith('.txt') else 'objeto_json'
        qtd = len(v.excluidos) if n.endswith('.jsonl') else len(stop.splitlines()) if n.endswith('.txt') else 1
        arquivos[n] = dict(sha256=sha256_bytes(b),bytes=len(b),registros=qtd,unidade_quantidade=unidade)
        if n.startswith('matriz_'):
            obj=produtos[n]; qual='corpus' if n=='matriz_corpus.json' else 'comparacao'
            arquivos[n].update(shape=obj['shape'],nnz=len(obj['data']),ids_linhas_ref=f'universos.json#ids_matriz_{qual}',vocabulario_ref='vocabulario.json#termos')
    ok(7)
    origem=dict(snapshot_id=entrada.snapshot_id,manifesto_sha256=sha256_bytes(entrada._bytes['manifest.json']),
        arquivos={n:dict(sha256=sha256_bytes(b),bytes=len(b),registros=entrada.manifesto['arquivos'][n]['registros']) for n,b in entrada._bytes.items() if n!='manifest.json'})
    with _saida(Path(raiz),exec_id,agora) as d:
        d.detalhes_falha.update(operacao='preparar-vetores',ambiente='sintetico',sintetico=True,congelamento=congelamento,entrada=origem,verificacoes=checks)
        _sobreposicao(Path(retrato),d.temporario)
        for n,b in conteudos.items(): d.escrever(n,b)
        relidos={}
        for n,b in conteudos.items():
            lido=d.ler(n); _exigir(lido==b and sha256_bytes(lido)==arquivos[n]['sha256'] and len(lido)==arquivos[n]['bytes'],'saida_relida')
            relidos[n]=lido if n.endswith('.txt') else [_json(l) for l in lido.splitlines()] if n.endswith('.jsonl') else _json(lido)
        _validar_produtos(relidos,entrada,inicial,final,v,corpus,comparacao,instante,exec_id); ok(8)
        scan=d.relatorio_varredura()
        manifesto=dict(schema_version='1',operacao='preparar-vetores',estado='concluido',data_utc=instante,ambiente='sintetico',sintetico=True,
            snapshot_id=entrada.snapshot_id,versoes=coletar_versoes(),congelamento=congelamento,entrada=origem,
            parametros={k:copy.deepcopy(PARAMETROS_DO_ESTUDO[k]) for k in ('vetorizacao','viabilidade')},n_idf_efetivo=len(v.ids),
            arquivos=arquivos,verificacoes=checks,varredura_credenciais={**scan,'escopo_final':'manifesto varrido em concluir antes da publicacao'},limitacoes=LIMITACOES)
        d.concluir(manifesto)
    via=produtos['viabilidade_poszero.json']
    resumo=dict(estado='concluido',operacao='preparar-vetores',ambiente='sintetico',sintetico=True,snapshot_id=entrada.snapshot_id,
                fase='apos_vetores_zero',estado_viabilidade=via['estado'],resultado_principal='nao_executado',destino=str(destino))
    motivos=tuple(via['motivos']) + ((v.motivo,) if v.motivo else ())
    return ResultadoVetores(resumo,motivos)
