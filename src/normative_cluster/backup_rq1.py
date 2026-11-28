"""Cópia seletiva do store de conveniência de 18/11 para o RQ1."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import stat
import tarfile
from pathlib import Path

from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.validacao_retrato import _diretorio, _json

PERFIL = "exploratorio-rq1-backup-20261118"
BACKUP_SHA256 = "21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66"
RAIZ_TAR = "dbms-cc4b78e3-9da4-46ae-ac77-c037398b0dfe"
VERSAO_NEO4J = "2026.04.0"
RECIBO_STORE = "copia-store.json"
SUBARVORES = {("data", "databases", "neo4j"), ("data", "transactions", "neo4j")}
LIMITE_BYTES = 6_000_000_000
NOME = re.compile(r"[A-Za-z0-9_.-]+")


def _partes(nome: str) -> tuple[str, ...]:
    partes = tuple(nome.split("/"))
    if not all(p not in (".", "..") and NOME.fullmatch(p) for p in partes):
        raise ValueError("caminho de store inválido")
    return partes


def _copiar(arquivo, destino: Path, tamanho: int) -> str:
    digest = hashlib.sha256()
    total = 0
    with destino.open("xb") as saida:
        os.fchmod(saida.fileno(), 0o600)
        while bloco := arquivo.read(1024 * 1024):
            total += len(bloco)
            digest.update(bloco)
            saida.write(bloco)
    if total != tamanho:
        raise ValueError("tamanho do membro do store divergente")
    return digest.hexdigest()


def preparar(backup: Path, destino: Path) -> str:
    """Copia apenas o banco neo4j e emite um recibo após conferir o inventário."""
    fd_pai = _diretorio(destino.parent)
    os.close(fd_pai)
    with os.fdopen(os.open(backup, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as fonte:
        antes = os.fstat(fonte.fileno())
        if not stat.S_ISREG(antes.st_mode) or hashlib.file_digest(fonte, "sha256").hexdigest() != BACKUP_SHA256:
            raise ValueError("SHA-256 do backup divergente ou arquivo não regular")
        if shutil.disk_usage(destino.parent).free < LIMITE_BYTES:
            raise ValueError("espaço insuficiente para a cópia seletiva do store")
        destino.mkdir(mode=0o700)
        try:
            fonte.seek(0)
            inventario, vistos = {}, set()
            total = 0
            with tarfile.open(fileobj=fonte, mode="r|gz") as tar:
                for membro in tar:
                    prefixo = membro.name.split("/")[:4]
                    if len(prefixo) != 4 or prefixo[0] != RAIZ_TAR or tuple(prefixo[1:]) not in SUBARVORES:
                        continue
                    partes = _partes(membro.name)[1:]
                    if partes in vistos or not (membro.isdir() or membro.type in (tarfile.REGTYPE, tarfile.AREGTYPE)) or membro.issparse():
                        raise ValueError("tipo ou nome de membro do store recusado")
                    vistos.add(partes)
                    if membro.isdir():
                        continue
                    if len(partes) <= 3 or membro.size < 0:
                        raise ValueError("membro regular do store inválido")
                    total += membro.size
                    if total > LIMITE_BYTES:
                        raise ValueError("store excede o limite de extração")
                    arquivo = destino.joinpath(*partes)
                    for nivel in range(1, len(partes)):
                        destino.joinpath(*partes[:nivel]).mkdir(mode=0o700, exist_ok=True)
                    with tar.extractfile(membro) as conteudo:
                        digest = _copiar(conteudo, arquivo, membro.size)
                    inventario["/".join(partes)] = {"bytes": membro.size, "sha256": digest}
            depois = os.fstat(fonte.fileno())
            if (antes.st_size, antes.st_mtime_ns, antes.st_ctime_ns) != (depois.st_size, depois.st_mtime_ns, depois.st_ctime_ns):
                raise ValueError("backup modificado durante a cópia")
            if {tuple(p.split("/")[:3]) for p in inventario} != SUBARVORES:
                raise ValueError("store ou logs transacionais ausentes")
            dados = serializar_json({"perfil": PERFIL, "backup_sha256": BACKUP_SHA256, "arquivos": inventario})
            with (destino / RECIBO_STORE).open("xb") as recibo:
                os.fchmod(recibo.fileno(), 0o600)
                recibo.write(dados)
            return sha256_bytes(dados)
        except BaseException:
            shutil.rmtree(destino)
            raise


def verificar_copia(destino: Path, recibo_sha256: str) -> None:
    """Confere os bytes e a ausência de entradas extras antes de abrir a cópia."""
    fd = _diretorio(destino)
    try:
        raiz = os.fstat(fd)
        if raiz.st_uid != os.geteuid() or stat.S_IMODE(raiz.st_mode) != 0o700:
            raise ValueError("store deve pertencer ao usuário efetivo e ter modo 0700")
    finally:
        os.close(fd)
    recibo = destino / RECIBO_STORE
    if not recibo.is_file() or recibo.is_symlink():
        raise ValueError("recibo do store ausente ou inválido")
    dados = recibo.read_bytes()
    meta = _json(dados)
    if (sha256_bytes(dados) != recibo_sha256 or not isinstance(meta, dict)
            or meta.get("perfil") != PERFIL or meta.get("backup_sha256") != BACKUP_SHA256
            or not isinstance(meta.get("arquivos"), dict)):
        raise ValueError("identidade da cópia do store divergente")
    inventario = meta["arquivos"]
    diretorios = {pai.as_posix() for nome in inventario for pai in Path(*_partes(nome)).parents}
    encontrados = set()
    for arquivo in destino.rglob("*"):
        modo = arquivo.lstat().st_mode
        nome = arquivo.relative_to(destino).as_posix()
        if stat.S_ISDIR(modo) and not modo & 0o077:
            if nome not in diretorios:
                raise ValueError("diretório fora do inventário do store")
            continue
        if not stat.S_ISREG(modo) or modo & 0o077 or arquivo.stat().st_nlink != 1:
            raise ValueError("permissão ou tipo de arquivo do store inválido")
        if arquivo == recibo:
            continue
        if _partes(nome)[:3] not in SUBARVORES or nome not in inventario:
            raise ValueError("arquivo fora do inventário do store")
        with arquivo.open("rb") as conteudo:
            if arquivo.stat().st_size != inventario[nome]["bytes"] or hashlib.file_digest(conteudo, "sha256").hexdigest() != inventario[nome]["sha256"]:
                raise ValueError("hash ou tamanho de arquivo do store divergente")
        encontrados.add(nome)
    if encontrados != inventario.keys():
        raise ValueError("inventário da cópia do store incompleto")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("destino", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        digest = preparar(args.backup, args.destino)
        verificar_copia(args.destino, digest)
    except (OSError, ValueError, tarfile.TarError) as erro:
        parser.exit(1, f"Cópia RQ1 recusada: {erro}\n")
    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
