"""CLI real protegida exercitada SOMENTE com PTY e driver falso."""
import json
import os
from pathlib import Path
import pty
import re
import select
import subprocess
import sys
import time

import pytest


@pytest.mark.parametrize('caso',['ok','gate1','gate2','arquivo','timeout','regras','destino','fabrica','close','poscoleta'])
def test_cli_pty_ficticia(tmp_path,caso):
    repo=Path(__file__).resolve().parents[1]
    fonte=tmp_path/'privado';fonte.mkdir(mode=0o700)
    arquivo=fonte/'fonte.json'
    dados={'NEO4J_LEITURA_URI':'bolt://fixture.invalid:7687','NEO4J_LEITURA_DATABASE':'fixture','NEO4J_LEITURA_USER':'legia_leitura','NEO4J_LEITURA_PASSWORD':'ficticia-cli-PTY-998877'}
    arquivo.write_text(json.dumps(dados));arquivo.chmod(0o600)
    script=tmp_path/'prova.py'
    script.write_text('''import sys,json
from pathlib import Path
from src.normative_cluster import __main__ as cli, acesso, autorizacao_tty as tty, exportacao_operacional as op, exportacao
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
marker=Path(sys.argv[2]);caso=sys.argv[4]
class Driver(FakeDriver):
 def close(self):
  marker.with_suffix('.closed').write_text('fechado')
  if caso=='close':raise RuntimeError('ficticia-cli-PTY-998877 /path-privado')
def fabrica(cfg):
 marker.write_text('fabrica')
 if caso=='fabrica':raise RuntimeError('ficticia-cli-PTY-998877 /path-privado')
 return Driver(gerar_grafo_sintetico())
acesso.criar_driver_leitura=fabrica
if caso=='arquivo':
 def proibido(self,chave):raise AssertionError('ambiente nao selecionado')
 tty._AmbienteProcessualDeliberado.__getitem__=proibido
original=tty._linha
def ler(**kw):
 resposta=original(**kw)
 if kw.get('inicio') is not None:
  if caso=='timeout':kw['inicio'].inicio-=300
  elif caso=='regras':tty.bloco_congelamento=lambda:{'regras':{'versao':'alterada'}}
  elif caso=='destino':
   Path(sys.argv[1]).mkdir();Path(sys.argv[1]).chmod(0o755)
 return resposta
tty._linha=ler
if caso=='poscoleta':
 def falhar(*a,**kw):raise RuntimeError('ficticia-cli-PTY-998877 /path-privado')
 exportacao.montar_registros=falhar
args=['exportar','--fonte','real','--exec-id','fixture','--raiz',sys.argv[1],'--json',sys.argv[3]]
raise SystemExit(cli.main(args))
''')
    ambiente={'PATH':'/usr/bin:/bin','HOME':str(tmp_path),'TMPDIR':str(tmp_path),'PYTHONDONTWRITEBYTECODE':'1','OPENBLAS_NUM_THREADS':'1',**dados}
    master,slave=pty.openpty();marker=tmp_path/'driver.marker'
    cmd=[sys.executable,'-c','import runpy,sys;sys.path.insert(0,sys.argv.pop(1));p=sys.argv.pop(1);sys.argv[0]=p;runpy.run_path(p,run_name="__main__")',str(repo),str(script),str(tmp_path/'saida'),str(marker),'--credencial-arquivo' if caso=='arquivo' else '--credencial-ambiente',caso]
    proc=subprocess.Popen(cmd,stdin=slave,stderr=slave,stdout=subprocess.PIPE,env=ambiente)
    texto=b''
    def ate(padrao):
        nonlocal texto
        prazo=time.monotonic()+10
        while not re.search(padrao,texto):
            if proc.poll() is not None:pytest.fail('CLI terminou antes do prompt: '+repr(texto))
            restante=prazo-time.monotonic();assert restante>0
            assert select.select([master],[],[],min(restante,1))[0] or proc.poll() is None
            if select.select([master],[],[],0)[0]:texto+=os.read(master,8192)
        return re.search(padrao,texto)
    try:
        if caso=='arquivo':
            ate(b'Caminho da fonte');os.write(master,str(arquivo).encode()+b'\n')
        ate(b'Digite LER FONTE: ');assert not marker.exists()
        os.write(master,b'NAO\n' if caso=='gate1' else b'LER FONTE\n')
        if caso!='gate1':
            m=ate(rb'Digite CONFIRMAR ([a-f0-9]{32})');assert not marker.exists()
            os.write(master,b'NAO\n' if caso=='gate2' else b'CONFIRMAR '+m.group(1)+b'\n')
        out,_=proc.communicate(timeout=15)
        if caso in ('ok','arquivo'):
            assert proc.returncode==0
            assert json.loads(out)['ambiente']=='origem' and marker.exists() and marker.with_suffix('.closed').exists()
        elif caso in ('fabrica','close','poscoleta'):
            assert proc.returncode==(8 if caso=='fabrica' else 1) and out==b'' and marker.exists()
            if caso!='fabrica':assert marker.with_suffix('.closed').exists()
            for p in (tmp_path/'saida').rglob('manifest.json'):
                assert b'/path-privado' not in p.read_bytes() and dados['NEO4J_LEITURA_PASSWORD'].encode() not in p.read_bytes()
        else:assert proc.returncode==(6 if caso=='destino' else 1) and out==b'' and not marker.exists()
        assert dados['NEO4J_LEITURA_PASSWORD'].encode() not in texto and b'bolt://' not in texto
        assert str(arquivo).encode() not in texto
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
        os.close(master);os.close(slave)


