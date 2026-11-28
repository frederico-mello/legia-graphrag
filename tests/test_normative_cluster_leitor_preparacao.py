"""Leitor persistido A: sem refit, escrita ou analiticas automaticas."""
import importlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.preparacao_vetores import preparar_vetores
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico


def produzir(tmp_path, modo='viavel'):
    g=gerar_grafo_sintetico()
    n=30 if modo in ('viavel','cliques') else 2
    pares=[(i,i+1) for i in range(1,n,2)] if modo=='viavel' else []
    if modo=='cliques':pares=[(o,d) for inicio in (1,11,21) for o in range(inicio,inicio+10) for d in range(o+1,inicio+10)]
    ns=[];cs=[]
    for i in range(1,n+1):
        texto='de a o as' if modo=='zero' else (f'Revoga a Lei {i+1}/2000.' if modo=='viavel' and i%2 else f'Pesquisa ensino sintetico {i}.')
        if modo=='cliques':texto='Pesquisa sintetica. '+' '.join(f'Revoga a Lei {d}/2000.' for o,d in pares if o==i)
        ns.append(dict(g.normas[0],id_norma=str(i),full_text=texto,ementa='Ementa sintetica distinta.'))
        cs.append(dict(id_norma=str(i),chunk_id=f'{i}-chunk-0000',split=0,texto=f'LEI Nº {i}/2000'))
    rs=tuple(dict(id_origem=str(o),id_destino=str(d),tipo='REVOGA',propriedades={}) for o,d in pares)
    g=replace(g,normas=tuple(ns),chunks=tuple(cs),next_chunk=(),relacoes_normativas=rs)
    a=AcessoLeitura(FakeDriver(g),'sintetico',host='sintetico.invalid',ambiente='sintetico')
    base=exportar_retrato(a,tmp_path/'base','entrada',versoes={},auditoria=True)
    resultado=preparar_vetores(base,tmp_path/'vetores','saida')
    return Path(resultado.resumo['destino'])


@pytest.mark.parametrize('modo',['viavel','zero','sem_arestas'])
def test_produtor_existente_sem_refit_e_consumidor_condicionado(tmp_path,monkeypatch,modo):
    caminho=produzir(tmp_path,modo)
    leitor=importlib.import_module('src.normative_cluster.leitor_preparacao')
    from src.normative_cluster import vetorizacao
    from sklearn.feature_extraction.text import TfidfVectorizer
    def proibido(*a,**kw):pytest.fail('refit na leitura')
    monkeypatch.setattr(vetorizacao,'vetorizar',proibido)
    monkeypatch.setattr(TfidfVectorizer,'fit_transform',proibido)
    antes={p.name:p.read_bytes() for p in caminho.iterdir()}
    recebido=leitor.ler_preparacao_sintetica(caminho)
    assert recebido._bytes==antes
    assert recebido.ids_comparacao==tuple(recebido.produtos['universos.json']['poszero']['u_cmp'])
    assert recebido.viabilidade.viavel is (modo=='viavel')
    chamadas=[]
    if recebido.viabilidade.viavel:
        from src.normative_cluster.agrupamento import selecionar_k
        chamadas.append(selecionar_k(recebido.ids_comparacao,recebido.matriz_comparacao,
                                    arestas_elegiveis=len(recebido.grafo_poszero.arestas)))
    assert len(chamadas)==(1 if modo=='viavel' else 0)
    assert antes=={p.name:p.read_bytes() for p in caminho.iterdir()}


def modulo():
    return importlib.import_module('src.normative_cluster.leitor_preparacao')


def manifesto(caminho, mudar):
    from src.normative_cluster.diretorio import serializar_json
    m=json.loads((caminho/'manifest.json').read_bytes());mudar(m)
    (caminho/'manifest.json').write_bytes(serializar_json(m))


def produto(caminho,nome,mudar):
    from src.normative_cluster.diretorio import serializar_json,sha256_bytes
    if nome.endswith('.jsonl'):
        obj=[json.loads(l) for l in (caminho/nome).read_bytes().splitlines()];mudar(obj)
        b=b''.join((json.dumps(x,ensure_ascii=False)+'\n').encode() for x in obj)
    elif nome.endswith('.txt'):
        b=mudar((caminho/nome).read_bytes())
    else:
        obj=json.loads((caminho/nome).read_bytes());mudar(obj);b=serializar_json(obj)
    (caminho/nome).write_bytes(b)
    manifesto(caminho,lambda m:m['arquivos'][nome].update(sha256=sha256_bytes(b),bytes=len(b)))


