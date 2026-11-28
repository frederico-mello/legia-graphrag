"""Exporta o retrato RQ1 de uma cópia de trabalho em namespace sem rede externa."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from src.normative_cluster.acesso import (
    AMBIENTE_COPIA_OFFLINE, CONSULTAS, HOST_COPIA_OFFLINE, PERFIL_LEITURA, AcessoLeitura,
)
from src.normative_cluster.backup_rq1 import PERFIL, RECIBO_STORE, verificar_copia
from src.normative_cluster.diretorio import ErroDiretorioEstudo, preparar_destino
from src.normative_cluster.entrada_exploratoria import selar_retrato
from src.normative_cluster.exportacao import FalhaExportacaoSanitizada, exportar_retrato

URI = f"bolt://{HOST_COPIA_OFFLINE}"
BANCO = "neo4j"
CONFIG = {
    "dbms.security.auth_enabled": "true",
    "dbms.security.allow_csv_import_from_file_urls": "false",
    "server.databases.read_only": BANCO,
    "server.default_listen_address": "127.0.0.1",
    "server.bolt.listen_address": HOST_COPIA_OFFLINE,
    "server.http.enabled": "false",
    "server.https.enabled": "false",
    "server.backup.enabled": "false",
    "server.metrics.enabled": "false",
    "db.logs.query.enabled": "OFF",
    "server.memory.heap.initial_size": "512m",
    "server.memory.heap.max_size": "2g",
    "server.memory.pagecache.size": "512m",
}


def conferir_namespace(namespace_externo: str) -> None:
    atual = os.readlink("/proc/self/ns/net")
    links = json.loads(subprocess.check_output(["ip", "-json", "link", "show"]))
    if (not re.fullmatch(r"net:\[\d+\]", namespace_externo) or atual == namespace_externo
            or [link["ifname"] for link in links] != ["lo"] or "UP" not in links[0]["flags"]):
        raise ValueError("namespace novo com apenas loopback ativo obrigatório")


def ambiente_local(trabalho: Path, neo4j_home: Path, java_home: Path) -> dict:
    config = dict(CONFIG)
    for item in ("data", "logs", "plugins", "import", "run"):
        config[f"server.directories.{item}"] = str(trabalho / item)
    conf = trabalho / "conf"
    conf.mkdir(mode=0o700)
    (conf / "neo4j.conf").write_text("".join(f"{chave}={valor}\n" for chave, valor in config.items()), encoding="utf-8")
    return {
        "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(trabalho),
        "JAVA_HOME": str(java_home), "NEO4J_HOME": str(neo4j_home), "NEO4J_CONF": str(conf),
    }


def aguardar_bolt(processo: subprocess.Popen, driver) -> None:
    from neo4j.exceptions import ServiceUnavailable

    limite = time.monotonic() + 90
    while processo.poll() is None and time.monotonic() < limite:
        try:
            driver.verify_connectivity()
            return
        except ServiceUnavailable:
            time.sleep(0.5)
    raise ValueError("instância local do Neo4j não iniciou")


def _leitor(processo: subprocess.Popen) -> tuple[str, dict]:
    from neo4j import GraphDatabase

    senha_admin, senha_leitor = (secrets.token_urlsafe(32) for _ in range(2))
    # Usuário inicial do system recém-criado, dentro do namespace privado.
    with GraphDatabase.driver(URI, auth=("neo4j", "neo4j"), connection_timeout=2) as inicial:
        aguardar_bolt(processo, inicial)
        inicial.execute_query("ALTER CURRENT USER SET PASSWORD FROM $inicial TO $nova",
                              inicial="neo4j", nova=senha_admin, database_="system")
    with GraphDatabase.driver(URI, auth=("neo4j", senha_admin)) as admin:
        estados, _, _ = admin.execute_query(
            "SHOW DATABASE neo4j YIELD access, currentStatus RETURN access, currentStatus", database_="system",
        )
        if len(estados) != 1 or estados[0]["access"] != "read-only" or estados[0]["currentStatus"] != "online":
            raise ValueError("a cópia de trabalho precisa estar online e somente leitura")
        # Remove os grants padrão somente do system recém-criado.
        for papel in ("reader", "PUBLIC"):
            comandos, _, _ = admin.execute_query(
                f"SHOW ROLE {papel} PRIVILEGES AS REVOKE COMMANDS", database_="system",
            )
            for comando in comandos:
                admin.execute_query(comando["command"], database_="system")
        for comando in (
            "GRANT ACCESS ON DATABASE neo4j TO reader",
            "GRANT MATCH {*} ON GRAPH neo4j TO reader",
            "GRANT SHOW CONSTRAINT ON DATABASE neo4j TO reader",
        ):
            admin.execute_query(comando, database_="system")
        admin.execute_query(f"CREATE USER {PERFIL_LEITURA} SET PASSWORD $senha CHANGE NOT REQUIRED SET HOME DATABASE neo4j",
                            senha=senha_leitor, database_="system")
        admin.execute_query(f"GRANT ROLE reader TO {PERFIL_LEITURA}", database_="system")
        metadados = {
            chave: [dict(r) for r in admin.execute_query(CONSULTAS[consulta], database_=banco)[0]]
            for chave, consulta, banco in (
                ("bancos", "bancos", "system"),
                ("privilegios", "privilegios_papel_leitor", "system"),
                ("versao", "versao_servidor", "neo4j"),
            )
        }
    return senha_leitor, metadados


def _coletar(trabalho: Path, env: dict, raiz: Path, store_sha256: str) -> tuple[Path, str]:
    from neo4j import GraphDatabase

    with (trabalho / "console.log").open("wb") as log:
        processo = subprocess.Popen([str(Path(env["NEO4J_HOME"]) / "bin/neo4j"), "console"],
                                    cwd=trabalho, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            senha, metadados = _leitor(processo)
            with GraphDatabase.driver(URI, auth=(PERFIL_LEITURA, senha), max_transaction_retry_time=0) as driver:
                acesso = AcessoLeitura(driver, BANCO, host=HOST_COPIA_OFFLINE, ambiente=AMBIENTE_COPIA_OFFLINE)
                pacote = exportar_retrato(acesso, raiz, PERFIL, segredos_exatos=(senha,),
                                          _sanitizar_falhas_operacionais=True, metadados_offline=metadados)
            return pacote, selar_retrato(pacote, store_sha256)
        finally:
            processo.terminate()
            try:
                processo.wait(timeout=30)
            except subprocess.TimeoutExpired:
                processo.kill()
                processo.wait()


def materializar(store: Path, recibo_sha256: str, raiz: Path, neo4j_home: Path, java_home: Path,
                 *, aceite_licenca: str, namespace_externo: str) -> tuple[Path, str]:
    if aceite_licenca not in ("commercial", "evaluation"):
        raise ValueError("aceite explícito de licença Neo4j Enterprise obrigatório")
    conferir_namespace(namespace_externo)
    destino = preparar_destino(raiz, PERFIL)
    if destino.exists() or destino.is_symlink():
        raise ValueError("destino da materialização já existe")
    verificar_copia(store, recibo_sha256)
    with TemporaryDirectory(prefix="rq1-trabalho-", dir=store.parent) as tmp:
        trabalho = Path(tmp)
        shutil.copytree(store / "data", trabalho / "data")
        shutil.copy2(store / RECIBO_STORE, trabalho / RECIBO_STORE)
        verificar_copia(trabalho, recibo_sha256)
        env = ambiente_local(trabalho, neo4j_home, java_home)
        admin = str(neo4j_home / "bin/neo4j-admin")
        subprocess.run([admin, "server", "license", f"--accept-{aceite_licenca}"],
                       cwd=trabalho, env=env, check=True, stdout=sys.stderr)
        subprocess.run([admin, "database", "check", BANCO], cwd=trabalho, env=env, check=True, stdout=sys.stderr)
        return _coletar(trabalho, env, raiz, recibo_sha256)


def main() -> int:
    from neo4j.exceptions import DriverError, Neo4jError

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("raiz", type=Path)
    parser.add_argument("--recibo-sha256", required=True)
    parser.add_argument("--neo4j-home", type=Path, required=True)
    parser.add_argument("--java-home", type=Path, required=True)
    parser.add_argument("--namespace-externo", required=True)
    parser.add_argument("--aceitar-licenca", choices=("commercial", "evaluation"), required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        pacote, digest = materializar(args.store.absolute(), args.recibo_sha256, args.raiz,
                                      args.neo4j_home.resolve(strict=True), args.java_home.resolve(strict=True),
                                      aceite_licenca=args.aceitar_licenca, namespace_externo=args.namespace_externo)
    except (DriverError, Neo4jError) as erro:
        parser.exit(1, f"Materialização RQ1 recusada pelo servidor local ({type(erro).__name__}).\n")
    except (ValueError, OSError, subprocess.SubprocessError, ErroDiretorioEstudo, FalhaExportacaoSanitizada) as erro:
        parser.exit(1, f"Materialização RQ1 recusada: {erro}\n")
    print(f"{digest}  {pacote}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
