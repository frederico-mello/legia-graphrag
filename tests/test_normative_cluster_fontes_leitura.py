"""Fontes D6: somente valores ficticios; sem ambiente host, driver ou rede."""
import json
from collections.abc import Mapping

import pytest

from src.normative_cluster import fontes_leitura as fontes


DADOS = {
    'NEO4J_LEITURA_URI': 'neo4j://fixture.invalid:7687',
    'NEO4J_LEITURA_USER': 'legia_leitura',
    'NEO4J_LEITURA_PASSWORD': '  segredo-ficticio-preservar  ',
    'NEO4J_LEITURA_DATABASE': 'fixture',
}


class NaoConsultar(Mapping):
    def __getitem__(self, chave):
        pytest.fail('fonte nao selecionada consultada')

    def __iter__(self):
        pytest.fail('fonte nao selecionada enumerada')

    def __len__(self):
        pytest.fail('fonte nao selecionada medida')


@pytest.mark.parametrize('ambiente,arquivo', [(False,None),(True,'/nao-abrir/segredo'),(1,None)])
def test_selecao_ausente_ambigua_ou_tipo_recusa_sem_consultar(ambiente,arquivo):
    with pytest.raises(fontes.FonteLeituraRecusada) as erro:
        fontes.selecionar_fonte(usar_ambiente=ambiente, caminho_arquivo=arquivo, ambiente=NaoConsultar())
    assert str(erro.value) == 'fonte_leitura:selecao'


def test_ambiente_deliberado_copia_somente_chaves_de_leitura():
    class Restrito(dict):
        def __iter__(self):
            pytest.fail('enumeracao ambiente inteiro')
    dados = Restrito(DADOS, NEO4J_PASSWORD='nao-consumir')
    assert fontes.selecionar_fonte(usar_ambiente=True,caminho_arquivo=None,ambiente=dados) == 'ambiente'
    copia = fontes.copiar_ambiente(dados)
    assert copia == DADOS and copia is not dados
    assert copia['NEO4J_LEITURA_PASSWORD'] == DADOS['NEO4J_LEITURA_PASSWORD']


def test_arquivo_deliberado_nao_consulta_ambiente():
    assert fontes.selecionar_fonte(usar_ambiente=False,caminho_arquivo='/fixture/credencial.json',
                                  ambiente=NaoConsultar()) == 'arquivo'


@pytest.mark.parametrize('alteracao', ['ausente','vazio','numero','extra'])
def test_mapping_incompleto_sem_fallback(alteracao):
    dados = dict(DADOS)
    if alteracao == 'ausente': del dados['NEO4J_LEITURA_PASSWORD']
    elif alteracao == 'vazio': dados['NEO4J_LEITURA_PASSWORD']=''
    elif alteracao == 'numero': dados['NEO4J_LEITURA_PASSWORD']=123
    else: dados['NEO4J_PASSWORD']='nao-consumir'
    if alteracao == 'extra':
        assert fontes.copiar_ambiente(dados) == DADOS
    else:
        with pytest.raises(fontes.FonteLeituraRecusada): fontes.copiar_ambiente(dados)


def test_json_preserva_valores_sem_interpolar():
    dados = dict(DADOS, NEO4J_LEITURA_PASSWORD=' ${NAO_EXPANDIR}  ')
    assert fontes.analisar_arquivo(json.dumps(dados).encode()) == dados


@pytest.mark.parametrize('dados', [b'\xff',b'[]',b'null',b'{}',b'{',
    b'{"NEO4J_LEITURA_URI":"a","NEO4J_LEITURA_URI":"b"}',
    json.dumps(dict(DADOS, extra='recusar')).encode(),
    json.dumps(dict(DADOS, NEO4J_LEITURA_PASSWORD=None)).encode(),
    json.dumps(dict(DADOS, NEO4J_LEITURA_PASSWORD=True)).encode(),
    json.dumps(dict(DADOS, NEO4J_LEITURA_PASSWORD='')).encode(),
    json.dumps(dict(DADOS, NEO4J_LEITURA_PASSWORD=float('nan'))).encode(),
    b' '*65537])
