"""Regressoes de propriedade da copia sintetica; sem emissao ativa."""
import gc
import json
import os
import subprocess
from pathlib import Path

from src.normative_cluster.lexico import ARQUIVO_LEXICO
from src.normative_cluster.lexico_verificacao import LexicoDivergente
from tests.test_normative_cluster_emissao_leitor import DIGEST, SHA

import pytest

from src.normative_cluster import emissao_sintetica as adaptador
from src.normative_cluster.emissao import Identidade, Recibo
from src.normative_cluster.diretorio import sha256_bytes
from tests.test_normative_cluster_emissao_sintetica import X, LEXICO, COMMIT
from tests.normative_emissao_fixtures import snapshot_externo


def ensaio(origem):
    return adaptador.ensaiar_emissao(origem, sha256_bytes(X), COMMIT, LEXICO, lambda _: None)


def test_recibo_legado_preserva_copia_apos_finalizador(tmp_path, monkeypatch):
    origem = tmp_path / 'origem'
    origem.write_bytes(X)
    caminhos = []

    def legado(arquivo, digest, commit, lexico, copia, conferir, **kwargs):
        copia.write_bytes(b'conteudo preservado')
        caminhos.append(copia)
        return Recibo(Identidade(digest, commit), copia, digest, sha256_bytes(lexico))

    monkeypatch.setattr(adaptador, 'materializar', legado)
    with pytest.raises(adaptador.EmissaoRecusada, match='propriedade incerta'):
        with ensaio(origem):
            pass
    gc.collect()
    assert caminhos[0].read_bytes() == b'conteudo preservado'
    caminhos[0].unlink()
    caminhos[0].parent.rmdir()


def test_delega_uma_vez(tmp_path, monkeypatch):
    origem = tmp_path / 'origem'
    origem.write_bytes(X)
    real = adaptador.materializar
    chamadas = []
    def materializar(*args, **kwargs):
        chamadas.append(1)
        return real(*args, **kwargs)
    monkeypatch.setattr(adaptador, 'materializar', materializar)
    with ensaio(origem) as resultado:
        copia = resultado['copia']
        assert copia.read_bytes() == X and resultado['ativa'] is False
    assert chamadas == [1] and not copia.parent.exists()


def test_substituto_antes_da_entrega(tmp_path, monkeypatch):
    origem = tmp_path / 'origem'
    origem.write_bytes(X)
    real = adaptador.verificar_lexico
    residuos = []
    def substituir(lexico, texto):
        resultado = real(lexico, texto)
        # A fixture descobre a raiz exclusiva criada neste ensaio pelo spy.
        copia = residuos[0] / 'regras_v2.md'
        outra = copia.parent / 'outra'
        outra.write_bytes(X)
        outra.replace(copia)
        return resultado
    temp = adaptador.TemporaryDirectory
    def criar(**kwargs):
        obj = temp(**kwargs)
        residuos.append(Path(obj.name))
        return obj
    monkeypatch.setattr(adaptador, 'TemporaryDirectory', criar)
    monkeypatch.setattr(adaptador, 'verificar_lexico', substituir)
    with pytest.raises(adaptador.EmissaoRecusada, match='substituido'):
        with ensaio(origem):
            pytest.fail('nao deve entregar substituto')
    gc.collect()
    copia = residuos[0] / 'regras_v2.md'
    assert copia.read_bytes() == X
    copia.unlink()
    copia.parent.rmdir()


@pytest.mark.parametrize('primario', [False, True])
def test_substituto_igual_preservado_apos_gc(tmp_path, primario):
    origem = tmp_path / 'origem'
    origem.write_bytes(X)
    erro = ValueError('consumidor')
    contexto = ensaio(origem)
    with pytest.raises(ValueError if primario else adaptador.EmissaoRecusada) as exc:
        with contexto as resultado:
            copia = resultado['copia']
            outra = copia.parent / 'outra'
            outra.write_bytes(X)
            outra.replace(copia)
            if primario:
                raise erro
    if primario:
        assert exc.value is erro
        assert str(copia.parent) in ' '.join(erro.__notes__)
    assert copia.read_bytes() == X
    del contexto
    gc.collect()
    assert copia.read_bytes() == X
    copia.unlink()
    copia.parent.rmdir()


