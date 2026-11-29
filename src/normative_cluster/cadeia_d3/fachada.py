"""Fachada C2: o único cliente da instância efêmera (tarefas 3.2 a 3.4; design.md, decisão 3).

Este módulo roda como **processo próprio** (`python -m src.normative_cluster.cadeia_d3.fachada`),
iniciado pelo ciclo. Antes de importar o driver ou abrir qualquer socket, o processo se isola em
um namespace de rede novo, em que só existe `lo`. Dali ele não alcança a origem, o loopback do
host nem rede alguma. Se o isolamento falhar, a fachada recusa e não tenta outro caminho.

O contêiner da instância também só tem `lo` (`--network none`) e não publica porta. A fachada
fala Bolt com o loopback **da instância** por uma ponte: um socket de escuta no loopback privado
do próprio processo, ligado por tubos (`exec` do runtime, entrada e saída padrão) a uma conexão
feita dentro do contêiner para `127.0.0.1:7687`. Não há endereço padrão: o nome do contêiner é
argumento obrigatório, e nenhuma variável `NEO4J_*` do ambiente é lida.

Papéis (decisão 3):

- administrador da instância descartável: confirma `online`/`read-only`, remove os privilégios
  padrão, cria o leitor e coleta bancos, privilégios do papel e versão. Não lê o grafo;
- leitor `legia_leitura`: `ACCESS`, `MATCH` e `SHOW CONSTRAINT` no banco `neo4j`. Confirma a
  própria identidade e extrai os dados em uma única transação de leitura;
- sondagem de escrita: instrução fixa e nomeada, tentada pelo leitor antes da coleta. O servidor
  tem de recusá-la; se aceitar, a transação é desfeita e a tentativa para sem coletar.

As senhas são geradas aqui, vivem só na memória deste processo e entram na varredura das saídas.
"""

from __future__ import annotations

import fcntl
import json
import os
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Mapping

from src.normative_cluster.acesso import CONSULTAS, PERFIL_LEITURA
from src.normative_cluster.cadeia_d3 import conteiner, emissor, recibos
from src.normative_cluster.cadeia_d3.recusa import RecusaD3

SONDAGEM_NOME = "sondagem_escrita_inocua"
# Instrução fixa. Roda em transação explícita que é sempre desfeita, e só contra a instância efêmera.
SONDAGEM_CYPHER = "CREATE (n:SondagemEscritaD3) RETURN 1 AS sondagem"
_ACOES_PERMITIDAS = {"access": "ACCESS", "match": "MATCH", "show_constraint": "SHOW CONSTRAINT"}
_CONCESSOES = (
    "GRANT ACCESS ON DATABASE neo4j TO reader",
    "GRANT MATCH {*} ON GRAPH neo4j TO reader",
    "GRANT SHOW CONSTRAINT ON DATABASE neo4j TO reader",
)
_RECUSAS_DE_ESCRITA = frozenset({
    "Neo.ClientError.General.WriteOnReadOnlyAccessDatabase",
    "Neo.ClientError.Security.Forbidden",
})
_SH_PONTE = (
    f"exec 3<>/dev/tcp/{conteiner.BOLT_INTERNO[0]}/{conteiner.BOLT_INTERNO[1]} || exit 7; "
    "cat <&3 & cat >&3; kill $! 2>/dev/null"
)
_SIOCGIFFLAGS, _SIOCSIFFLAGS, _IFF_UP = 0x8913, 0x8914, 0x1
_ESPERA_BOLT = 180.0


def isolar_rede() -> None:
    """Entra em namespace de usuário e de rede novos e exige que só exista `lo`, ativo."""
    try:
        uid, gid = os.getuid(), os.getgid()
        os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET)
        Path("/proc/self/setgroups").write_text("deny")
        Path("/proc/self/uid_map").write_text(f"{uid} {uid} 1")
        Path("/proc/self/gid_map").write_text(f"{gid} {gid} 1")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sonda:
            pedido = struct.pack("16sH", b"lo", 0)
            ativos = struct.unpack("16sH", fcntl.ioctl(sonda, _SIOCGIFFLAGS, pedido))[1]
            fcntl.ioctl(sonda, _SIOCSIFFLAGS, struct.pack("16sH", b"lo", ativos | _IFF_UP))
    except (OSError, AttributeError):
        raise RecusaD3("fachada", "isolamento_de_rede_indisponivel") from None
    conferir_so_loopback()


def conferir_so_loopback() -> None:
    if [nome for _, nome in socket.if_nameindex()] != ["lo"]:
        raise RecusaD3("fachada", "interface_de_rede_alem_de_loopback")


