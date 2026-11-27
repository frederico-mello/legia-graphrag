import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.normative_cluster import emissao
from src.normative_cluster.diretorio import sha256_bytes
from tests.test_normative_cluster_emissao_sintetica import X, LEXICO, COMMIT


@pytest.fixture(autouse=True)
def os_do_operador_isolado(monkeypatch):
    """As falhas injetadas nao podem atingir captura nem limpeza do tempfile."""
    proxy = SimpleNamespace(**vars(os))
    monkeypatch.setattr(sys.modules[__name__], 'os', proxy)
    monkeypatch.setattr(emissao, 'os', proxy)


def test_recibo_assinatura_legada_e_identidade_keyword(tmp_path):
    identidade = emissao.Identidade('a' * 64, COMMIT)
    args = (identidade, tmp_path / 'copia', 'b' * 64, 'c' * 64)
    antigo = emissao.Recibo(*args)
    assert antigo.ativa is False and antigo.rotulo == 'NAO ATIVADA'
    assert antigo._identidade_arquivo is None
    posicional = emissao.Recibo(*args, True, 'rotulo')
    assert posicional.ativa is True and posicional.rotulo == 'rotulo'
    nominal = emissao.Recibo(*args, ativa=True, rotulo='rotulo')
    assert nominal == posicional
    interno = emissao.Recibo(*args, _identidade_arquivo=(1, 2))
    assert interno._identidade_arquivo == (1, 2)
    with pytest.raises(TypeError):
        emissao.Recibo(*args, False, 'rotulo', (1, 2))


@pytest.fixture
def contexto():
    with tempfile.TemporaryDirectory(prefix='snc-materializacao-', dir='/tmp/opencode') as diretorio:
        raiz = Path(diretorio)
        origem = raiz / 'origem'
        origem.write_bytes(X)
        yield origem, raiz / 'destino'


def executar(contexto, **kwargs):
    origem, destino = contexto
    args = dict(arquivo_x=origem, sha256_esperado_x=sha256_bytes(X),
                commit_x=COMMIT, lexico=LEXICO, destino=destino,
                conferir=lambda dados, identidade: None, raiz_prova=origem.parent)
    args.update(kwargs)
    return emissao.materializar(**args)


def test_sucesso(contexto):
    eventos = []
    recibo = executar(contexto, conferir=lambda b, i: eventos.append((b, i)))
    assert recibo.ativa is False and recibo.rotulo == 'NAO ATIVADA'
    assert recibo.sha256_copia == sha256_bytes(X)
    assert recibo.sha256_lexico == sha256_bytes(LEXICO)
    assert eventos == [(X, recibo.identidade)]
    assert recibo.copia.read_bytes() == X


@pytest.mark.parametrize('alteracao', [dict(sha256_esperado_x='x'), dict(commit_x='x'),
                                       dict(sha256_esperado_x='0' * 64)])
def test_identidade_recusa_antes_das_fases(contexto, alteracao):
    eventos = []
    with pytest.raises(emissao.EmissaoRecusada):
        executar(contexto, validar=lambda b: eventos.append('validar'),
                 conferir=lambda b, i: eventos.append('conferir'), **alteracao)
    assert eventos == [] and not contexto[1].exists()


@pytest.mark.parametrize('antigo,novo', [(b'| **0.1** | **fechada** |', b'| **0.1** | pendente |'),
    (b'| (i) | executado |', b'| (i) | pendente |'),
    (b'| (ii) | executado |', b'| (ii) | pendente |'),
    (b'| D12 | DECIDIDA em fixture |', b'| D12 | pendente |')])
def test_condicoes(contexto, antigo, novo):
    assert antigo in X
    dados = X.replace(antigo, novo)
    contexto[0].write_bytes(dados)
    eventos = []
    with pytest.raises(emissao.EmissaoRecusada):
        executar(contexto, sha256_esperado_x=sha256_bytes(dados),
                 conferir=lambda *a: eventos.append('conferir'))
    assert eventos == [] and not contexto[1].exists()


