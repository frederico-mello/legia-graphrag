"""Verificações offline do harness do ensaio A/B/C; não evidenciam compatibilidade Neo4j.

Rodam em `tests.yml` sem Docker: um runtime falso substitui `_docker` e as instâncias.
"""
from contextlib import contextmanager
import subprocess

import pytest

from tests import cadeia_d3_ensaio_load as ensaio
from tests import test_cadeia_d3_ensaio_load_docker as nativo


def _proibir_docker(monkeypatch):
    monkeypatch.setattr(ensaio, "_docker", lambda *a, **k: pytest.fail("Docker chamado"))
    monkeypatch.setattr(ensaio.subprocess, "run", lambda *a, **k: pytest.fail("subprocesso chamado"))


@pytest.mark.parametrize("valor", [None, "", "commercial", "EVALUATION", "eval"])
def test_sem_aceite_explicito_nada_fala_com_o_docker(monkeypatch, valor):
    if valor is None:
        monkeypatch.delenv("LEGIA_ENSAIO_ACEITE", raising=False)
    else:
        monkeypatch.setenv("LEGIA_ENSAIO_ACEITE", valor)
    _proibir_docker(monkeypatch)
    for chamada in (ensaio.main, ensaio.executar_matriz):
        with pytest.raises(RuntimeError, match="pesquisador"):
            chamada()


def test_modulo_nativo_e_pulado_sem_aceite_antes_de_consultar_o_runtime(monkeypatch):
    monkeypatch.delenv("LEGIA_ENSAIO_ACEITE", raising=False)
    monkeypatch.setattr(nativo.ensaio, "motivo_sem_runtime", lambda: pytest.fail("runtime consultado"))
    assert "aceite" in nativo._motivo()


def _daemon_remoto(monkeypatch, codigo=0):
    """Operador com contexto e host remotos; registra cada chamada ao Docker com o ambiente usado."""
    chamadas = []
    monkeypatch.setenv("LEGIA_ENSAIO_ACEITE", "evaluation")
    monkeypatch.setenv("DOCKER_CONTEXT", "remoto")
    monkeypatch.setenv("DOCKER_HOST", "tcp://10.0.0.1:2375")
    monkeypatch.setattr(ensaio.shutil, "which", lambda nome: "/usr/bin/docker")

    def run(args, **k):
        chamadas.append((args, k["env"]))
        return subprocess.CompletedProcess(args, codigo, b"", b"erro" if codigo else b"")

    monkeypatch.setattr(ensaio.subprocess, "run", run)
    return chamadas


def _so_local(chamadas):
    assert chamadas and all(env["DOCKER_HOST"] == "unix:///var/run/docker.sock" and "DOCKER_CONTEXT" not in env
                            for _, env in chamadas)


def test_com_aceite_e_daemon_remoto_pre_requisitos_e_sobras_consultam_so_o_local(monkeypatch):
    chamadas = _daemon_remoto(monkeypatch)
    assert nativo._motivo() is None  # imagens conferidas no daemon local, não no remoto
    assert [tuple(a[1:3]) for a, _ in chamadas] == [("image", "inspect")] * 2
    assert ensaio.remanescentes_do_ensaio() == []
    assert [a[1] for a, _ in chamadas[2:]] == ["ps", "volume", "network"]
    assert all(f"label={ensaio.ROTULO_FIXTURE}" in a for a, _ in chamadas[2:])
    _so_local(chamadas)


def test_com_aceite_falhas_do_daemon_local_nao_passam_despercebidas(monkeypatch):
    chamadas = _daemon_remoto(monkeypatch, codigo=1)
    assert "ausente no daemon local" in nativo._motivo()
    with pytest.raises(RuntimeError, match="exit=1"):
        ensaio.remanescentes_do_ensaio()
    _so_local(chamadas)


def test_docker_usa_so_o_daemon_local(monkeypatch):
    visto = {}
    monkeypatch.setenv("DOCKER_CONTEXT", "remoto")
    monkeypatch.setenv("DOCKER_HOST", "tcp://10.0.0.1:2375")
    monkeypatch.setattr(ensaio.subprocess, "run", lambda args, **k: visto.update(args=args, env=k["env"]))
    ensaio._docker("ps")
    assert visto["args"] == ["docker", "ps"]
    assert visto["env"]["DOCKER_HOST"] == "unix:///var/run/docker.sock" and "DOCKER_CONTEXT" not in visto["env"]


