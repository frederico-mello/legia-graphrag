"""Orquestracao interna com fontes ficticias e driver falso, sem acesso real."""
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.normative_cluster import exportacao_operacional as op
from src.normative_cluster import acesso, __main__ as cli
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from tests.normative_cluster_fakes import ambiente_leitura_de_teste

SEGREDO='valor-ficticio-exato-778899'


class Driver(FakeDriver):
    def __init__(self, grafo=None):
        super().__init__(grafo or gerar_grafo_sintetico())
        self.fechamentos=0
        self.falha_close=None
        self.objetos_sessao=[]

    def session(self,*a,**kw):
        sessao=super().session(*a,**kw)
        self.objetos_sessao.append(sessao)
        return sessao

    def close(self):
        self.fechamentos+=1
        if self.falha_close is not None:raise self.falha_close


class NaoConsultar(dict):
    def __getitem__(self,k):pytest.fail('fonte nao selecionada consultada')
    def get(self,*a):pytest.fail('fonte nao selecionada consultada')
    def __iter__(self):pytest.fail('fonte nao selecionada enumerada')


@pytest.fixture
def contexto(tmp_path,monkeypatch):
    dados=dict(ambiente_leitura_de_teste(),NEO4J_LEITURA_PASSWORD=SEGREDO)
    driver=Driver();chamadas=[]
    def fabrica(cfg):
        assert cfg.senha==SEGREDO
        chamadas.append(cfg)
        return driver
    def proibido(*a,**kw):pytest.fail('fabrica de driver real chamada')
    monkeypatch.setattr(acesso,'criar_driver_leitura',proibido)
    return dados,driver,fabrica,chamadas,tmp_path/'saida'


def rodar(c,**kw):
    dados,_,fabrica,_,raiz=c
    args=dict(raiz=raiz,exec_id='fixture',fabrica_driver=fabrica,usar_ambiente=True,ambiente=dados)
    args.update(kw)
    return op.exportar_com_fonte(**args)


def test_vertical_driver_falso_origem_explicita(tmp_path,contexto,capsys,caplog):
    pasta=rodar(contexto)
    dados,driver,_,chamadas,_=contexto
    assert len(chamadas)==driver.fechamentos==driver.transacoes==1
    assert driver.sessoes and all(s.fechada for s in driver.objetos_sessao)
    assert set(driver.consultas)==set(acesso.CONSULTAS)
    m=json.loads((pasta/'manifest.json').read_bytes())
    assert m['ambiente']=='origem' and m['acesso']['modo_solicitado_ao_driver']=='READ'
    assert m['acesso']['transacoes_de_leitura']==1
    assert m['congelamento']['regras']['versao']=='v2'
    assert 'auditoria' not in m
    for p in pasta.iterdir():
        assert SEGREDO.encode() not in p.read_bytes()
        assert dados['NEO4J_LEITURA_URI'].encode() not in p.read_bytes()
    assert capsys.readouterr().out=='' and caplog.text==''


def test_arquivo_ficticio_ignora_ambiente(contexto,tmp_path):
    privado=tmp_path/'privado';privado.mkdir(mode=0o700)
    arquivo=privado/'config.json';arquivo.write_text(json.dumps(contexto[0]));arquivo.chmod(0o600)
    antes=arquivo.read_bytes()
    pasta=rodar(contexto,usar_ambiente=False,caminho_arquivo=arquivo,ambiente=NaoConsultar())
    assert pasta.is_dir() and arquivo.read_bytes()==antes and contexto[1].fechamentos==1


@pytest.mark.parametrize('caso',['ausente','ambigua','incompleta','arquivo_ausente','fabrica_ausente','destino','congelamento'])
def test_recusas_antes_fabrica(contexto,tmp_path,monkeypatch,caso):
    args={}
    if caso=='ausente':args['usar_ambiente']=False
    elif caso=='ambigua':args['caminho_arquivo']=tmp_path/'nao-abrir'
    elif caso=='incompleta':args['ambiente']={}
    elif caso=='arquivo_ausente':args.update(usar_ambiente=False,caminho_arquivo=tmp_path/'ausente')
    elif caso=='fabrica_ausente':args['fabrica_driver']=None
    elif caso=='destino':args['exec_id']='../recusar'
    else:
        def falhar():raise ValueError(SEGREDO)
        monkeypatch.setattr(op,'bloco_congelamento',falhar)
    with pytest.raises(op.ExportacaoOperacionalRecusada):rodar(contexto,**args)
    assert contexto[3]==[] and contexto[1].fechamentos==0 and not contexto[4].exists()