class Ponte:
    """Liga o loopback privado da fachada ao loopback da instância, por tubos do `exec` do runtime."""

    def __init__(self, docker: conteiner.Docker, nome: str) -> None:
        self._comando = docker.comando(["exec", "--interactive", nome, "bash", "-c", _SH_PONTE])
        self._escuta = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._escuta.bind(("127.0.0.1", 0))
        self._escuta.listen(16)
        self.porta = self._escuta.getsockname()[1]
        self._processos: list[subprocess.Popen] = []
        self._fechada = False
        threading.Thread(target=self._aceitar, daemon=True).start()

    @property
    def uri(self) -> str:
        return f"bolt://127.0.0.1:{self.porta}"

    def _aceitar(self) -> None:
        while not self._fechada:
            try:
                conexao, _ = self._escuta.accept()
            except OSError:
                return
            threading.Thread(target=self._ligar, args=(conexao,), daemon=True).start()

    def _ligar(self, conexao: socket.socket) -> None:
        try:
            processo = subprocess.Popen(self._comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0)
        except OSError:
            conexao.close()
            return
        self._processos.append(processo)

        def ida() -> None:
            try:
                while dados := conexao.recv(65536):
                    processo.stdin.write(dados)
            except OSError:
                pass
            finally:
                try:
                    processo.stdin.close()
                except OSError:
                    pass

        threading.Thread(target=ida, daemon=True).start()
        try:
            while dados := processo.stdout.read(65536):
                conexao.sendall(dados)
        except OSError:
            pass
        finally:
            try:
                conexao.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            conexao.close()
            try:
                processo.wait(timeout=10)
            except subprocess.TimeoutExpired:
                processo.kill()

    def fechar(self) -> None:
        self._fechada = True
        try:
            self._escuta.close()
        except OSError:
            pass
        for processo in self._processos:
            if processo.poll() is None:
                processo.kill()


def _linhas(driver: Any, consulta: str, banco: str, **parametros: Any) -> list[dict]:
    return [dict(registro) for registro in driver.execute_query(consulta, database_=banco, **parametros)[0]]


def _trocar_senha_inicial(uri: str, nova: str) -> None:
    """Usuário inicial do `system` recém-criado da instância descartável; não é credencial da origem."""
    from neo4j import GraphDatabase
    from neo4j.exceptions import DriverError, Neo4jError

    limite = time.monotonic() + _ESPERA_BOLT
    while True:
        try:
            with GraphDatabase.driver(uri, auth=("neo4j", "neo4j"), connection_timeout=10) as inicial:
                inicial.execute_query("ALTER CURRENT USER SET PASSWORD FROM $inicial TO $nova",
                                      inicial="neo4j", nova=nova, database_="system")
            return
        except (DriverError, Neo4jError, OSError):
            if time.monotonic() >= limite:
                raise RecusaD3("servidor", "servidor_nao_respondeu") from None
            time.sleep(1.0)


def _preparar_leitor(admin: Any, senha_leitor: str) -> tuple[dict, dict]:
    """Papel administrativo local: estado do banco, leitor de menor privilégio e metadados. Não lê o grafo."""
    estados = _linhas(admin, "SHOW DATABASE neo4j YIELD access, currentStatus RETURN access, currentStatus", "system")
    if len(estados) != 1:
        raise RecusaD3("servidor", "banco_nao_online_read_only")
    estado = {"status": str(estados[0]["currentStatus"]), "acesso": str(estados[0]["access"])}
    if estado != {"status": "online", "acesso": "read-only"}:
        raise RecusaD3("servidor", "banco_nao_online_read_only")
    for papel in ("reader", "PUBLIC"):  # remove os privilégios padrão do `system` recém-criado
        for comando in _linhas(admin, f"SHOW ROLE {papel} PRIVILEGES AS REVOKE COMMANDS", "system"):
            admin.execute_query(comando["command"], database_="system")
    for concessao in _CONCESSOES:
        admin.execute_query(concessao, database_="system")
    admin.execute_query(
        f"CREATE USER {PERFIL_LEITURA} SET PASSWORD $senha CHANGE NOT REQUIRED SET HOME DATABASE neo4j",
        senha=senha_leitor, database_="system")
    admin.execute_query(f"GRANT ROLE reader TO {PERFIL_LEITURA}", database_="system")

    efetivos = _linhas(admin, f"SHOW USER {PERFIL_LEITURA} PRIVILEGES", "system")
    privilegios = privilegios_efetivos(efetivos)
    metadados = {
        "bancos": _linhas(admin, CONSULTAS["bancos"], "system"),
        "privilegios": _linhas(admin, CONSULTAS["privilegios_papel_leitor"], "system"),
        "versao": _linhas(admin, CONSULTAS["versao_servidor"], "neo4j"),
    }
    return {"estado_acesso": estado, "privilegios_leitor": privilegios}, metadados