def test_cli_non_tty_sem_driver(tmp_path,monkeypatch,capsys):
    from src.normative_cluster import __main__ as cli,acesso
    def proibido(*a,**kw):pytest.fail('driver chamado')
    monkeypatch.setattr(acesso,'criar_driver_leitura',proibido)
    assert cli.main(['exportar','--fonte','real','--credencial-ambiente','--exec-id','fixture','--raiz',str(tmp_path/'s')])==1
    assert capsys.readouterr().out==''


@pytest.mark.parametrize('flags',[[],['--credencial-ambiente','--credencial-arquivo'],
 ['--credencial-arquivo','/path-nao-aceito'],['--yes'],['--credencial-ambiente','--auditoria']])
def test_opcoes_invalidas_sem_fonte_ou_sdk(tmp_path,monkeypatch,capsys,flags):
    from src.normative_cluster import __main__ as cli,acesso,autorizacao_tty as tty
    def proibido(*a,**kw):pytest.fail('fonte/SDK acionado')
    monkeypatch.setattr(acesso,'criar_driver_leitura',proibido)
    monkeypatch.setattr(tty,'carregar_configuracao',proibido)
    assert cli.main(['exportar','--fonte','real','--exec-id','fixture','--raiz',str(tmp_path/'s'),*flags])==1
    assert capsys.readouterr().out==''


def test_non_tty_nao_consulta_ambiente(tmp_path,monkeypatch,capsys):
    from src.normative_cluster import __main__ as cli,autorizacao_tty as tty
    def proibido(self,chave):pytest.fail('host environment consulted')
    monkeypatch.setattr(tty._AmbienteProcessualDeliberado,'__getitem__',proibido)
    assert cli.main(['exportar','--fonte','real','--exec-id','fixture','--credencial-ambiente','--raiz',str(tmp_path/'s')])==1
    assert capsys.readouterr().out==''


@pytest.mark.parametrize('extra',[
 ['--credencial-arquivo','/fonte-privada-991'],
 ['--credencial-arquivo=/fonte-privada-991'],
 ['--opcao-privada-991'],
 ['--semente','neo4j://usuario:valor-privado-991@fixture.invalid'],
 ['--agora','/fonte-privada-991'],
 ['--fonte','valor-privado-991'],
])
@pytest.mark.parametrize('fonte',['real','sintetica'])
def test_erros_exportar_nao_ecoam_tokens(tmp_path,monkeypatch,capsys,extra,fonte):
    from src.normative_cluster import __main__ as cli,acesso,autorizacao_tty as tty
    def proibido(*a,**kw):pytest.fail('fonte ou SDK consultado')
    monkeypatch.setattr(acesso,'criar_driver_leitura',proibido)
    monkeypatch.setattr(tty,'carregar_configuracao',proibido)
    codigo=cli.main(['exportar','--fonte',fonte,'--exec-id','fixture',
                     '--raiz',str(tmp_path/'saida'),*extra])
    captura=capsys.readouterr()
    assert codigo==1 and captura.out==''
    assert '991' not in captura.err and 'neo4j://' not in captura.err
    assert not (tmp_path/'saida').exists()


def test_help_exportar_continua_disponivel(capsys):
    from src.normative_cluster import __main__ as cli
    assert cli.main(['exportar','--help'])==0
    captura=capsys.readouterr()
    assert '--credencial-arquivo' in captura.out and captura.err==''


def test_exec_id_invalido_real_nao_expoe_token(monkeypatch,capsys,tmp_path):
    from src.normative_cluster import __main__ as cli,acesso,autorizacao_tty as tty
    def proibido(*a,**kw):pytest.fail('fonte/SDK consultado')
    monkeypatch.setattr(acesso,'criar_driver_leitura',proibido)
    monkeypatch.setattr(tty,'carregar_configuracao',proibido)
    assert cli.main(['exportar','--fonte','real','--credencial-ambiente','--exec-id','/privado-991\x1b[2J','--raiz',str(tmp_path/'s')])==1
    captura=capsys.readouterr()
    assert captura.out=='' and '991' not in captura.err and '\x1b' not in captura.err
