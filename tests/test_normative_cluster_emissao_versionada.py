"""Mecanismo versionado em fixtures: nunca grava copia v2 real."""
import hashlib
from pathlib import Path

import pytest

from src.normative_cluster import emissao_versionada as ev
from src.normative_cluster import congelamento as cg

CAMINHO = 'openspec/changes/study-normative-text-communities/regras.md'


@pytest.fixture(autouse=True)
def referencia_inativa_da_fixture(monkeypatch):
    # Testar o mecanismo pre-ativacao sem alterar as referencias reais no disco.
    for nome in cg.CAMPOS_ATIVACAO_V2:
        monkeypatch.delattr(cg, nome, raising=False)


@pytest.fixture
def contexto(tmp_path, monkeypatch):
    # Bytes documentais publicos retidos; nomes/identidades da fixture sao independentes.
    vivo_atual = Path(CAMINHO).read_bytes()
    inicio_registro = vivo_atual.index(b'**Registro da sele')
    fim_registro = vivo_atual.index(b'**Registro da emiss', inicio_registro)
    registro = vivo_atual[inicio_registro:fim_registro]
    x = (Path(cg.__file__).parent/'congelado'/'regras_v2.md').read_bytes()
    inicio = x.index(b'## 13. Fora do primeiro marco')
    ident = ev.IdentidadeX('a'*40, CAMINHO,
        hashlib.sha1(b'blob '+str(len(x)).encode()+b'\0'+x).hexdigest(), hashlib.sha256(x).hexdigest())
    registro = registro.replace(b'fd4c3da1d6f226a0bb626c97c63e6e511333a4fb', ident.commit.encode())
    vivo = x[:inicio]+registro+x[inicio:]
    origem=tmp_path/'X.md';origem.write_bytes(x)
    destino=tmp_path/'congelado'/'regras_v2.md';destino.parent.mkdir()
    monkeypatch.setattr(ev,'_destino',lambda:destino)
    return origem,ident,vivo,hashlib.sha256(vivo).hexdigest(),destino


def rodar(c):return ev.materializar_versionada(*c[:4])


def test_sucesso_inativo_sem_git_e_preparacao_sem_ativar(contexto,monkeypatch):
    import subprocess
    def proibido(*a,**kw):pytest.fail('Git/processo em runtime')
    monkeypatch.setattr(subprocess,'Popen',proibido)
    recibo=rodar(contexto)
    assert not recibo.ativa and contexto[4].read_bytes()==contexto[0].read_bytes()
    meta=ev.preparar_ativacao(recibo,contexto[2],contexto[3], '2026-11-17T20:00:00Z')
    assert meta['sha256']==contexto[1].sha256 and meta['versao']=='v2'
    assert meta['emitida_em_utc']=='2026-11-17T20:00:00Z'
    assert not hasattr(cg,'REGRAS_V2_SHA256')


@pytest.mark.parametrize('caso',['hash','blob','commit','caminho','registro_hash','registro_id','fora_secao','duplicado','resultado','data','executor','tfidf','d6','limites','registro_ausente'])
def test_recusas_antes_copy(contexto,caso):
    from dataclasses import replace
    origem,ident,vivo,digest,destino=contexto
    if caso=='hash':ident=replace(ident,sha256='0'*64)
    elif caso=='blob':ident=replace(ident,blob='0'*40)
    elif caso=='commit':ident=replace(ident,commit='curto')
    elif caso=='caminho':ident=replace(ident,caminho='outro.md')
    elif caso=='registro_hash':digest='0'*64
    else:
        if caso=='registro_id':vivo=vivo.replace(b'- Commit X: `'+ident.commit.encode(),b'- Commit X: `'+b'b'*40)
        elif caso=='fora_secao':
            a=vivo.index(b'**Registro da sele');b=vivo.index(b'## 13.',a);bloco=vivo[a:b];vivo=vivo[:a]+vivo[b:]+bloco
        elif caso=='duplicado':vivo=vivo.replace(b'| D1 | `U_cmp`',b'| D2 | `U_cmp`')
        elif caso=='resultado':vivo=vivo.replace(b'conforme, mesmo resultado |',b'divergente |',1)
        elif caso=='data':vivo=vivo.replace(b'2026-11-17T19:14:51Z',b'2026-11-17T20:14:51Z')
        elif caso=='executor':vivo=vivo.replace(b'Executor: implementa',b'Outro: implementa')
        elif caso=='tfidf':vivo=vivo.replace(b'N=0 implica nenhum ajuste;',b'N=0 diferente;')
        elif caso=='d6':vivo=vivo.replace('D6 opção 3, registrada separadamente em X'.encode(),b'D6 outro')
        elif caso=='limites':vivo=vivo.replace('não libera D6/DI/AV/D10'.encode(),b'libera tudo')
        else:vivo=origem.read_bytes()
        digest=hashlib.sha256(vivo).hexdigest()
    with pytest.raises(ev.EmissaoVersionadaRecusada):ev.materializar_versionada(origem,ident,vivo,digest)
    assert not destino.exists()


