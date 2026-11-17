"""Fronteira de escrita do temporario; somente arquivos sinteticos locais."""

import os
import stat

import pytest

from src.normative_cluster.diretorio import CaminhoNaoConfinado, DiretorioExecucao


@pytest.fixture
def diretorio(tmp_path):
    diretorio = DiretorioExecucao(tmp_path / "raiz", "escrita")
    diretorio.__enter__()
    # Sem exit: as entradas hostis ficam somente na arvore descartavel do teste.
    return diretorio


@pytest.mark.parametrize("nome", ["a..b", "../fora", "/fora", "a/b", ""])
def test_nome_invalido_antes_de_escrever(diretorio, nome):
    with pytest.raises(CaminhoNaoConfinado):
        diretorio.escrever(nome, b"novo")
    assert list(diretorio.temporario.iterdir()) == []


@pytest.mark.parametrize("parte", ["raiz", "subdir", "temporario"])
@pytest.mark.parametrize("substituto", ["link", "ausente", "modo"])
def test_cadeia_revalidada_antes_de_escrever(diretorio, tmp_path, monkeypatch, parte, substituto):
    caminho = {"raiz": diretorio.raiz, "subdir": diretorio.destino.parent,
               "temporario": diretorio.temporario}[parte]
    externo = tmp_path / "externo"
    externo.mkdir(mode=0o700)
    sentinela = externo / "manifest.json"
    sentinela.write_bytes(b"intacto")
    guardado = caminho.with_name(caminho.name + "-guardado")
    if substituto == "modo":
        caminho.chmod(0o755)
    else:
        caminho.rename(guardado)
        if substituto == "link":
            caminho.symlink_to(externo, target_is_directory=True)
    def nao_abrir(*args, **kwargs):
        pytest.fail("abertura de arquivo antes da recusa da cadeia")

    monkeypatch.setattr(os, "open", nao_abrir)
    try:
        with pytest.raises(CaminhoNaoConfinado):
            diretorio.escrever("manifest.json", b"novo", substituir=True)
        assert sentinela.read_bytes() == b"intacto"
        assert sorted(p.name for p in externo.iterdir()) == ["manifest.json"]
    finally:
        if substituto == "modo":
            caminho.chmod(0o700)
        else:
            if substituto == "link":
                caminho.unlink()
            guardado.rename(caminho)


@pytest.mark.parametrize("tipo", ["link", "pendente", "fifo", "diretorio"])
def test_substituicao_recusa_nao_regular_sem_remover(diretorio, tmp_path, tipo):
    sentinela = tmp_path / "sentinela"
    sentinela.write_bytes(b"intacto")
    caminho = diretorio.temporario / "manifest.json"
    if tipo in ("link", "pendente"):
        caminho.symlink_to(sentinela if tipo == "link" else tmp_path / "ausente")
    elif tipo == "fifo":
        os.mkfifo(caminho)
    else:
        caminho.mkdir()
    antes = caminho.lstat()
    with pytest.raises(CaminhoNaoConfinado):
        diretorio.escrever("manifest.json", b"novo", substituir=True)
    depois = caminho.lstat()
    assert (depois.st_ino, depois.st_mode) == (antes.st_ino, antes.st_mode)
    assert sentinela.read_bytes() == b"intacto"


def test_substituir_so_manifesto_e_criacao_exclusiva(diretorio):
    diretorio.escrever("dados.txt", b"original")
    with pytest.raises(CaminhoNaoConfinado):
        diretorio.escrever("dados.txt", b"novo", substituir=True)
    with pytest.raises(FileExistsError):
        diretorio.escrever("dados.txt", b"novo")
    assert diretorio.ler("dados.txt") == b"original"
    diretorio.escrever("manifest.json", b"primeiro", substituir=True)
    diretorio.escrever("manifest.json", b"segundo", substituir=True)
    assert diretorio.ler("manifest.json") == b"segundo"
    assert stat.S_IMODE((diretorio.temporario / "manifest.json").stat().st_mode) == 0o600


def test_falha_fchmod_fecha_descritor_sem_alterar_sentinela(diretorio, tmp_path, monkeypatch):
    sentinela = tmp_path / "sentinela"
    sentinela.write_bytes(b"intacto")
    antes = len(os.listdir("/proc/self/fd"))

    def falhar(_fd, _modo):
        raise OSError("falha sintetica de fchmod")

    monkeypatch.setattr(os, "fchmod", falhar)
    with pytest.raises(OSError, match="falha sintetica de fchmod"):
        diretorio.escrever("dados.txt", b"novo")
    assert len(os.listdir("/proc/self/fd")) == antes
    assert (diretorio.temporario / "dados.txt").read_bytes() == b""
    assert sentinela.read_bytes() == b"intacto"