def privilegios_efetivos(linhas: list[Mapping[str, Any]]) -> list[str]:
    """Privilégios efetivos do leitor, como o servidor os reporta. Qualquer coisa fora dos três é recusa."""
    nomes = set()
    for linha in linhas:
        acao, grafo = str(linha.get("action")), linha.get("graph")
        if linha.get("access") != "GRANTED" or acao not in _ACOES_PERMITIDAS or grafo != conteiner.BANCO:
            raise RecusaD3("servidor", "privilegios_do_leitor")
        nomes.add(_ACOES_PERMITIDAS[acao])
    return [nome for nome in recibos.PRIVILEGIOS_LEITOR if nome in nomes]


def sondar_escrita(leitor: Any) -> str:
    """Tenta a escrita fixa com o leitor. Devolve `recusada` ou `aceita`; a transação nunca é confirmada."""
    from neo4j.exceptions import Neo4jError

    with leitor.session(database=conteiner.BANCO, default_access_mode="WRITE") as sessao:
        transacao = sessao.begin_transaction()
        try:
            transacao.run(SONDAGEM_CYPHER).consume()
        except Neo4jError as erro:
            # Só conta como recusa a que o servidor atribui ao banco somente leitura ou à falta de privilégio.
            if str(getattr(erro, "code", "")) not in _RECUSAS_DE_ESCRITA:
                raise RecusaD3("servidor", "sondagem_de_escrita_inconclusiva") from None
            return "recusada"
        finally:
            try:
                transacao.rollback()
            except Exception:  # noqa: BLE001 - desfazer não pode mascarar o resultado da sondagem
                pass
    return "aceita"


def abrir_e_coletar(*, nome: str, perfil: str, recibo: Mapping[str, Any], raiz_coleta: Path,
                    versoes: dict | None, docker: conteiner.Docker) -> dict:
    """Roda com a instância aberta. Devolve o que foi observado; os dados ficam em `raiz_coleta`."""
    from neo4j import GraphDatabase

    conferir_so_loopback()
    senha_admin, senha_leitor = (secrets.token_urlsafe(32) for _ in range(2))
    ponte = Ponte(docker, nome)
    try:
        _trocar_senha_inicial(ponte.uri, senha_admin)
        with GraphDatabase.driver(ponte.uri, auth=("neo4j", senha_admin)) as admin:
            abertura, metadados = _preparar_leitor(admin, senha_leitor)
        with GraphDatabase.driver(ponte.uri, auth=(PERFIL_LEITURA, senha_leitor),
                                  max_transaction_retry_time=0) as leitor:
            abertura["sondagem_escrita"] = {"instrucao": SONDAGEM_NOME, "resultado": sondar_escrita(leitor)}
            recibos.conferir_condicoes_do_servidor(abertura)  # sondagem aceita interrompe sem coletar
            abertura["consultas_executadas"] = emissor.coletar(
                perfil=perfil, recibo=recibo, driver=emissor.DriverEfemero(leitor), raiz_coleta=raiz_coleta,
                versoes=versoes, metadados=metadados, segredos=(senha_admin, senha_leitor))
        return abertura
    finally:
        ponte.fechar()


def main() -> int:
    """Lê os parâmetros (sem segredos) da entrada padrão e escreve o resultado, só com códigos, na saída."""
    try:
        with emissor.falha_fechada():
            isolar_rede()
            pedido = json.loads(sys.stdin.buffer.read())
            if set(pedido) != {"conteiner", "perfil", "recibo_l0", "raiz_coleta", "versoes", "runtime"}:
                raise RecusaD3("fachada", "pedido_invalido")
            _, recibo = emissor.ler_recibo_l0(Path(pedido["recibo_l0"]))
            abertura = abrir_e_coletar(
                nome=pedido["conteiner"], perfil=pedido["perfil"], recibo=recibo,
                raiz_coleta=Path(pedido["raiz_coleta"]), versoes=pedido["versoes"],
                docker=conteiner.Docker(pedido["runtime"]))
        resposta: dict = {"ok": True, "abertura": abertura}
    except RecusaD3 as recusa:
        resposta = {"ok": False, "elo": recusa.elo, "criterio": recusa.criterio}
    sys.stdout.write(json.dumps(resposta, sort_keys=True) + "\n")
    return 0 if resposta["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