def test_json_invalido_sanitizado(dados):
    with pytest.raises(fontes.FonteLeituraRecusada) as erro: fontes.analisar_arquivo(dados)
    assert str(erro.value) in ('fonte_leitura:formato','fonte_leitura:tamanho')
    assert erro.value.__cause__ is None


def test_limite_json_exato():
    dados=json.dumps(DADOS).encode()
    assert fontes.analisar_arquivo(dados+b' '*(65536-len(dados))) == DADOS


def test_compatibilidade_api_mapping_sem_driver():
    from src.normative_cluster.acesso import configuracao_a_partir_do_ambiente
    cfg=configuracao_a_partir_do_ambiente(fontes.analisar_arquivo(json.dumps(DADOS).encode()))
    assert cfg.senha == DADOS['NEO4J_LEITURA_PASSWORD']
    assert 'segredo' not in repr(cfg)


def arquivo_ficticio(tmp_path):
    pasta=tmp_path/'privado';pasta.mkdir(mode=0o700)
    arquivo=pasta/'fixture.json';arquivo.write_text(json.dumps(DADOS));arquivo.chmod(0o600)
    return arquivo


def test_carregar_arquivo_sem_consultar_ambiente_ou_driver(tmp_path,monkeypatch):
    from src.normative_cluster import acesso
    def proibido(*a,**kw):pytest.fail('driver proibido')
    monkeypatch.setattr(acesso,'criar_driver_leitura',proibido)
    arquivo=arquivo_ficticio(tmp_path)
    antes=arquivo.read_bytes()
    cfg=fontes.carregar_configuracao(usar_ambiente=False,caminho_arquivo=arquivo,ambiente=NaoConsultar())
    assert cfg.senha==DADOS['NEO4J_LEITURA_PASSWORD'] and arquivo.read_bytes()==antes
    assert fontes.carregar_configuracao(usar_ambiente=True,ambiente=DADOS).banco=='fixture'


@pytest.mark.parametrize('modo',[0o644,0o400,0o660])
def test_permissao_arquivo_antes_conteudo(tmp_path,monkeypatch,modo):
    arquivo=arquivo_ficticio(tmp_path);arquivo.chmod(modo)
    def proibido(*a):pytest.fail('conteudo lido antes protecao')
    monkeypatch.setattr(fontes.os,'read',proibido)
    with pytest.raises(fontes.FonteLeituraRecusada):fontes.ler_arquivo(arquivo)


@pytest.mark.parametrize('caso',['pai','link','pendente','fifo','diretorio','relativo','traversal','owner'])
def test_caminhos_recusados_antes_conteudo(tmp_path,monkeypatch,caso):
    import os
    arquivo=arquivo_ficticio(tmp_path)
    if caso=='pai':arquivo.parent.chmod(0o755)
    elif caso=='link':
        link=arquivo.parent/'link';link.symlink_to(arquivo);arquivo=link
    elif caso=='pendente':
        arquivo=arquivo.parent/'link';arquivo.symlink_to('ausente')
    elif caso=='fifo':
        arquivo=arquivo.parent/'fifo';os.mkfifo(arquivo,0o600)
    elif caso=='diretorio':arquivo=arquivo.parent
    elif caso=='relativo':arquivo='relativo.json'
    elif caso=='traversal':arquivo=str(arquivo.parent)+'/../privado/fixture.json'
    else:monkeypatch.setattr(fontes.os,'geteuid',lambda: -1)
    def proibido(*a):pytest.fail('conteudo lido')
    monkeypatch.setattr(fontes.os,'read',proibido)
    with pytest.raises(fontes.FonteLeituraRecusada):fontes.ler_arquivo(arquivo)