def test_canais_da_matriz_e_mesmo_backup(monkeypatch):
    chamadas = []
    dump, backup = b"dump simulado", b"backup simulado"

    @contextmanager
    def instancia(digest, sessao, caso):
        assert digest == ensaio.conteiner.DIGEST_FIXADO

        def executar(*args, entrada=None):
            chamadas.append((caso, args, entrada))
            return (ensaio.sha(backup) + "  neo4j.backup").encode()

        yield caso, executar, None, None

    monkeypatch.setattr(ensaio, "instancia", instancia)
    monkeypatch.setattr(ensaio, "iniciar", lambda *a: None)
    monkeypatch.setattr(ensaio, "verificar_ro", lambda *a: None)
    for caso, dados in (("A", dump), ("B", backup), ("C", backup)):
        assert ensaio.braco("sessao", caso, dados) == ensaio.sha(dados)

    assert [c for c in chamadas if c[1][0] == "neo4j-admin"] == [
        ("A", ensaio.DUMP_LOAD + ("--from-stdin",), dump),
        ("B", ensaio.DUMP_LOAD + ("--from-stdin",), backup),
        ("C", ensaio.DUMP_LOAD + ("--from-path=/data/backup",), None),
    ]
    assert [entrada for caso, _, entrada in chamadas if caso == "C" and entrada is not None] == [backup]
    assert [args[0] for caso, args, _ in chamadas if caso == "C"] == [
        "bash", "sha256sum", "neo4j-admin", "sha256sum",
    ]


def test_c_recusa_bytes_diferentes_no_caminho(monkeypatch):
    @contextmanager
    def instancia(digest, sessao, caso):
        yield caso, lambda *a, entrada=None: b"0" * 64 + b"  neo4j.backup", None, None

    monkeypatch.setattr(ensaio, "instancia", instancia)
    monkeypatch.setattr(ensaio, "iniciar", lambda *a: pytest.fail("não deveria iniciar"))
    with pytest.raises(RuntimeError, match="bytes diferentes"):
        ensaio.braco("sessao", "C", b"backup simulado")


class _RuntimeFalso:
    """Registra as chamadas ao Docker; `falhar_em` faz o passo com esse prefixo sair com erro.

    `estourar_em` faz cada passo com um desses prefixos levantar `TimeoutExpired`, como `_docker` real.
    """

    def __init__(self, falhar_em=None, sobras=b"", estourar_em=()):
        self.chamadas, self.falhar_em, self.sobras, self.estourar_em = [], falhar_em, sobras, estourar_em

    def __call__(self, *args, entrada=None, prazo=600):
        self.chamadas.append(args)
        if any(args[:len(p)] == p for p in self.estourar_em):
            raise subprocess.TimeoutExpired(["docker", *args], prazo)
        codigo, saida = 0, b""
        if self.falhar_em and args[:len(self.falhar_em)] == self.falhar_em:
            codigo = 1
        elif args[:2] == ("inspect", "--format"):
            saida = b"none|{}\n"
        elif args[:1] == ("exec",) and args[-2:] == ("ls", "/sys/class/net"):
            saida = b"lo\n"
        elif args[:2] in (("ps", "-aq"), ("volume", "ls")):
            saida = self.sobras
        return subprocess.CompletedProcess(args, codigo, saida, b"falha simulada" if codigo else b"")

    def removidos(self):
        return [a for a in self.chamadas if a[:1] == ("rm",) or a[:2] == ("volume", "rm")]


@pytest.mark.parametrize("onde", ["corpo", "run", "isolamento"])
def test_limpeza_conferida_tambem_quando_um_passo_falha(monkeypatch, onde):
    falhar_em = {"corpo": None, "run": ("run",), "isolamento": ("inspect", "--format")}[onde]
    runtime = _RuntimeFalso(falhar_em)
    monkeypatch.setattr(ensaio, "_docker", runtime)
    with pytest.raises(RuntimeError, match="boom" if onde == "corpo" else "exit=1"):
        with ensaio.instancia("sha256:" + "0" * 64, "sessao-x", "B"):
            raise RuntimeError("boom")
    nome = runtime.chamadas[0][-1].removesuffix("-data")
    assert runtime.removidos() == [("rm", "--force", "--volumes", nome), ("volume", "rm", "--force", nome + "-data")]
    filtros = [a for a in runtime.chamadas if f"label=legia.d3.load={nome}" in a]
    assert [a[:2] for a in filtros] == [("ps", "-aq"), ("volume", "ls"), ("network", "ls")]


def test_rotulos_isolamento_e_sem_pull(monkeypatch):
    runtime = _RuntimeFalso()
    monkeypatch.setattr(ensaio, "_docker", runtime)
    with ensaio.instancia("sha256:" + "0" * 64, "sessao-x", "A"):
        pass
    run = next(a for a in runtime.chamadas if a[:1] == ("run",))
    for par in (("--pull", "never"), ("--network", "none"), ("--cap-drop", "ALL")):
        assert run[run.index(par[0]) + 1] == par[1]
    assert "--publish" not in run and "-p" not in run
    rotulos = {run[i + 1] for i, a in enumerate(run) if a == "--label"}
    assert {ensaio.ROTULO_FIXTURE, "ao.session=sessao-x"} <= rotulos
    assert any(r.startswith("legia.d3.load=d3-load-") for r in rotulos)


