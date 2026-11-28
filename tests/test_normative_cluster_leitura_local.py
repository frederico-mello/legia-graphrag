"""Fatia A: leitura local sintetica sem CLI/produtos; falhas em fixtures descartaveis."""

import hashlib
import json
import os
from dataclasses import replace

import pytest

from src.normative_cluster import leitura_local as local, validacao_retrato
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.contrato import RegistrosRetrato, calcular_snapshot_id
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.relacoes import derivar_registros
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico


def gravar_json(caminho, valor):
    caminho.write_bytes((json.dumps(valor, ensure_ascii=False, sort_keys=True) + "\n").encode())


@pytest.fixture
def retrato(tmp_path):
    acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    return exportar_retrato(acesso, tmp_path / "saidas", "entrada", versoes={})


def alterar_manifesto(retrato, mudar):
    m = json.loads((retrato / "manifest.json").read_bytes())
    mudar(m)
    gravar_json(retrato / "manifest.json", m)


def alterar_dados(retrato, nome, mudar):
    caminho = retrato / nome
    linhas = [json.loads(linha) for linha in caminho.read_bytes().splitlines()]
    mudar(linhas)
    caminho.write_bytes(b"".join((json.dumps(r, ensure_ascii=False) + "\n").encode() for r in linhas))
    dados = caminho.read_bytes()
    alterar_manifesto(retrato, lambda m: m["arquivos"][nome].update(
        sha256=hashlib.sha256(dados).hexdigest(), bytes=len(dados), registros=len(linhas)))


def recusa(retrato, check, categoria="inconsistencia"):
    with pytest.raises(local.LeituraLocalRecusada) as erro:
        local.ler_retrato_sintetico(retrato)
    assert erro.value.verificacao == check
    assert erro.value.categoria == categoria


@pytest.mark.parametrize("optin", [False, True])
def test_retrato_existente_padrao_optin_e_bytes_retidos(tmp_path, optin):
    acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    caminho = exportar_retrato(acesso, tmp_path / "raiz", "entrada", versoes={}, auditoria=optin)
    antes = {p.name: p.read_bytes() for p in caminho.iterdir()}
    recebido = local.ler_retrato_sintetico(caminho)
    assert recebido._bytes == antes
    assert recebido.normas == tuple(json.loads(l) for l in antes["normas.jsonl"].splitlines())
    assert recebido.snapshot_id == recebido.manifesto["snapshot_id"]
    assert recebido.declaracoes_historicas == ("C1_constraint", "C7_acesso", "C10_perfil", "C9_NEXT_CHUNK")
    aud = auditar_normas(recebido.normas)
    regs = derivar_registros(recebido.normas, aud, recebido.relacoes_normativas, carregar_lexico())
    assert len(regs) == 1 and regs[0]["decisao_de_uso"] == "nao_elegivel"
    assert {p.name: p.read_bytes() for p in caminho.iterdir()} == antes