@pytest.mark.parametrize('tipo',['normal','gitfile','nested','pendente','interior','bare','packed'])
def test_git_visivel_recusado_sem_conteudo(tmp_path,monkeypatch,tipo):
    arquivo=arquivo_ficticio(tmp_path)
    raiz=tmp_path
    if tipo=='normal':(raiz/'.git').mkdir()
    elif tipo=='gitfile':(raiz/'.git').write_text('gitdir: /nao-consultar')
    elif tipo=='nested':(arquivo.parent/'.git').mkdir()
    elif tipo=='pendente':(raiz/'.git').symlink_to('ausente')
    elif tipo=='interior':
        pasta=raiz/'.git';pasta.mkdir(mode=0o700);arquivo=pasta/'fixture.json'
    else:
        (raiz/'HEAD').write_text('ref: refs/heads/fixture')
        (raiz/'objects').mkdir()
        if tipo=='bare':(raiz/'refs').mkdir()
        else:(raiz/'packed-refs').write_text('fixture')
    def proibido(*a):pytest.fail('conteudo lido em Git')
    monkeypatch.setattr(fontes.os,'read',proibido)
    with pytest.raises(fontes.FonteLeituraRecusada) as e:fontes.ler_arquivo(arquivo)
    assert str(e.value)=='fonte_leitura:repositorio'


def test_inspecao_negada_sanitizada(tmp_path,monkeypatch):
    arquivo=arquivo_ficticio(tmp_path);original=fontes.os.stat
    def negar(nome,*a,**kw):
        if nome=='.git':raise PermissionError('CAMINHO-SENHA-SECRETA')
        return original(nome,*a,**kw)
    monkeypatch.setattr(fontes.os,'stat',negar)
    with pytest.raises(fontes.FonteLeituraRecusada) as e:fontes.ler_arquivo(arquivo)
    assert str(e.value)=='fonte_leitura:io' and e.value.__suppress_context__


def test_troca_observavel_e_fechamento(tmp_path,monkeypatch):
    arquivo=arquivo_ficticio(tmp_path);original=fontes.os.read;fechar=fontes.os.close
    fechados=[]
    def ler(fd,n):
        dados=original(fd,n)
        if dados:arquivo.write_bytes(b'alterado')
        return dados
    def close(fd):fechados.append(fd);return fechar(fd)
    monkeypatch.setattr(fontes.os,'read',ler);monkeypatch.setattr(fontes.os,'close',close)
    with pytest.raises(fontes.FonteLeituraRecusada) as e:fontes.ler_arquivo(arquivo)
    assert str(e.value)=='fonte_leitura:alterado' and len(fechados)>=2


def test_leitura_limite_erro_json_e_api_sanitizados(tmp_path):
    arquivo=arquivo_ficticio(tmp_path);arquivo.write_bytes(b' '*65537)
    with pytest.raises(fontes.FonteLeituraRecusada,match='tamanho'):fontes.ler_arquivo(arquivo)
    arquivo.write_bytes(b'NAO-ECOAR-SEGREDO')
    with pytest.raises(fontes.FonteLeituraRecusada,match='formato'):
        fontes.carregar_configuracao(usar_ambiente=False,caminho_arquivo=arquivo)
    dados=dict(DADOS,NEO4J_LEITURA_URI='neo4j://usuario:SEGREDO@fixture.invalid')
    with pytest.raises(fontes.FonteLeituraRecusada) as e:
        fontes.carregar_configuracao(usar_ambiente=True,ambiente=dados)
    assert str(e.value)=='fonte_leitura:configuracao'


def test_ambiguidade_integrada_antes_open(tmp_path,monkeypatch):
    def proibido(*a,**kw):pytest.fail('arquivo aberto antes selecao')
    monkeypatch.setattr(fontes.os,'open',proibido)
    for kw in ({},dict(usar_ambiente=True,caminho_arquivo=tmp_path/'segredo')):
        with pytest.raises(fontes.FonteLeituraRecusada,match='selecao'):
            fontes.carregar_configuracao(ambiente=NaoConsultar(),**kw)