def test_conferencia(contexto):
    with pytest.raises(emissao.EmissaoRecusada):
        executar(contexto, conferir=None)
    erro = RuntimeError('falha')
    def falhar(*args):
        raise erro
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, conferir=falhar)
    assert exc.value.__cause__ is erro and not contexto[1].exists()


@pytest.mark.parametrize('tipo', ['arquivo', 'link', 'mesmo', 'inode'])
def test_destinos_protegidos(contexto, tipo):
    origem, destino = contexto
    if tipo == 'arquivo':
        destino.write_bytes(b'sentinel')
    elif tipo == 'link':
        destino.symlink_to(origem)
    elif tipo == 'mesmo':
        destino = origem
    else:
        os.link(origem, destino)
    with pytest.raises(emissao.EmissaoRecusada):
        executar(contexto, destino=destino)
    assert origem.read_bytes() == X
    assert destino.is_symlink() if tipo == 'link' else destino.read_bytes() == (b'sentinel' if tipo == 'arquivo' else X)


def test_raiz_obrigatoria(contexto):
    with pytest.raises(TypeError, match='raiz_prova'):
        emissao.materializar(contexto[0], sha256_bytes(X), COMMIT, LEXICO,
                            contexto[1], lambda *a: None)
    assert not contexto[1].exists()


@pytest.mark.parametrize('tipo', ['ausente', 'arquivo', 'base', 'fora'])
def test_raiz_invalida(contexto, tmp_path, tipo, monkeypatch):
    raiz = contexto[0].parent
    arquivo = raiz / 'arquivo'
    arquivo.write_bytes(b'sentinela')
    candidatas = {'ausente': raiz / 'ausente', 'arquivo': arquivo,
                  'base': Path('/tmp/opencode'), 'fora': tmp_path}
    eventos = []
    monkeypatch.setattr(os, 'open', lambda *a, **kw: eventos.append('open'))
    with pytest.raises(emissao.EmissaoRecusada):
        executar(contexto, raiz_prova=candidatas[tipo],
                 verificar=lambda *a: eventos.append('verificar'))
    assert eventos == [] and not contexto[1].exists()
    assert arquivo.read_bytes() == b'sentinela' and contexto[0].read_bytes() == X


def test_raiz_prefixo_parecido(contexto, monkeypatch):
    with tempfile.TemporaryDirectory(prefix='opencode-prefixo-', dir='/tmp') as nome:
        eventos = []
        with monkeypatch.context() as patch:
            patch.setattr(os, 'open', lambda *a, **kw: eventos.append('open'))
            with pytest.raises(emissao.EmissaoRecusada):
                executar(contexto, raiz_prova=Path(nome),
                         verificar=lambda *a: eventos.append('verificar'))
            assert eventos == [] and not contexto[1].exists()
            assert contexto[0].read_bytes() == X


def test_destinos_fora_e_link_escape(contexto, tmp_path, monkeypatch):
    raiz = contexto[0].parent
    checkout = tmp_path / 'checkout'
    checkout.mkdir()
    (checkout / '.git').write_text('marcador')
    sentinela = checkout / 'sentinela'
    sentinela.write_bytes(b'externo')
    link = raiz / 'escape'
    link.symlink_to(checkout, target_is_directory=True)
    eventos = []
    monkeypatch.setattr(os, 'open', lambda *a, **kw: eventos.append('open'))
    for destino in (checkout / 'novo', link / 'novo', sentinela, raiz):
        with pytest.raises(emissao.EmissaoRecusada):
            executar(contexto, destino=destino,
                     verificar=lambda *a: eventos.append('verificar'))
    assert eventos == [] and not (checkout / 'novo').exists()
    assert sentinela.read_bytes() == b'externo' and link.is_symlink()
    assert (checkout / '.git').read_text() == 'marcador'
    assert contexto[0].read_bytes() == X