def conferir_erro(erro,caplog,capsys):
    import traceback
    texto=''.join(traceback.format_exception(type(erro),erro,erro.__traceback__))
    assert SEGREDO not in texto and 'neo4j://' not in texto and '/caminho-sensivel' not in texto
    captura=capsys.readouterr()
    assert captura.out==captura.err=='' and caplog.text==''


@pytest.mark.parametrize('fase',['fabrica','exportar','sessao','close','exportar_close','cancelar','cancelar_close'])
def test_erros_sanitizados_e_primario_preservado(contexto,monkeypatch,caplog,capsys,fase):
    driver=contexto[1]
    mensagem=SEGREDO+' neo4j://u:p@fixture.invalid /caminho-sensivel'
    args={}
    if fase=='fabrica':
        def falhar(cfg):raise RuntimeError(mensagem)
        args['fabrica_driver']=falhar
    elif fase=='sessao':driver.falha_execute_read=RuntimeError(mensagem)
    elif fase!='close':
        def falhar(*a,**kw):
            if fase.startswith('cancelar'):raise KeyboardInterrupt(mensagem)
            raise RuntimeError(mensagem)
        monkeypatch.setattr(op,'exportar_retrato',falhar)
    if fase in ('close','exportar_close','cancelar_close'):driver.falha_close=RuntimeError(mensagem)
    esperado=KeyboardInterrupt if fase.startswith('cancelar') else op.ExportacaoOperacionalRecusada
    with pytest.raises(esperado) as e:rodar(contexto,**args)
    conferir_erro(e.value,caplog,capsys)
    assert driver.fechamentos==(0 if fase=='fabrica' else 1)
    if fase=='exportar_close':
        assert e.value.categoria=='exportacao' and e.value.falha_fechamento is True
    if fase=='close':
        assert e.value.categoria=='fechamento' and e.value.entrega_concluida is True
        assert (contexto[4]/'normative-cluster-comparison'/'fixture'/'manifest.json').is_file()


def test_senha_no_corpus_recusa_manifesto_sem_vazamento(contexto,caplog,capsys):
    g=gerar_grafo_sintetico()
    ns=tuple(dict(n,full_text=SEGREDO) for n in g.normas)
    driver=Driver(replace(g,normas=ns))
    with pytest.raises(op.ExportacaoOperacionalRecusada) as e:
        rodar(contexto,fabrica_driver=lambda cfg:driver)
    assert e.value.categoria=='segredo' and driver.fechamentos==1
    conferir_erro(e.value,caplog,capsys)
    pasta=contexto[4]/'normative-cluster-comparison'/'fixture'
    assert not any(pasta.iterdir())
    # Temporario rejeitado pode conter corpus original: nao e entrega nem e removido silenciosamente.


def test_cli_real_sem_fonte_sem_orquestracao(contexto,monkeypatch,capsys):
    def proibido(*a,**kw):pytest.fail('CLI real chamou orquestracao')
    monkeypatch.setattr(op,'exportar_com_fonte',proibido)
    code=cli.main(['exportar','--fonte','real','--exec-id','fixture','--raiz',str(contexto[4])])
    assert code==1 and capsys.readouterr().out=='' and not contexto[4].exists()


def test_falha_transacao_manifesto_sanitizado(contexto,caplog,capsys):
    driver=contexto[1]
    driver.falha_execute_read=RuntimeError(SEGREDO+' /caminho-sensivel neo4j://u:p@fixture.invalid')
    with pytest.raises(op.ExportacaoOperacionalRecusada) as e:rodar(contexto)
    assert e.value.categoria=='fonte'
    conferir_erro(e.value,caplog,capsys)
    for p in contexto[4].rglob('manifest.json'):
        dados=p.read_bytes()
        assert SEGREDO.encode() not in dados and b'/caminho-sensivel' not in dados and b'neo4j://' not in dados
    assert driver.fechamentos==1 and all(s.fechada for s in driver.objetos_sessao)


def test_perfil_admin_recusado_antes_dados_e_fecha(contexto):
    driver=contexto[1]
    driver.usuario_linhas=[dict(user='legia_leitura',roles=['admin'])]
    with pytest.raises(op.ExportacaoOperacionalRecusada) as e:rodar(contexto)
    assert e.value.categoria=='fonte' and driver.consultas==['usuario_corrente']
    assert driver.fechamentos==1 and all(s.fechada for s in driver.objetos_sessao)


def test_cancelamento_fabrica_sem_driver_adquirido(contexto):
    def cancelar(cfg):raise KeyboardInterrupt(SEGREDO)
    with pytest.raises(KeyboardInterrupt) as e:rodar(contexto,fabrica_driver=cancelar)
    assert str(e.value)=='exportacao_operacional:cancelamento'
    assert contexto[1].fechamentos==0