@pytest.mark.parametrize('tipo',['arquivo','link','pai_link'])
def test_preexistentes_preservados(contexto,tmp_path,tipo):
    destino=contexto[4]
    if tipo=='arquivo':destino.write_bytes(b'sentinela')
    elif tipo=='link':destino.symlink_to(contexto[0])
    else:
        destino.parent.rmdir();destino.parent.symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises(ev.EmissaoVersionadaRecusada):rodar(contexto)
    if tipo=='arquivo':assert destino.read_bytes()==b'sentinela'
    if tipo=='link':assert destino.is_symlink()


@pytest.mark.parametrize('etapa',['write','read','close','lexico'])
def test_falha_remove_so_copia_criada(contexto,monkeypatch,etapa):
    import os
    if etapa=='lexico':
        def falhar(*a,**kw):raise ValueError('fixture')
        monkeypatch.setattr(ev,'bloco_lexico',falhar)
    elif etapa=='read':
        original=ev._ler_fd;chamadas=[]
        def ler(fd):
            chamadas.append(fd)
            return original(fd)+(b'alterado' if len(chamadas)==2 else b'')
        monkeypatch.setattr(ev,'_ler_fd',ler)
    else:
        original=getattr(os,etapa if etapa!='write' else 'write')
        def erro(*a):
            if etapa=='close':original(*a)
            raise OSError('fixture')
        monkeypatch.setattr(os,etapa,erro)
    with pytest.raises(ev.EmissaoVersionadaRecusada):rodar(contexto)
    assert not contexto[4].exists()


def test_recibo_adulterado_ou_copia_alterada_recusa(contexto):
    from dataclasses import replace
    r=rodar(contexto)
    with pytest.raises(ev.EmissaoVersionadaRecusada):
        ev.preparar_ativacao(replace(r,sha256_copia='0'*64),contexto[2],contexto[3],'2026-11-17T20:00:00Z')
    contexto[4].write_bytes(b'alterado')
    with pytest.raises(ev.EmissaoVersionadaRecusada):
        ev.preparar_ativacao(r,contexto[2],contexto[3],'2026-11-17T20:00:00Z')


def refazer_identidade(contexto, transformar):
    from dataclasses import replace
    origem,ident,vivo,_,destino=contexto
    antes=origem.read_bytes();depois=transformar(antes)
    nova=replace(ident,sha256=hashlib.sha256(depois).hexdigest(),
        blob=hashlib.sha1(b'blob '+str(len(depois)).encode()+b'\0'+depois).hexdigest())
    inicio=vivo.index(ev.INICIO_REGISTRO.encode());fim=vivo.index(b'## 13.',inicio)
    bloco=vivo[inicio:fim].replace(ident.sha256.encode(),nova.sha256.encode()).replace(ident.blob.encode(),nova.blob.encode())
    # X cresce/encolhe somente fora do registro externo.
    pos=depois.index(b'## 13.')
    novo_vivo=depois[:pos]+bloco+depois[pos:]
    origem.write_bytes(depois)
    return origem,nova,novo_vivo,hashlib.sha256(novo_vivo).hexdigest(),destino


@pytest.mark.parametrize('chave',['0.1','(i)','(ii)','D12'])
def test_condicoes_x_recusadas(contexto,chave):
    def mudar(dados):
        linhas=[l for l in dados.splitlines() if l.startswith(('| **'+chave+'** |').encode()) or l.startswith(('| '+chave+' |').encode())]
        linha=next(l for l in linhas if b'**executado**' in l) if chave in ('(i)','(ii)') else linhas[0]
        alvo=b'fechada' if chave=='0.1' else b'DECIDIDA' if chave=='D12' else b'executado'
        return dados.replace(linha,linha.replace(alvo,b'pendente'))
    c=refazer_identidade(contexto,mudar)
    with pytest.raises(ev.EmissaoVersionadaRecusada):rodar(c)
    assert not c[4].exists()


def test_identidade_antes_condicoes_registro(contexto,monkeypatch):
    from dataclasses import replace
    def proibido(*a):pytest.fail('condicoes antes identidade')
    monkeypatch.setattr(ev,'validar_condicoes',proibido)
    with pytest.raises(ev.EmissaoVersionadaRecusada,match='hash_x'):
        ev.materializar_versionada(contexto[0],replace(contexto[1],sha256='0'*64),contexto[2],contexto[3])


def test_nao_aceita_parametros_bypass(contexto):
    for nome in ('destino','conferir','validar','verificar'):
        with pytest.raises(TypeError):ev.materializar_versionada(*contexto[:4],**{nome:lambda *a:None})


def test_rollback_nao_apaga_substituto(contexto,monkeypatch):
    def trocar(*a,**kw):
        destino=contexto[4];outro=destino.with_name('substituto');outro.write_bytes(b'sentinela');outro.replace(destino)
        raise ValueError('falha fixture')
    monkeypatch.setattr(ev,'bloco_lexico',trocar)
    with pytest.raises(ev.EmissaoVersionadaRecusada) as e:rodar(contexto)
    assert contexto[4].read_bytes()==b'sentinela'
    assert any('residuo' in n for n in e.value.__notes__)