def test_releitura_adulterada(contexto, monkeypatch):
    original = Path.read_bytes
    def leitura(path):
        return b'adulterado' if path == contexto[1] else original(path)
    monkeypatch.setattr(Path, 'read_bytes', leitura)
    eventos = []
    with pytest.raises(emissao.EmissaoRecusada):
        executar(contexto, verificar=lambda *a: eventos.append('verificar'))
    assert not contexto[1].exists() and eventos == []


def test_lexico_e_sentinelas(contexto):
    outro = contexto[0].parent / 'outro'
    v1 = contexto[0].parent / 'regras_v1.md'
    outro.write_bytes(b'outro')
    v1.write_bytes(b'v1')
    with pytest.raises(emissao.EmissaoRecusada):
        executar(contexto, lexico=b'{}')
    assert not contexto[1].exists()
    assert outro.read_bytes() == b'outro' and v1.read_bytes() == b'v1'


def test_falha_limpeza_preserva_erro(contexto, monkeypatch, caplog):
    erro = ValueError('lexico recusado')
    def falhar(*args):
        raise erro
    def falha_unlink(*args):
        raise OSError('negado')
    monkeypatch.setattr(Path, 'unlink', falha_unlink)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, verificar=falhar)
    assert exc.value.__cause__ is erro
    assert 'residuo' in ' '.join(exc.value.__notes__) and 'residuo' in caplog.text
    assert contexto[1].exists()


def test_ordem(contexto):
    eventos = []
    def validar(dados):
        eventos.append('condicoes')
    def conferir(dados, identidade):
        assert not contexto[1].exists()
        eventos.append('conferencia')
    def verificar(lexico, texto):
        assert contexto[1].read_bytes().decode() == texto
        eventos.append('lexico')
    executar(contexto, validar=validar, conferir=conferir, verificar=verificar)
    assert eventos == ['condicoes', 'conferencia', 'lexico']


@pytest.mark.parametrize('relativo', ['src/normative_cluster/prova', 'openspec/prova',
                                     'tests/prova', 'src/normative_cluster/congelado/regras_v2.md'])
def test_destino_versionado(contexto, relativo):
    destino = Path(emissao.__file__).resolve().parents[2] / relativo
    antes = destino.read_bytes() if destino.is_file() else None
    with pytest.raises(emissao.EmissaoRecusada, match='caminho versionado'):
        executar(contexto, destino=destino)
    if antes is None:
        assert not destino.exists()
    else:
        assert destino.read_bytes() == antes


@pytest.mark.parametrize('fase', ['identidade', 'condicoes', 'conferencia', 'criacao', 'releitura', 'lexico'])
def test_ordem_recusas(contexto, monkeypatch, fase):
    eventos = []
    erro = ValueError('recusa')
    def validar(b):
        eventos.append('condicoes')
        if fase == 'condicoes':
            raise erro
    def conferir(b, i):
        eventos.append('conferencia')
        if fase == 'conferencia':
            raise erro
    def verificar(*a):
        eventos.append('lexico')
        raise erro
    abrir = os.open
    def criar(*a, **kw):
        eventos.append('criacao')
        if fase == 'criacao':
            raise erro
        return abrir(*a, **kw)
    ler = Path.read_bytes
    def leitura(p):
        if p == contexto[1]:
            eventos.append('releitura')
            if fase == 'releitura':
                return b'corrompido'
        return ler(p)
    monkeypatch.setattr(os, 'open', criar)
    monkeypatch.setattr(Path, 'read_bytes', leitura)
    with pytest.raises(emissao.EmissaoRecusada):
        executar(contexto, sha256_esperado_x='0' * 64 if fase == 'identidade' else sha256_bytes(X),
                 validar=validar, conferir=conferir, verificar=verificar)
    ordem = ['identidade', 'condicoes', 'conferencia', 'criacao', 'releitura', 'lexico']
    assert eventos == ordem[1:ordem.index(fase) + 1]
    assert not contexto[1].exists()


