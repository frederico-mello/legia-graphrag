import os
from pathlib import Path

import pytest

from src.normative_cluster import emissao
from src.normative_cluster.diretorio import sha256_bytes
from tests.test_normative_cluster_emissao_sintetica import X, LEXICO, COMMIT


@pytest.fixture
def contexto(tmp_path):
    origem = tmp_path / 'origem'
    origem.write_bytes(X)
    return origem, tmp_path / 'destino'


def executar(contexto, **kwargs):
    origem, destino = contexto
    args = dict(arquivo_x=origem, sha256_esperado_x=sha256_bytes(X),
                commit_x=COMMIT, lexico=LEXICO, destino=destino,
                conferir=lambda dados, identidade: None)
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
