"""Consentimento TTY apenas com respostas/fontes ficticias; nunca alvo real."""
import io
import json
import pytest
from src.normative_cluster import autorizacao_tty as tty
from tests.normative_cluster_fakes import ambiente_leitura_de_teste

NONCE='ab'*16


class Canal(io.StringIO):
    def isatty(self):return True
    def fileno(self):return 999


@pytest.fixture
def contexto(tmp_path,monkeypatch):
    entrada=Canal();saida=Canal();eventos=[];respostas=['LER FONTE','CONFIRMAR '+NONCE]
    def ler(*a,**kw):return respostas.pop(0)
    monkeypatch.setattr(tty,'_linha',ler)
    monkeypatch.setattr(tty,'_mesmo_terminal',lambda *a:True)
    monkeypatch.setattr(tty.secrets,'token_hex',lambda n:NONCE)
    monkeypatch.setattr(tty,'_canais',lambda:(entrada,saida))
    def executar(cfg,**kw):
        assert cfg.senha=='senha-sintetica-de-teste-123'
        kw['fabrica_driver'](cfg)
        eventos.append('exportacao')
        return tmp_path/'entrega'
    monkeypatch.setattr(tty,'_exportar_configuracao',executar)
    def fabrica(cfg):eventos.append('fabrica');return object()
    return dict(raiz=tmp_path/'saida',exec_id='fixture',modalidade='ambiente',
                ambiente=ambiente_leitura_de_teste(),fabrica_driver=fabrica),eventos,respostas,saida


def rodar(c,**kw):
    args=dict(c[0]);args.update(kw);return tty.exportar_interativo(**args)


def test_sucesso_duas_etapas_sem_segredos(contexto,capsys):
    assert rodar(contexto).name=='entrega'
    assert contexto[1]==['fabrica','exportacao']
    texto=contexto[3].getvalue()
    assert 'sintetico.invalid' in texto and '7687' in texto and 'v2' in texto
    assert 'senha-sintetica-de-teste-123' not in texto and 'neo4j://' not in texto
    assert capsys.readouterr().out==''


@pytest.mark.parametrize('etapa',[0,1])
@pytest.mark.parametrize('resposta',['', 'nao', ' CONFIRMAR '+NONCE])
def test_recusa_sem_fabrica(contexto,monkeypatch,etapa,resposta):
    contexto[2][etapa]=resposta
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert not contexto[1]


def test_sem_leitura_fonte_antes_gate(contexto,monkeypatch):
    contexto[2][0]='nao'
    def proibido(*a,**kw):pytest.fail('fonte lida antes gate')
    monkeypatch.setattr(tty,'carregar_configuracao',proibido)
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)


@pytest.mark.parametrize('canal',['stdin','stderr'])
def test_naotty_recusa_antes_prompt(contexto,monkeypatch,canal):
    monkeypatch.setattr(tty,'_canais',lambda:(io.StringIO(),contexto[3]) if canal=='stdin' else (Canal(),io.StringIO()))
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert not contexto[1]


@pytest.mark.parametrize('fim',[300,301,-1])
def test_tempo_limite_e_regressao(contexto,monkeypatch,fim):
    valores=iter([100,100,100+fim])
    monkeypatch.setattr(tty.time,'monotonic',lambda:next(valores))
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert not contexto[1]


@pytest.mark.parametrize('caso',['regras','destino','config','reuso'])
def test_recheck_antes_fabrica(contexto,monkeypatch,caso):
    original=tty._exportar_configuracao
    def executar(cfg,**kw):
        if caso=='regras':monkeypatch.setattr(tty,'bloco_congelamento',lambda:{'regras':{'versao':'outro'}})
        elif caso=='destino':contexto[0]['raiz'].mkdir();contexto[0]['raiz'].chmod(0o755)
        elif caso=='config':object.__setattr__(cfg,'banco','outro')
        elif caso=='reuso':
            kw['fabrica_driver'](cfg)
            kw['fabrica_driver'](cfg)
        return original(cfg,**kw)
    monkeypatch.setattr(tty,'_exportar_configuracao',executar)
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert contexto[1]==(['fabrica'] if caso=='reuso' else [])