@pytest.mark.parametrize('tipo', [KeyboardInterrupt, SystemExit])
def test_interrupcao_limpeza_preserva_primario(tmp_path, monkeypatch, tipo):
    origem = tmp_path / 'origem'
    origem.write_bytes(X)
    primario = ValueError('consumidor')
    unlink = Path.unlink
    def interromper(path, *args, **kwargs):
        if path.name == 'regras_v2.md':
            raise tipo('limpeza')
        return unlink(path, *args, **kwargs)
    with pytest.raises(ValueError) as exc:
        with ensaio(origem) as resultado:
            copia = resultado['copia']
            monkeypatch.setattr(Path, 'unlink', interromper)
            raise primario
    assert exc.value is primario
    assert str(copia.parent) in ' '.join(primario.__notes__)
    assert copia.read_bytes() == X
    unlink(copia)
    copia.parent.rmdir()


@pytest.mark.parametrize('caso', ['positivo', 'ausente', 'incompleto', 'identidade',
                                  'hash', 'decisao', 'escrita', 'releitura',
                                  'x-divergente', 'lexico'])
def test_vertical_registro_vivo(tmp_path, monkeypatch, caso):
    snapshot = snapshot_externo()
    dados = snapshot.read_bytes()
    assert sha256_bytes(dados) == DIGEST
    origem = tmp_path / 'X.md'
    origem.write_bytes(dados + (b' divergente' if caso == 'x-divergente' else b''))
    registro = tmp_path / 'registro-fixture.json'
    sentinela = tmp_path / 'sentinela'
    sentinela.write_bytes(b'nao pertence ao ensaio')
    lexico = ARQUIVO_LEXICO.read_bytes()
    if caso == 'lexico':
        alterado = json.loads(lexico)
        alterado['verbos'][0]['tipo_sugerido'] = 'ALTERA'
        lexico = json.dumps(alterado).encode()
    esperado = {'versao': 'fixture-1', 'data': '2026-11-16', 'sha256': DIGEST,
                'commit': SHA, 'resultado': 'conforme',
                'decisoes': {'fixture-A': 'conforme', 'fixture-B': 'conforme'}}
    eventos = []
    raizes = []
    temp = adaptador.TemporaryDirectory
    materializar = adaptador.materializar
    verificar = adaptador.verificar_lexico
    abrir = os.open
    escrever_registro = Path.write_text
    reler_registro = Path.read_text
    def vigiar_abertura(path, flags, *args, **kwargs):
        if Path(path).name == 'regras_v2.md' and flags & os.O_CREAT:
            eventos.append('criar-copia')
        return abrir(path, flags, *args, **kwargs)
    def escrever(path, *args, **kwargs):
        if path == registro and caso == 'escrita':
            raise OSError('escrita recusada')
        return escrever_registro(path, *args, **kwargs)
    def reler(path, *args, **kwargs):
        if path == registro and caso == 'releitura':
            raise OSError('releitura recusada')
        return reler_registro(path, *args, **kwargs)
    def criar(**kwargs):
        obj = temp(**kwargs)
        raizes.append(Path(obj.name))
        return obj
    def delegar(*args, **kwargs):
        eventos.append('materializar')
        return materializar(*args, **kwargs)
    def conferir(entrada):
        eventos.append('callback')
        assert entrada == dados and list(raizes[0].iterdir()) == []
        documento = json.loads(json.dumps(esperado))
        if caso == 'incompleto':
            del documento['resultado']
        elif caso == 'identidade':
            documento['commit'] = 'b' * 40
        elif caso == 'hash':
            documento['sha256'] = '0' * 64
        elif caso == 'decisao':
            documento['decisoes']['fixture-A'] = 'divergente'
        if caso != 'ausente':
            registro.write_text(json.dumps(documento), encoding='utf-8')
        lido = json.loads(registro.read_text(encoding='utf-8'))
        if lido != esperado:
            raise ValueError('registro divergente')
        eventos.append('registro-relido')
        assert list(raizes[0].iterdir()) == []
    def verificar_copia(entrada, texto):
        eventos.append('verificador-real')
        assert (raizes[0] / 'regras_v2.md').read_bytes() == texto.encode() == dados
        return verificar(entrada, texto)
    def proibido(*args, **kwargs):
        pytest.fail('subprocesso proibido durante vertical')
    monkeypatch.setattr(subprocess, 'Popen', proibido)
    monkeypatch.setattr(os, 'open', vigiar_abertura)
    monkeypatch.setattr(Path, 'write_text', escrever)
    monkeypatch.setattr(Path, 'read_text', reler)
    monkeypatch.setattr(adaptador, 'TemporaryDirectory', criar)
    monkeypatch.setattr(adaptador, 'materializar', delegar)
    monkeypatch.setattr(adaptador, 'verificar_lexico', verificar_copia)
    if caso == 'positivo':
        with adaptador.ensaiar_emissao(origem, DIGEST, SHA, lexico, conferir) as resultado:
            copia = resultado['copia']
            assert resultado == {'sintetico': True, 'ativa': False, 'copia': copia,
                                  'commit_x': SHA, 'sha256': DIGEST,
                                  'lexico_sha256': sha256_bytes(lexico)}
            assert copia.read_bytes() == dados and sha256_bytes(copia.read_bytes()) == DIGEST
        assert eventos == ['materializar', 'callback', 'registro-relido', 'criar-copia', 'verificador-real']
        assert json.loads(registro.read_text(encoding='utf-8')) == esperado
    else:
        with pytest.raises(adaptador.EmissaoRecusada) as exc:
            with adaptador.ensaiar_emissao(origem, DIGEST, SHA, lexico, conferir):
                pytest.fail('nao deve entregar copia')
        if caso == 'lexico':
            assert isinstance(exc.value.__cause__, LexicoDivergente)
            assert eventos == ['materializar', 'callback', 'registro-relido', 'criar-copia', 'verificador-real']
        elif caso == 'x-divergente':
            assert eventos == ['materializar']
        else:
            assert eventos == ['materializar', 'callback']
    assert len(raizes) == 1 and not raizes[0].exists()
    assert sentinela.read_bytes() == b'nao pertence ao ensaio'
    assert origem.read_bytes() == dados + (b' divergente' if caso == 'x-divergente' else b'')


@pytest.mark.parametrize('tipo', [KeyboardInterrupt, SystemExit, OSError])
@pytest.mark.parametrize('primario', [False, True])
def test_falha_unlink_real_com_residuo(tmp_path, monkeypatch, tipo, primario):
    origem = tmp_path / 'origem'
    origem.write_bytes(X)
    sentinela = tmp_path / 'sentinela'
    sentinela.write_bytes(b'preservada')
    unlink = Path.unlink
    erro = ValueError('consumidor')
    def falhar(path, *args, **kwargs):
        if path.name == 'regras_v2.md':
            raise tipo('unlink recusado')
        return unlink(path, *args, **kwargs)
    with pytest.raises(ValueError if primario else adaptador.EmissaoRecusada) as exc:
        with ensaio(origem) as resultado:
            copia = resultado['copia']
            monkeypatch.setattr(Path, 'unlink', falhar)
            if primario:
                raise erro
    if primario:
        assert exc.value is erro and str(copia.parent) in ' '.join(erro.__notes__)
    else:
        assert isinstance(exc.value.__cause__, tipo) and str(copia.parent) in str(exc.value)
    assert copia.read_bytes() == X and sentinela.read_bytes() == b'preservada'
    unlink(copia)
    copia.parent.rmdir()
