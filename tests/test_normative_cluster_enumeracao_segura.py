import json
import os
import runpy
import socket
import sys

import src.normative_cluster.exportacao as exportacao

import pytest

from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico

from src.normative_cluster.diretorio import CaminhoNaoConfinado, DiretorioExecucao


@pytest.fixture
def diretorio(tmp_path):
    raiz = tmp_path / "raiz"
    diretorio = DiretorioExecucao(raiz, "exec")
    diretorio.__enter__()
    # Nao chamar __exit__: ele publica; tmp_path limpa apenas a arvore sintetica.
    return diretorio


def test_nomes_regulares_ordenados_e_varredura(diretorio):
    diretorio.escrever("z.txt", b"normal")
    diretorio.escrever("a.txt", b"normal")
    assert diretorio.nomes() == ["a.txt", "z.txt"]
    assert diretorio.varrer_credenciais() == {}


@pytest.mark.parametrize("tipo", ["invalido", "interno", "externo", "pendente", "fifo", "socket", "diretorio"])
def test_entrada_invalida_recusada(diretorio, tmp_path, tipo, monkeypatch):
    pasta = diretorio.temporario
    entrada = pasta / ("Invalido" if tipo == "invalido" else "entrada")
    sock = None
    if tipo == "invalido":
        entrada.write_bytes(b"teste")
    elif tipo in ("interno", "externo", "pendente"):
        alvo = (pasta if tipo == "interno" else tmp_path) / "alvo"
        if tipo != "pendente":
            alvo.write_bytes(b"sentinela externa")
        entrada.symlink_to(alvo)
    elif tipo == "fifo":
        os.mkfifo(entrada)
    elif tipo == "socket":
        sock = socket.socket(socket.AF_UNIX)
        monkeypatch.chdir(pasta)
        sock.bind(entrada.name)
    else:
        entrada.mkdir()
    try:
        for operacao in (diretorio.nomes, diretorio.relatorio_varredura, diretorio.varrer_credenciais):
            with pytest.raises(CaminhoNaoConfinado):
                operacao()
    finally:
        if sock is not None:
            sock.close()


@pytest.mark.parametrize("componente", ["temporario", "ancestral"])
def test_substituicao_por_link_externo_completo_recusada(diretorio, tmp_path, componente, monkeypatch):
    temporario = diretorio.temporario
    externo = tmp_path / "externo"
    externo.mkdir(mode=0o700)
    if componente == "temporario":
        alvo = externo
        caminho = temporario
    else:
        caminho = diretorio.raiz
        alvo = externo
        (alvo / temporario.parent.name / temporario.name).mkdir(parents=True, mode=0o700)
        alvo = externo
    pasta_externa = alvo if componente == "temporario" else alvo / temporario.parent.name / temporario.name
    (pasta_externa / "sentinela.txt").write_bytes(b"externo")
    caminho.rename(caminho.with_name(caminho.name + "-original"))
    caminho.symlink_to(alvo, target_is_directory=True)
    def nao_listar(_):
        pytest.fail("diretorio externo listado")
    monkeypatch.setattr(type(temporario), "iterdir", nao_listar)
    for operacao in (diretorio.nomes, diretorio.relatorio_varredura, diretorio.varrer_credenciais):
        with pytest.raises(CaminhoNaoConfinado):
            operacao()