def test_copy_existente_com_referencia_ativa_nao_remove(contexto,monkeypatch):
    contexto[4].write_bytes(b'sentinela')
    monkeypatch.setattr(cg,'REGRAS_V2_SHA256','0'*64,raising=False)
    with pytest.raises(ev.EmissaoVersionadaRecusada,match='ja_referenciada'):rodar(contexto)
    assert contexto[4].read_bytes()==b'sentinela'


def test_preparar_nao_aceita_objeto_falso_e_revalida_registro(contexto):
    with pytest.raises(ev.EmissaoVersionadaRecusada):ev.preparar_ativacao(object(),contexto[2],contexto[3],'2026-11-17T20:00:00Z')
    r=rodar(contexto)
    with pytest.raises(ev.EmissaoVersionadaRecusada,match='registro_hash'):
        ev.preparar_ativacao(r,contexto[2]+b'x',contexto[3],'2026-11-17T20:00:00Z')
    with pytest.raises(ev.EmissaoVersionadaRecusada,match='data'):
        ev.preparar_ativacao(r,contexto[2],contexto[3],'2026-11-17T18:00:00Z')


def test_lexico_divergente_real_limpa(contexto,monkeypatch):
    import json
    lexico=json.loads(cg.ler_lexico());lexico['verbos'][0]['formas'].append('fixture_incompativel')
    monkeypatch.setattr(cg,'ler_lexico',lambda:json.dumps(lexico).encode())
    with pytest.raises(ev.EmissaoVersionadaRecusada):rodar(contexto)
    assert not contexto[4].exists()


def test_registro_utf8_e_hash_ausente_recusados(contexto):
    for vivo,digest in ((b'\xff',hashlib.sha256(b'\xff').hexdigest()),(contexto[2],None)):
        with pytest.raises(ev.EmissaoVersionadaRecusada):ev.materializar_versionada(contexto[0],contexto[1],vivo,digest)
    assert not contexto[4].exists()


def test_erro_limpeza_preserva_primario_e_sentinela(contexto,monkeypatch):
    import os
    def falhar(*a,**kw):raise ValueError('primario-fixture')
    monkeypatch.setattr(ev,'bloco_lexico',falhar)
    unlink=Path.unlink
    def negar(p,*a,**kw):
        if p==contexto[4]:raise OSError('limpeza-fixture')
        return unlink(p,*a,**kw)
    monkeypatch.setattr(Path,'unlink',negar)
    with pytest.raises(ev.EmissaoVersionadaRecusada) as erro:rodar(contexto)
    assert isinstance(erro.value.__cause__,ValueError)
    assert contexto[4].read_bytes()==contexto[0].read_bytes()
    assert any('residuo' in n for n in erro.value.__notes__)


def test_data_ativacao_invalida_e_recibo_bool_recusados(contexto):
    from dataclasses import replace
    r=rodar(contexto)
    for data in ('2026-02-30T00:00:00Z','2026-11-17T20:00:00+00:00',None):
        with pytest.raises(ev.EmissaoVersionadaRecusada):ev.preparar_ativacao(r,contexto[2],contexto[3],data)
    with pytest.raises(ev.EmissaoVersionadaRecusada):
        ev.preparar_ativacao(replace(r,inode=(True,r.inode[1])),contexto[2],contexto[3],'2026-11-17T20:00:00Z')


@pytest.mark.parametrize('fase',['fstat','close','releitura','write_parcial'])
def test_falha_apos_criar_sem_residuo(contexto,monkeypatch,fase):
    import os
    abrir,fechar,inspecionar,escrever=os.open,os.close,os.fstat,os.write
    alvo=[];falhou=[];vivos=set()
    def open_spy(nome,flags,*a,**kw):
        fd=abrir(nome,flags,*a,**kw);vivos.add(fd)
        if flags & os.O_CREAT:alvo.append(fd)
        return fd
    def close_spy(fd):
        fechar(fd);vivos.discard(fd)
        if fase=='close' and fd in alvo and not falhou:
            falhou.append(True);raise OSError('close fixture')
    def fstat_spy(fd):
        if fase=='fstat' and fd in alvo and not falhou:
            falhou.append(True);raise OSError('fstat fixture')
        return inspecionar(fd)
    def write_spy(fd,dados):
        if fase=='write_parcial' and fd in alvo:
            escrever(fd,dados[:5]);raise OSError('write fixture')
        return escrever(fd,dados)
    ler=ev._ler_fd
    def read_spy(fd):
        if fase=='releitura' and fd in alvo:raise OSError('read fixture')
        return ler(fd)
    for n,fn in [('open',open_spy),('close',close_spy),('fstat',fstat_spy),('write',write_spy)]:monkeypatch.setattr(os,n,fn)
    monkeypatch.setattr(ev,'_ler_fd',read_spy)
    with pytest.raises(ev.EmissaoVersionadaRecusada):rodar(contexto)
    assert alvo and not vivos and not contexto[4].exists()