@pytest.mark.parametrize('situacao', ['substituido', 'ausente'])
def test_propriedade_limpeza(contexto, situacao, caplog):
    erro = ValueError('primario')
    def verificar(*a):
        contexto[1].unlink()
        if situacao == 'substituido':
            contexto[1].write_bytes(b'alheio')
        raise erro
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, verificar=verificar)
    assert exc.value.__cause__ is erro
    if situacao == 'substituido':
        assert contexto[1].read_bytes() == b'alheio'
        assert 'propriedade' in ' '.join(exc.value.__notes__)
        assert 'residuo' in caplog.text
    else:
        assert not contexto[1].exists() and not hasattr(exc.value, '__notes__')


@pytest.mark.parametrize('persistente', [False, True])
def test_fstat_falha_sem_vazar(contexto, monkeypatch, persistente):
    fstat = os.fstat
    close = os.close
    erro = OSError('fstat falhou')
    chamadas, fechados = [], []
    def falha(fd):
        chamadas.append(fd)
        if persistente or len(chamadas) == 1:
            raise erro
        return fstat(fd)
    def fechar(fd):
        fechados.append(fd)
        return close(fd)
    # Injetar no namespace do operador, nao no os compartilhado com o pytest.
    monkeypatch.setattr(emissao, 'os', SimpleNamespace(**{
        **vars(os), 'fstat': falha, 'close': fechar,
    }))
    assert os.fstat is fstat and os.close is close
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto)
    assert exc.value.__cause__ is erro and chamadas[0] in fechados
    assert contexto[1].exists() is persistente
    if persistente:
        assert 'residuo' in ' '.join(exc.value.__notes__)


def test_diagnostico_nao_substitui_primario(contexto, monkeypatch):
    class Ilegivel(OSError):
        def __str__(self):
            raise RuntimeError('str')
    primario = ValueError('primario')
    def verificar(*a):
        raise primario
    def falhar(*a, **kw):
        raise Ilegivel()
    monkeypatch.setattr(Path, 'unlink', falhar)
    monkeypatch.setattr(emissao.logging.Logger, 'error', falhar)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, verificar=verificar)
    assert exc.value.__cause__ is primario
    assert 'residuo' in ' '.join(exc.value.__notes__)


@pytest.mark.parametrize('primario', [False, True])
def test_close_ambiguo_uma_tentativa(contexto, monkeypatch, primario):
    real = os.close
    chamadas = []
    falha = OSError('close')
    erro = ValueError('primario')
    def fechar(fd):
        chamadas.append(fd)
        real(fd)  # A fixture libera o descritor antes de simular resultado ambiguo.
        raise falha
    def verificar(*args):
        if primario:
            raise erro
    monkeypatch.setattr(os, 'close', fechar)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, verificar=verificar)
    assert len(chamadas) == 1
    assert exc.value.__cause__ is (erro if primario else falha)
    assert not contexto[1].exists()
    if primario:
        assert 'fechamento' in ' '.join(exc.value.__notes__)


def test_buffer_retido(contexto, monkeypatch):
    original = Path.read_bytes
    eventos = []
    def ler(p):
        if p == contexto[0]:
            eventos.append('origem')
        elif p == contexto[1]:
            eventos.append('releitura')
        return original(p)
    def conferir(dados, identidade):
        eventos.append('conferencia')
        contexto[0].write_bytes(b'alterado')
    monkeypatch.setattr(Path, 'read_bytes', ler)
    recibo = executar(contexto, validar=lambda b: eventos.append('condicoes'),
                       conferir=conferir, verificar=lambda *a: eventos.append('verificacao'))
    assert eventos == ['origem', 'condicoes', 'conferencia', 'releitura', 'verificacao']
    assert original(recibo.copia) == X and recibo.sha256_copia == sha256_bytes(X)