def test_varredura_preserva_escopos_e_nao_expoe_valores(tmp_path, capsys):
    segredo = "sintetico-exato-938472"
    diretorio = DiretorioExecucao(tmp_path / "raiz", "exec", arquivos_corpus=("corpus.jsonl",), segredos_exatos=(segredo,))
    diretorio.__enter__()
    diretorio.escrever("manifest.json", b'{"ok": true}')
    diretorio.escrever("sistema.txt", f"password: ficticio123 {segredo}".encode())
    diretorio.escrever("corpus.jsonl", (json.dumps({"texto": "password: ficticio123"}) + "\n").encode())
    relatorio = diretorio.relatorio_varredura()
    assert relatorio["arquivos"]["manifest.json"]["escopo"] == "sistema"
    assert relatorio["arquivos"]["sistema.txt"]["achados"] == ["atribuicao_de_credencial", "valor_exato_do_segredo_configurado"]
    corpus = relatorio["arquivos"]["corpus.jsonl"]
    assert corpus["escopo"] == "corpus"
    assert corpus["abortos"] == {}
    assert corpus["contagens_por_campo"]["texto"]["atribuicao_de_credencial"] == 1
    assert diretorio.varrer_credenciais() == {"sistema.txt": ["atribuicao_de_credencial", "valor_exato_do_segredo_configurado"]}
    assert segredo not in repr(relatorio)
    assert "ficticio123" not in repr(relatorio)
    assert capsys.readouterr() == ("", "")


def test_substituicao_entre_listagem_e_leitura_recusada(diretorio, tmp_path, monkeypatch):
    diretorio.escrever("entrada.txt", b"interna")
    externo = tmp_path / "externo.txt"
    externo.write_bytes(b"sentinela externa")
    original = diretorio.nomes

    def substituir():
        nomes = original()
        entrada = diretorio.temporario / "entrada.txt"
        entrada.unlink()
        entrada.symlink_to(externo)
        return nomes

    monkeypatch.setattr(diretorio, "nomes", substituir)
    with pytest.raises(CaminhoNaoConfinado):
        diretorio.relatorio_varredura()
    assert externo.read_bytes() == b"sentinela externa"


@pytest.mark.parametrize("fronteira", ["iterdir", "lstat"])
@pytest.mark.parametrize("tipo", [OSError, KeyboardInterrupt])
def test_enumeracao_propaga_primario(diretorio, monkeypatch, fronteira, tipo):
    diretorio.escrever("entrada.txt", b"conteudo-sintetico-nao-expor")
    erro = tipo("falha sintetica de enumeracao")
    lstat_real = os.lstat

    def falhar_iterdir(_):
        raise erro

    def falhar_lstat(caminho, *args, **kwargs):
        if caminho == diretorio.temporario / "entrada.txt":
            raise erro
        return lstat_real(caminho, *args, **kwargs)

    with monkeypatch.context() as patch:
        if fronteira == "iterdir":
            patch.setattr(type(diretorio.temporario), "iterdir", falhar_iterdir)
        else:
            patch.setattr(os, "lstat", falhar_lstat)
        for operacao in (diretorio.nomes, diretorio.relatorio_varredura, diretorio.varrer_credenciais):
            with pytest.raises(tipo) as captura:
                operacao()
            assert captura.value is erro
            assert "conteudo-sintetico-nao-expor" not in str(captura.value)


def test_scan_read_preserva_primario_e_fecha_uma_vez(diretorio, monkeypatch):
    diretorio.escrever("entrada.txt", b"conteudo-sintetico-na-expor")
    primario = KeyboardInterrupt("primario sintetico")
    close_real = os.close
    fechados = []
    antes = len(os.listdir("/proc/self/fd"))

    def falhar_read(*_):
        raise primario

    def falhar_close(fd):
        fechados.append(fd)
        close_real(fd)
        raise OSError("secundario sintetico")

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", falhar_read)
        patch.setattr(os, "close", falhar_close)
        with pytest.raises(KeyboardInterrupt) as captura:
            diretorio.relatorio_varredura()
        assert captura.value is primario
        assert len(fechados) == 1
    assert len(os.listdir("/proc/self/fd")) == antes


