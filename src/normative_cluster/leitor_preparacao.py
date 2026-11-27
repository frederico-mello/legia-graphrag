"""Leitura interna dos produtos preparar-vetores; sem escrita, refit ou analiticas.

Somente preparacoes sinteticas locais confiaveis. Buffers retidos, frozen raso,
sem teto RAM, autenticacao ou snapshot contra escritor hostil. Textos/anos e
historico do ajuste nao sao reconstruidos a partir da matriz persistida.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
from scipy import sparse

from src.normative_cluster.agrupamento import Viabilidade, avaliar_viabilidade
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.diretorio import REGEX_EXEC_ID, sha256_bytes
from src.normative_cluster.grafo import ContratoGrafoInvalido, GrafoInduzido, construir_grafo_induzido
from src.normative_cluster.leitura_local import (
    LeituraLocalRecusada, _diretorio, _exigir, _fechar, _inteiro, _json, _ler,
)
from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO
from src.normative_cluster.preparacao_vetores import CHECKS, LIMITACOES, PRODUTOS, VetoresInconsistentes, ler_csr
from src.normative_cluster.relacoes import (
    DECISAO_ENTRA, DECISAO_FORA, DECISAO_NAO_ELEGIVEL, DECISOES, FONTE_RELACAO,
    METODO, REGRA_RESOLUCAO, REVISAO_PENDENTE, VERSAO_REGRAS, MOTIVOS,
    POSICOES_CRITERIO_4, violacoes_do_contrato,
)
from src.normative_cluster.stopwords import conteudo_stopwords_efetivas
from src.normative_cluster.tabela import ALCANCES, LINHA_PADRAO, ROTULO_VOZ, ROTULO_PAPEL
from src.normative_cluster.vetorizacao import (
    MOTIVO_TEXTO_IGUAL_EMENTA, MOTIVO_TEXTO_VAZIO, MOTIVO_VETOR_ZERO, construir_vetorizador,
)
from src.normative_cluster.viabilidade_local import ViabilidadeInconsistente, _mesmo_schema_valor, _validar_grafo

HISTORICO = ('auditoria_identidade_texto', 'analyzer_e_exclusoes_textuais', 'ajuste_unico_e_pesos_idf',
             'origem_texto_e_duplicados', 'evidencia_textual_nao_reconferida', 'proveniencia_do_retrato_base')
EXTENSOES = {'situacao_no_grafo_induzido', 'aresta', 'motivo_grafo'}
CAMPOS_RELACAO = {'id_origem', 'id_destino', 'tipo', 'elegivel', 'decisao_de_uso', 'motivos_observados',
                  'linha_tabela', 'evidencia', 'alcance', 'fonte', 'metodo', 'versao', 'regra_resolucao', 'revisao'}


@dataclass(frozen=True)
class PreparacaoPersistidaValidada:
    snapshot_id: str
    manifesto: dict[str, Any]
    produtos: dict[str, Any]
    matriz_corpus: sparse.csr_matrix
    matriz_comparacao: sparse.csr_matrix
    ids_corpus: tuple[str, ...]
    ids_comparacao: tuple[str, ...]
    vocabulario: tuple[str, ...]
    grafo_poszero: GrafoInduzido
    viabilidade: Viabilidade
    evidencias_historicas: tuple[str, ...]
    _bytes: dict[str, bytes] = field(repr=False)


def _schema(obj, campos, check):
    _exigir(type(obj) is dict and set(obj) == set(campos), check)


def _igual(obj, esperado, check):
    _exigir(_mesmo_schema_valor(obj, esperado), check)


def _texto(obj):
    return type(obj) is str and bool(obj)


def _hash(obj):
    return type(obj) is str and re.fullmatch(r'[0-9a-f]{64}', obj) is not None


def _ids(obj, check):
    _exigir(type(obj) is list and all(_texto(i) for i in obj) and obj == sorted(set(obj)), check)
    return tuple(obj)


def _instante(obj):
    _exigir(type(obj) is str and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', obj), 'instante')
    try:
        datetime.strptime(obj, '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        raise LeituraLocalRecusada('inconsistencia', 'instante') from None


def _meta(meta, check, extra=()):
    _schema(meta, {'sha256', 'bytes', 'registros', *extra}, check)
    _exigir(_hash(meta['sha256']) and _inteiro(meta['bytes']) and _inteiro(meta['registros']), check)


def _versoes(v):
    _schema(v, {'python', 'servidor_neo4j', 'dependencias', 'ausentes'}, 'versoes')
    _schema(v['python'], {'medido', 'instalado', 'status'}, 'versoes')
    _exigir(all(_texto(v['python'][k]) for k in ('medido', 'instalado'))
             and v['python']['status'] in ('igual', 'divergente'), 'versoes')
    _schema(v['servidor_neo4j'], {'medido', 'verificado_por_este_comando'}, 'versoes')
    _exigir(_texto(v['servidor_neo4j']['medido']) and v['servidor_neo4j']['verificado_por_este_comando'] is False, 'versoes')
    _exigir(type(v['dependencias']) is list and type(v['ausentes']) is list
             and all(_texto(x) for x in v['ausentes']), 'versoes')
    nomes = []
    ausentes = []
    for d in v['dependencias']:
        _schema(d, {'nome', 'medida', 'instalada', 'status'}, 'versoes')
        _exigir(_texto(d['nome']) and _texto(d['medida']) and d['status'] in ('igual', 'divergente', 'ausente'), 'versoes')
        _exigir((d['status'] == 'ausente' and d['instalada'] is None)
                 or (d['status'] != 'ausente' and _texto(d['instalada'])), 'versoes')
        if d['status'] != 'ausente':
            _exigir((d['status'] == 'igual') == (d['instalada'] == d['medida']), 'versoes')
        else:
            ausentes.append(d['nome'])
        nomes.append(d['nome'])
    _exigir(len(set(nomes)) == len(nomes) and v['ausentes'] == ausentes, 'versoes')


def _declaracoes(m):
    _schema(m, {'schema_version', 'operacao', 'estado', 'data_utc', 'ambiente', 'sintetico', 'snapshot_id',
                'versoes', 'congelamento', 'entrada', 'parametros', 'n_idf_efetivo', 'arquivos',
                'verificacoes', 'varredura_credenciais', 'limitacoes'}, 'manifesto')
    _exigir(m['sintetico'] is True and _texto(m['snapshot_id']) and _inteiro(m['n_idf_efetivo']), 'manifesto')
    _instante(m['data_utc'])
    _versoes(m['versoes'])
    _igual(m['limitacoes'], LIMITACOES, 'limitacoes')
    _igual(m['parametros'], {k: PARAMETROS_DO_ESTUDO[k] for k in ('vetorizacao', 'viabilidade')}, 'parametros_manifesto')
    checks = m['verificacoes']
    _exigir(type(checks) is list and len(checks) == len(CHECKS), 'checks')
    for i, (c, nome) in enumerate(zip(checks, CHECKS), 1):
        _schema(c, {'id', 'nome', 'resultado', 'detalhe'}, 'checks')
        _exigir(c['id'] == f'T{i}' and c['nome'] == nome and c['resultado'] == 'ok'
                 and type(c['detalhe']) is str, 'checks')
    entrada = m['entrada']
    _schema(entrada, {'snapshot_id', 'manifesto_sha256', 'arquivos'}, 'entrada_historica')
    _exigir(entrada['snapshot_id'] == m['snapshot_id'] and _hash(entrada['manifesto_sha256'])
             and type(entrada['arquivos']) is dict, 'entrada_historica')
    obrigatorios = {'normas.jsonl', 'relacoes_normativas.jsonl', 'relacoes_tema.jsonl'}
    opcionais = {'auditoria.csv', 'resumo_auditoria.json'}
    nomes = set(entrada['arquivos'])
    _exigir(nomes in (obrigatorios, obrigatorios | opcionais), 'entrada_historica')
    for meta in entrada['arquivos'].values():
        _meta(meta, 'entrada_historica')
    _exigir(type(m['arquivos']) is dict, 'arquivos')
    for nome in sorted(m['arquivos']):
        _exigir(type(nome) is str and re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,80}', nome)
                 and '..' not in nome, 'nome_arquivo', 'caminho')
        _exigir(nome in PRODUTOS, 'arquivo_declarado', 'formato_nao_suportado')
    _exigir(set(m['arquivos']) == set(PRODUTOS), 'arquivos')
    scan = m['varredura_credenciais']
    _schema(scan, {'executada', 'padroes_verificados', 'verificacao_exata', 'arquivos', 'escopo_final'}, 'scan_historico')
    _exigir(scan['executada'] is True and type(scan['padroes_verificados']) is list
             and all(_texto(n) for n in scan['padroes_verificados']) and _texto(scan['verificacao_exata'])
             and _texto(scan['escopo_final']) and type(scan['arquivos']) is dict
             and set(scan['arquivos']) == set(PRODUTOS), 'scan_historico')
    for registro in scan['arquivos'].values():
        _igual(registro, {'escopo': 'sistema', 'achados': []}, 'scan_historico')


def _universo(obj, check):
    _schema(obj, {'u_corpus', 'u_cmp', 'isolados'}, check)
    corpus, cmp, isolados = (_ids(obj[k], check) for k in ('u_corpus', 'u_cmp', 'isolados'))
    _exigir(set(cmp).isdisjoint(isolados) and set(cmp) | set(isolados) == set(corpus), check)
    return corpus, cmp, isolados


def _localizacao(e):
    _exigir(_texto(e['norma_do_texto']) and type(e['campo']) is str and
             (e['campo'] == 'full_text' or (e['campo'].startswith('chunk:') and len(e['campo']) > 6))
             and _inteiro(e['inicio']) and _inteiro(e['fim']) and e['fim'] > e['inicio']
             and type(e['trecho']) is str and len(e['trecho']) == e['fim'] - e['inicio'], 'evidencia_localizacao')
    return (e['norma_do_texto'], e['campo'], e['inicio'], e['fim'])


def _evidencia(ev, r):
    if ev is None:
        return
    singulares = {'norma_do_texto', 'campo', 'inicio', 'fim', 'trecho'}
    _schema(ev, singulares | {'janelas', 'janelas_que_sustentam'}, 'evidencia')
    _localizacao(ev)
    _exigir(ev['norma_do_texto'] in (r['id_origem'], r['id_destino']), 'norma_evidencia')
    _exigir(type(ev['janelas']) is list and _inteiro(ev['janelas_que_sustentam'])
             and ev['janelas_que_sustentam'] == len(ev['janelas']), 'evidencia')
    chaves = []
    for janela in ev['janelas']:
        _schema(janela, singulares | {'par', 'voz', 'cardinalidade', 'tipo_sugerido'}, 'janela')
        chaves.append(_localizacao(janela))
        _igual(janela['par'], [r['id_origem'], r['id_destino']], 'janela_par')
        _exigir(janela['voz'] in ('ativa', 'passiva') and type(janela['cardinalidade']) is int
                 and janela['cardinalidade'] == 1 and janela['tipo_sugerido'] == r['tipo']
                 and janela['norma_do_texto'] == r['id_origem' if janela['voz'] == 'ativa' else 'id_destino'], 'janela')
    _exigir(chaves == sorted(set(chaves)), 'ordem_janelas')
    if ev['janelas']:
        _igual({k: ev[k] for k in singulares}, {k: ev['janelas'][0][k] for k in singulares}, 'singulares')


def _registro(estendido):
    _exigir(type(estendido) is dict and type(estendido.get('decisao_de_uso')) is str
             and estendido['decisao_de_uso'] in DECISOES, 'registro')
    campos = CAMPOS_RELACAO | EXTENSOES
    if estendido['decisao_de_uso'] != DECISAO_ENTRA:
        campos = campos | {'motivo'}
    _schema(estendido, campos, 'schema_registro')
    r = {k: v for k, v in estendido.items() if k not in EXTENSOES}
    _exigir(all(_texto(r[k]) for k in ('id_origem', 'id_destino', 'tipo'))
             and type(r['elegivel']) is bool and type(r['motivos_observados']) is list
             and all(type(x) is str and x in MOTIVOS for x in r['motivos_observados'])
             and len(set(r['motivos_observados'])) == len(r['motivos_observados'])
             and type(r['linha_tabela']) is str and type(r['alcance']) is str and r['alcance'] in ALCANCES, 'registro')
    if 'motivo' in r:
        _exigir(type(r['motivo']) is str and r['motivo'] in MOTIVOS, 'registro')
    for chave, valor in (('fonte', FONTE_RELACAO), ('metodo', METODO), ('versao', VERSAO_REGRAS),
                         ('regra_resolucao', REGRA_RESOLUCAO), ('revisao', REVISAO_PENDENTE)):
        _igual(r[chave], valor, 'metadados_registro')
    _exigir(not violacoes_do_contrato(r), 'contrato_registro')
    posicoes = {'tipo_nao_elegivel': 1, 'extremo_fora_do_universo': 2, 'destino_nao_resolvido': 4,
                **POSICOES_CRITERIO_4, 'sem_evidencia_textual': 13,
                'origem_fora_do_universo_corpus': 14, 'destino_fora_do_universo_corpus': 14,
                'ambos_fora_do_universo_corpus': 14}
    if r['id_origem'] == r['id_destino']:
        posicoes['autorrelacao'] = 3
    observados = r['motivos_observados']
    _exigir(observados == sorted(observados, key=lambda x: posicoes[x]), 'precedencia_motivos')
    if observados and observados[0] in ('tipo_nao_elegivel', 'extremo_fora_do_universo'):
        _exigir(len(observados) == 1, 'criterio_encerrado')
    fora = {'origem_fora_do_universo_corpus', 'destino_fora_do_universo_corpus', 'ambos_fora_do_universo_corpus'}
    if r['decisao_de_uso'] == DECISAO_FORA:
        _exigir(len(observados) == 1 and observados[0] in fora, 'motivo_fora')
    else:
        _exigir(not (set(observados) & fora), 'motivo_fora')
    if 'sem_evidencia_textual' in observados:
        especificos = set(POSICOES_CRITERIO_4)
        if r['id_origem'] == r['id_destino']:
            especificos.discard('autorrelacao')  # motivo compartilhado do criterio 5, nao necessariamente janela
        _exigir(not (set(observados) & especificos), 'residual_evidencia')
    _evidencia(r['evidencia'], r)
    sustenta = r['evidencia'] is not None and bool(r['evidencia']['janelas'])
    if observados and observados[0] in ('tipo_nao_elegivel', 'extremo_fora_do_universo'):
        _exigir(r['evidencia'] is None and r['linha_tabela'] == '', 'criterio_encerrado')
    if r['elegivel']:
        _exigir(sustenta and r['tipo'] in ('ALTERA', 'REVOGA'), 'evidencia_elegivel')
    motivos_locais = set(observados) & set(POSICOES_CRITERIO_4)
    if r['id_origem'] == r['id_destino']:
        motivos_locais.discard('autorrelacao')
    if sustenta:
        _exigir(r['linha_tabela'] == '' and not motivos_locais and 'sem_evidencia_textual' not in observados,
                 'linha_sustentada')
    elif motivos_locais:
        selecionado = min(motivos_locais, key=lambda m: POSICOES_CRITERIO_4[m])
        _exigir(r['evidencia'] is not None and bool(r['linha_tabela']) == (selecionado != 'forma_partida'),
                 'recusa_local')
    if r['linha_tabela']:
        cardinalidades = ('0', '1, não resolvida', '1, resolvida, igual à norma do texto',
                         '1, resolvida, distinta', '2 ou mais, distintas')
        linhas = {f"{ROTULO_VOZ[voz]} | {c} | {ROTULO_PAPEL[voz]}"
                  for voz in ROTULO_VOZ for c in cardinalidades}
        _exigir(r['evidencia'] is not None and not sustenta
                 and r['linha_tabela'] in linhas | {LINHA_PADRAO}, 'linha_tabela')
        locais = [m for m in observados if m in POSICOES_CRITERIO_4
                  and not (m == 'autorrelacao' and r['id_origem'] == r['id_destino'])]
        if not locais and r['id_origem'] == r['id_destino'] and 'autorrelacao' in observados:
            # O motivo compartilhado pode tambem ter ocorrido na janela; o texto nao esta disponivel.
            locais = ['autorrelacao']
        _exigir(bool(locais), 'linha_sem_recusa')
        escolhido = min(locais, key=lambda m: POSICOES_CRITERIO_4[m])
        linha = r['linha_tabela']
        if escolhido == 'fora_da_tabela':
            _exigir(linha == LINHA_PADRAO, 'linha_motivo')
        elif escolhido == 'forma_partida':
            _exigir(False, 'linha_forma_partida')
        else:
            voz, cardinalidade, _ = linha.split(' | ') if linha != LINHA_PADRAO else ('', '', '')
            condicao = {
                'voz_nao_coberta': voz == 'não coberta', 'voz_ambigua': voz == 'ambígua',
                'sem_referencia': voz in ('ativa', 'passiva') and cardinalidade == '0',
                'autorrelacao': voz in ('ativa', 'passiva') and cardinalidade == '1, resolvida, igual à norma do texto',
                'referencia_nao_resolvida': voz in ('ativa', 'passiva') and cardinalidade == '1, não resolvida',
                'multiplas_referencias': voz in ('ativa', 'passiva') and cardinalidade == '2 ou mais, distintas',
            }
            _exigir(condicao.get(escolhido, False), 'linha_motivo')
    return r


def _parametros(v):
    params = construir_vetorizador().get_params()
    esperado = {k: params[k] for k in ('token_pattern', 'min_df', 'max_df', 'norm', 'sublinear_tf', 'use_idf')}
    esperado.update(ngram_range=list(params['ngram_range']), stopwords_quantidade=len(params['stop_words']))
    _igual(v, esperado, 'parametros_efetivos')


def _produtos(m, p, congelamento):
    snapshot = m['snapshot_id']
    config = p['config.json']
    _schema(config, {'schema_version', 'operacao', 'ambiente', 'sintetico', 'exec_id', 'data_utc'}, 'config')
    _exigir(_texto(config['exec_id']) and REGEX_EXEC_ID.fullmatch(config['exec_id'])
             and '..' not in config['exec_id'], 'config')
    _igual(config, dict(schema_version='1', operacao='preparar-vetores', ambiente='sintetico', sintetico=True,
                        exec_id=config['exec_id'], data_utc=m['data_utc']), 'config')
    u = p['universos.json']
    _schema(u, {'schema_version', 'snapshot_id', 'inicial', 'poszero', 'ids_matriz_corpus', 'ids_matriz_comparacao'}, 'universos')
    _exigir(u['schema_version'] == '1' and u['snapshot_id'] == snapshot, 'universos')
    corpus_inicial, cmp_inicial, iso_inicial = _universo(u['inicial'], 'universo_inicial')
    corpus_final, cmp_final, iso_final = _universo(u['poszero'], 'universo_final')
    _igual(u['ids_matriz_corpus'], list(corpus_final), 'ids_matriz')
    _igual(u['ids_matriz_comparacao'], list(cmp_final), 'ids_matriz')
    excluidos = p['exclusoes_vetorizacao.jsonl']
    _exigir(type(excluidos) is list, 'exclusoes')
    for e in excluidos:
        _schema(e, {'id_norma', 'motivo'}, 'exclusoes')
        _exigir(e['id_norma'] in corpus_inicial and type(e['motivo']) is str
                 and e['motivo'] in (MOTIVO_VETOR_ZERO, MOTIVO_TEXTO_VAZIO, MOTIVO_TEXTO_IGUAL_EMENTA), 'exclusoes')
    ids_excluidos = [e['id_norma'] for e in excluidos]
    _exigir(len(set(ids_excluidos)) == len(ids_excluidos) and excluidos == sorted(excluidos, key=lambda e: (e['id_norma'], e['motivo']))
             and tuple(i for i in corpus_inicial if i not in ids_excluidos) == corpus_final, 'sobreviventes')
    vet = p['vetorizacao.json']
    campos_vet = {'schema_version', 'sintetico', 'ambiente', 'snapshot_id', 'fase', 'estado', 'motivo',
        'parametros_declarados', 'parametros_efetivos', 'dtype_efetivo', 'populacao_fit', 'n_corpus_inicial', 'n_idf_efetivo',
        'fit_executado', 'ajustes', 'refit', 'origem_texto', 'duplicados'}
    _schema(vet, campos_vet, 'vetorizacao')
    _parametros(vet['parametros_efetivos'])
    _igual(vet['parametros_declarados'], PARAMETROS_DO_ESTUDO['vetorizacao'], 'parametros_declarados')
    for chave, esperado in dict(schema_version='1', sintetico=True, ambiente='sintetico', snapshot_id=snapshot,
        fase='apos_vetores_zero', populacao_fit='u_corpus_inicial_sobrevivente_analyzer', n_corpus_inicial=len(corpus_inicial),
        n_idf_efetivo=len(corpus_final), fit_executado=bool(corpus_final), ajustes=1 if corpus_final else 0, refit=False,
        dtype_efetivo='float64' if corpus_final else None, estado='ok' if corpus_final else 'inconclusivo',
        motivo=None if corpus_final else 'vocabulário vazio: nenhum texto restou com termo após stopwords e tokens de 2+ caracteres').items():
        _igual(vet[chave], esperado, 'vetorizacao')
    _igual(m['n_idf_efetivo'], len(corpus_final), 'n_manifesto')
    origem = vet['origem_texto']
    _exigir(type(origem) is dict and all(k in (corpus_final if corpus_final else corpus_inicial)
             and type(v) is str and v in ('full_text', 'chunks') for k, v in origem.items()), 'origem_texto')
    _exigir(set(origem) == set(corpus_final if corpus_final else (i for i in corpus_inicial
             if i not in {e['id_norma'] for e in excluidos if e['motivo'] != MOTIVO_VETOR_ZERO})), 'origem_texto')
    duplicados = vet['duplicados']
    _exigir(type(duplicados) is list, 'duplicados')
    vistos = set()
    for grupo in duplicados:
        _ids(grupo, 'duplicados')
        _exigir(len(grupo) > 1 and set(grupo) <= set(corpus_final) and vistos.isdisjoint(grupo), 'duplicados')
        vistos.update(grupo)
    vocab = p['vocabulario.json']
    _schema(vocab, {'schema_version', 'termos'}, 'vocabulario')
    _exigir(vocab['schema_version'] == '1', 'vocabulario')
    termos = _ids(vocab['termos'], 'vocabulario')
    _exigir(bool(termos) == bool(corpus_final), 'vocabulario')
    try:
        matriz = ler_csr(p['matriz_corpus.json'])
        comparacao = ler_csr(p['matriz_comparacao.json'])
    except VetoresInconsistentes:
        raise LeituraLocalRecusada('inconsistencia', 'csr') from None
    for nome, x, ids in (('matriz_corpus.json', matriz, corpus_final), ('matriz_comparacao.json', comparacao, cmp_final)):
        _igual(p[nome]['matriz_aprendida'], bool(corpus_final), 'matriz_aprendida')
        _exigir(x.shape == (len(ids), len(termos)), 'shape_ids')
        meta = m['arquivos'][nome]
        qual = 'corpus' if nome == 'matriz_corpus.json' else 'comparacao'
        _igual(meta['shape'], list(x.shape), 'metadata_csr')
        _igual(meta['nnz'], x.nnz, 'metadata_csr')
        _igual(meta['ids_linhas_ref'], f'universos.json#ids_matriz_{qual}', 'metadata_csr')
        _igual(meta['vocabulario_ref'], 'vocabulario.json#termos', 'metadata_csr')
    pos = {i: idx for idx, i in enumerate(corpus_final)}
    esperado = matriz[[pos[i] for i in cmp_final]]
    _exigir(np.array_equal(comparacao.data, esperado.data) and np.array_equal(comparacao.indices, esperado.indices)
             and np.array_equal(comparacao.indptr, esperado.indptr), 'slice_csr')
    g = p['grafo_poszero.json']
    _schema(g, {'schema_version', 'nos', 'isolados', 'u_cmp', 'arestas', 'registros', 'contagens'}, 'grafo')
    _exigir(g['schema_version'] == '1' and type(g['registros']) is list, 'grafo')
    _ids(g['nos'], 'nos_grafo')
    _ids(g['isolados'], 'isolados_grafo')
    _ids(g['u_cmp'], 'cmp_grafo')
    _exigir(type(g['arestas']) is list and all(type(a) is list and len(a) == 2
             and all(_texto(i) for i in a) and a[0] < a[1] for a in g['arestas']), 'arestas_grafo')
    _exigir(g['arestas'] == sorted(g['arestas']) and len({tuple(a) for a in g['arestas']}) == len(g['arestas']), 'arestas_grafo')
    _exigir(type(g['contagens']) is dict and all(type(k) is str and _inteiro(v) for k, v in g['contagens'].items()), 'contagens_grafo')
    registros = [_registro(r) for r in g['registros']]
    _exigir([(r['id_origem'], r['id_destino'], r['tipo']) for r in registros] == sorted(
        (r['id_origem'], r['id_destino'], r['tipo']) for r in registros), 'ordem_registros')
    _igual(m['entrada']['arquivos']['relacoes_normativas.jsonl']['registros'], len(registros), 'quantidade_origem')
    try:
        inicial = construir_grafo_induzido(corpus_inicial, registros)
        final = construir_grafo_induzido(corpus_final, registros)
        recebido = GrafoInduzido(tuple(g['nos']), tuple(g['isolados']), tuple(tuple(a) for a in g['arestas']),
                                 tuple(g['u_cmp']), tuple(g['registros']), g['contagens'])
        _validar_grafo(corpus_final, registros, recebido)
    except (ContratoGrafoInvalido, ViabilidadeInconsistente):
        raise LeituraLocalRecusada('inconsistencia', 'contrato_grafo') from None
    _igual(u['inicial'], {'u_corpus': list(inicial.nos), 'u_cmp': list(inicial.u_cmp), 'isolados': list(inicial.isolados)}, 'grafo_inicial')
    _igual(g, {'schema_version': '1', 'nos': list(final.nos), 'isolados': list(final.isolados), 'u_cmp': list(final.u_cmp),
              'arestas': [list(a) for a in final.arestas], 'registros': list(final.registros), 'contagens': final.contagens}, 'grafo_final')
    _igual(u['poszero'], {'u_corpus': list(final.nos), 'u_cmp': list(final.u_cmp), 'isolados': list(final.isolados)}, 'grafo_final')
    via = avaliar_viabilidade(len(final.u_cmp), len(final.arestas))
    _igual(p['viabilidade_poszero.json'], dict(schema_version='1', sintetico=True, ambiente='sintetico', snapshot_id=snapshot,
        fase='apos_vetores_zero', estado='limiar_atendido' if via.viavel else 'inconclusivo', viavel=via.viavel,
        motivos=list(via.motivos), limiares=dict(PARAMETROS_DO_ESTUDO['viabilidade']),
        unidades={'arestas': 'aresta_simples_induzida', 'registros': 'informativa'}, universos_poszero=u['poszero'],
        arestas=g['arestas'], contagens=g['contagens'], cobertura={'numerador': len(cmp_final), 'denominador': len(corpus_final),
            'percentual': 100 * len(cmp_final) / len(corpus_final) if corpus_final else None},
        resultado_principal='nao_executado', decisao_humana_necessaria=not via.viavel,
        bloqueios=['agrupamentos_comparacao_nao_executados', 'execucao_empirica_nao_autorizada']), 'viabilidade')
    stop = conteudo_stopwords_efetivas()
    _exigir(p['stopwords_efetivas.txt'] == stop and sha256_bytes(stop) == congelamento['stopwords_efetivas']['sha256']
             and len(stop.splitlines()) == congelamento['stopwords_efetivas']['quantidade'], 'stopwords')
    return matriz, comparacao, corpus_final, cmp_final, termos, final, via


def ler_preparacao_sintetica(caminho: Path) -> PreparacaoPersistidaValidada:
    """Le/valida antes de retornar; nao executa fit ou analiticas, mesmo se viavel."""
    fd = _diretorio(Path(caminho))
    try:
        buffers = {'manifest.json': _ler(fd, 'manifest.json')}
        m = _json(buffers['manifest.json'])
        _exigir(type(m) is dict and m.get('schema_version') == '1' and m.get('operacao') == 'preparar-vetores'
                 and m.get('estado') == 'concluido' and type(m.get('ambiente')) is str, 'envelope_preparacao')
        _exigir(m['ambiente'] == 'sintetico', 'ambiente', 'fonte_nao_habilitada')
        congelamento = bloco_congelamento()
        ref = m.get('congelamento')
        _exigir(type(ref) is dict and all(type(ref.get(k)) is dict and _hash(ref[k].get('sha256'))
                 for k in ('regras', 'stopwords_efetivas', 'lexico')), 'referencia_congelamento')
        _exigir(all(ref[k]['sha256'] == congelamento[k]['sha256'] for k in ('regras', 'stopwords_efetivas', 'lexico'))
                 and ref['regras'].get('versao') == congelamento['regras']['versao'], 'referencia_congelamento', 'congelamento')
        _igual(ref, congelamento, 'schema_congelamento')
        _declaracoes(m)
        produtos = {}
        for nome in sorted(m['arquivos']):
            meta = m['arquivos'][nome]
            extra = {'unidade_quantidade'} | ({'shape', 'nnz', 'ids_linhas_ref', 'vocabulario_ref'} if nome.startswith('matriz_') else set())
            _meta(meta, 'metadados_arquivo', extra)
            b = _ler(fd, nome, meta['bytes'])
            buffers[nome] = b
            _exigir(len(b) == meta['bytes'] and sha256_bytes(b) == meta['sha256'], 'hash_bytes')
            if nome.endswith('.jsonl'):
                obj = [_json(l) for l in b.splitlines()]
                quantidade, unidade = len(obj), 'registro_exclusao'
            elif nome.endswith('.txt'):
                obj = b
                quantidade, unidade = len(b.splitlines()), 'linha_stopword'
            else:
                obj = _json(b)
                quantidade, unidade = 1, 'objeto_json'
            _igual(meta['registros'], quantidade, 'quantidade')
            _igual(meta['unidade_quantidade'], unidade, 'unidade_quantidade')
            produtos[nome] = obj
        resultado = _produtos(m, produtos, congelamento)
        return PreparacaoPersistidaValidada(m['snapshot_id'], m, produtos, *resultado, HISTORICO, buffers)
    finally:
        _fechar(fd)
