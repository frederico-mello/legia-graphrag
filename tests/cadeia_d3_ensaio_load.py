"""Ensaio sintético A/B/C da restauração de L0 (P2), com Neo4j Enterprise nativo e sem dado real.

Não é coletado pelo pytest. Há duas formas de rodar, ambas exigindo o aceite explícito do operador:

    LEGIA_ENSAIO_ACEITE=evaluation PYTHONPATH=src python -m pytest \
        tests/test_cadeia_d3_ensaio_load_docker.py -v -s
    LEGIA_ENSAIO_ACEITE=evaluation PYTHONPATH=src python -m tests.cadeia_d3_ensaio_load

`LEGIA_ENSAIO_ACEITE=evaluation` só pode ser fornecido por quem aceitou pessoalmente, para esta
execução, a licença de avaliação das imagens 2026.04.0 e 2026.10.1 Enterprise. Sem ele nada fala
com o Docker. O ensaio não baixa imagens (`--pull never`), não publica porta, usa só contêineres
`--network none` com `lo`, fala apenas com o daemon local por socket Unix e nunca se conecta a
servidor do host. O banco é sintético (dois nós e uma aresta); dump e backup ficam só em memória
ou em volumes descartáveis, removidos e conferidos inclusive quando um passo falha.

Matriz:
- origem 2026.04.0: grava o grafo sintético, faz backup online `--type=full` com o servidor no ar,
  para o servidor e faz `dump --to-stdout`;
- A: dump restaurado em 2026.10.1 por `load --from-stdin`;
- B: backup full restaurado em 2026.10.1 por `load --from-stdin`;
- C: os mesmos bytes do backup de B, gravados no volume e restaurados por `load --from-path`.
Em cada braço: kernel 2026.10.1 Enterprise, banco `read-only`/`online`, recusa específica da
escrita, nós, rótulos, tipo e direção da aresta, e SHA-256 da entrada igual antes e depois.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import uuid

from src.normative_cluster.cadeia_d3 import conteiner
from tests.cadeia_d3_conteiner_fixtures import DIGEST_ORIGEM, ROTULO_FIXTURE, VERSAO_ORIGEM, _CONF_CRIACAO

ACEITE = "evaluation"
VERSAO_RUNTIME = "2026.10.1"
DUMP_LOAD = ("neo4j-admin", "database", "load", "neo4j")
SEED = ("CREATE (:Norma {id_norma:'fixture-1'})-[:REVOGA]->"
        "(:Norma {id_norma:'fixture-2'});")
NOS = "MATCH (n) RETURN labels(n) AS rotulos, n.id_norma AS id ORDER BY id;"
ARESTAS = ("MATCH (a)-[r]->(b) RETURN a.id_norma AS origem, type(r) AS tipo,"
           " b.id_norma AS destino ORDER BY origem, tipo, destino;")
NOS_ESPERADOS = ['["Norma"], "fixture-1"', '["Norma"], "fixture-2"']
ARESTAS_ESPERADAS = ['"fixture-1", "REVOGA", "fixture-2"']
SONDAGEM = "CREATE (n:SondagemEscritaD3) RETURN 1 AS sondagem;"
RECUSA_RO_NEO = "Neo.ClientError.General.WriteOnReadOnlyAccessDatabase"
RECUSA_RO_GQL = "42N18"
_AMBIENTE_DOCKER = {"DOCKER_HOST": "unix:///var/run/docker.sock"}


def exigir(condicao, motivo):
    if not condicao:
        raise RuntimeError(motivo)


def exigir_aceite():
    exigir(os.getenv("LEGIA_ENSAIO_ACEITE") == ACEITE,
           "O pesquisador deve aceitar pessoalmente a licença evaluation para 2026.04.0 e 2026.10.1 "
           "e declarar LEGIA_ENSAIO_ACEITE=evaluation nesta execução.")


def _docker(*argumentos, entrada=None, prazo=600):
    """Docker do daemon local por socket Unix, ignorando contexto ou host remoto do operador."""
    ambiente = {k: v for k, v in os.environ.items() if k != "DOCKER_CONTEXT"} | _AMBIENTE_DOCKER
    return subprocess.run(["docker", *argumentos], input=entrada, capture_output=True, timeout=prazo,
                          check=False, env=ambiente,
                          stdin=subprocess.DEVNULL if entrada is None else None)


def conferir(ret, passo):
    if ret.stderr:
        print(f"{passo} stderr: {ret.stderr.decode(errors='replace')[-2000:]}", file=sys.stderr, flush=True)
    exigir(ret.returncode == 0, f"{passo}: exit={ret.returncode}; stdout={ret.stdout[:4096]!r}")
    return ret.stdout


def executar(*args, **kwargs):
    return conferir(_docker(*args, **kwargs), " ".join(args))


def _rotulos(nome, sessao):
    rotulos = ["--label", ROTULO_FIXTURE, "--label", f"legia.d3.load={nome}"]
    if sessao:
        rotulos += ["--label", f"ao.session={sessao}"]
    return tuple(rotulos)


def motivo_sem_runtime():
    """Motivo para pular o ensaio nativo, conferido só no daemon local; None quando ele é possível."""
    if shutil.which("docker") is None:
        return "docker não está instalado"
    try:
        for digest in (DIGEST_ORIGEM, conteiner.DIGEST_FIXADO):
            ret = _docker("image", "inspect", "--format", "{{.Id}}", f"neo4j@{digest}", prazo=30)
            if ret.returncode != 0:
                return f"imagem neo4j@{digest[:19]}… ausente no daemon local (o ensaio nunca faz pull)"
    except (OSError, subprocess.SubprocessError):
        return "daemon Docker local não respondeu"
    return None


def remanescentes_do_ensaio():
    """Contêineres, volumes e redes com o rótulo de fixture no daemon local; falha se a consulta falhar."""
    filtro = ("--filter", f"label={ROTULO_FIXTURE}")
    return [item for args in (("ps", "--all", "--quiet"), ("volume", "ls", "--quiet"), ("network", "ls", "--quiet"))
            for item in executar(*args, *filtro).split()]


def remanescentes(nome):
    filtro = ("--filter", f"label=legia.d3.load={nome}")
    return [executar(*args, *filtro, prazo=PRAZO_LIMPEZA).strip() for args in
            (("ps", "-aq"), ("volume", "ls", "-q"), ("network", "ls", "-q"))]


PRAZO_LIMPEZA = 120
TENTATIVAS_LIMPEZA = 3
PAUSA_LIMPEZA = 2.0
_ERROS_DE_RUNTIME = (OSError, subprocess.SubprocessError)


def limpar(caso, nome, volume, original=None):
    """Remove só os recursos desta instância e confere a ausência, com tentativas limitadas.

    Cada remoção e cada conferência isolam suas exceções (inclusive timeout), para que uma não
    impeça a outra. Sem ausência confirmada, falha com os diagnósticos e preserva o erro original.
    """
    diagnosticos = []

    def tentar(*args):
        try:
            ret = _docker(*args, prazo=PRAZO_LIMPEZA)
        except _ERROS_DE_RUNTIME as erro:
            diagnosticos.append(f"{' '.join(args)}: {type(erro).__name__}")
            return
        if ret.returncode and b"No such" not in ret.stderr:
            diagnosticos.append(f"{' '.join(args)}: exit={ret.returncode} "
                                f"{ret.stderr.decode(errors='replace').strip()[-300:]}")

    for tentativa in range(1, TENTATIVAS_LIMPEZA + 1):
        # Remoção só dos nomes desta instância: nunca `prune` nem filtro compartilhado com outro ensaio.
        tentar("rm", "--force", "--volumes", nome)
        tentar("volume", "rm", "--force", volume)
        try:
            sobras = remanescentes(nome)
        except (*_ERROS_DE_RUNTIME, RuntimeError) as erro:
            diagnosticos.append(f"conferência: {type(erro).__name__}: {str(erro)[:300]}")
        else:
            if not any(sobras):
                print(f"{caso}: limpeza conferida", flush=True)
                return
            diagnosticos.append(f"sobras={sobras!r}")
        if tentativa < TENTATIVAS_LIMPEZA:
            time.sleep(PAUSA_LIMPEZA)
    for diagnostico in diagnosticos:
        print(f"{caso}: limpeza: {diagnostico}", file=sys.stderr, flush=True)
    motivo = (f"{caso}: limpeza não confirmada; remover contêiner {nome} e volume {volume}; "
              f"último diagnóstico: {diagnosticos[-1]}")
    if original is not None:
        motivo += f"; erro original: {type(original).__name__}: {str(original)[:300]}"
    raise RuntimeError(motivo) from original


@contextmanager
def instancia(digest, sessao, caso, *, origem=False):
    nome = f"d3-load-{uuid.uuid4().hex[:12]}-{caso.lower()}"
    volume = nome + "-data"
    imagem = f"neo4j@{digest}"
    original = None

    def comando(*args, entrada=None):
        return _docker("exec", *(("-i",) if entrada is not None else ()), nome, *args, entrada=entrada)

    def exec_(*args, entrada=None):
        return conferir(comando(*args, entrada=entrada), f"{caso} {' '.join(args)}")

    def cypher(query, banco="neo4j", *, bruto=False):
        shell = ("cypher-shell", "-a", "bolt://127.0.0.1:7687", "-d", banco, "--format", "plain", query)
        return comando(*shell) if bruto else exec_(*shell).decode().splitlines()

    try:
        executar("volume", "create", *_rotulos(nome, sessao), volume)
        executar("run", "--detach", "--pull", "never", "--network", "none",
                 "--hostname", "d3fx", "--add-host", "d3fx:127.0.0.1", "--name", nome,
                 *_rotulos(nome, sessao), "--user", "7474:7474", "--read-only", "--tmpfs", "/tmp:exec",
                 "--tmpfs", "/logs", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                 "--mount", f"type=volume,source={volume},target=/data",
                 # `eval` é o valor da imagem para a licença evaluation já exigida por `exigir_aceite`.
                 "--env", "NEO4J_CONF=/data/conf", "--env", "NEO4J_ACCEPT_LICENSE_AGREEMENT=eval",
                 "--entrypoint", "/usr/bin/tini", imagem, "--", "sleep", "infinity")
        print(f"{caso}: contêiner={nome} imagem={imagem}", flush=True)
        isolamento = executar("inspect", "--format",
                              "{{.HostConfig.NetworkMode}}|{{json .HostConfig.PortBindings}}", nome)
        exigir(isolamento.strip() in (b"none|{}", b"none|null"), f"{caso}: isolamento {isolamento!r}")
        exigir(exec_("ls", "/sys/class/net").split() == [b"lo"], f"{caso}: interface além de lo")
        conf = [l for l in _CONF_CRIACAO if not l.startswith("server.backup.enabled=")]
        conf += (["server.backup.enabled=true", "server.backup.listen_address=127.0.0.1:6362"]
                 if origem else ["server.backup.enabled=false", "server.databases.read_only=neo4j"])
        exec_("bash", "-c", "mkdir -p /data/conf /data/backup && "
              "{ grep '^server.jvm.additional=' /var/lib/neo4j/conf/neo4j.conf; cat; }"
              " > /data/conf/neo4j.conf", entrada=("\n".join(conf) + "\n").encode())
        yield nome, exec_, comando, cypher
    except Exception as erro:
        original = erro
        try:  # diagnóstico best effort: nunca substitui o erro original
            log = _docker("exec", nome, "tail", "-n", "40", "/data/console.log", prazo=PRAZO_LIMPEZA)
            if log.returncode == 0 and log.stdout:
                print(log.stdout.decode(errors="replace"), file=sys.stderr)
        except _ERROS_DE_RUNTIME as falha:
            print(f"{caso}: log indisponível: {type(falha).__name__}", file=sys.stderr)
        raise
    finally:
        limpar(caso, nome, volume, original)


def iniciar(nome, cypher, versao):
    executar("exec", "--detach", nome, "bash", "-c", "exec neo4j console > /data/console.log 2>&1")
    for _ in range(90):
        pronto = cypher("RETURN 1;", bruto=True)
        if pronto.returncode == 0:
            break
        time.sleep(2)
    conferir(pronto, "espera Bolt interno")
    # `dbms.components()` devolve outros componentes além do kernel; só o kernel identifica o servidor.
    linhas = cypher("CALL dbms.components() YIELD name, versions, edition "
                    "WHERE name = 'Neo4j Kernel' RETURN versions[0], edition;")
    exigir(linhas[1:] == [f'"{versao}", "enterprise"'], f"runtime inesperado: {linhas!r}")
    print(f"{nome}: runtime {linhas[1]}", flush=True)


def grafo(cypher):
    nos, arestas = cypher(NOS), cypher(ARESTAS)
    exigir(nos[1:] == NOS_ESPERADOS, f"nós: {nos!r}")
    exigir(arestas[1:] == ARESTAS_ESPERADAS, f"arestas: {arestas!r}")
    print(f"nós={nos[1:]} arestas dirigidas={arestas[1:]}", flush=True)


def recusa_de_somente_leitura(codigo_saida, erro):
    """Só conta a recusa atribuída ao banco somente leitura; erro genérico ou sucesso não contam."""
    if codigo_saida == 0:
        return False
    if RECUSA_RO_NEO in erro:
        return True
    return bool(re.search(rf"\b{RECUSA_RO_GQL}\b", erro)) and bool(re.search(r"read-only database", erro, re.I))


def verificar_ro(cypher):
    estado = cypher("SHOW DATABASE neo4j YIELD access, currentStatus RETURN access, currentStatus;", "system")
    exigir(estado[1:] == ['"read-only", "online"'], f"estado: {estado!r}")
    prova = cypher(SONDAGEM, bruto=True)
    erro = prova.stderr.decode(errors="replace").strip()
    print(f"sondagem de escrita: exit={prova.returncode}, stderr={erro[:300]}", flush=True)
    exigir(recusa_de_somente_leitura(prova.returncode, erro), "escrita aceita ou recusa não específica")
    grafo(cypher)  # inclui a ausência do nó da sondagem


def extrair(sessao):
    with instancia(DIGEST_ORIGEM, sessao, "origem", origem=True) as (nome, exec_, _, cypher):
        iniciar(nome, cypher, VERSAO_ORIGEM)
        cypher(SEED)
        grafo(cypher)
        # Backup online: o servidor de origem continua no ar durante a cópia.
        exec_("neo4j-admin", "database", "backup", "neo4j", "--type=full",
              "--from=127.0.0.1:6362", "--to-path=/data/backup")
        backup = exec_("bash", "-c", 'set -- /data/backup/*.backup; test "$#" -eq 1 && cat "$1"')
        exec_("bash", "-c", "pkill -TERM -x java && for i in $(seq 1 240); do "
              "pgrep -x java >/dev/null || exit 0; sleep 0.5; done; exit 9")
        dump = exec_("neo4j-admin", "database", "dump", "neo4j", "--to-stdout")
    exigir(backup and dump, "artefato vazio")
    return dump, backup


def sha(dados):
    return hashlib.sha256(dados).hexdigest()


def braco(sessao, caso, dados):
    """Restaura `dados` no runtime e devolve o SHA-256 da entrada, conferido igual antes e depois."""
    antes = sha(dados)
    print(f"{caso}: entrada bytes={len(dados)} sha256={antes}", flush=True)
    try:
        with instancia(conteiner.DIGEST_FIXADO, sessao, caso) as (nome, exec_, _, cypher):
            if caso == "C":
                exec_("bash", "-c", "cat > /data/backup/neo4j.backup && chmod a-w /data/backup/neo4j.backup",
                      entrada=dados)

                def conferir_copia():
                    remoto = exec_("sha256sum", "/data/backup/neo4j.backup").decode().split()[0]
                    print(f"C: sha256 no caminho={remoto}", flush=True)
                    exigir(remoto == antes, f"C: bytes diferentes no caminho: {remoto}")

                conferir_copia()
                try:
                    exec_(*DUMP_LOAD, "--from-path=/data/backup")
                finally:
                    conferir_copia()
            else:
                exec_(*DUMP_LOAD, "--from-stdin", entrada=dados)
            iniciar(nome, cypher, VERSAO_RUNTIME)
            verificar_ro(cypher)
    finally:
        depois = sha(dados)
        print(f"{caso}: sha256 depois={depois}", flush=True)
        exigir(depois == antes, f"{caso}: entrada alterada")
    return antes


def conferir_imagens():
    for digest in (DIGEST_ORIGEM, conteiner.DIGEST_FIXADO):
        imagem = "neo4j@" + digest
        linha = executar("image", "inspect", "--format", "{{.Os}}/{{.Architecture}} {{json .RepoDigests}}", imagem)
        exigir(linha.startswith(b"linux/amd64 ") and imagem.encode() in linha, repr(linha))
        print(linha.decode().strip(), flush=True)


def executar_matriz(sessao=None):
    """Executa origem, A, B e C; devolve hashes e falhas por braço sem interromper os demais braços."""
    exigir_aceite()
    exigir(sessao is None or bool(re.fullmatch(r"[a-zA-Z0-9_.-]+", sessao)), "sessão inválida")
    conferir_imagens()
    dump, backup = extrair(sessao)
    hashes = {"dump": sha(dump), "backup": sha(backup)}
    entradas, falhas = {}, {}
    for caso, dados in (("A", dump), ("B", backup), ("C", backup)):
        try:
            entradas[caso] = braco(sessao, caso, dados)
        except Exception as erro:
            falhas[caso] = str(erro)
            print(f"{caso}: FALHA: {erro}", file=sys.stderr, flush=True)
        else:
            print(f"{caso}: OK", flush=True)
    exigir({"dump": sha(dump), "backup": sha(backup)} == hashes, "artefatos alterados durante a matriz")
    if not falhas:
        exigir(entradas == {"A": hashes["dump"], "B": hashes["backup"], "C": hashes["backup"]},
               f"entradas inesperadas: {entradas!r}")
    return {"hashes": hashes, "entradas": entradas, "falhas": falhas}


def main():
    exigir_aceite()
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    sujo = bool(subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip())
    print(f"HEAD={head or 'desconhecido'} árvore_alterada={sujo}", flush=True)
    resultado = executar_matriz(os.getenv("AO_SESSION_ID") or None)
    print(f"dump sha256={resultado['hashes']['dump']} backup sha256={resultado['hashes']['backup']}", flush=True)
    return int(bool(resultado["falhas"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as erro:
        sys.exit(f"Ensaio não concluído: {erro}")