@pytest.mark.parametrize('uri',['http://fixture','neo4j://','neo4j://x:0','neo4j://x:65536',
 'neo4j://u:p@x','neo4j://x/path','neo4j://x?token=privado','neo4j://x#fragmento','neo4j://x\nspoof'])
def test_uri_invalida_sem_fabrica(contexto,uri):
    contexto[0]['ambiente']['NEO4J_LEITURA_URI']=uri
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert not contexto[1]


@pytest.mark.parametrize('chave',['NEO4J_LEITURA_DATABASE','NEO4J_LEITURA_USER'])
def test_controles_config_sem_spoof(contexto,chave):
    contexto[0]['ambiente'][chave]='privado\x1b[2J'
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert '\x1b' not in contexto[3].getvalue()


def test_arquivo_path_sem_exibicao_e_leitura_unica(contexto,tmp_path,monkeypatch):
    pasta=tmp_path/'privado';pasta.mkdir(mode=0o700)
    arquivo=pasta/'fonte.json';arquivo.write_text(json.dumps(contexto[0]['ambiente']));arquivo.chmod(0o600)
    contexto[2].insert(0,str(arquivo))
    chamadas=[];original=tty.carregar_configuracao
    def carregar(**kw):chamadas.append(kw);return original(**kw)
    monkeypatch.setattr(tty,'carregar_configuracao',carregar)
    rodar(contexto,modalidade='arquivo')
    assert len(chamadas)==1 and chamadas[0]['ambiente'] is None
    assert str(arquivo) not in contexto[3].getvalue()


@pytest.mark.parametrize('classe',[EOFError,KeyboardInterrupt,SystemExit])
def test_cancelamento_sem_fabrica(contexto,monkeypatch,classe):
    def falhar(*a,**kw):raise classe('privado')
    monkeypatch.setattr(tty,'_linha',falhar)
    with pytest.raises(tty.AutorizacaoRecusada) as e:rodar(contexto)
    assert str(e.value)=='autorizacao_tty:consentimento' and not contexto[1]


def test_config_alterada_durante_confirmacao_recusada(contexto,monkeypatch):
    from src.normative_cluster.fontes_leitura import carregar_configuracao
    cfg=carregar_configuracao(usar_ambiente=True,ambiente=contexto[0]['ambiente'])
    monkeypatch.setattr(tty,'carregar_configuracao',lambda **kw:cfg)
    def ler(*a,**kw):
        if kw.get('inicio') is not None:object.__setattr__(cfg,'banco','mudou')
        return contexto[2].pop(0)
    monkeypatch.setattr(tty,'_linha',ler)
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert not contexto[1]


def test_expira_durante_ultima_rechecagem(contexto,monkeypatch):
    valores=iter([100,101,102,400])
    monkeypatch.setattr(tty.time,'monotonic',lambda:next(valores))
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert not contexto[1]


def test_caminho_controle_nao_e_aberto(contexto,monkeypatch):
    contexto[2].insert(0,'/privado\x1b[2J')
    def proibido(**kw):pytest.fail('abriu fonte')
    monkeypatch.setattr(tty,'carregar_configuracao',proibido)
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto,modalidade='arquivo')
    assert '\x1b' not in contexto[3].getvalue()


def test_leitura_pty_sem_echo_e_restaura(tmp_path,monkeypatch):
    import os,pty,termios,threading
    master,slave=pty.openpty();inicio=termios.tcgetattr(slave)
    entrada=os.fdopen(os.dup(slave),'r');saida=Canal();pronto=threading.Event();resultado=[]
    monkeypatch.setattr(tty,'_canais',lambda:(entrada,saida))
    tcset=termios.tcsetattr
    def aplicar(fd,quando,attrs):
        tcset(fd,quando,attrs)
        if not attrs[3]&termios.ECHO:pronto.set()
    monkeypatch.setattr(tty.termios,'tcsetattr',aplicar)
    def trabalho():resultado.append(tty._linha(ocultar=True))
    t=threading.Thread(target=trabalho)
    try:
        t.start();assert pronto.wait(3)
        assert not termios.tcgetattr(slave)[3]&termios.ECHO
        os.write(master,b'/fixture/privada.json\n');t.join(3);assert not t.is_alive()
        assert resultado==['/fixture/privada.json'] and termios.tcgetattr(slave)==inicio
        import select
        assert not select.select([master],[],[],0)[0]
    finally:
        entrada.close();os.close(master);os.close(slave)