def recusar(caminho,categoria='inconsistencia'):
    from src.normative_cluster.leitura_local import LeituraLocalRecusada
    with pytest.raises(LeituraLocalRecusada) as erro:modulo().ler_preparacao_sintetica(caminho)
    assert erro.value.categoria==categoria
    return erro.value.verificacao


@pytest.fixture
def preparado(tmp_path):
    return produzir(tmp_path)


@pytest.mark.parametrize('campo,valor', [('schema_version','2'),('operacao','preparar-relacoes'),('estado','falhou'),('ambiente',None)])
def test_envelope(preparado,campo,valor):
    manifesto(preparado,lambda m:m.update({campo:valor}));assert recusar(preparado)=='envelope_preparacao'


def test_precedencia_real_antes_guarda_dados(preparado,monkeypatch):
    manifesto(preparado,lambda m:m.update(ambiente='real',verificacoes=[]))
    (preparado/'matriz_corpus.json').unlink()
    monkeypatch.setattr(modulo(),'bloco_congelamento',lambda:pytest.fail('guarda em entrada real'))
    assert recusar(preparado,'fonte_nao_habilitada')=='ambiente'


@pytest.mark.parametrize('caso',['hash','bytes','q','unidade','ref','nnz','shape','bool'])
def test_metadados(preparado,caso):
    chave,valor={'hash':('sha256','0'*64),'bytes':('bytes',0),'q':('registros',0),
                 'unidade':('unidade_quantidade','linha_matriz_csr'),'ref':('ids_linhas_ref','outra'),
                 'nnz':('nnz',99),'shape':('shape',[0,0]),'bool':('bytes',True)}[caso]
    manifesto(preparado,lambda m:m['arquivos']['matriz_corpus.json'].update({chave:valor}))
    recusar(preparado)


@pytest.mark.parametrize('caso',['ausente','duplicado','falho','nome','extra'])
def test_checks_exatos(preparado,caso):
    def mudar(m):
        if caso=='ausente':m['verificacoes'].pop()
        elif caso=='duplicado':m['verificacoes'][1]=dict(m['verificacoes'][0])
        elif caso=='falho':m['verificacoes'][0]['resultado']='falhou'
        elif caso=='nome':m['verificacoes'][0]['nome']='outro'
        else:m['verificacoes'][0]['extra']=1
    manifesto(preparado,mudar);assert recusar(preparado)=='checks'


@pytest.mark.parametrize('nome', ['config.json','universos.json','vetorizacao.json','vocabulario.json',
    'matriz_corpus.json','matriz_comparacao.json','grafo_poszero.json','viabilidade_poszero.json'])
def test_schema_exato_produtos(preparado,nome):
    produto(preparado,nome,lambda x:x.update(extra=True));recusar(preparado)


@pytest.mark.parametrize('caso',['id','estado','n','origem','dup','param','dtype','fit'])
def test_metadata_vetorizacao_declarada(preparado,caso):
    def mudar(v):
        if caso=='id':v['snapshot_id']='outro'
        elif caso=='estado':v['estado']='inconclusivo'
        elif caso=='n':v['n_idf_efetivo']=True
        elif caso=='origem':v['origem_texto']['fantasma']='full_text'
        elif caso=='dup':v['duplicados']=[['1','2'],['2','3']]
        elif caso=='param':v['parametros_efetivos']['min_df']=True
        elif caso=='dtype':v['dtype_efetivo']='float32'
        else:v['ajustes']=2
    produto(preparado,'vetorizacao.json',mudar);recusar(preparado)


@pytest.mark.parametrize('caso',['schema','data','zero','indices','indptr','shape','aprendida'])
def test_csr_estrito(preparado,caso):
    def mudar(x):
        if caso=='schema':x['formato']='csc'
        elif caso=='data':x['data'][0]=float('nan')
        elif caso=='zero':x['data'][0]=0.0
        elif caso=='indices':x['indices'][0]=99999
        elif caso=='indptr':x['indptr'][-1]-=1
        elif caso=='shape':x['shape'][0]=True
        else:x['matriz_aprendida']=False
    produto(preparado,'matriz_corpus.json',mudar);recusar(preparado)


