import os
import socket

import pytest

from src.normative_cluster.diretorio import CaminhoNaoConfinado, DiretorioExecucao


@pytest.fixture
def diretorio(tmp_path):
    diretorio = DiretorioExecucao(tmp_path / "raiz", "leitura")
    diretorio.__enter__()
    return diretorio


def test_leitura_regular(diretorio):
    diretorio.escrever("dados.txt", b"conteudo")
    assert diretorio.ler("dados.txt") == b"conteudo"


@pytest.mark.parametrize("nome", ["", "/tmp/fora", "../fora", "a/b", "a..b", "MAIUSCULO", "a\\b"])
def test_nome_invalido(diretorio, nome):
    with pytest.raises(CaminhoNaoConfinado):
        diretorio.ler(nome)


@pytest.mark.parametrize("alvo", ["interno", "externo", "pendente"])
def test_link_recusado(diretorio, tmp_path, alvo):
    interno = diretorio.temporario / "interno.txt"
    interno.write_bytes(b"interno")
    externo = tmp_path / "sentinela"
    externo.write_bytes(b"sentinela externa")
    destino = {"interno": interno, "externo": externo, "pendente": tmp_path / "ausente"}[alvo]
    (diretorio.temporario / "link.txt").symlink_to(destino)
    with pytest.raises(CaminhoNaoConfinado):
        diretorio.ler("link.txt")
    assert externo.read_bytes() == b"sentinela externa"


@pytest.mark.parametrize("tipo", ["diretorio", "fifo", "socket"])
def test_especial_recusado_sem_vazar_fd(diretorio, tipo):
    caminho = diretorio.temporario / "especial"
    sock = None
    if tipo == "diretorio":
        caminho.mkdir()
    elif tipo == "fifo":
        os.mkfifo(caminho)
    else:
        sock = socket.socket(socket.AF_UNIX)
        fd = os.open(diretorio.temporario, os.O_RDONLY | os.O_DIRECTORY)
        try:
            sock.bind(f"/proc/self/fd/{fd}/especial")
        finally:
            os.close(fd)
    try:
        antes = len(os.listdir("/proc/self/fd"))
        with pytest.raises(CaminhoNaoConfinado):
            diretorio.ler("especial")
        assert len(os.listdir("/proc/self/fd")) == antes
    finally:
        if sock is not None:
            sock.close()


def test_fstat_falha_fecha_fd(diretorio, monkeypatch):
    diretorio.escrever("dados.txt", b"x")
    antes = len(os.listdir("/proc/self/fd"))
    def falhar(_fd):
        raise OSError("falha sintetica")
    monkeypatch.setattr(os, "fstat", falhar)
    with pytest.raises(OSError, match="falha sintetica"):
        diretorio.ler("dados.txt")
    assert len(os.listdir("/proc/self/fd")) == antes