def test_symlink_pai_e_pai_owner(tmp_path,monkeypatch):
    arquivo=arquivo_ficticio(tmp_path);link=tmp_path/'atalho';link.symlink_to(arquivo.parent,target_is_directory=True)
    with pytest.raises(fontes.FonteLeituraRecusada):fontes.ler_arquivo(link/arquivo.name)
    original=fontes.os.fstat
    from types import SimpleNamespace
    def owner(fd):
        info=original(fd)
        if fontes.stat.S_ISDIR(info.st_mode) and info.st_ino==arquivo.parent.stat().st_ino:
            return SimpleNamespace(**{nome:getattr(info,nome) for nome in dir(info) if nome.startswith('st_') and nome!='st_uid'},st_uid=-1)
        return info
    monkeypatch.setattr(fontes.os,'fstat',owner)
    with pytest.raises(fontes.FonteLeituraRecusada,match='protecao'):fontes.ler_arquivo(arquivo)


@pytest.mark.parametrize('falha',['sucesso','read','fstat','open','json'])
def test_descritores_fechados_sem_chmod_ou_vazamento(tmp_path,monkeypatch,falha):
    import os,traceback
    from types import SimpleNamespace
    arquivo=arquivo_ficticio(tmp_path)
    if falha=='json':arquivo.write_bytes(b'SEGREDO-CONTROLE')
    abrir,fechar,ler,inspecionar=os.open,os.close,os.read,os.fstat
    vivos=set()
    def abrir_spy(*a,**kw):
        if falha=='open' and a[0]==arquivo.name:raise OSError('SEGREDO-CONTROLE')
        fd=abrir(*a,**kw);vivos.add(fd);return fd
    def fechar_spy(fd):vivos.remove(fd);return fechar(fd)
    def ler_spy(*a):
        if falha=='read':raise OSError('SEGREDO-CONTROLE')
        return ler(*a)
    def fstat_spy(fd):
        if falha=='fstat' and fontes.stat.S_ISREG(inspecionar(fd).st_mode):raise OSError('SEGREDO-CONTROLE')
        return inspecionar(fd)
    def proibido(*a,**kw):pytest.fail('alteracao de permissoes')
    # O framework tambem usa fstat em seus arquivos de captura.
    proxy = SimpleNamespace(**vars(os))
    for nome,fn in [('open',abrir_spy),('close',fechar_spy),('read',ler_spy),('fstat',fstat_spy),('chmod',proibido),('chown',proibido)]:
        setattr(proxy,nome,fn)
    monkeypatch.setattr(fontes,'os',proxy)
    assert os.fstat is inspecionar and os.open is abrir and os.close is fechar
    if falha=='sucesso':assert fontes.ler_arquivo(arquivo)==arquivo.read_bytes()
    else:
        with pytest.raises(fontes.FonteLeituraRecusada) as e:
            fontes.carregar_configuracao(caminho_arquivo=arquivo)
        tb=''.join(traceback.format_exception(e.type,e.value,e.tb))
        assert 'SEGREDO-CONTROLE' not in tb and str(arquivo) not in str(e.value)
    assert not vivos


def test_substituicao_arquivo_observavel(tmp_path,monkeypatch):
    arquivo=arquivo_ficticio(tmp_path);ler=fontes.os.read;feito=[]
    def trocar(fd,n):
        b=ler(fd,n)
        if not feito:
            feito.append(1);outro=arquivo.parent/'outro';outro.write_bytes(b);outro.chmod(0o600);outro.replace(arquivo)
        return b
    monkeypatch.setattr(fontes.os,'read',trocar)
    with pytest.raises(fontes.FonteLeituraRecusada,match='alterado'):fontes.ler_arquivo(arquivo)


