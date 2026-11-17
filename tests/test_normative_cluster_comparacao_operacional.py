"""Comparacao operacional sintetica de preparacao persistida; sem refit/AV."""
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.normative_cluster import __main__ as cli
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.preparacao_vetores import preparar_vetores
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico

AGORA = datetime(2026, 11, 17, 12, tzinfo=timezone.utc)
PRODUTOS = ('config.json', 'normas_atribuidas.csv', 'contingencia.csv', 'metricas.json',
            'caracterizacao.json', 'resumo.md')


def preparar(tmp_path, modo='cliques'):
    base = gerar_grafo_sintetico()
    n = 30 if modo in ('cliques', 'iguais') else 2
    grupos = [list(range(i, i + 10)) for i in (1, 11, 21)] if n == 30 else []
    pares = [(o, d) for grupo in grupos for p, o in enumerate(grupo) for d in grupo[p+1:]]
    temas = ('ensino docente graduacao disciplina', 'orcamento financeiro dotacao despesa',
             'servidor carreira aposentadoria vencimento')
    normas, chunks = [], []
    for i in range(1, n+1):
        corpo = 'de a o as' if modo == 'zero' else temas[min((i-1)//10, 2)] + '. ' + ' '.join(
            f'Revoga a Lei {d}/2000.' for o, d in pares if o == i)
        if modo == 'iguais': corpo = 'pesquisa ensino'
        normas.append(dict(base.normas[0], id_norma=str(i), full_text=corpo, ementa='Ementa sintetica distinta.'))
        chunks.append(dict(id_norma=str(i), chunk_id=f'{i}-chunk-0000', split=0, texto=f'LEI Nº {i}/2000'))
    relacoes = tuple(dict(id_origem=str(o), id_destino=str(d), tipo='REVOGA', propriedades={}) for o, d in pares)
    base = replace(base, normas=tuple(normas), chunks=tuple(chunks), next_chunk=(), relacoes_normativas=relacoes)
    acesso = AcessoLeitura(FakeDriver(base), 'sintetico', host='sintetico.invalid', ambiente='sintetico')
    retrato = exportar_retrato(acesso, tmp_path/'base', 'entrada', agora=AGORA, versoes={})
    return Path(preparar_vetores(retrato, tmp_path/'vetores', 'entrada', agora=AGORA).resumo['destino'])


def rodar(entrada, raiz, capsys, ident='saida', extra=()):
    code = cli.main(['comparar-agrupamentos', '--preparacao', str(entrada), '--raiz', str(raiz),
                     '--exec-id', ident, '--agora', AGORA.isoformat(), '--json', *extra])
    captura = capsys.readouterr()
    return code, captura.out, captura.err


@pytest.mark.parametrize('modo,estado', [('cliques', 'ok'), ('zero', 'inconclusivo'), ('sem_arestas', 'inconclusivo')])
def test_entrega_completa_codigo_zero_estados(tmp_path, capsys, monkeypatch, modo, estado):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from src.normative_cluster import vetorizacao
    entrada = preparar(tmp_path, modo)
    def proibido(*args, **kwargs): pytest.fail('refit TFIDF no consumidor')
    monkeypatch.setattr(vetorizacao, 'vetorizar', proibido)
    monkeypatch.setattr(TfidfVectorizer, 'fit_transform', proibido)
    code, out, err = rodar(entrada, tmp_path/'saida', capsys)
    assert code == 0 and err == ''
    stdout = json.loads(out)
    assert stdout['estado_principal']['estado'] == estado
    assert set(stdout) == {'estado', 'operacao', 'ambiente', 'sintetico', 'snapshot_id', 'fase',
                           'estado_principal', 'resultado_empirico', 'destino'}
    pasta = Path(stdout['destino'])
    assert sorted(x.name for x in pasta.iterdir()) == sorted((*PRODUTOS, 'manifest.json'))


def test_produtos_reais_conteudo_proveniencia_reproducao(tmp_path, capsys, monkeypatch):
    import csv, hashlib, io, stat
    import numpy as np
    from src.normative_cluster import comparacao_operacional as op, agrupamento, comunidades
    from src.normative_cluster.diretorio import DiretorioExecucao
    entrada = preparar(tmp_path)
    antes = {x.name: x.read_bytes() for x in entrada.iterdir()}
    fits, ls, mods, conclusoes = [], [], [], []
    fabrica = agrupamento.KMeans
    def observar_k(**kw): fits.append(kw); return fabrica(**kw)
    monkeypatch.setattr(agrupamento, 'KMeans', observar_k)
    louvain, modularidade = comunidades.nxc.louvain_communities, comunidades.nxc.modularity
    def l(*a, **kw): ls.append(kw); return louvain(*a, **kw)
    def m(*a, **kw): mods.append(kw); return modularidade(*a, **kw)
    monkeypatch.setattr(comunidades.nxc, 'louvain_communities', l)
    monkeypatch.setattr(comunidades.nxc, 'modularity', m)
    concluir = DiretorioExecucao.concluir
    def uma(d, manifesto): conclusoes.append(manifesto); return concluir(d, manifesto)
    monkeypatch.setattr(DiretorioExecucao, 'concluir', uma)
    pastas = []
    for ident in ('a', 'b'):
        code, out, err = rodar(entrada, tmp_path/'saida', capsys, ident)
        assert code == 0 and err == ''
        stdout = json.loads(out); pasta = Path(stdout['destino']); pastas.append(pasta)
        metricas = json.loads((pasta/'metricas.json').read_bytes())
        assert set(metricas) == {'schema_version','sintetico','ambiente','snapshot_id','fase','estado_principal',
            'estado_comparacao','populacao','parametros','selecao_k','comunidades','comparacao','disponibilidade_produtos','resultado_empirico','limitacoes'}
        assert metricas['estado_principal'] == {'estado':'ok','motivo':None}
        assert metricas['estado_comparacao'] == 'ok' and metricas['comparacao']['metrica_informativa'] is True
        assert metricas['populacao']['ids'] == sorted(str(i) for i in range(1,31))
        assert metricas['populacao']['n'] == metricas['populacao']['u_corpus_n'] == 30
        assert metricas['populacao']['arestas_simples'] == 135
        candidatos = metricas['selecao_k']['candidatos']
        validos = [c for c in candidatos if c['silhouette'] is not None]
        assert metricas['selecao_k']['k_escolhido'] == min(validos,key=lambda c:(-c['silhouette'],c['k_pedido']))['k_pedido']
        assert metricas['comunidades']['n_comunidades'] == 3 and metricas['comunidades']['tamanhos'] == [10,10,10]
        assert metricas['comunidades']['modularidade'] == pytest.approx(2/3,abs=1e-12)
        atribs = list(csv.DictReader(io.StringIO((pasta/'normas_atribuidas.csv').read_text())))
        contingencia = list(csv.DictReader(io.StringIO((pasta/'contingencia.csv').read_text())))
        assert len(atribs) == 30 and list(atribs[0]) == ['id_norma','grupo_textual','comunidade']
        assert sum(int(c['contagem']) for c in contingencia) == 30
        from collections import Counter
        assert Counter((r['grupo_textual'],r['comunidade']) for r in atribs) == {
            (r['rotulo_textual'],r['rotulo_comunidade']):int(r['contagem']) for r in contingencia}
        for campo in ('tamanhos_textual','tamanhos_comunidades'):
            assert all(isinstance(k,str) and k.isdecimal() for k in metricas['comparacao'][campo])
        car = json.loads((pasta/'caracterizacao.json').read_bytes())
        assert car['escopo'] == 'automatico_limitado_sem_retrato_base'
        assert car['disponibilidade_fontes'] == {'anos':'indisponiveis','textos_originais':'indisponiveis','evidencias':'historicas_nao_reconferidas'}
        assert all(c['ano']=='indisponível' for c in car['resultado']['casos'])
        assert all(v['conferencia_humana']=='pendente (julgamento humano da tarefa 2.8)' for c in car['resultado']['casos'] for v in c['vinculos'])
        resumo = (pasta/'resumo.md').read_text()
        assert resumo.startswith('# Resultado sintético — não é resposta empírica do estudo')
        assert resumo.index('## Causa de granularidade') < resumo.index('## Métricas')
        assert 'Anos e textos originais indisponíveis' in resumo and 'AV' in resumo
        manifesto = json.loads((pasta/'manifest.json').read_bytes())
        assert set(manifesto)=={'schema_version','operacao','estado','data_utc','ambiente','sintetico','snapshot_id','versoes','congelamento','entrada','parametros','arquivos','verificacoes','varredura_credenciais','limitacoes'}
        assert [x['id'] for x in manifesto['verificacoes']]==[f'G{i}' for i in range(1,7)]
        assert manifesto['entrada']['manifesto_preparacao_sha256']==hashlib.sha256(antes['manifest.json']).hexdigest()
        assert len(manifesto['entrada']['arquivos'])==10 and manifesto['congelamento']['regras']['versao']=='v1'
        for nome in PRODUTOS:
            dados=(pasta/nome).read_bytes(); meta=manifesto['arquivos'][nome]
            assert meta['sha256']==hashlib.sha256(dados).hexdigest() and meta['bytes']==len(dados)
            qtd=len(atribs) if nome=='normas_atribuidas.csv' else len(contingencia) if nome=='contingencia.csv' else 1
            assert meta['registros']==qtd
            assert meta['unidade_quantidade']==('linha_csv' if nome.endswith('.csv') else 'documento_markdown' if nome.endswith('.md') else 'objeto_json')
            assert manifesto['varredura_credenciais']['arquivos'][nome]=={'escopo':'sistema','achados':[]}
            assert stat.S_IMODE((pasta/nome).stat().st_mode)==0o600
        assert stat.S_IMODE(pasta.stat().st_mode)==0o700
    assert fits==[dict(n_clusters=k,random_state=42,n_init=10) for _ in range(2) for k in range(2,11)]
    assert ls==[dict(seed=42,resolution=1.0,weight=None)]*2
    assert mods and all('weight' in x and x['weight'] is None for x in mods)
    assert len(conclusoes)==2
    for nome in PRODUTOS:
        if nome!='config.json': assert (pastas[0]/nome).read_bytes()==(pastas[1]/nome).read_bytes()
    assert antes=={x.name:x.read_bytes() for x in entrada.iterdir()}


def test_parada_viabilidade_arquivos_completos_cabecalhos(tmp_path,capsys,monkeypatch):
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path,'zero')
    def proibido(*a,**kw):pytest.fail('etapa apos viabilidade insuficiente')
    for nome in ('selecionar_k','detectar_comunidades','comparar_particoes'):monkeypatch.setattr(op,nome,proibido)
    code,out,_=rodar(entrada,tmp_path/'saida',capsys);assert code==0
    d=Path(json.loads(out)['destino']);m=json.loads((d/'metricas.json').read_bytes())
    assert m['selecao_k'] is m['comunidades'] is m['comparacao'] is None
    assert m['estado_comparacao']=='nao_executada' and m['estado_principal']['motivo']
    assert (d/'normas_atribuidas.csv').read_bytes()==b'id_norma,grupo_textual,comunidade\n'
    assert (d/'contingencia.csv').read_bytes()==b'rotulo_textual,rotulo_comunidade,contagem\n'
    assert all(not v['disponivel'] and v['motivo'] for v in m['disponibilidade_produtos'].values())
    c=json.loads((d/'caracterizacao.json').read_bytes())['resultado']
    assert c['metricas']['ari'] is c['metricas']['nmi_aritmetico'] is None and c['casos']==[]