@pytest.mark.parametrize('modo', ['curta', 'erro'])
def test_escrita_parcial(contexto, monkeypatch, modo):
    fdopen = os.fdopen
    eventos = []
    erro = OSError('escrita')
    class Saida:
        def __init__(self, fd, *args, **kwargs):
            self.arquivo = fdopen(fd, *args, **kwargs)
        def __enter__(self):
            self.arquivo.__enter__()
            return self
        def __exit__(self, *args):
            return self.arquivo.__exit__(*args)
        def write(self, dados):
            eventos.append('escrita')
            self.arquivo.write(dados[:5])
            if modo == 'erro':
                raise erro
            return 5
    ler = Path.read_bytes
    def leitura(p):
        if p == contexto[1]:
            eventos.append('releitura')
        return ler(p)
    monkeypatch.setattr(os, 'fdopen', Saida)
    monkeypatch.setattr(Path, 'read_bytes', leitura)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, validar=lambda b: eventos.append('condicoes'),
                 conferir=lambda *a: eventos.append('conferencia'),
                 verificar=lambda *a: eventos.append('verificacao'))
    if modo == 'erro':
        assert exc.value.__cause__ is erro
    assert eventos == ['condicoes', 'conferencia', 'escrita'] + (['releitura'] if modo == 'curta' else [])
    assert not contexto[1].exists()


@pytest.mark.parametrize('situacao', ['substituido', 'ausente', 'unlink'])
def test_close_residuo(contexto, monkeypatch, situacao, caplog):
    fechar = os.close
    unlink = Path.unlink
    chamadas = []
    erro = OSError('close')
    def close(fd):
        chamadas.append(fd)
        if situacao != 'unlink':
            unlink(contexto[1])
            if situacao == 'substituido':
                contexto[1].write_bytes(b'alheio')
        fechar(fd)
        raise erro
    def remover(p):
        if p == contexto[1]:
            raise OSError('negado')
        return unlink(p)
    monkeypatch.setattr(os, 'close', close)
    if situacao == 'unlink':
        monkeypatch.setattr(Path, 'unlink', remover)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto)
    assert exc.value.__cause__ is erro and len(chamadas) == 1
    if situacao == 'ausente':
        assert not contexto[1].exists() and not hasattr(exc.value, '__notes__')
    else:
        assert contexto[1].exists() and 'residuo' in ' '.join(exc.value.__notes__)
        assert 'residuo' in caplog.text
        assert str(contexto[1]) in caplog.text
        assert str(contexto[1]) in ' '.join(exc.value.__notes__)
        if situacao == 'substituido':
            assert contexto[1].read_bytes() == b'alheio'


def test_close_diagnostico_hostil(contexto, monkeypatch):
    class Ilegivel(OSError):
        def __str__(self):
            raise RuntimeError('str')
    fechar = os.close
    primario = emissao.EmissaoRecusada('primario')
    def close(fd):
        fechar(fd)
        raise Ilegivel()
    def falhar(*args, **kwargs):
        raise RuntimeError('log')
    def verificar(*args):
        raise primario
    monkeypatch.setattr(os, 'close', close)
    monkeypatch.setattr(emissao.logging.Logger, 'error', falhar)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, verificar=verificar)
    assert exc.value is primario and 'fechamento' in ' '.join(primario.__notes__)


def test_add_note_real_hostil_preserva_primario(contexto, monkeypatch, caplog):
    primario = emissao.EmissaoRecusada('primario')
    # BaseException.add_note exige lista: exercita a chamada real, nao override.
    primario.__notes__ = 42
    with pytest.raises(TypeError):
        BaseException.add_note(primario, 'controle de adversidade')
    fechar = os.close
    chamadas = []
    def close(fd):
        chamadas.append(fd)
        fechar(fd)  # Libera FD real na fixture; o codigo nao deve repetir close.
        raise OSError('fechamento injetado')
    def verificar(*args):
        raise primario
    monkeypatch.setattr(os, 'close', close)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, verificar=verificar)
    assert exc.value is primario and primario.__notes__ == 42
    assert len(chamadas) == 1 and not contexto[1].exists()
    assert 'falha de fechamento' in caplog.text


def test_aliases_internos_estaveis(contexto):
    raiz = contexto[0].parent
    interno = raiz / 'interno'
    interno.mkdir()
    alias = raiz / 'alias'
    alias.symlink_to(interno, target_is_directory=True)
    recibo = executar(contexto, raiz_prova=alias / '..', destino=alias / 'copia')
    assert recibo.copia.read_bytes() == X and not recibo.ativa


