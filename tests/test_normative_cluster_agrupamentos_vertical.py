"""Cadeia S recomputada do retrato-base; nao e leitor dos produtos persistidos."""
import hashlib
import warnings
from collections import Counter
from dataclasses import replace

import numpy as np
import pytest
from scipy import sparse
from sklearn.cluster import KMeans
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score

from src.normative_cluster import agrupamento as ag, comunidades as co, comparacao as cp
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.caracterizacao import caracterizar, renderizar_relatorio
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.grafo import construir_grafo_induzido
from src.normative_cluster.leitura_local import ler_retrato_sintetico
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.relacoes import derivar_registros
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from src.normative_cluster.vetorizacao import vetorizar

# Oraculos fixados antes da execucao: tres K10 desconexos, 45 arestas por clique.
GRUPOS = tuple(tuple(str(i) for i in range(inicio, inicio + 10)) for inicio in (1, 11, 21))
PARES = tuple((o, d) for grupo in GRUPOS for p, o in enumerate(grupo) for d in grupo[p + 1:])
TEMAS = ('ensino docente disciplina graduacao', 'orcamento dotacao despesa financeiro',
         'servidor carreira aposentadoria vencimento')


def fonte(tmp_path, *, invertida=False, pequeno=False):
    base = gerar_grafo_sintetico()
    pares = (('1', '2'),) if pequeno else (*PARES, ('32', '31'))
    ids = ('1', '2', '3') if pequeno else tuple(str(i) for i in range(1, 34))
    ns, cs = [], []
    for ident in ids:
        tema = TEMAS[min((int(ident) - 1) // 10, 2)]
        frases = [f'Revoga a Lei {d}/2000.' for o, d in pares if o == ident]
        texto = 'de a o as' if ident == '31' else tema + '. ' + ' '.join(frases)
        ns.append(dict(base.normas[0], id_norma=ident, full_text=texto, ementa='Ementa sintetica distinta.'))
        cs.append(dict(id_norma=ident, chunk_id=ident+'-chunk-0000', split=0, texto=f'LEI Nº {ident}/2000'))
    rs = [dict(id_origem=o, id_destino=d, tipo='REVOGA', propriedades={}) for o, d in pares]
    if invertida: ns.reverse(); cs.reverse(); rs.reverse()
    base = replace(base, normas=tuple(ns), chunks=tuple(cs), next_chunk=(), relacoes_normativas=tuple(rs))
    acesso = AcessoLeitura(FakeDriver(base), 'sintetico', host='sintetico.invalid', ambiente='sintetico')
    return exportar_retrato(acesso, tmp_path/'fonte', 'entrada', versoes={})


def cadeia(caminho):
    entrada = ler_retrato_sintetico(caminho)
    aud = auditar_normas(entrada.normas)
    regs = derivar_registros(entrada.normas, aud, entrada.relacoes_normativas, carregar_lexico())
    universo = tuple(aud.u_corpus)  # fixado antes do unico fit sobre corpus
    v = vetorizar(tuple(n for n in entrada.normas if n['id_norma'] in universo))
    g = construir_grafo_induzido(v.ids, regs)
    pos = {ident: i for i, ident in enumerate(v.ids)}
    matriz = v.matriz[[pos[i] for i in g.u_cmp]] if v.matriz is not None else None
    via = ag.avaliar_viabilidade(len(g.u_cmp), len(g.arestas))
    selecao = com = comparacao = None
    if via.viavel:
        selecao = ag.selecionar_k(g.u_cmp, matriz, arestas_elegiveis=len(g.arestas))
        if selecao.estado == 'ok':
            escolhido = next(c for c in selecao.candidatos if c['k_pedido'] == selecao.k_escolhido)
            com = co.detectar_comunidades(g, k_efetivo=escolhido['k_efetivo'],
                                         k_maximo_testado=max(c['k_pedido'] for c in selecao.candidatos))
            if com.estado == 'ok':
                comparacao = cp.comparar_particoes(selecao.rotulos_textuais, com.particao)
    caso = caracterizar(u_corpus=len(g.nos), u_cmp=len(g.u_cmp), arestas_elegiveis=len(g.arestas),
        viabilidade=via, selecao_k=selecao, comunidades=com, comparacao=comparacao,
        vetorizacao=v, registros_grafo=g.registros, anos={})
    return g, v, matriz, via, selecao, com, comparacao, caso


def conjuntos(particao):
    return {frozenset(i for i, r in particao.items() if r == rotulo) for rotulo in set(particao.values())}


def test_cadeia_real_alinhada_criterio_k_e_comparacao(tmp_path, monkeypatch):
    entrada = fonte(tmp_path)
    antes = {p.name: p.read_bytes() for p in entrada.iterdir()}
    kmeans = ag.KMeans
    parametros_k = []
    def observar_k(**kw):
        parametros_k.append(kw)
        return kmeans(**kw)
    monkeypatch.setattr(ag, 'KMeans', observar_k)
    louvain, modularidade = co.nxc.louvain_communities, co.nxc.modularity
    parametros_l, parametros_m = [], []
    def observar_l(*args, **kw):
        parametros_l.append(kw)
        return louvain(*args, **kw)
    def observar_m(*args, **kw):
        parametros_m.append(kw)
        return modularidade(*args, **kw)
    monkeypatch.setattr(co.nxc, 'louvain_communities', observar_l)
    monkeypatch.setattr(co.nxc, 'modularity', observar_m)
    fit = TfidfVectorizer.fit_transform
    chamadas = []
    def contar(self, docs, *args, **kw):
        docs = list(docs); chamadas.append(len(docs)); return fit(self, docs, *args, **kw)
    monkeypatch.setattr(TfidfVectorizer, 'fit_transform', contar)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', ConvergenceWarning)
        g, v, matriz, via, sel, com, cmp, caso = cadeia(entrada)
    assert chamadas == [32] and sparse.isspmatrix_csr(matriz)
    assert via.viavel and len(g.u_cmp) == 30 and len(g.arestas) == 135
    assert g.isolados == ('32', '33') and len(v.ids) == 32 and '31' not in v.ids
    assert set(sel.rotulos_textuais) == set(com.particao) == set(g.u_cmp)
    assert matriz.shape == (30, len(v.vocabulario))
    for linha, ident in enumerate(g.u_cmp): assert (matriz[linha] - v.matriz[v.ids.index(ident)]).nnz == 0
    # Avaliacao independente dos nove candidatos: nao copia o resultado do seletor.
    scores = {}
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', ConvergenceWarning)
        for k in range(2, 11):
            rotulos = KMeans(n_clusters=k, random_state=42, n_init=10).fit(matriz).labels_
            if 2 <= len(set(rotulos)) < 30:
                scores[k] = silhouette_score(matriz, rotulos, metric='cosine')
    esperado = min(scores, key=lambda k: (-scores[k], k))
    assert sel.k_escolhido == esperado
    assert [c['k_pedido'] for c in sel.candidatos] == list(range(2, 11))
    for c in sel.candidatos:
        assert c['k_efetivo'] == sum(t > 0 for t in c['tamanhos_grupos'])
        if c['k_pedido'] in scores: assert c['silhouette'] == pytest.approx(scores[c['k_pedido']], abs=1e-12)
    assert sel.amostra['tamanho'] == 30
    assert sel.amostra['sha256_identificadores'] == hashlib.sha256('\n'.join(g.u_cmp).encode()).hexdigest()
    assert parametros_k == [dict(n_clusters=k, random_state=42, n_init=10) for k in range(2,11)]
    assert parametros_l == [dict(seed=42, resolution=1.0, weight=None)]
    assert parametros_m and all(x.get('weight') is None for x in parametros_m)
    assert conjuntos(com.particao) == {frozenset(grupo) for grupo in GRUPOS}
    assert com.n_componentes == com.n_comunidades == 3 and com.tamanhos == (10, 10, 10)
    assert set(com.graus.values()) == {9} and com.modularidade == pytest.approx(2/3, abs=1e-12)
    assert com.coincidencia_com_componentes and com.coincidencia_trivial_por_construcao
    assert not com.tratada_como_rejeicao_automatica and not com.tratada_como_concordancia_substantiva
    esperado_c = Counter((sel.rotulos_textuais[i], com.particao[i]) for i in g.u_cmp)
    assert {(r['rotulo_textual'], r['rotulo_comunidade']): r['contagem'] for r in cmp.contingencia} == esperado_c
    assert sum(r['contagem'] for r in cmp.contingencia) == 30
    assert cmp.tamanhos_textual == dict(Counter(sel.rotulos_textuais.values()))
    assert cmp.tamanhos_comunidades == {0: 10, 1: 10, 2: 10}
    assert cmp.metrica_informativa and np.isfinite(cmp.ari) and np.isfinite(cmp.nmi_aritmetico)
    assert caso['estado_principal']['estado'] == 'ok' and len(caso['casos']) == 30
    for item in caso['casos']:
        for vinculo in item['vinculos']:
            assert vinculo['status'] == 'hipótese automática (mesma extração e resolução da aresta)'
            assert vinculo['conferencia_humana'] == 'pendente (julgamento humano da tarefa 2.8)'
    texto = renderizar_relatorio(caso)
    assert texto.index('## Causa de granularidade') < texto.index('## Métricas')
    assert antes == {p.name: p.read_bytes() for p in entrada.iterdir()}


def test_reproducao_mesmo_ambiente_sem_novo_fit_na_cadeia(tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', ConvergenceWarning)
        a = cadeia(fonte(tmp_path/'a'))
        b = cadeia(fonte(tmp_path/'b', invertida=True))
    assert a[0] == b[0] and a[1].ids == b[1].ids and a[1].vocabulario == b[1].vocabulario
    assert conjuntos(a[4].rotulos_textuais) == conjuntos(b[4].rotulos_textuais)
    assert conjuntos(a[5].particao) == conjuntos(b[5].particao)
    assert a[6].contingencia == b[6].contingencia
    for x, y in ((a[6].ari,b[6].ari),(a[6].nmi_aritmetico,b[6].nmi_aritmetico),(a[5].modularidade,b[5].modularidade)):
        assert x == pytest.approx(y, rel=0, abs=1e-12)
    for x,y in zip(a[4].candidatos,b[4].candidatos):
        if x['silhouette'] is not None: assert x['silhouette'] == pytest.approx(y['silhouette'], rel=0, abs=1e-12)


def test_parada_limiar_nao_chama_consumidores(tmp_path, monkeypatch):
    chamadas = []
    def proibido(*a, **kw): chamadas.append(True); pytest.fail('consumidor apos limiar insuficiente')
    monkeypatch.setattr(ag,'selecionar_k',proibido)
    monkeypatch.setattr(co,'detectar_comunidades',proibido)
    monkeypatch.setattr(cp,'comparar_particoes',proibido)
    resultado = cadeia(fonte(tmp_path, pequeno=True))
    assert not chamadas and resultado[4:7] == (None,None,None)
    assert resultado[7]['estado_principal']['estado'] == 'inconclusivo'
    assert resultado[7]['metricas']['ari'] is resultado[7]['metricas']['nmi_aritmetico'] is None


def test_parada_k_invalido_usa_seletor_real(tmp_path, monkeypatch):
    selecionar = ag.selecionar_k
    def iguais(ids, matriz, **kw):
        # Fixture de falha textual na fronteira K, nao simulacao de particao humana.
        repetida = sparse.vstack([matriz[0]] * len(ids), format='csr')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', ConvergenceWarning)
            return selecionar(ids,repetida,**kw)
    monkeypatch.setattr(ag,'selecionar_k',iguais)
    def proibido(*a, **kw): pytest.fail('comunidades/comparacao apos falha K')
    monkeypatch.setattr(co,'detectar_comunidades',proibido)
    monkeypatch.setattr(cp,'comparar_particoes',proibido)
    resultado = cadeia(fonte(tmp_path))
    assert resultado[4].estado == 'inconclusivo' and resultado[5:7] == (None,None)
    assert resultado[7]['metricas']['ari'] is None


def test_oraculos_exatos_metricas_e_recusas():
    ids = ('a','b','c','d')
    a = dict(zip(ids,(0,0,1,1))); igual = dict(zip(reversed(ids),('y','y','x','x')))
    r = cp.comparar_particoes(a,igual)
    assert r.ari == pytest.approx(1) and r.nmi_aritmetico == pytest.approx(1)
    cruzada = cp.comparar_particoes(a,dict(zip(ids,(0,1,0,1))))
    assert cruzada.ari == pytest.approx(-0.5) and cruzada.nmi_aritmetico == pytest.approx(0)
    assert [c['contagem'] for c in cruzada.contingencia] == [1,1,1,1]
    for particao in (dict.fromkeys(ids,0), dict(zip(ids,range(4)))):
        r = cp.comparar_particoes(a,particao)
        assert r.estado == 'inconclusivo' and r.ari is r.nmi_aritmetico is None
    with pytest.raises(ValueError): cp.comparar_particoes(a,{'a':0})


def test_zero_arestas_guarda_biblioteca(monkeypatch):
    from src.normative_cluster.grafo import construir_grafo_induzido
    def proibido(*a, **kw): pytest.fail('biblioteca em grafo sem arestas')
    monkeypatch.setattr(co.nxc,'louvain_communities',proibido)
    monkeypatch.setattr(co.nxc,'modularity',proibido)
    r = co.detectar_comunidades(construir_grafo_induzido(['1'],[]),k_efetivo=None,k_maximo_testado=0)
    assert r.estado == 'inconclusivo' and r.particao is r.modularidade is None