@pytest.mark.parametrize('caso',['eof','cancelamento','timeout'])
def test_echo_restaura_em_erro(monkeypatch,caso):
    import os,pty,termios
    master,slave=pty.openpty();antes=termios.tcgetattr(slave)
    entrada=os.fdopen(os.dup(slave),'r');monkeypatch.setattr(tty,'_canais',lambda:(entrada,Canal()))
    try:
        if caso=='eof':monkeypatch.setattr(tty.os,'read',lambda *a:b'')
        elif caso=='cancelamento':
            def cancelar(*a):raise KeyboardInterrupt('ficticio')
            monkeypatch.setattr(tty.os,'read',cancelar)
        else:
            monkeypatch.setattr(tty.time,'monotonic',lambda:10)
            monkeypatch.setattr(tty.select,'select',lambda *a:([],[],[]))
        with pytest.raises((tty.AutorizacaoRecusada,KeyboardInterrupt)):
            tty._linha(ocultar=True,inicio=10 if caso=='timeout' else None)
        assert termios.tcgetattr(slave)==antes
    finally:entrada.close();os.close(master);os.close(slave)


@pytest.mark.parametrize('scheme,tls,routing',[
 ('bolt','sem-TLS','direto'),('bolt+s','certificado-confiavel','direto'),
 ('bolt+ssc','certificado-autossinado','direto'),('neo4j','sem-TLS','routing-do-driver'),
 ('neo4j+s','certificado-confiavel','routing-do-driver'),('neo4j+ssc','certificado-autossinado','routing-do-driver')])
def test_esquema_preservado_e_resumo_sem_rede(contexto,scheme,tls,routing):
    contexto[0]['ambiente']['NEO4J_LEITURA_URI']=scheme+'://sintetico.invalid:8888'
    rodar(contexto)
    assert tls in contexto[3].getvalue() and routing in contexto[3].getvalue() and '8888' in contexto[3].getvalue()


def test_cli_real_sem_fonte_recusa_antes_mecanismo(contexto,monkeypatch,capsys):
    from src.normative_cluster import __main__ as cli
    def proibido(**kw):pytest.fail('CLI acionou consentimento')
    monkeypatch.setattr(tty,'exportar_interativo',proibido)
    assert cli.main(['exportar','--fonte','real','--exec-id','fixture'])==1
    assert capsys.readouterr().out==''


def test_fluxo_completo_pty_ficticio(tmp_path):
    import os,pty,subprocess,sys,select,re,time
    from pathlib import Path
    script=tmp_path/'prova.py'
    script.write_text('''from pathlib import Path
import sys
from src.normative_cluster.autorizacao_tty import exportar_interativo
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
class Driver(FakeDriver):
 def close(self): pass
dados={'NEO4J_LEITURA_URI':'bolt://fixture.invalid:7687','NEO4J_LEITURA_DATABASE':'fixture','NEO4J_LEITURA_USER':'legia_leitura','NEO4J_LEITURA_PASSWORD':'senha-ficticia-PTY-123'}
p=exportar_interativo(raiz=Path(sys.argv[1]),exec_id='pty-fixture',modalidade='ambiente',ambiente=dados,fabrica_driver=lambda cfg:Driver(gerar_grafo_sintetico()))
print('ENTREGA_FICTICIA_OK')
''')
    master,slave=pty.openpty()
    repo=Path(__file__).resolve().parents[1]
    comando=[sys.executable,'-c','import runpy,sys;sys.path.insert(0,sys.argv.pop(1));script=sys.argv.pop(1);sys.argv[0]=script;runpy.run_path(script,run_name="__main__")',str(repo),str(script),str(tmp_path/'saidas')]
    proc=subprocess.Popen(comando,stdin=slave,stderr=slave,stdout=subprocess.PIPE)
    transcrito=b''
    def ate(padrao):
        nonlocal transcrito
        prazo=time.monotonic()+15
        while not re.search(padrao,transcrito):
            restante=prazo-time.monotonic();assert restante>0,transcrito
            assert select.select([master],[],[],restante)[0]
            transcrito+=os.read(master,8192)
        return re.search(padrao,transcrito)
    try:
        ate(b'Digite LER FONTE: ')
        assert not (tmp_path/'saidas').exists()
        os.write(master,b'LER FONTE\n')
        match=ate(rb'Digite CONFIRMAR ([0-9a-f]{32})')
        assert not (tmp_path/'saidas').exists()
        os.write(master,b'CONFIRMAR '+match.group(1)+b'\n')
        out,_=proc.communicate(timeout=20)
        assert proc.returncode==0 and out==b'ENTREGA_FICTICIA_OK\n'
        assert b'senha-ficticia-PTY-123' not in transcrito and b'bolt://' not in transcrito
        assert (tmp_path/'saidas'/'normative-cluster-comparison'/'pty-fixture'/'manifest.json').is_file()
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
        os.close(master);os.close(slave)