@pytest.mark.parametrize('caso',['ids','isolados','arestas','contagens','situacao','motivo','extra','ausente','original_bool'])
def test_grafo_e_registro_exatos(preparado,caso):
    def mudar(g):
        if caso=='ids':g['nos'].reverse()
        elif caso=='isolados':g['isolados']=['1']
        elif caso=='arestas':g['arestas'][0].reverse()
        elif caso=='contagens':g['contagens']['arestas_simples']=99
        elif caso=='situacao':g['registros'][0]['situacao_no_grafo_induzido']='nao_elegivel'
        elif caso=='motivo':g['registros'][0]['motivo_grafo']='inventado'
        elif caso=='extra':g['registros'][0]['extra']=1
        elif caso=='ausente':del g['registros'][0]['evidencia']
        else:g['registros'][0]['elegivel']=1
    produto(preparado,'grafo_poszero.json',mudar);recusar(preparado)


@pytest.mark.parametrize('caso',['campo','offset','contador','par','voz','cardinalidade','tipo','singular','extra'])
def test_evidencia_completa_estrutura(preparado,caso):
    def mudar(g):
        e=g['registros'][0]['evidencia'];j=e['janelas'][0]
        if caso=='campo':j['campo']='ementa'
        elif caso=='offset':j['inicio']=True
        elif caso=='contador':e['janelas_que_sustentam']=True
        elif caso=='par':j['par'].reverse()
        elif caso=='voz':j['voz']='ambigua'
        elif caso=='cardinalidade':j['cardinalidade']=True
        elif caso=='tipo':j['tipo_sugerido']='ALTERA'
        elif caso=='singular':e['trecho']='outro'
        else:j['extra']=1
    produto(preparado,'grafo_poszero.json',mudar);recusar(preparado)


@pytest.mark.parametrize('caso',['estado','universo','cobertura','motivo','bloqueio','limiar'])
def test_viabilidade_recalculada(preparado,caso):
    def mudar(v):
        if caso=='estado':v['estado']='inconclusivo'
        elif caso=='universo':v['universos_poszero']['u_cmp']=[]
        elif caso=='cobertura':v['cobertura']['percentual']=0
        elif caso=='motivo':v['motivos']=['inventado']
        elif caso=='bloqueio':v['bloqueios']=[]
        else:v['limiares']['min_u_cmp']=1
    produto(preparado,'viabilidade_poszero.json',mudar);assert recusar(preparado)=='viabilidade'


def test_exclusao_estrita_e_stopwords(tmp_path):
    caminho=produzir(tmp_path,'zero')
    produto(caminho,'exclusoes_vetorizacao.jsonl',lambda xs:xs[0].update(motivo='inventado'))
    recusar(caminho)
    caminho=produzir(tmp_path/'outra','zero')
    produto(caminho,'stopwords_efetivas.txt',lambda b:b.replace(b'\n',b'X\n',1))
    recusar(caminho)


def test_versoes_historicas_nao_exigem_ambiente_atual(preparado):
    def mudar(m):
        for d in m['versoes']['dependencias']:
            d['instalada']='0.0.0-historico';d['status']='divergente'
    manifesto(preparado,mudar)
    assert modulo().ler_preparacao_sintetica(preparado).snapshot_id


def test_declared_extra_e_nao_declarado_ignorado(preparado):
    (preparado/'extra').symlink_to('ausente')
    assert modulo().ler_preparacao_sintetica(preparado).snapshot_id
    manifesto(preparado,lambda m:m['arquivos'].update(extra={}))
    recusar(preparado,'formato_nao_suportado')


@pytest.mark.parametrize('nome',['manifest.json','matriz_corpus.json'])
@pytest.mark.parametrize('tipo',['link','pendente','fifo','diretorio','socket'])
def test_caminhos_nao_regulares(preparado,tmp_path,nome,tipo):
    import os,socket
    caminho=preparado/nome;guardado=tmp_path/'guardado';caminho.rename(guardado)
    sock=None
    if tipo=='link':caminho.symlink_to(guardado)
    elif tipo=='pendente':caminho.symlink_to(tmp_path/'ausente')
    elif tipo=='fifo':os.mkfifo(caminho)
    elif tipo=='diretorio':caminho.mkdir()
    else:
        sock=socket.socket(socket.AF_UNIX);fd=os.open(preparado,os.O_RDONLY|os.O_DIRECTORY)
        try:sock.bind(f'/proc/self/fd/{fd}/{nome}')
        finally:os.close(fd)
    try:
        from src.normative_cluster.leitura_local import LeituraLocalRecusada
        with pytest.raises((LeituraLocalRecusada,OSError)) as erro:modulo().ler_preparacao_sintetica(preparado)
        if isinstance(erro.value,LeituraLocalRecusada):assert erro.value.categoria=='caminho'
        assert guardado.read_bytes()
    finally:
        if sock is not None:sock.close()


