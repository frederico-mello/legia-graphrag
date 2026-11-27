"""Preparacao pos-zero sintetica; nenhum agrupamento ou comparacao."""
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from scipy import sparse

from src.normative_cluster import __main__ as cli
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico

AGORA = datetime(2026, 11, 17, 12, tzinfo=timezone.utc)
PRODUTOS = ('config.json', 'universos.json', 'exclusoes_vetorizacao.jsonl', 'vetorizacao.json',
            'vocabulario.json', 'matriz_corpus.json', 'matriz_comparacao.json', 'grafo_poszero.json',
            'viabilidade_poszero.json', 'stopwords_efetivas.txt')


def fonte(tmp_path, textos, pares=(), optin=False):
    g = gerar_grafo_sintetico()
    ns = tuple(dict(g.normas[0], id_norma=i, full_text=t, ementa=f'Ementa distinta {i}.') for i,t in textos.items())
    cs = tuple({'id_norma':i, 'chunk_id':i+'-chunk-0000', 'split':0, 'texto':f'LEI Nº {i}/2000'} for i in textos)
    rs = tuple({'id_origem':o,'id_destino':d,'tipo':t,'propriedades':{}} for o,d,t in pares)
    g = replace(g, normas=ns, chunks=cs, next_chunk=(), relacoes_normativas=rs)
    a = AcessoLeitura(FakeDriver(g), 'sintetico', host='sintetico.invalid', ambiente='sintetico')
    return exportar_retrato(a,tmp_path/'fonte','entrada',agora=AGORA,versoes={},auditoria=optin)


def rodar(entrada, raiz, capsys, ident='saida', extra=()):
    code = cli.main(['preparar-vetores','--retrato',str(entrada),'--raiz',str(raiz),'--exec-id',ident,
                     '--agora',AGORA.isoformat(),'--json',*extra])
    captura = capsys.readouterr()
    return code,captura.out,captura.err


@pytest.mark.parametrize('textos,shape,aprendida', [({'1':'de a o as','2':'x y z'},[0,0],False),
                                                    ({'1':'pesquisa ensino'},[1,3],True)])
def test_produto_vazio_ou_comparacao_sem_arestas(tmp_path,capsys,textos,shape,aprendida):
    entrada=fonte(tmp_path,textos)
    code,out,err=rodar(entrada,tmp_path/'saida',capsys)
    assert code==0 and err==''
    stdout=json.loads(out); assert len(stdout)==9 and stdout['estado_viabilidade']=='inconclusivo'
    d=Path(stdout['destino']); assert sorted(p.name for p in d.iterdir())==sorted((*PRODUTOS,'manifest.json'))
    corpus=json.loads((d/'matriz_corpus.json').read_bytes())
    cmp=json.loads((d/'matriz_comparacao.json').read_bytes())
    assert corpus['shape']==shape and corpus['matriz_aprendida'] is aprendida
    assert cmp['shape']==[0,shape[1]] and cmp['indptr']==[0] and cmp['matriz_aprendida'] is aprendida


@pytest.fixture(autouse=True)
def sem_agrupamentos(monkeypatch):
    from src.normative_cluster import agrupamento,comunidades,comparacao
    def proibido(*a,**kw): pytest.fail('etapa posterior chamada')
    for m,n in ((agrupamento,'selecionar_k'),(comunidades,'detectar_comunidades'),(comparacao,'comparar_particoes')):
        monkeypatch.setattr(m,n,proibido)