def test_sobras_depois_da_remocao_fazem_o_braco_falhar(monkeypatch):
    runtime = _RuntimeFalso(sobras=b"abc123\n")
    monkeypatch.setattr(ensaio, "_docker", runtime)
    monkeypatch.setattr(ensaio.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="limpeza não confirmada.*sobras"):
        with ensaio.instancia("sha256:" + "0" * 64, None, "A"):
            pass
    assert len(runtime.removidos()) == 2 * ensaio.TENTATIVAS_LIMPEZA  # tentativas limitadas, depois falha


def _nome(runtime):
    return runtime.chamadas[0][-1].removesuffix("-data")


def test_timeout_no_rm_nao_impede_remover_o_volume_nem_conferir(monkeypatch):
    """`docker rm` estoura o prazo, mas o daemon concluiu: o volume é removido e a ausência confirmada."""
    runtime = _RuntimeFalso(estourar_em=(("rm",),))
    monkeypatch.setattr(ensaio, "_docker", runtime)
    with pytest.raises(RuntimeError, match="boom") as info:
        with ensaio.instancia("sha256:" + "0" * 64, None, "B"):
            raise RuntimeError("boom")
    assert info.value.__cause__ is None  # limpeza confirmada: só o erro original sobe
    nome = _nome(runtime)
    assert runtime.removidos() == [("rm", "--force", "--volumes", nome), ("volume", "rm", "--force", nome + "-data")]
    assert [a[0] for a in runtime.chamadas if f"label=legia.d3.load={nome}" in a] == ["ps", "volume", "network"]


def test_timeout_persistente_com_sobras_falha_explicita_e_preserva_o_erro_original(monkeypatch, capsys):
    runtime = _RuntimeFalso(sobras=b"abc123\n", estourar_em=(("rm",), ("volume", "rm")))
    monkeypatch.setattr(ensaio, "_docker", runtime)
    monkeypatch.setattr(ensaio.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="limpeza não confirmada") as info:
        with ensaio.instancia("sha256:" + "0" * 64, None, "B"):
            raise ValueError("boom")
    nome = _nome(runtime)
    assert isinstance(info.value.__cause__, ValueError) and "erro original: ValueError: boom" in str(info.value)
    assert nome in str(info.value) and nome + "-data" in str(info.value)  # o que remover à mão
    assert len(runtime.removidos()) == 2 * ensaio.TENTATIVAS_LIMPEZA
    assert "TimeoutExpired" in capsys.readouterr().err


def test_conferencia_impossivel_e_falha_explicita(monkeypatch):
    runtime = _RuntimeFalso(estourar_em=(("ps", "-aq"),))
    monkeypatch.setattr(ensaio, "_docker", runtime)
    monkeypatch.setattr(ensaio.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="limpeza não confirmada.*conferência: TimeoutExpired"):
        with ensaio.instancia("sha256:" + "0" * 64, None, "A"):
            pass
    assert len(runtime.removidos()) == 2 * ensaio.TENTATIVAS_LIMPEZA


def test_conferencia_que_falha_uma_vez_e_retentada(monkeypatch):
    runtime = _RuntimeFalso()
    real = runtime.__call__
    estado = {"falhou": False}

    def instavel(*args, **k):
        if args[:2] == ("ps", "-aq") and not estado["falhou"]:
            estado["falhou"] = True
            return subprocess.CompletedProcess(args, 1, b"", b"daemon ocupado")
        return real(*args, **k)

    monkeypatch.setattr(ensaio, "_docker", instavel)
    monkeypatch.setattr(ensaio.time, "sleep", lambda s: None)
    with ensaio.instancia("sha256:" + "0" * 64, None, "A"):
        pass
    assert len(runtime.removidos()) == 4  # duas rodadas, a segunda confirma


def test_log_indisponivel_nao_substitui_o_erro_original(monkeypatch, capsys):
    runtime = _RuntimeFalso()
    real = runtime.__call__

    def tail_estoura(*args, **k):
        if args[:1] == ("exec",) and "tail" in args:
            runtime.chamadas.append(args)
            raise subprocess.TimeoutExpired(["docker", *args], k.get("prazo"))
        return real(*args, **k)

    monkeypatch.setattr(ensaio, "_docker", tail_estoura)
    with pytest.raises(RuntimeError, match="^boom$") as info:
        with ensaio.instancia("sha256:" + "0" * 64, None, "A"):
            raise RuntimeError("boom")
    assert info.value.__cause__ is None
    assert any(a[:1] == ("exec",) and "tail" in a for a in runtime.chamadas)
    assert len(runtime.removidos()) == 2
    assert "log indisponível: TimeoutExpired" in capsys.readouterr().err