def test_cadeia_componentes_relativo_travessia(preparado,tmp_path,monkeypatch):
    link=tmp_path/'link';link.symlink_to(preparado,target_is_directory=True)
    recusar(link,'caminho')
    recusar(preparado/'..'/preparado.name,'caminho')
    monkeypatch.chdir(preparado.parent)
    assert modulo().ler_preparacao_sintetica(Path(preparado.name)).snapshot_id


@pytest.mark.parametrize('dados',[b'{',b'\xff',b'{"x":NaN}',b'{"x":Infinity}',b'{"x":1,"x":2}',b'{"x":"\\ud800"}'])
def test_json_estrito_manifesto(preparado,dados):
    (preparado/'manifest.json').write_bytes(dados);recusar(preparado)


@pytest.mark.parametrize('nome',['manifest.json','matriz_comparacao.json'])
def test_arquivo_ausente_e_io_preservado(preparado,nome):
    (preparado/nome).unlink()
    with pytest.raises(FileNotFoundError):modulo().ler_preparacao_sintetica(preparado)


def test_fd_sem_vazamento_e_primario_preservado(preparado,monkeypatch):
    import os
    leitor=modulo();antes=len(os.listdir('/proc/self/fd'))
    erro=PermissionError('IO sintetico')
    def falhar(*a):raise erro
    monkeypatch.setattr(os,'read',falhar)
    with pytest.raises(PermissionError) as e:leitor.ler_preparacao_sintetica(preparado)
    assert e.value is erro and len(os.listdir('/proc/self/fd'))==antes


def test_fstat_falho_fecha_fd(preparado,monkeypatch):
    import os
    from types import SimpleNamespace
    from src.normative_cluster import validacao_retrato
    antes=len(os.listdir('/proc/self/fd'));erro=RuntimeError('bug fstat')
    def falhar(*a):raise erro
    original=os.fstat
    # Injeta a falha no módulo que define _ler, preservando os.fstat global.
    monkeypatch.setattr(validacao_retrato,'os',SimpleNamespace(**{**vars(os),'fstat':falhar}))
    assert os.fstat is original
    with pytest.raises(RuntimeError) as e:modulo().ler_preparacao_sintetica(preparado)
    assert e.value is erro and len(os.listdir('/proc/self/fd'))==antes


def test_alteracao_observavel_rejeitada(preparado,monkeypatch):
    import os
    read=os.read;alterado=[]
    def ler(fd,tamanho):
        dados=read(fd,tamanho)
        if not alterado and dados:
            alterado.append(True)
            with (preparado/'manifest.json').open('ab') as f:f.write(b' ')
        return dados
    monkeypatch.setattr(os,'read',ler)
    assert recusar(preparado)=='arquivo_alterado'


def test_bug_fora_parser_nao_reclassificado(preparado,monkeypatch):
    def falhar(*a):raise ValueError('bug sintetico')
    monkeypatch.setattr(modulo(),'avaliar_viabilidade',falhar)
    with pytest.raises(ValueError,match='bug sintetico'):modulo().ler_preparacao_sintetica(preparado)


def test_congelamento_precede_declaracoes(preparado):
    manifesto(preparado,lambda m:(m.update(verificacoes=[]),m['congelamento']['lexico'].update(sha256='0'*64)))
    assert recusar(preparado,'congelamento')=='referencia_congelamento'


def test_schemas_adicionais_manifesto_config_origem(preparado):
    manifesto(preparado,lambda m:m.update(extra=1));assert recusar(preparado)=='manifesto'


def test_consumidor_inconclusivo_nao_chama_analiticas(tmp_path,monkeypatch):
    from src.normative_cluster import agrupamento,comunidades,comparacao
    caminho=produzir(tmp_path,'zero')
    chamadas=[]
    def proibido(*a,**kw):chamadas.append(True);pytest.fail('analitica indevida')
    monkeypatch.setattr(agrupamento,'selecionar_k',proibido)
    monkeypatch.setattr(comunidades,'detectar_comunidades',proibido)
    monkeypatch.setattr(comparacao,'comparar_particoes',proibido)
    r=modulo().ler_preparacao_sintetica(caminho)
    if r.viabilidade.viavel:agrupamento.selecionar_k(r.ids_comparacao,r.matriz_comparacao,arestas_elegiveis=len(r.grafo_poszero.arestas))
    assert not chamadas and not r.viabilidade.viavel