def test_unico_fit_corpus_preservacao_csr_e_reproducao(tmp_path,capsys,monkeypatch):
    import copy
    import hashlib
    import stat
    from sklearn.feature_extraction.text import TfidfVectorizer
    from src.normative_cluster import preparacao_vetores as p
    from src.normative_cluster.diretorio import DiretorioExecucao
    textos={'1':'Revoga a Lei 2/2000.','2':'de a o as','3':'Revoga a Lei 4/2000.',
            '4':'pesquisa ensino sintetico','5':'de a o as','10':'jabuticabaisolada'}
    entrada=fonte(tmp_path,textos,[('1','2','REVOGA'),('3','4','REVOGA')],optin=True)
    antes={x.name:x.read_bytes() for x in entrada.iterdir()}
    fits=[];fim=[];matrizes=[];regs=[]
    fit=TfidfVectorizer.fit_transform
    def contar(self,docs,*a,**kw):
        docs=list(docs);m=fit(self,docs,*a,**kw)
        fits.append((docs,dict(zip(self.get_feature_names_out(),self.idf_))))
        return m
    monkeypatch.setattr(TfidfVectorizer,'fit_transform',contar)
    vetorizar=p.vetorizar
    def nao_ordenada(*a,**kw):
        v=vetorizar(*a,**kw);m=v.matriz
        for i in range(m.shape[0]):
            inicio,final=m.indptr[i:i+2];m.indices[inicio:final]=m.indices[inicio:final][::-1];m.data[inicio:final]=m.data[inicio:final][::-1]
        m.has_sorted_indices=False
        matrizes.append((m,m.data.copy(),m.indices.copy(),m.indptr.copy()))
        return v
    monkeypatch.setattr(p,'vetorizar',nao_ordenada)
    derivar=p.derivar_registros
    def guardar(*a):
        r=derivar(*a);regs.append((r,copy.deepcopy(r)));return r
    monkeypatch.setattr(p,'derivar_registros',guardar)
    concluir=DiretorioExecucao.concluir
    def uma(d,m): fim.append(m);return concluir(d,m)
    monkeypatch.setattr(DiretorioExecucao,'concluir',uma)
    saidas=[]
    for ident in ('a','b'):
        code,out,err=rodar(entrada,tmp_path/'saida',capsys,ident)
        assert code==0 and err==''
        resumo=json.loads(out);assert set(resumo)=={'estado','operacao','ambiente','sintetico','snapshot_id','fase','estado_viabilidade','resultado_principal','destino'}
        d=Path(resumo['destino']);saidas.append(d)
        assert sorted(x.name for x in d.iterdir())==sorted((*PRODUTOS,'manifest.json'))
        u=json.loads((d/'universos.json').read_bytes());v=json.loads((d/'vetorizacao.json').read_bytes())
        assert u['inicial']=={'u_corpus':['1','10','2','3','4','5'],'u_cmp':['1','2','3','4'],'isolados':['10','5']}
        assert u['poszero']=={'u_corpus':['1','10','3','4'],'u_cmp':['3','4'],'isolados':['1','10']}
        assert v['n_idf_efetivo']==4 and v['n_corpus_inicial']==6 and v['ajustes']==1 and v['refit'] is False
        exclusoes=[json.loads(l) for l in (d/'exclusoes_vetorizacao.jsonl').read_bytes().splitlines()]
        assert [e['id_norma'] for e in exclusoes]==['2','5']
        corpus=p.ler_csr(json.loads((d/'matriz_corpus.json').read_bytes()));cmp=p.ler_csr(json.loads((d/'matriz_comparacao.json').read_bytes()))
        assert sparse.isspmatrix_csr(corpus) and sparse.isspmatrix_csr(cmp) and corpus.dtype==np.float64
        assert cmp.shape[0]==2 and (cmp-corpus[[2,3]]).nnz==0
        g=json.loads((d/'grafo_poszero.json').read_bytes())
        assert g['arestas']==[['3','4']] and g['registros'][0]['situacao_no_grafo_induzido']=='extremo_fora_de_u_corpus'
        for r,original in zip(g['registros'],regs[-1][1]): assert all(r[k]==x for k,x in original.items())
        manifest=json.loads((d/'manifest.json').read_bytes())
        assert [x['id'] for x in manifest['verificacoes']]==[f'T{i}' for i in range(1,9)]
        for nome in PRODUTOS:
            b=(d/nome).read_bytes();meta=manifest['arquivos'][nome]
            assert meta['sha256']==hashlib.sha256(b).hexdigest() and meta['bytes']==len(b)
            assert manifest['varredura_credenciais']['arquivos'][nome]=={'escopo':'sistema','achados':[]}
            assert stat.S_IMODE((d/nome).stat().st_mode)==0o600
            if nome.startswith('matriz_'): assert meta['registros']==1 and meta['unidade_quantidade']=='objeto_json'
        assert stat.S_IMODE(d.stat().st_mode)==0o700
    assert len(fits)==len(fim)==2 and all(len(docs)==4 for docs,_ in fits)
    assert fits[0][1]['jabuticabaisolada']==pytest.approx(np.log(5/2)+1)
    for m,data,indices,indptr in matrizes:
        assert np.array_equal(m.data,data) and np.array_equal(m.indices,indices) and np.array_equal(m.indptr,indptr)
    assert all(r==original for r,original in regs)
    for nome in PRODUTOS:
        if nome!='config.json': assert (saidas[0]/nome).read_bytes()==(saidas[1]/nome).read_bytes()
    assert antes=={x.name:x.read_bytes() for x in entrada.iterdir()}