def test_consumidor_incluido_duplicatas_ordem_e_snapshot(tmp_path):
    grafo = gerar_grafo_sintetico()
    normas = tuple(dict(n, full_text="Revoga a Lei 1/2000." if n["id_norma"] == "9002" else "Corpo sintetico unico.") for n in grafo.normas)
    chunks = tuple(dict(c, texto="LEI Nº " + ("1" if c["id_norma"] == "9001" else "2") + "/2000")
                   if c["split"] == 0 else c for c in grafo.chunks)
    grafo = replace(grafo, normas=normas, chunks=chunks, relacoes_normativas=grafo.relacoes_normativas * 2)
    acesso = AcessoLeitura(FakeDriver(grafo), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    caminho = exportar_retrato(acesso, tmp_path / "raiz", "entrada", versoes={})
    recebido = local.ler_retrato_sintetico(caminho)
    assert len(recebido.relacoes_normativas) == 2
    aud = auditar_normas(recebido.normas)
    assert aud.u_corpus == ("9001", "9002")
    regs = derivar_registros(recebido.normas, aud, recebido.relacoes_normativas, carregar_lexico())
    assert [r["decisao_de_uso"] for r in regs] == ["entra_no_grafo_induzido"] * 2
    assert regs[0] == regs[1]
    # Nao reler arquivos apos o retorno para auditar/derivar.
    (caminho / "normas.jsonl").write_bytes(b"adulterado")
    assert recebido.normas[0]["full_text"] == "Corpo sintetico unico."


@pytest.mark.parametrize("dados", [b"{", b"\xff", b'{"schema_version":"1","schema_version":"1"}',
                                   b'{"x":NaN}', b'{"x":1e999}'])
def test_manifesto_json_estrito(retrato, dados):
    (retrato / "manifest.json").write_bytes(dados)
    with pytest.raises(local.LeituraLocalRecusada):
        local.ler_retrato_sintetico(retrato)


@pytest.mark.parametrize("campo,valor", [("schema_version", 1), ("schema_version", "2"), ("estado", "falhou"), ("ambiente", None)])
def test_envelope(retrato, campo, valor):
    alterar_manifesto(retrato, lambda m: m.update({campo: valor}))
    recusa(retrato, "envelope")


def test_real_antes_de_congelamento_dados_ou_derivacao(retrato, monkeypatch):
    alterar_manifesto(retrato, lambda m: m.update(ambiente="real", verificacoes=[]))
    (retrato / "normas.jsonl").unlink()
    monkeypatch.setattr(local, "bloco_congelamento", lambda: pytest.fail("guarda chamada em entrada real"))
    recusa(retrato, "ambiente", "fonte_nao_habilitada")


@pytest.mark.parametrize("caso", ["ausente", "duplicado", "falhou", "nome", "tipo"])
@pytest.mark.parametrize("ident", range(1, 13))
def test_declaracoes_c_obrigatorias(retrato, caso, ident):
    def mudar(m):
        v = next(v for v in m["verificacoes"] if v["id"] == f"C{ident}")
        if caso == "ausente":
            m["verificacoes"].remove(v)
        elif caso == "duplicado":
            m["verificacoes"].append(dict(v))
        elif caso == "falhou":
            v["resultado"] = "falhou"
        elif caso == "nome":
            v["nome"] = "outro"
        else:
            v["detalhe"] = None
    alterar_manifesto(retrato, mudar)
    recusa(retrato, "declaracoes")


def test_congelamento_antes_de_declaracoes(retrato):
    alterar_manifesto(retrato, lambda m: (m.update(verificacoes=[]), m["congelamento"]["lexico"].update(sha256="0" * 64)))
    recusa(retrato, "referencia_congelamento", "congelamento")


@pytest.mark.parametrize("nome", local.BASE)
def test_obrigatorio_ausente_io(retrato, nome):
    (retrato / nome).unlink()
    with pytest.raises(FileNotFoundError):
        local.ler_retrato_sintetico(retrato)


@pytest.mark.parametrize("campo,valor", [("bytes", True), ("registros", -1), ("sha256", "invalido")])
def test_metadados_tipos_exatos(retrato, campo, valor):
    alterar_manifesto(retrato, lambda m: m["arquivos"]["normas.jsonl"].update({campo: valor}))
    recusa(retrato, "metadados_arquivo")


@pytest.mark.parametrize("modo", ["hash", "bytes", "quantidade", "json", "duplicada", "nan"])
def test_arquivo_estrito(retrato, modo):
    if modo in ("hash", "bytes", "quantidade"):
        chave, valor = {"hash": ("sha256", "0" * 64), "bytes": ("bytes", 0), "quantidade": ("registros", 3)}[modo]
        alterar_manifesto(retrato, lambda m: m["arquivos"]["normas.jsonl"].update({chave: valor}))
        recusa(retrato, "quantidade_jsonl" if modo == "quantidade" else "hash_bytes")
    else:
        dados = {"json": b"{\n", "duplicada": b'{"x":1,"x":2}\n', "nan": b'{"x":Infinity}\n'}[modo]
        (retrato / "normas.jsonl").write_bytes(dados)
        alterar_manifesto(retrato, lambda m: m["arquivos"]["normas.jsonl"].update(
            sha256=hashlib.sha256(dados).hexdigest(), bytes=len(dados), registros=1))
        with pytest.raises(local.LeituraLocalRecusada):
            local.ler_retrato_sintetico(retrato)


@pytest.mark.parametrize("caso,check", [("split_bool", "C12"), ("ordem_bool", "C12"), ("id_repetido", "C1"),
                                       ("extremo", "C4"), ("rotulo", "C5"), ("ordem", "C9"), ("snapshot", "snapshot")])
def test_invariantes(retrato, caso, check):
    if caso == "snapshot":
        alterar_manifesto(retrato, lambda m: m.update(snapshot_id="snap-divergente"))
    elif caso in ("extremo", "rotulo"):
        alterar_dados(retrato, "relacoes_normativas.jsonl", lambda rs: rs[0].update(
            {"id_destino": "ausente"} if caso == "extremo" else {"rotulos_destino": ["Tema"]}))
    else:
        def mudar(ns):
            if caso == "split_bool": ns[0]["chunks"][0]["split"] = True
            elif caso == "ordem_bool": ns[0]["chunks"][0]["ordem"] = True
            elif caso == "id_repetido": ns[1]["id_norma"] = ns[0]["id_norma"]
            else: ns[0]["chunks"][0]["ordem"] = 5
        alterar_dados(retrato, "normas.jsonl", mudar)
    recusa(retrato, check)


@pytest.mark.parametrize("campo", ["nos_norma", "chunks_vinculados", "isolamento_subgrafo_normativo"])
def test_contagens_e_isolamento(retrato, campo):
    alterar_manifesto(retrato, lambda m: m["contagens"].update({campo: 999}))
    recusa(retrato, "C2_C11")


def test_extras_declarados_nao_suportados_e_nao_declarados_ignorados(retrato):
    (retrato / "extra.txt").symlink_to("ausente")
    assert local.ler_retrato_sintetico(retrato).snapshot_id
    alterar_manifesto(retrato, lambda m: m["arquivos"].update({"extra.txt": {}}))
    recusa(retrato, "arquivo_declarado", "formato_nao_suportado")


@pytest.mark.parametrize("parte", ["raiz", "manifest.json", "normas.jsonl"])
def test_link_recusado_sem_tocar_origem(retrato, tmp_path, parte):
    origem = retrato if parte == "raiz" else retrato / parte
    link = tmp_path / "link" if parte == "raiz" else origem
    if parte != "raiz":
        guardado = origem.with_name(origem.name + ".guardado")
        origem.rename(guardado)
        link.symlink_to(guardado)
    else:
        link.symlink_to(origem, target_is_directory=True)
    recusa(link if parte == "raiz" else retrato, "link_ou_componente_incompativel", "caminho")


@pytest.mark.parametrize("tipo", ["fifo", "diretorio"])
def test_especial_recusado(retrato, tipo):
    caminho = retrato / "normas.jsonl"
    caminho.unlink()
    os.mkfifo(caminho) if tipo == "fifo" else caminho.mkdir()
    recusa(retrato, "arquivo_nao_regular", "caminho")


def test_fd_fechados_apos_falha_parse(retrato):
    (retrato / "manifest.json").write_bytes(b"{")
    antes = len(os.listdir("/proc/self/fd"))
    with pytest.raises(local.LeituraLocalRecusada):
        local.ler_retrato_sintetico(retrato)
    assert len(os.listdir("/proc/self/fd")) == antes


def test_relativo_sem_resolve_e_travessia(retrato, monkeypatch):
    monkeypatch.chdir(retrato.parent)
    assert local.ler_retrato_sintetico(retrato.relative_to(retrato.parent)).snapshot_id
    recusa(retrato / ".." / retrato.name, "travessia", "caminho")


@pytest.mark.parametrize("caso", ["par", "csv", "resumo"])
def test_opcionais_declarados_conferidos(tmp_path, caso):
    acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    caminho = exportar_retrato(acesso, tmp_path / "raiz", "entrada", versoes={}, auditoria=True)
    if caso == "par":
        alterar_manifesto(caminho, lambda m: m["arquivos"].pop("resumo_auditoria.json"))
        recusa(caminho, "opcionais")
    else:
        nome = "auditoria.csv" if caso == "csv" else "resumo_auditoria.json"
        dados = (caminho / nome).read_bytes()
        dados = dados.replace(b"false", b"true", 1) if caso == "csv" else dados.replace(b'"u_corpus_n": 0', b'"u_corpus_n": 1')
        (caminho / nome).write_bytes(dados)
        alterar_manifesto(caminho, lambda m: m["arquivos"][nome].update(
            sha256=hashlib.sha256(dados).hexdigest(), bytes=len(dados)))
        recusa(caminho, "conteudo_auditoria" if caso == "csv" else "conteudo_resumo")


def test_alteracao_observavel_durante_leitura(retrato, monkeypatch):
    original = os.read
    alterado = False
    def ler(fd, tamanho):
        nonlocal alterado
        dados = original(fd, tamanho)
        if not alterado and dados:
            alterado = True
            with (retrato / "manifest.json").open("ab") as arquivo:
                arquivo.write(b" ")
        return dados
    monkeypatch.setattr(os, "read", ler)
    recusa(retrato, "arquivo_alterado")


def test_falha_read_preserva_primario_com_close_falho(retrato, monkeypatch):
    original = os.close
    erro = RuntimeError("primario sintetico")
    def ler(*args):
        raise erro
    def fechar(fd):
        original(fd)
        raise OSError("secundario sintetico")
    monkeypatch.setattr(os, "read", ler)
    # So falhar close para arquivo; fechamento de componentes ocorre antes do read.
    def close_arquivo(fd):
        import stat
        if stat.S_ISREG(os.fstat(fd).st_mode):
            fechar(fd)
        else:
            original(fd)
    monkeypatch.setattr(os, "close", close_arquivo)
    with pytest.raises(RuntimeError) as captura:
        local.ler_retrato_sintetico(retrato)
    assert captura.value is erro


def test_link_pendente_e_socket(retrato, tmp_path):
    import socket
    caminho = retrato / "normas.jsonl"
    caminho.unlink()
    caminho.symlink_to(tmp_path / "ausente")
    recusa(retrato, "link_ou_componente_incompativel", "caminho")
    caminho.unlink()
    sock = socket.socket(socket.AF_UNIX)
    fd = os.open(retrato, os.O_RDONLY | os.O_DIRECTORY)
    try:
        sock.bind(f"/proc/self/fd/{fd}/normas.jsonl")
        recusa(retrato, "link_ou_componente_incompativel", "caminho")
    finally:
        os.close(fd)
        sock.close()


def test_hash_precede_schema_e_tipo_precede_snapshot(retrato):
    (retrato / "normas.jsonl").write_bytes(b"{")
    recusa(retrato, "hash_bytes")


def test_tipo_precede_snapshot(retrato):
    alterar_dados(retrato, "normas.jsonl", lambda ns: ns[0]["chunks"][0].update(split=True))
    alterar_manifesto(retrato, lambda m: m.update(snapshot_id="divergente"))
    recusa(retrato, "C12")


def test_envelope_precede_real(retrato):
    alterar_manifesto(retrato, lambda m: m.update(schema_version="2", ambiente="real"))
    recusa(retrato, "envelope")


def test_prefixo_exportado_sem_hifen(tmp_path):
    grafo = gerar_grafo_sintetico()
    pagina = dict(grafo.normas[0], id_norma="pag-1", full_text="Pagina sintetica.")
    chunk = dict(grafo.chunks[0], id_norma="pag-1", chunk_id="pag-1-chunk-0000", texto="Pagina sintetica.")
    grafo = replace(grafo, normas=grafo.normas + (pagina,), chunks=grafo.chunks + (chunk,))
    acesso = AcessoLeitura(FakeDriver(grafo), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    caminho = exportar_retrato(acesso, tmp_path / "raiz", "entrada", versoes={})
    recebido = local.ler_retrato_sintetico(caminho)
    assert recebido.manifesto["contagens"]["prefixos"] == {"numerico": 2, "pag": 1}
    assert "pag-1" not in auditar_normas(recebido.normas).u_corpus


@pytest.mark.parametrize("caso,check", [("prefixo", "C8"), ("inventario", "C2"), ("barra", "C6"),
                                       ("perfil", "historico_perfil"), ("sessao", "historico_acesso")])
def test_metadados_e_invariantes_adicionais(retrato, caso, check):
    def mudar(m):
        if caso == "prefixo": m["contagens"]["prefixos"] = {"outro": 2}
        elif caso == "inventario": m["contagens"]["inventario_relacoes"][0]["total"] = True
        elif caso == "barra": m["ids_nao_canonicos"] = ["inventado/2000"]
        elif caso == "perfil": m["origem"]["papeis"].append("admin")
        else: m["acesso"]["sessoes"] = True
    alterar_manifesto(retrato, mudar)
    recusa(retrato, check)


def test_programacao_nao_reclassificada(retrato, monkeypatch):
    erro = RuntimeError("bug sintetico")
    def falhar(*args):
        raise erro
    monkeypatch.setattr(validacao_retrato, "calcular_snapshot_id", falhar)
    with pytest.raises(RuntimeError) as captura:
        local.ler_retrato_sintetico(retrato)
    assert captura.value is erro


def test_ordem_dos_conjuntos_nao_normalizada(retrato):
    alterar_dados(retrato, "normas.jsonl", lambda ns: ns.reverse())
    # Reordenar sem atualizar identidade deve falhar: leitor nao reordena para esconder divergencia.
    recusa(retrato, "snapshot")


def test_arquivo_declarado_travessia(retrato):
    alterar_manifesto(retrato, lambda m: m["arquivos"].update({"../fora": {}}))
    recusa(retrato, "nome_arquivo", "caminho")


def test_erro_io_nao_reclassificado(retrato, monkeypatch):
    erro = PermissionError("IO sintetico")
    def falhar(*args):
        raise erro
    monkeypatch.setattr(os, "read", falhar)
    with pytest.raises(PermissionError) as captura:
        local.ler_retrato_sintetico(retrato)
    assert captura.value is erro


@pytest.mark.parametrize("rotulos", [["Norma"], [], ["Chunk"], ["Norma", "Chunk"]])
def test_origem_tematica_com_hash_e_snapshot_coerentes(tmp_path, rotulos):
    grafo = replace(gerar_grafo_sintetico(), relacoes_tema=({
        "id_origem": "9001", "id_destino_no": "tema-sintetico", "tipo": "REGULAMENTA",
        "rotulos_destino": ["Tema"], "propriedades": {},
    },))
    acesso = AcessoLeitura(FakeDriver(grafo), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    caminho = exportar_retrato(acesso, tmp_path / "raiz", "entrada", versoes={})
    alterar_dados(caminho, "relacoes_tema.jsonl", lambda rs: rs[0].update(rotulos_origem=rotulos))
    conjuntos = {nome: [json.loads(linha) for linha in (caminho / nome).read_bytes().splitlines()]
                 for nome in local.BASE}
    registros = RegistrosRetrato(normas=conjuntos["normas.jsonl"],
                                      relacoes_normativas=conjuntos["relacoes_normativas.jsonl"],
                                      relacoes_tema=conjuntos["relacoes_tema.jsonl"])
    alterar_manifesto(caminho, lambda m: m.update(snapshot_id=calcular_snapshot_id(registros)))
    antes = {p.name: p.read_bytes() for p in caminho.iterdir()}
    if rotulos == ["Norma"]:
        recebido = local.ler_retrato_sintetico(caminho)
        assert recebido.relacoes_tema[0]["rotulos_origem"] == ["Norma"]
    else:
        recusa(caminho, "C5")
    assert {p.name: p.read_bytes() for p in caminho.iterdir()} == antes


@pytest.mark.parametrize("dados", [b'"\\ud800"', b'"\\udfff"', b'{"\\ud800":0}'])
def test_surrogate_isolado_recusado_no_parser(dados):
    with pytest.raises(local.LeituraLocalRecusada, match="json_unicode"):
        local._json(dados)


def test_par_surrogate_valido_aceito():
    assert local._json(b'"\\ud83d\\ude00"') == "\U0001f600"


def test_inteiro_acima_limite_python_sem_alterar_global():
    import sys
    limite = sys.get_int_max_str_digits()
    if limite == 0:
        pytest.skip("limite de inteiro Python desabilitado; nao alterar global")
    with pytest.raises(local.LeituraLocalRecusada, match="json_inteiro"):
        local._json(b"1" * (limite + 1))


@pytest.mark.parametrize("nome", ["normas.jsonl", "resumo_auditoria.json"])
@pytest.mark.parametrize("dados", [b'{"x":"\\ud800"}\n', b'{"\\udfff":0}\n'])
def test_surrogate_em_dados_e_opcional_no_limite_parser(tmp_path, nome, dados):
    acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    caminho = exportar_retrato(acesso, tmp_path / "raiz", "entrada", versoes={}, auditoria=True)
    (caminho / nome).write_bytes(dados)
    alterar_manifesto(caminho, lambda m: m["arquivos"][nome].update(
        sha256=hashlib.sha256(dados).hexdigest(), bytes=len(dados), registros=1))
    recusa(caminho, "json_unicode")