def test_reproducao_arrays_csr_integrais_sem_refit(tmp_path,monkeypatch):
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    a=produzir(tmp_path/'a');b=produzir(tmp_path/'b')
    def proibido(*a,**kw):pytest.fail('fit proibido')
    monkeypatch.setattr(TfidfVectorizer,'fit_transform',proibido)
    ra,rb=(modulo().ler_preparacao_sintetica(x) for x in (a,b))
    assert ra.ids_corpus==rb.ids_corpus and ra.ids_comparacao==rb.ids_comparacao and ra.vocabulario==rb.vocabulario
    for x,y in ((ra.matriz_corpus,rb.matriz_corpus),(ra.matriz_comparacao,rb.matriz_comparacao)):
        assert x.format==y.format=='csr' and x.dtype==y.dtype==np.float64
        assert np.array_equal(x.indices,y.indices) and np.array_equal(x.indptr,y.indptr)
        np.testing.assert_allclose(x.data,y.data,rtol=0,atol=1e-12)


def test_registros_legitimos_duplicatas_autorrelacao_recusa_fora_u(tmp_path):
    textos={'1':'Revoga a Lei 2/2000.\nRevoga a Lei 2/2000 e a Lei 3/2000.',
            '2':'Corpo sintetico B.','3':'Revoga a Lei 2/1999.',
            '4':'Corpo sintetico excluido.','5':'Revoga a Lei 4/2000.',
            '6':'Revoga o anexo desta Lei.','7':'Revoga a Lei n. 2/2000.'}
    g=gerar_grafo_sintetico()
    ns=tuple(dict(g.normas[0],id_norma=i,full_text=t,ementa=t if i=='4' else 'ementa distinta') for i,t in textos.items())
    cs=tuple(dict(id_norma=i,chunk_id=i+'-chunk-0000',split=0,texto=f'LEI Nº {i}/2000') for i in textos)
    pares=[('1','2'),('1','2'),('1','1'),('3','2'),('5','4'),('6','2'),('7','2')]
    rs=tuple(dict(id_origem=o,id_destino=d,tipo='REVOGA',propriedades={}) for o,d in pares)
    g=replace(g,normas=ns,chunks=cs,next_chunk=(),relacoes_normativas=rs)
    acesso=AcessoLeitura(FakeDriver(g),'sintetico',host='sintetico.invalid',ambiente='sintetico')
    base=exportar_retrato(acesso,tmp_path/'base','entrada',versoes={})
    preparado=Path(preparar_vetores(base,tmp_path/'vetores','saida').resumo['destino'])
    recebido=modulo().ler_preparacao_sintetica(preparado)
    regs=recebido.grafo_poszero.registros
    assert len(regs)==7
    assert [r['motivo'] for r in regs if r['id_origem']=='7']==['forma_partida']
    assert next(r for r in regs if r['id_origem']=='6')['linha_tabela']=='ativa | 0 | origem (O)'
    assert next(r for r in regs if r['id_origem']=='5')['motivo']=='destino_fora_do_universo_corpus'
    assert next(r for r in regs if r['id_origem']==r['id_destino'])['situacao_no_grafo_induzido']=='autorrelacao_excluida'
    assert next(r for r in regs if r['id_origem']=='1' and r['id_destino']=='2')['evidencia']['janelas_que_sustentam']==1


def test_sem_base_original_nao_inventa_textos_anos(preparado):
    import shutil
    # A preparacao nao referencia caminhos a abrir para revalidar a historia.
    base=preparado.parents[2]/'base'
    shutil.rmtree(base)
    r=modulo().ler_preparacao_sintetica(preparado)
    assert r.evidencias_historicas==('auditoria_identidade_texto','analyzer_e_exclusoes_textuais',
        'ajuste_unico_e_pesos_idf','origem_texto_e_duplicados','evidencia_textual_nao_reconferida','proveniencia_do_retrato_base')
    assert not hasattr(r,'anos') and not hasattr(r,'textos')