def test_abertura_descritores_flags_e_bytes_retidos(tmp_path,monkeypatch):
    import os
    arquivo=arquivo_ficticio(tmp_path);abrir=os.open;chamadas=[]
    def spy(nome,flags,*a,**kw):
        chamadas.append((nome,flags,kw));return abrir(nome,flags,*a,**kw)
    monkeypatch.setattr(os,'open',spy)
    retidos=fontes.ler_arquivo(arquivo)
    assert retidos==arquivo.read_bytes()
    for nome,flags,kw in chamadas:
        assert flags & os.O_NOFOLLOW and flags & os.O_NONBLOCK
        if nome!='/':assert 'dir_fd' in kw
    assert chamadas[-1][0]==arquivo.name
    arquivo.write_bytes(b'mudanca posterior')
    assert fontes.analisar_arquivo(retidos)==DADOS


def test_git_aparece_durante_leitura_recusa(tmp_path,monkeypatch):
    arquivo=arquivo_ficticio(tmp_path);ler=fontes.os.read;feito=[]
    def mudar(fd,n):
        b=ler(fd,n)
        if not feito:feito.append(True);(tmp_path/'.git').write_text('fixture')
        return b
    monkeypatch.setattr(fontes.os,'read',mudar)
    with pytest.raises(fontes.FonteLeituraRecusada,match='repositorio'):fontes.ler_arquivo(arquivo)


def test_limite_sem_leitura_alem_de_limite_mais_um(tmp_path,monkeypatch):
    arquivo=arquivo_ficticio(tmp_path);original=fontes.os.fstat
    from types import SimpleNamespace
    total=[]
    def ocultar_tamanho(fd):
        info=original(fd)
        if fontes.stat.S_ISREG(info.st_mode):
            return SimpleNamespace(**{nome:getattr(info,nome) for nome in dir(info) if nome.startswith('st_') and nome!='st_size'},st_size=1)
        return info
    def infinito(fd,n):total.append(n);return b'x'*n
    monkeypatch.setattr(fontes.os,'fstat',ocultar_tamanho)
    # Isola a prova do limite do controle independente de identidade pre-open.
    monkeypatch.setattr(fontes,'_identidade',lambda info:(info.st_dev,info.st_ino))
    monkeypatch.setattr(fontes.os,'read',infinito)
    with pytest.raises(fontes.FonteLeituraRecusada,match='tamanho'):fontes.ler_arquivo(arquivo)
    assert sum(total)==65537


@pytest.mark.parametrize('via_arquivo', [False, True])
def test_inteiro_excessivo_recusa_formato(tmp_path, via_arquivo):
    import sys
    import traceback
    limite = sys.get_int_max_str_digits()
    assert 0 < limite < 60000, 'executar com limite decimal explicito no processo isolado'
    dados = json.dumps(dict(DADOS, NEO4J_LEITURA_PASSWORD='TOKEN_NUMERICO')).replace(
        '"TOKEN_NUMERICO"', '9' * (limite + 1)).encode()
    assert len(dados) <= fontes.LIMITE_BYTES
    arquivo = arquivo_ficticio(tmp_path)
    arquivo.write_bytes(dados)
    with pytest.raises(fontes.FonteLeituraRecusada) as erro:
        if via_arquivo:
            fontes.carregar_configuracao(caminho_arquivo=arquivo)
        else:
            fontes.analisar_arquivo(dados)
    assert str(erro.value) == 'fonte_leitura:formato'
    saida = ''.join(traceback.format_exception(erro.type, erro.value, erro.tb))
    assert '9' * 100 not in saida and str(arquivo) not in saida
    assert sys.get_int_max_str_digits() == limite


def test_valueerror_externo_ao_parse_int_nao_e_recusa(monkeypatch):
    def bug(*args, **kwargs):
        raise ValueError('bug-ficticio-do-parser')
    monkeypatch.setattr(fontes.json, 'loads', bug)
    with pytest.raises(ValueError, match='bug-ficticio-do-parser') as erro:
        fontes.analisar_arquivo(json.dumps(DADOS).encode())
    assert type(erro.value) is ValueError