def test_csr_oraculo_arrays_e_rejeicoes():
    from src.normative_cluster import preparacao_vetores as p
    m=sparse.csr_matrix((np.array([0.8,0.6]),np.array([1,0]),np.array([0,2])),shape=(1,2))
    original=m.copy();obj=p.serializar_csr(m,True)
    assert obj=={'schema_version':'1','formato':'csr','dtype':'float64','shape':[1,2],
                 'data':[0.6,0.8],'indices':[0,1],'indptr':[0,2],'matriz_aprendida':True}
    assert np.array_equal(m.indices,original.indices) and np.array_equal(m.data,original.data)
    assert (p.ler_csr(obj)-m).nnz==0
    for chave,valor in [('data',[float('nan'),0.8]),('data',[0.0,1.0]),('indices',[1,0]),
                        ('indptr',[0,1]),('shape',[True,2]),('dtype','float32'),('extra',0)]:
        ruim=dict(obj);ruim[chave]=valor
        with pytest.raises(p.VetoresInconsistentes):p.ler_csr(ruim)


@pytest.mark.parametrize('nome',PRODUTOS)
def test_projecao_adulterada_antes_reserva(tmp_path,capsys,monkeypatch,nome):
    from src.normative_cluster import preparacao_vetores as p
    entrada=fonte(tmp_path,{'1':'pesquisa ensino'})
    original=p._projetar
    def adulterar(*a):
        objs=original(*a)
        if nome.endswith('.txt'):objs[nome]+=b'x'
        elif nome.endswith('.jsonl'):objs[nome].append({'id_norma':'x','motivo':'inventado'})
        else:objs[nome]['extra']=True
        return objs
    monkeypatch.setattr(p,'_projetar',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()


@pytest.mark.parametrize('nome',PRODUTOS)
@pytest.mark.parametrize('fase',['write','read','segredo'])
def test_falhas_por_produto(tmp_path,capsys,monkeypatch,nome,fase):
    from src.normative_cluster.diretorio import DiretorioExecucao
    entrada=fonte(tmp_path,{'1':'pesquisa ensino'})
    escrever,ler,scan=DiretorioExecucao.escrever,DiretorioExecucao.ler,DiretorioExecucao.relatorio_varredura
    instancias=[]
    def escrita(d,n,b,**kw):
        if n==nome and fase=='write':
            escrever(d,n,b[:2],**kw);raise OSError('nao-ecoar')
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
    assert code=={'write':1,'read':4,'segredo':7}[fase] and out=='' and 'nao-ecoar' not in err and 'segredo-sintetico123' not in err
    if fase=='segredo':assert list(instancias[0].destino.iterdir())==[]


@pytest.mark.parametrize('zero',[False,True])
def test_limiar_recalculado_trinta_vinteoito(tmp_path,capsys,zero):
    textos={str(i):f'Revoga a Lei {i+1}/2000.' if i%2 else f'Pesquisa sintetica documento {i}.' for i in range(1,31)}
    if zero:textos['2']='de a o as'
    entrada=fonte(tmp_path,textos,[(str(i),str(i+1),'REVOGA') for i in range(1,30,2)])
    code,out,_=rodar(entrada,tmp_path/'saida',capsys);assert code==0
    d=Path(json.loads(out)['destino']);v=json.loads((d/'viabilidade_poszero.json').read_bytes())
    assert len(v['universos_poszero']['u_cmp'])==(28 if zero else 30)
    assert v['contagens']['arestas_simples']==(14 if zero else 15)
    assert v['estado']==('inconclusivo' if zero else 'limiar_atendido')
    assert v['motivos']==(['|U_cmp| = 28 abaixo do mínimo de 30'] if zero else [])
    assert v['resultado_principal']=='nao_executado'


@pytest.mark.parametrize('fase',['manifest','scan','rename','permissao'])
def test_finalizacao_residuos(tmp_path,capsys,monkeypatch,fase):
    import os
    from src.normative_cluster.diretorio import DiretorioExecucao
    entrada=fonte(tmp_path,{'1':'pesquisa ensino'})
    escrever=DiretorioExecucao.escrever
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
    base=raiz/'normative-cluster-comparison';assert list((base/'saida').iterdir())==[]
    assert any(x.name.startswith('.tmp-') for x in base.iterdir())


def test_precedencia_colisao_sobreposicao_e_texto_retido(tmp_path,capsys,monkeypatch):
    from src.normative_cluster import preparacao_vetores as p
    entrada=fonte(tmp_path,{'1':'pesquisa ensino'})
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys);assert code==0
    antes=(Path(json.loads(out)['destino'])/'manifest.json').read_bytes()
    code,out,_=rodar(entrada,raiz,capsys);assert code==5 and out==''
    assert (raiz/'normative-cluster-comparison'/'saida'/'manifest.json').read_bytes()==antes
    code,out,_=rodar(entrada,entrada,capsys);assert code==6 and out==''
    original=Path.read_bytes
    def nao_reler(c):
        if c.name=='viabilidade_poszero.json':pytest.fail('releitura publicada')
        return original(c)
    monkeypatch.setattr(Path,'read_bytes',nao_reler)
    assert cli.main(['preparar-vetores','--retrato',str(entrada),'--raiz',str(tmp_path/'texto'),'--exec-id','texto'])==0
    assert 'inconclusivo' in capsys.readouterr().out
    m=json.loads((entrada/'manifest.json').read_bytes());m['ambiente']='real';(entrada/'manifest.json').write_text(json.dumps(m))
    code,out,_=rodar(entrada,tmp_path/'real',capsys);assert code==9 and out==''
    def guarda():raise cli.cg.CongelamentoDivergente('nao-ecoar')
    monkeypatch.setattr(p,'bloco_congelamento',guarda)
    code,out,err=rodar(entrada,tmp_path/'real',capsys);assert code==3 and out=='' and 'nao-ecoar' not in err