@pytest.mark.parametrize("tipo", ["link", "fifo"])
def test_exportacao_recusa_entrada_antes_scan(tmp_path, monkeypatch, capsys, tipo):
    externo = tmp_path / "sentinela.txt"
    conteudo = b"conteudo-externo-sintetico-93742"
    externo.write_bytes(conteudo)
    relatorio_real = DiretorioExecucao.relatorio_varredura
    instancias = []

    def injetar(dirx):
        if not instancias:
            instancias.append(dirx)
            entrada = dirx.temporario / "entrada"
            if tipo == "link":
                entrada.symlink_to(externo)
            else:
                os.mkfifo(entrada)
        return relatorio_real(dirx)

    monkeypatch.setattr(DiretorioExecucao, "relatorio_varredura", injetar)
    acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "sintetico", host="sintetico.invalid:7687", ambiente="sintetico")
    with pytest.raises(CaminhoNaoConfinado) as captura:
        exportar_retrato(acesso, tmp_path / "raiz", "negativa")
    dirx = instancias[0]
    assert not dirx.publicado
    assert list(dirx.destino.iterdir()) == []
    assert not (dirx.temporario / "manifest.json").exists()
    assert (dirx.temporario / "entrada").lstat()
    assert externo.read_bytes() == conteudo
    assert conteudo.decode() not in str(captura.value)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("tipo", ["nome_invalido", "fifo_segredo"])
@pytest.mark.parametrize("consumidor", ["api", "cli"])
def test_diagnosticos_de_nome_nao_expoem_segredos(tmp_path, monkeypatch, capsys, tipo, consumidor):
    segredo = "segredo-sintetico-nome-629371"
    generico = "credencial-sintetica-nome-318245"
    nome = "password=" + generico if tipo == "nome_invalido" else segredo
    sentinela = tmp_path / "sentinela.txt"
    sentinela.write_bytes(b"conteudo-externo-sintetico")
    original_scan = DiretorioExecucao.relatorio_varredura
    original_nomes = DiretorioExecucao.nomes
    original_exportar = exportacao.exportar_retrato
    instancias, erros = [], []

    def injetar(dirx):
        if not instancias:
            instancias.append(dirx)
            entrada = dirx.temporario / nome
            if tipo == "nome_invalido":
                entrada.write_bytes(b"local")
            else:
                os.mkfifo(entrada)
        return original_scan(dirx)

    def observar(dirx):
        try:
            return original_nomes(dirx)
        except CaminhoNaoConfinado as erro:
            erros.append(erro)
            raise

    def com_segredo(*args, **kwargs):
        return original_exportar(*args, **kwargs, segredos_exatos=(segredo,))

    monkeypatch.setattr(DiretorioExecucao, "relatorio_varredura", injetar)
    monkeypatch.setattr(DiretorioExecucao, "nomes", observar)
    if consumidor == "api":
        acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "sintetico", host="sintetico.invalid:7687", ambiente="sintetico")
        with pytest.raises(CaminhoNaoConfinado):
            com_segredo(acesso, tmp_path / "raiz", "diagnostico")
    else:
        # O modulo real importa o wrapper, que apenas fornece o segredo sintetico.
        monkeypatch.setattr(exportacao, "exportar_retrato", com_segredo)
        monkeypatch.setattr(sys, "argv", ["src.normative_cluster", "exportar", "--fonte", "sintetica", "--exec-id", "diagnostico", "--raiz", str(tmp_path / "raiz"), "--json"])
        with pytest.raises(SystemExit) as saida:
            runpy.run_module("src.normative_cluster", run_name="__main__", alter_sys=True)
        assert saida.value.code == 6
    assert len(erros) == 2  # Primeira varredura e nova enumeracao de __exit__.
    mensagem = "nome de arquivo inválido na enumeração" if tipo == "nome_invalido" else "arquivo não regular recusado na enumeração"
    assert all(str(erro) == mensagem for erro in erros)
    captura = capsys.readouterr()
    assert captura.out == ""
    assert captura.err == ("" if consumidor == "api" else f"ERRO: saída recusada: {mensagem}\n")
    for valor in (segredo, generico, nome):
        assert all(valor not in str(erro) for erro in erros)
        assert valor not in captura.err
    dirx = instancias[0]
    assert not dirx.publicado
    assert list(dirx.destino.iterdir()) == []
    assert not (dirx.temporario / "manifest.json").exists()
    assert (dirx.temporario / nome).lstat()
    assert sentinela.read_bytes() == b"conteudo-externo-sintetico"