def test_parada_k_real_sem_candidatos_validos(tmp_path,capsys,monkeypatch):
    import warnings
    from scipy import sparse
    from sklearn.exceptions import ConvergenceWarning
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path)
    original=op.selecionar_k
    def iguais(ids,matriz,**kw):
        # Alteracao sintetica controlada na entrada da API de K, nao particao humana.
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',ConvergenceWarning)
            return original(ids,sparse.vstack([matriz[0]]*len(ids),format='csr'),**kw)
    monkeypatch.setattr(op,'selecionar_k',iguais)
    def proibido(*a,**kw):pytest.fail('etapa apos K inconclusivo')
    monkeypatch.setattr(op,'detectar_comunidades',proibido);monkeypatch.setattr(op,'comparar_particoes',proibido)
    code,out,_=rodar(entrada,tmp_path/'saida',capsys);assert code==0
    m=json.loads((Path(json.loads(out)['destino'])/'metricas.json').read_bytes())
    assert m['selecao_k']['estado']=='inconclusivo' and len(m['selecao_k']['candidatos'])==9
    assert m['comunidades'] is m['comparacao'] is None and m['estado_principal']['estado']=='inconclusivo'


@pytest.mark.parametrize('nome',PRODUTOS)
def test_projecoes_incoerentes_sem_reserva(tmp_path,capsys,monkeypatch,nome):
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path,'sem_arestas');original=op._projetar
    def adulterar(*a):
        objs=original(*a)
        if isinstance(objs[nome],bytes):objs[nome]+=b'extra'
        else:objs[nome]['extra']=True
        return objs
    monkeypatch.setattr(op,'_projetar',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()


@pytest.mark.parametrize('nome',PRODUTOS)
@pytest.mark.parametrize('fase',['write','read','segredo'])
def test_falhas_produtos(tmp_path,capsys,monkeypatch,nome,fase):
    from src.normative_cluster.diretorio import DiretorioExecucao
    entrada=preparar(tmp_path,'sem_arestas')
    escrever,ler,scan=DiretorioExecucao.escrever,DiretorioExecucao.ler,DiretorioExecucao.relatorio_varredura
    instancias=[]
    def escrita(d,n,b,**kw):
        if n==nome and fase=='write':
            escrever(d,n,b[:3],**kw);raise OSError('nao-ecoar')
        return escrever(d,n,b,**kw)
    def leitura(d,n):
        b=ler(d,n);return b+b'x' if n==nome and fase=='read' else b
    def varrer(d):
        if fase=='segredo' and not instancias:
            instancias.append(d)
            with (d.temporario/nome).open('ab') as f:f.write(b'\npassword: segredo-sintetico123\n')
        return scan(d)
    monkeypatch.setattr(DiretorioExecucao,'escrever',escrita);monkeypatch.setattr(DiretorioExecucao,'ler',leitura)
    monkeypatch.setattr(DiretorioExecucao,'relatorio_varredura',varrer)
    code,out,err=rodar(entrada,tmp_path/'saida',capsys)
    assert code=={'write':1,'read':4,'segredo':7}[fase] and out==''
    assert 'nao-ecoar' not in err and 'segredo-sintetico123' not in err
    if fase=='segredo':assert not instancias[0].publicado and list(instancias[0].destino.iterdir())==[]


@pytest.mark.parametrize('fase',['manifest','scan','rename','permissao'])
def test_finalizacao_residuos(tmp_path,capsys,monkeypatch,fase):
    import os
    from src.normative_cluster.diretorio import DiretorioExecucao
    entrada=preparar(tmp_path,'sem_arestas');escrever=DiretorioExecucao.escrever
    def falhar(*a,**kw):raise OSError('sintetico')
    def escrita(d,n,b,**kw):
        if fase=='permissao':raise PermissionError('saida')
        if fase=='manifest' and n=='manifest.json':falhar()
        return escrever(d,n,b,**kw)
    monkeypatch.setattr(DiretorioExecucao,'escrever',escrita)
    if fase=='scan':monkeypatch.setattr(DiretorioExecucao,'relatorio_varredura',falhar)
    if fase=='rename':monkeypatch.setattr(os,'rename',falhar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code=={'manifest':1,'scan':1,'rename':5,'permissao':6}[fase] and out==''
    base=raiz/'normative-cluster-comparison'
    assert list((base/'saida').iterdir())==[] and any(p.name.startswith('.tmp-') for p in base.iterdir())


@pytest.mark.parametrize('campo',['escolha','ids','candidato','amostra','bool','extra'])
def test_retorno_k_invalido_quatro(tmp_path,capsys,monkeypatch,campo):
    import copy
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path);original=op.selecionar_k
    def adulterar(*a,**kw):
        s=original(*a,**kw)
        if campo=='escolha':return replace(s,k_escolhido=99)
        if campo=='ids':return replace(s,rotulos_textuais={'fantasma':0})
        if campo=='bool':return replace(s,k_escolhido=True)
        if campo=='extra':object.__setattr__(s,'extra',1);return s
        if campo=='amostra':return replace(s,amostra=dict(s.amostra,tamanho=1))
        candidatos=copy.deepcopy(s.candidatos);candidatos[0]['tamanhos_grupos']=[1]
        return replace(s,candidatos=candidatos)
    monkeypatch.setattr(op,'selecionar_k',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()


@pytest.mark.parametrize('campo',['particao','modularidade','estado','graus','extra'])
def test_retorno_comunidades_invalido_quatro(tmp_path,capsys,monkeypatch,campo):
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path);original=op.detectar_comunidades
    def adulterar(*a,**kw):
        c=original(*a,**kw)
        if campo=='particao':return replace(c,particao={'fantasma':0})
        if campo=='modularidade':return replace(c,modularidade=99.0)
        if campo=='estado':return replace(c,estado='inconclusivo',motivo='inventado')
        if campo=='graus':return replace(c,graus={})
        object.__setattr__(c,'extra',True);return c
    monkeypatch.setattr(op,'detectar_comunidades',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()


@pytest.mark.parametrize('campo',['ari','contingencia','grupos','bool','extra'])
def test_retorno_comparacao_invalido_quatro(tmp_path,capsys,monkeypatch,campo):
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path);original=op.comparar_particoes
    def adulterar(*a):
        c=original(*a)
        if campo=='ari':return replace(c,ari=float('nan'))
        if campo=='contingencia':return replace(c,contingencia=())
        if campo=='grupos':return replace(c,grupos_textual=99)
        if campo=='bool':return replace(c,metrica_informativa=1)
        object.__setattr__(c,'extra',0);return c
    monkeypatch.setattr(op,'comparar_particoes',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()


def test_caracterizacao_adulterada_bug_e_recusa_real(tmp_path,capsys,monkeypatch):
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path);original=op.caracterizar
    def adulterar(**kw):
        c=original(**kw);c['casos'][0]['ano']=2000;return c
    monkeypatch.setattr(op,'caracterizar',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()
    monkeypatch.setattr(op,'caracterizar',original)
    def bug(*a,**kw):raise ValueError('bug-nao-ecoar')
    monkeypatch.setattr(op,'selecionar_k',bug)
    code,out,err=rodar(entrada,raiz,capsys);assert code==1 and out=='' and 'bug-nao-ecoar' not in err
    from src.normative_cluster.agrupamento import selecionar_k
    def entrada_invalida(ids,m,**kw):return selecionar_k(ids[:-1],m,**kw)
    monkeypatch.setattr(op,'selecionar_k',entrada_invalida)
    code,out,_=rodar(entrada,raiz,capsys);assert code==4 and out==''


def test_controles_nmi_aritmetico_empate_amostra_grande():
    import numpy as np
    from scipy import sparse
    from unittest.mock import patch
    from src.normative_cluster import agrupamento as ag
    from src.normative_cluster.comparacao import comparar_particoes
    ids=[str(i) for i in range(8)]
    c=comparar_particoes(dict(zip(ids,[0]*4+[1]*4)),dict(zip(ids,[0,0,1,1,2,2,3,3])))
    assert c.nmi_aritmetico==pytest.approx(2/3,abs=1e-12)
    matriz=sparse.csr_matrix(np.repeat(np.eye(3),10,axis=0))
    import warnings
    from sklearn.exceptions import ConvergenceWarning
    with warnings.catch_warnings(), patch.object(ag,'silhouette_score',return_value=0.5):
        warnings.simplefilter('ignore', ConvergenceWarning)
        s=ag.selecionar_k([f'{i:03d}' for i in range(30)],matriz,arestas_elegiveis=15)
    assert s.k_escolhido==2
    indices=ag.amostra_fixa_de_indices(2001)
    rng=np.random.default_rng(42)
    assert indices==sorted(int(i) for i in rng.choice(2001,size=2000,replace=False))


def test_precedencia_io_texto_retido_colisao_sobreposicao(tmp_path,capsys,monkeypatch):
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path,'zero');raiz=tmp_path/'saida'
    code,out,_=rodar(entrada,raiz,capsys);assert code==0
    code,out,_=rodar(entrada,raiz,capsys);assert code==5 and out==''
    code,out,_=rodar(entrada,entrada,capsys);assert code==6 and out==''
    original=Path.read_bytes
    def nao_reler(p):
        if p.name in ('metricas.json','caracterizacao.json','resumo.md'):pytest.fail('releitura publicada')
        return original(p)
    monkeypatch.setattr(Path,'read_bytes',nao_reler)
    assert cli.main(['comparar-agrupamentos','--preparacao',str(entrada),'--raiz',str(tmp_path/'texto'),'--exec-id','saida'])==0
    assert 'inconclusivo' in capsys.readouterr().out
    def entrada_io(*a):raise PermissionError('entrada')
    monkeypatch.setattr(op,'ler_preparacao_sintetica',entrada_io)
    code,out,_=rodar(entrada,tmp_path/'io',capsys);assert code==1 and out==''
    def saida_permissao(*a):raise PermissionError('saida')
    monkeypatch.setattr(op,'preparar_destino',saida_permissao)
    code,out,_=rodar(entrada,tmp_path/'io',capsys);assert code==6 and out==''
    def guarda():raise cli.cg.CongelamentoDivergente('segredo')
    monkeypatch.setattr(op,'bloco_congelamento',guarda)
    code,out,err=rodar(entrada,tmp_path/'io',capsys);assert code==3 and out=='' and 'segredo' not in err


def test_comunidades_degeneradas_particao_disponivel_cp_nao_executada(tmp_path,capsys,monkeypatch):
    import csv,io
    from src.normative_cluster import comparacao_operacional as op, comunidades
    entrada=preparar(tmp_path)
    # Fixture de particionamento na fronteira da biblioteca; API real calcula estado/motivo/modularidade.
    monkeypatch.setattr(comunidades.nxc,'louvain_communities',lambda g,**kw:[set(g.nodes)])
    def proibido(*a):pytest.fail('comparacao apos comunidade degenerada')
    monkeypatch.setattr(op,'comparar_particoes',proibido)
    code,out,_=rodar(entrada,tmp_path/'saida',capsys);assert code==0
    d=Path(json.loads(out)['destino']);m=json.loads((d/'metricas.json').read_bytes())
    assert m['estado_principal']['estado']=='inconclusivo' and m['comunidades']['estado']=='inconclusivo'
    assert m['comparacao'] is None and m['estado_comparacao']=='nao_executada'
    assert m['comunidades']['modularidade']==pytest.approx(0,abs=1e-12)
    assert m['selecao_k']['candidatos'] and m['disponibilidade_produtos']['normas_atribuidas']['disponivel'] is True
    assert len(list(csv.DictReader(io.StringIO((d/'normas_atribuidas.csv').read_text()))))==30
    assert (d/'contingencia.csv').read_bytes()==b'rotulo_textual,rotulo_comunidade,contagem\n'
    car=json.loads((d/'caracterizacao.json').read_bytes())['resultado']
    assert car['metricas']['ari'] is car['metricas']['nmi_aritmetico'] is None
    assert len(car['casos'])==30


@pytest.mark.parametrize('campo',['fase','populacao','estado','metodo','car_ano','car_estado','disponibilidade','parametros'])
def test_adulteracao_aninhada_produtos_contra_apis(tmp_path,capsys,monkeypatch,campo):
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path);original=op._projetar
    def adulterar(*a):
        d=original(*a);m=d['metricas.json'];c=d['caracterizacao.json']
        if campo=='fase':m['fase']='empirica'
        elif campo=='populacao':m['populacao']['n']=True
        elif campo=='estado':m['estado_principal']['estado']='inconclusivo'
        elif campo=='metodo':m['comparacao']['nmi_aritmetico']=99.0
        elif campo=='car_ano':c['resultado']['casos'][0]['ano']=0
        elif campo=='car_estado':c['resultado']['estado_principal']['motivo']='inventado'
        elif campo=='disponibilidade':m['disponibilidade_produtos']['contingencia']['disponivel']=False
        else:m['parametros']['grafo']['weight']='weight'
        return d
    monkeypatch.setattr(op,'_projetar',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()


def test_bibliotecas_metricas_degeneradas_sem_fabricacao():
    from src.normative_cluster.comparacao import comparar_particoes,ParticoesIncompativeis
    ids=['a','b','c','d']
    textual=dict(zip(ids,[0,0,1,1]))
    for p in (dict.fromkeys(ids,0),dict(zip(ids,range(4)))):
        r=comparar_particoes(textual,p)
        assert r.estado=='inconclusivo' and not r.metrica_informativa and r.ari is r.nmi_aritmetico is None
    with pytest.raises(ParticoesIncompativeis):comparar_particoes(textual,{'a':0})
    assert issubclass(ParticoesIncompativeis,ValueError)


@pytest.mark.parametrize('alvo',['rotulo_textual','rotulo_comunidade','contagem','chave_textual','chave_comunidades','valor_textual','valor_comunidades'])
@pytest.mark.parametrize('tipo',['bool','float'])
def test_tipos_exatos_retorno_comparacao_real(tmp_path,capsys,monkeypatch,alvo,tipo):
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path);original=op.comparar_particoes
    def adulterar(*args):
        r=original(*args)
        assert r.estado=='ok' and type(r.contingencia) is tuple
        if alvo in ('rotulo_textual','rotulo_comunidade','contagem'):
            linhas=[dict(x) for x in r.contingencia]
            indice=next((i for i,x in enumerate(linhas) if x[alvo]==0),0)
            valor=linhas[indice][alvo]
            linhas[indice][alvo]=bool(valor) if tipo=='bool' else float(valor)
            return replace(r,contingencia=tuple(linhas))
        campo='tamanhos_textual' if alvo.endswith('textual') else 'tamanhos_comunidades'
        mapa=getattr(r,campo)
        if alvo.startswith('chave'):
            chave=next(k for k in mapa if k==0)
            adulterado={(bool(k) if tipo=='bool' else float(k)) if k==chave else k:v for k,v in mapa.items()}
        else:
            chave=next(iter(mapa))
            adulterado={k:(bool(v) if tipo=='bool' else float(v)) if k==chave else v for k,v in mapa.items()}
        return replace(r,**{campo:adulterado})
    monkeypatch.setattr(op,'comparar_particoes',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()


@pytest.mark.parametrize('etapa',['k','comunidades'])
@pytest.mark.parametrize('tipo',['bool','float'])
def test_tamanhos_etapas_tipos_exatos(tmp_path,capsys,monkeypatch,etapa,tipo):
    import copy
    from src.normative_cluster import comparacao_operacional as op
    entrada=preparar(tmp_path)
    nome='selecionar_k' if etapa=='k' else 'detectar_comunidades'
    original=getattr(op,nome)
    def adulterar(*args,**kw):
        r=original(*args,**kw)
        if etapa=='k':
            candidatos=copy.deepcopy(r.candidatos)
            valor=candidatos[0]['tamanhos_grupos'][0]
            candidatos[0]['tamanhos_grupos'][0]=bool(valor) if tipo=='bool' else float(valor)
            return replace(r,candidatos=candidatos)
        tamanhos=list(r.tamanhos);tamanhos[0]=bool(tamanhos[0]) if tipo=='bool' else float(tamanhos[0])
        return replace(r,tamanhos=tuple(tamanhos))
    monkeypatch.setattr(op,nome,adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()