def test_escape_por_pai(contexto):
    destino = contexto[0].parent / '..' / (contexto[0].parent.name + '-irmao')
    with pytest.raises(emissao.EmissaoRecusada, match='fora da raiz'):
        executar(contexto, destino=destino)
    assert not destino.exists()


@pytest.mark.parametrize('tipo', [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize('fase', ['lstat', 'fstat', 'unlink'])
def test_interrupcao_limpeza_preserva_primario(contexto, monkeypatch, tipo, fase):
    origem, destino = contexto
    sentinela = origem.parent / 'sentinela'
    sentinela.write_bytes(b'intocada')
    primario = ValueError('primario')
    close, fstat, lstat, unlink = os.close, os.fstat, Path.lstat, Path.unlink
    fechados, estatisticas = [], []
    def fechar(fd):
        fechados.append(fd)
        close(fd)
    def estatistica(fd):
        estatisticas.append(fd)
        if fase == 'fstat' and len(estatisticas) == 2:
            raise tipo('interrupcao')
        return fstat(fd)
    def consultar(path, *args, **kwargs):
        if fase == 'lstat' and path == destino and destino.exists():
            raise tipo('interrupcao')
        return lstat(path, *args, **kwargs)
    def remover(path, *args, **kwargs):
        if fase == 'unlink' and path == destino:
            raise tipo('interrupcao')
        return unlink(path, *args, **kwargs)
    def verificar(*args):
        raise primario
    monkeypatch.setattr(os, 'close', fechar)
    monkeypatch.setattr(os, 'fstat', estatistica)
    monkeypatch.setattr(Path, 'lstat', consultar)
    monkeypatch.setattr(Path, 'unlink', remover)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto, verificar=verificar)
    assert exc.value.__cause__ is primario
    assert len(fechados) == 1
    assert str(destino) in ' '.join(exc.value.__notes__)
    assert destino.exists() and sentinela.read_bytes() == b'intocada'
    assert origem.read_bytes() == X


@pytest.mark.parametrize('primario', [False, True])
def test_close_ambiguo_fd_permanece_aberto(contexto, monkeypatch, primario):
    real_close = os.close
    descritores = []
    falha = OSError('close ambiguo')
    erro = ValueError('primario')
    def fechar(fd):
        descritores.append(fd)
        raise falha
    def verificar(*args):
        if primario:
            raise erro
    monkeypatch.setattr(os, 'close', fechar)
    try:
        with pytest.raises(emissao.EmissaoRecusada) as exc:
            executar(contexto, verificar=verificar)
        assert len(descritores) == 1
        assert exc.value.__cause__ is (erro if primario else falha)
        os.fstat(descritores[0])
        assert not contexto[1].exists()
    finally:
        for fd in descritores:
            real_close(fd)


def test_falha_saida_contexto_e_fechamento(contexto, monkeypatch):
    fdopen, close = os.fdopen, os.close
    erro = OSError('flush')
    fechados = []
    class Saida:
        def __init__(self, fd, *args, **kwargs):
            self.arquivo = fdopen(fd, *args, **kwargs)
        def __enter__(self):
            return self.arquivo.__enter__()
        def __exit__(self, *args):
            self.arquivo.__exit__(*args)
            raise erro
    def fechar(fd):
        fechados.append(fd)
        close(fd)
    monkeypatch.setattr(os, 'fdopen', Saida)
    monkeypatch.setattr(os, 'close', fechar)
    with pytest.raises(emissao.EmissaoRecusada) as exc:
        executar(contexto)
    assert exc.value.__cause__ is erro and len(fechados) == 1
    assert not contexto[1].exists()


def test_recibo_somente_apos_close(contexto, monkeypatch):
    close = os.close
    eventos = []
    def fechar(fd):
        close(fd)
        eventos.append('close concluido')
    monkeypatch.setattr(os, 'close', fechar)
    recibo = executar(contexto)
    assert eventos == ['close concluido']
    assert recibo.copia.read_bytes() == X