def test_ttys_diferentes_recusam_sem_fonte(contexto,monkeypatch):
    monkeypatch.setattr(tty,'_mesmo_terminal',lambda *a:False)
    def proibido(**kw):pytest.fail('leu fonte')
    monkeypatch.setattr(tty,'carregar_configuracao',proibido)
    with pytest.raises(tty.AutorizacaoRecusada):rodar(contexto)
    assert not contexto[1]


def test_mecanismo_integrado_close_primario(contexto,monkeypatch):
    from src.normative_cluster.exportacao_operacional import _exportar_configuracao
    from src.normative_cluster import exportacao_operacional as op
    monkeypatch.setattr(tty,'_exportar_configuracao',_exportar_configuracao)
    class Driver:
        fechado=False
        def close(self):self.fechado=True;raise RuntimeError('privado-close')
    d=Driver()
    def falhar(*a,**kw):raise RuntimeError('privado-exportacao')
    monkeypatch.setattr(op,'exportar_retrato',falhar)
    with pytest.raises(op.ExportacaoOperacionalRecusada) as e:rodar(contexto,fabrica_driver=lambda cfg:d)
    assert d.fechado and e.value.categoria=='exportacao' and e.value.falha_fechamento
    assert 'privado' not in str(e.value)


@pytest.mark.parametrize('caso',['regressao_enter','normal','expira_enter','regressao_select'])
def test_regressao_espera_enter_nao_reseta_relogio(tmp_path,monkeypatch,caso):
    # _linha real; apenas transporte de bytes/termios/relogio sao ficticios.
    entrada,saida=Canal(),Canal();estado={'agora':100.0,'enter':False};fabricas=[]
    bytes_entrada=iter(b'LER FONTE\nCONFIRMAR '+NONCE.encode()+b'\n')
    lidos=[]
    def read(fd,n):
        b=bytes([next(bytes_entrada)]);lidos.append(b)
        if len(lidos)>len(b'LER FONTE\n'):
            estado['agora']=150.0
            if b==b'\n':estado['enter']=True
        return b
    def clock():
        if estado['enter']:return 151.0 if caso=='normal' else 400.0 if caso=='expira_enter' else 120.0
        return estado['agora']
    monkeypatch.setattr(tty,'_canais',lambda:(entrada,saida))
    monkeypatch.setattr(tty,'_mesmo_terminal',lambda *a:True)
    monkeypatch.setattr(tty.termios,'tcgetattr',lambda fd:[0,0,0,8,0,0,[]])
    monkeypatch.setattr(tty.termios,'tcsetattr',lambda *a:None)
    monkeypatch.setattr(tty.os,'read',read)
    def selecionar(*a):
        if caso=='regressao_select' and estado['agora']==150.0:estado['agora']=120.0
        return ([999],[],[])
    monkeypatch.setattr(tty.select,'select',selecionar)
    monkeypatch.setattr(tty.time,'monotonic',clock)
    monkeypatch.setattr(tty.secrets,'token_hex',lambda n:NONCE)
    def executar(cfg,**kw):return kw['fabrica_driver'](cfg)
    monkeypatch.setattr(tty,'_exportar_configuracao',executar)
    def executar_prova():
        return tty.exportar_interativo(raiz=tmp_path/'saida',exec_id='fixture',modalidade='ambiente',
            ambiente=ambiente_leitura_de_teste(),fabrica_driver=lambda cfg:fabricas.append(cfg))
    if caso=='normal':
        executar_prova()
        assert len(fabricas)==1
    else:
        with pytest.raises(tty.AutorizacaoRecusada):executar_prova()
        assert not fabricas