def test_cancelamento_primario_nao_mascarado_pelo_close(contexto,monkeypatch):
    def cancelar(*a,**kw):raise SystemExit(SEGREDO)
    monkeypatch.setattr(op,'exportar_retrato',cancelar)
    contexto[1].falha_close=RuntimeError(SEGREDO)
    with pytest.raises(SystemExit) as e:rodar(contexto)
    assert str(e.value)=='exportacao_operacional:cancelamento'
    assert e.value.__notes__==['exportacao_operacional:falha_fechamento']
    assert contexto[1].fechamentos==1


def test_primario_exportacao_sobre_cancelamento_close(contexto,monkeypatch):
    def falhar(*a,**kw):raise RuntimeError(SEGREDO)
    monkeypatch.setattr(op,'exportar_retrato',falhar)
    contexto[1].falha_close=KeyboardInterrupt(SEGREDO)
    with pytest.raises(op.ExportacaoOperacionalRecusada) as e:rodar(contexto)
    assert e.value.categoria=='exportacao' and e.value.falha_fechamento


def test_fabrica_obrigatoria_sem_padrao(contexto):
    with pytest.raises(TypeError):
        op.exportar_com_fonte(raiz=contexto[4],exec_id='fixture',usar_ambiente=True,ambiente=contexto[0])
    assert not contexto[3]


@pytest.mark.parametrize('caso',['split','bug_pos_coleta','verificacao'])
def test_pipeline_pos_coleta_sanitiza_todos_manifestos(contexto,monkeypatch,caplog,capsys,caso):
    from src.normative_cluster import exportacao
    from src.normative_cluster.contrato import Verificacao
    privado='/caminho-sensivel URI-PRIVADA valor-privado-fora-regex'
    if caso=='split':
        g=gerar_grafo_sintetico()
        contexto[1].grafo=replace(g,chunks=tuple(dict(c,split=privado) for c in g.chunks))
    elif caso=='bug_pos_coleta':
        def falhar(*a,**kw):raise RuntimeError(privado)
        monkeypatch.setattr(exportacao,'montar_registros',falhar)
    else:
        def falhar(*a,**kw):return [Verificacao('C9','ordenacao_chunks','falhou',privado)]
        monkeypatch.setattr(exportacao,'verificar_registros',falhar)
    with pytest.raises(op.ExportacaoOperacionalRecusada) as erro:rodar(contexto)
    assert erro.value.categoria==('exportacao' if caso=='bug_pos_coleta' else 'retrato')
    conferir_erro(erro.value,caplog,capsys)
    manifestos=list(contexto[4].rglob('manifest.json'))
    assert manifestos
    for p in manifestos:
        texto=p.read_text()
        assert privado not in texto and '/caminho-sensivel' not in texto and 'valor-privado-fora-regex' not in texto
        m=json.loads(texto);assert m['estado']=='falhou'
        if caso!='bug_pos_coleta':
            assert any(v['id']=='C9' and v['resultado']=='falhou' for v in m['detalhes']['verificacoes'])
    assert contexto[1].fechamentos==1


@pytest.mark.parametrize('classe',[KeyboardInterrupt,SystemExit])
def test_cancelamento_pos_coleta_manifesto_seguro(contexto,monkeypatch,classe):
    from src.normative_cluster import exportacao
    def falhar(*a,**kw):raise classe('/caminho-sensivel '+SEGREDO)
    monkeypatch.setattr(exportacao,'montar_registros',falhar)
    with pytest.raises(classe) as e:rodar(contexto)
    assert str(e.value)=='exportacao_operacional:cancelamento'
    for p in contexto[4].rglob('manifest.json'):
        texto=p.read_text();m=json.loads(texto)
        assert '/caminho-sensivel' not in texto and SEGREDO not in texto
        assert m['detalhes']['congelamento']['regras']['versao']=='v2'
    assert contexto[1].fechamentos==1


def test_exportador_padrao_sintetico_sem_optin_preservado(tmp_path,monkeypatch):
    from src.normative_cluster import exportacao
    from src.normative_cluster.acesso import AcessoLeitura
    mensagem='diagnostico-legado-fixture'
    def falhar(*a,**kw):raise RuntimeError(mensagem)
    monkeypatch.setattr(exportacao,'montar_registros',falhar)
    a=AcessoLeitura(Driver(),'fixture',host='fixture.invalid',ambiente='sintetico')
    with pytest.raises(RuntimeError,match=mensagem):exportacao.exportar_retrato(a,tmp_path/'s','fixture',versoes={})
    manifestos=list((tmp_path/'s').rglob('manifest.json'))
    assert manifestos and mensagem in manifestos[0].read_text()