@pytest.mark.parametrize('nome', ['config.json','universos.json','vetorizacao.json','vocabulario.json',
                                'matriz_corpus.json','matriz_comparacao.json','grafo_poszero.json','viabilidade_poszero.json'])
def test_campo_obrigatorio_ausente_produto(preparado,nome):
    produto(preparado,nome,lambda o:o.pop(next(iter(o))))
    recusar(preparado)


def test_fechamento_preserva_erro_primario(preparado,monkeypatch):
    import os,stat
    close=os.close
    primario=RuntimeError('primario sintetico')
    def ler(*a):raise primario
    def fechar(fd):
        arquivo=stat.S_ISREG(os.fstat(fd).st_mode)
        close(fd)
        if arquivo:raise OSError('close secundario')
    monkeypatch.setattr(os,'read',ler);monkeypatch.setattr(os,'close',fechar)
    with pytest.raises(RuntimeError) as e:modulo().ler_preparacao_sintetica(preparado)
    assert e.value is primario


@pytest.mark.parametrize('caso',['metadata_antes_schema','schema_antes_real','lexico_arquivos'])
def test_precedencia_erros_simultaneos(preparado,caso):
    if caso=='schema_antes_real':
        manifesto(preparado,lambda m:m.update(schema_version='2',ambiente='real'))
        assert recusar(preparado)=='envelope_preparacao'
    elif caso=='metadata_antes_schema':
        (preparado/'config.json').write_bytes(b'{')
        assert recusar(preparado)=='hash_bytes'
    else:
        (preparado/'config.json').write_bytes(b'{')
        (preparado/'matriz_corpus.json').unlink()
        assert recusar(preparado)=='hash_bytes'


@pytest.mark.parametrize('caso',['motivo_ausente','motivo_null','ordem_motivos','local_em_sustentada','janela_extra',
                                'janelas_tipo','motivos_tipo','alcance_tipo','metodo'])
def test_vocabulos_tipos_e_presenca_registro(preparado,caso):
    def mudar(g):
        r=g['registros'][0]
        if caso=='motivo_ausente':r['decisao_de_uso']='nao_elegivel';r['elegivel']=False
        elif caso=='motivo_null':r['motivo']=None
        elif caso=='ordem_motivos':
            r.update(decisao_de_uso='nao_elegivel',elegivel=False,motivo='sem_evidencia_textual',
                     motivos_observados=['sem_evidencia_textual','destino_nao_resolvido'])
        elif caso=='local_em_sustentada':
            r.update(decisao_de_uso='nao_elegivel',elegivel=False,motivo='sem_referencia',motivos_observados=['sem_referencia'])
        elif caso=='janela_extra':r['evidencia']['janelas'].append(dict(r['evidencia']['janelas'][0]))
        elif caso=='janelas_tipo':r['evidencia']['janelas']=None
        elif caso=='motivos_tipo':r['motivos_observados']={}
        elif caso=='alcance_tipo':r['alcance']=True
        else:r['metodo']='inventado'
    produto(preparado,'grafo_poszero.json',mudar);recusar(preparado)


def test_tres_cliques_persistidos_k_real_sem_refit(tmp_path,monkeypatch):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from src.normative_cluster import vetorizacao,agrupamento,comunidades,comparacao
    caminho=produzir(tmp_path,'cliques')
    def proibido(*a,**kw):pytest.fail('fitTFIDF ou analitica automatica no leitor')
    monkeypatch.setattr(vetorizacao,'vetorizar',proibido)
    monkeypatch.setattr(TfidfVectorizer,'fit_transform',proibido)
    original=agrupamento.selecionar_k
    monkeypatch.setattr(agrupamento,'selecionar_k',proibido)
    monkeypatch.setattr(comunidades,'detectar_comunidades',proibido)
    monkeypatch.setattr(comparacao,'comparar_particoes',proibido)
    r=modulo().ler_preparacao_sintetica(caminho)
    assert r.viabilidade.viavel and len(r.ids_comparacao)==30 and len(r.grafo_poszero.arestas)==135
    assert r.grafo_poszero.contagens['arestas_simples']==135
    # Consumidor do teste explicitamente condicionado; nao e chamada automatica do leitor.
    selecao=original(r.ids_comparacao,r.matriz_comparacao,arestas_elegiveis=135)
    assert selecao.estado=='ok' and set(selecao.rotulos_textuais)==set(r.ids_comparacao)