@pytest.mark.parametrize("codigo,erro,esperado", [
    (1, "42N18: syntax error or access rule violation - read-only database. "
        "The database is in read-only mode.", True),
    (1, "Neo.ClientError.General.WriteOnReadOnlyAccessDatabase: No write operations are allowed", True),
    (0, "42N18: read-only database", False),  # escrita aceita
    (1, "The database is in read only mode", False),  # menção genérica, sem código
    (1, "Neo.ClientError.Security.Forbidden: permission denied", False),  # privilégio, não modo RO
    (1, "42N18: syntax error or access rule violation - permission/access denied", False),
    (1, "Connection refused", False),
])
def test_so_a_recusa_especifica_de_somente_leitura_conta(codigo, erro, esperado):
    assert ensaio.recusa_de_somente_leitura(codigo, erro) is esperado


def _cypher(respostas):
    def cypher(query, banco="neo4j", *, bruto=False):
        if bruto:
            return subprocess.CompletedProcess(query, 0, b"", b"")
        return respostas[query.split()[0]]
    return cypher


def test_iniciar_confere_so_o_kernel(monkeypatch):
    monkeypatch.setattr(ensaio, "executar", lambda *a, **k: b"")
    ok = _cypher({"CALL": ["versions[0], edition", '"2026.10.1", "enterprise"']})
    ensaio.iniciar("n", ok, "2026.10.1")
    for linhas in (["versions[0], edition", '"2026.04.0", "enterprise"'],
                   ["versions[0], edition", '"2026.10.1", "community"'],
                   ["versions[0], edition", '"2026.10.1", "enterprise"', '"5", ""']):
        with pytest.raises(RuntimeError, match="runtime inesperado"):
            ensaio.iniciar("n", _cypher({"CALL": linhas}), "2026.10.1")


@pytest.mark.parametrize("nos,arestas", [
    (ensaio.NOS_ESPERADOS, ['"fixture-2", "REVOGA", "fixture-1"']),  # direção invertida
    (ensaio.NOS_ESPERADOS, ['"fixture-1", "REVOGOU", "fixture-2"']),  # outro tipo
    (ensaio.NOS_ESPERADOS + ['["SondagemEscritaD3"], NULL'], ensaio.ARESTAS_ESPERADAS),  # escrita entrou
    (['["Norma"], "fixture-1"'], ensaio.ARESTAS_ESPERADAS),
])
def test_grafo_recusa_conteudo_tipo_ou_direcao_diferentes(nos, arestas):
    respostas = iter([["rotulos, id", *nos], ["origem, tipo, destino", *arestas]])
    with pytest.raises(RuntimeError):
        ensaio.grafo(lambda q, *a, **k: next(respostas))


def test_grafo_aceita_exatamente_o_sintetico():
    respostas = iter([["rotulos, id", *ensaio.NOS_ESPERADOS], ["origem, tipo, destino", *ensaio.ARESTAS_ESPERADAS]])
    ensaio.grafo(lambda q, *a, **k: next(respostas))


def test_matriz_agrega_falhas_e_confere_b_e_c_com_os_mesmos_bytes(monkeypatch):
    monkeypatch.setenv("LEGIA_ENSAIO_ACEITE", "evaluation")
    monkeypatch.setattr(ensaio, "conferir_imagens", lambda: None)
    dump, backup = b"dump", b"backup"
    monkeypatch.setattr(ensaio, "extrair", lambda sessao: (dump, backup))
    vistos = []

    def braco(sessao, caso, dados):
        vistos.append((caso, dados))
        if caso == "A":
            raise RuntimeError("A falhou")
        return ensaio.sha(dados)

    monkeypatch.setattr(ensaio, "braco", braco)
    resultado = ensaio.executar_matriz("sessao")
    assert [c for c, _ in vistos] == ["A", "B", "C"]  # falha em A não interrompe B e C
    assert vistos[1][1] is vistos[2][1] is backup
    assert resultado["falhas"] == {"A": "A falhou"}
    assert resultado["entradas"] == {"B": ensaio.sha(backup), "C": ensaio.sha(backup)}

    monkeypatch.setattr(ensaio, "braco", lambda sessao, caso, dados: ensaio.sha(dados))
    resultado = ensaio.executar_matriz(None)
    assert resultado["falhas"] == {}
    assert resultado["entradas"]["B"] == resultado["entradas"]["C"] == resultado["hashes"]["backup"]


def test_matriz_recusa_sessao_com_caracteres_invalidos(monkeypatch):
    monkeypatch.setenv("LEGIA_ENSAIO_ACEITE", "evaluation")
    monkeypatch.setattr(ensaio, "_docker", lambda *a, **k: pytest.fail("Docker chamado"))
    with pytest.raises(RuntimeError, match="sessão inválida"):
        ensaio.executar_matriz("x; rm -rf /")
