import os
import socket

import pytest

from src.normative_cluster.diretorio import CaminhoNaoConfinado, DiretorioExecucao


@pytest.fixture
def diretorio(tmp_path):
    ancestral = tmp_path / "ancestral"
    ancestral.mkdir()
    diretorio = DiretorioExecucao(ancestral / "raiz", "leitura")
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


@pytest.mark.parametrize("parte", ["ancestral", "raiz", "subdir", "temporario"])
@pytest.mark.parametrize("substituto", ["externo", "interno", "ausente", "arquivo", "modo"])
def test_cadeia_substituida_recusada(diretorio, tmp_path, monkeypatch, parte, substituto):
    diretorio.escrever("dados.txt", b"original")
    if parte == "ancestral" and substituto == "modo":
        pytest.skip("modo dos ancestrais externos nao integra o contrato")
    caminho = {"ancestral": diretorio.raiz.parent, "raiz": diretorio.raiz,
               "subdir": diretorio.destino.parent, "temporario": diretorio.temporario}[parte]
    externo = tmp_path / "externo"
    externo.mkdir()
    (externo / "dados.txt").write_bytes(b"sentinela")
    guardado = caminho.with_name(caminho.name + "-guardado")
    if substituto == "modo":
        caminho.chmod(0o755)
    else:
        caminho.rename(guardado)
        if substituto == "arquivo":
            caminho.write_bytes(b"arquivo")
        elif substituto in ("externo", "interno"):
            caminho.symlink_to(externo if substituto == "externo" else guardado, target_is_directory=True)
    def nao_ler(*args):
        pytest.fail("os.read chamado antes da recusa")
    monkeypatch.setattr(os, "read", nao_ler)
    try:
        with pytest.raises(CaminhoNaoConfinado):
            diretorio.ler("dados.txt")
        assert (externo / "dados.txt").read_bytes() == b"sentinela"
    finally:
        if substituto == "modo":
            caminho.chmod(0o700)
        else:
            if substituto in ("externo", "interno", "arquivo"):
                caminho.unlink()
            guardado.rename(caminho)


def test_fstat_falha_fecha_fd(diretorio, monkeypatch):
    from types import SimpleNamespace
    from src.normative_cluster import diretorio as modulo_diretorio
    diretorio.escrever("dados.txt", b"x")
    antes = len(os.listdir("/proc/self/fd"))
    def falhar(_fd):
        raise OSError("falha sintetica")
    original = os.fstat
    monkeypatch.setattr(modulo_diretorio, "os", SimpleNamespace(**{**vars(os), "fstat": falhar}))
    assert os.fstat is original
    with pytest.raises(OSError, match="falha sintetica"):
        diretorio.ler("dados.txt")
    assert len(os.listdir("/proc/self/fd")) == antes


@pytest.mark.parametrize("primario", [OSError, KeyboardInterrupt])
@pytest.mark.parametrize("secundario", [OSError, KeyboardInterrupt])
def test_falha_read_preserva_primario_e_nao_repete_close(diretorio, monkeypatch, primario, secundario):
    diretorio.escrever("dados.txt", b"x")
    close_real = os.close
    chamadas = []

    def falhar_read(fd, tamanho):
        raise primario("primario")

    def falhar_close(fd):
        chamadas.append(fd)
        close_real(fd)
        raise secundario("secundario")

    monkeypatch.setattr(os, "read", falhar_read)
    monkeypatch.setattr(os, "close", falhar_close)
    with pytest.raises(primario, match="primario"):
        diretorio.ler("dados.txt")
    assert len(chamadas) == 1


def test_falha_close_apos_leitura_propagada_sem_repeticao(diretorio, monkeypatch):
    diretorio.escrever("dados.txt", b"x")
    close_real = os.close
    chamadas = []

    def falhar_close(fd):
        chamadas.append(fd)
        close_real(fd)
        raise OSError("close falhou")

    monkeypatch.setattr(os, "close", falhar_close)
    with pytest.raises(OSError, match="close falhou"):
        diretorio.ler("dados.txt")
    assert len(chamadas) == 1