@pytest.mark.parametrize('caso',['bug','matriz','ids','parametros','exclusoes'])
def test_api_incoerente_ou_bug_nao_mascarado(tmp_path,capsys,monkeypatch,caso):
    from src.normative_cluster import preparacao_vetores as p
    entrada=fonte(tmp_path,{'1':'pesquisa ensino'})
    original=p.vetorizar
    def alterar(*a):
        if caso=='bug':raise ValueError('bug-nao-ecoar')
        v=original(*a)
        if caso=='matriz':
            m=v.matriz.copy();m.data=m.data[::-1].copy();m.data[0]+=0.01;return replace(v,matriz=m)
        if caso=='ids':return replace(v,ids=('outro',))
        if caso=='parametros':return replace(v,parametros=dict(v.parametros,min_df=True))
        return replace(v,excluidos=({'id_norma':'1','motivo':'inventado'},))
    monkeypatch.setattr(p,'vetorizar',alterar)
    raiz=tmp_path/'saida';code,out,err=rodar(entrada,raiz,capsys)
    assert code==(1 if caso=='bug' else 4) and out=='' and not raiz.exists() and 'bug-nao-ecoar' not in err


@pytest.mark.parametrize('campo',['shape','data','indices','indptr','ids','vocabulario','n','grafo','estado','stop','parametro'])
def test_campos_aninhados_contra_api_antes_reserva(tmp_path,capsys,monkeypatch,campo):
    from src.normative_cluster import preparacao_vetores as p
    entrada=fonte(tmp_path,{'1':'pesquisa ensino'})
    original=p._projetar
    def mudar(*a):
        d=original(*a)
        if campo in ('shape','data','indices','indptr'):
            d['matriz_corpus.json'][campo]={'shape':[True,3],'data':[float('inf')],'indices':[99],'indptr':[0]}[campo]
        elif campo=='ids':d['universos.json']['ids_matriz_corpus']=['x']
        elif campo=='vocabulario':d['vocabulario.json']['termos'].reverse()
        elif campo=='n':d['vetorizacao.json']['n_idf_efetivo']=True
        elif campo=='grafo':d['grafo_poszero.json']['contagens']['arestas_simples']=99
        elif campo=='estado':d['viabilidade_poszero.json']['estado']='limiar_atendido'
        elif campo=='stop':d['stopwords_efetivas.txt']=b'outra\n'
        else:d['vetorizacao.json']['parametros_efetivos']['min_df']=True
        return d
    monkeypatch.setattr(p,'_projetar',mudar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()


def test_grafo_incoerente_recusa_especifica_e_permissoes_pre_reserva(tmp_path,capsys,monkeypatch):
    from src.normative_cluster import preparacao_vetores as p
    entrada=fonte(tmp_path,{'1':'pesquisa ensino'})
    construir=p.construir_grafo_induzido
    def adulterar(*a):
        g=construir(*a);return replace(g,contagens=dict(g.contagens,arestas_simples=99))
    monkeypatch.setattr(p,'construir_grafo_induzido',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()
    def negar(*a):raise PermissionError('saida')
    monkeypatch.setattr(p,'preparar_destino',negar)
    code,out,_=rodar(entrada,raiz,capsys);assert code==6 and out==''
    monkeypatch.undo()
    def ilegivel(*a):raise PermissionError('entrada')
    monkeypatch.setattr(p,'ler_retrato_sintetico',ilegivel)
    code,out,_=rodar(entrada,raiz,capsys);assert code==1 and out==''


@pytest.mark.parametrize('etapa',[1,2])
@pytest.mark.parametrize('situacao',['incluida','consolidada_em_aresta_existente','extremo_fora_de_u_corpus'])
@pytest.mark.parametrize('adulteracao',['motivo','tipo_motivo','extra','ausente'])
def test_produtor_grafo_registro_estendido_invalido(tmp_path,capsys,monkeypatch,etapa,situacao,adulteracao):
    from src.normative_cluster import preparacao_vetores as p
    entrada=fonte(tmp_path,{'1':'Revoga a Lei 2/2000.','2':'pesquisa ensino',
                          '3':'Revoga a Lei 4/2000.','4':'pesquisa extensao'},
                  [('1','2','REVOGA'),('1','2','REVOGA'),('3','4','REVOGA')])
    # Destino4 permanece resolvivel mas excluido por texto igual a ementa.
    from src.normative_cluster.contrato import RegistrosRetrato,calcular_snapshot_id
    m=json.loads((entrada/'manifest.json').read_bytes())
    ns=[json.loads(l) for l in (entrada/'normas.jsonl').read_bytes().splitlines()]
    ns[-1]['ementa']=ns[-1]['full_text']
    dados=b''.join((json.dumps(n,ensure_ascii=False)+'\n').encode() for n in ns)
    (entrada/'normas.jsonl').write_bytes(dados)
    import hashlib
    m['arquivos']['normas.jsonl'].update(sha256=hashlib.sha256(dados).hexdigest(),bytes=len(dados))
    rs=[json.loads(l) for l in (entrada/'relacoes_normativas.jsonl').read_bytes().splitlines()]
    m['snapshot_id']=calcular_snapshot_id(RegistrosRetrato(normas=ns,relacoes_normativas=rs))
    (entrada/'manifest.json').write_text(json.dumps(m))
    original=p.construir_grafo_induzido
    chamadas=[]
    def adulterar(*args):
        g=original(*args);chamadas.append(g)
        if len(chamadas)!=etapa:return g
        registros=[dict(r) for r in g.registros]
        r=next(r for r in registros if r['situacao_no_grafo_induzido']==situacao)
        if adulteracao=='motivo':r['motivo_grafo']='inventado'
        elif adulteracao=='tipo_motivo':r['motivo_grafo']=True
        elif adulteracao=='extra':r['campo_inesperado']=1
        else:del r['motivo_grafo']
        return replace(g,registros=tuple(registros))
    monkeypatch.setattr(p,'construir_grafo_induzido',adulterar)
    raiz=tmp_path/'saida';code,out,_=rodar(entrada,raiz,capsys)
    assert code==4 and out=='' and not raiz.exists()
