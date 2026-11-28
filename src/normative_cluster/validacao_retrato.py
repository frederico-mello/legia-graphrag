"""Leitura confinada e validação de conteúdo do retrato, sem política de origem."""

from __future__ import annotations

import errno
import json
import math
import os
import re
import stat
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from src.normative_cluster.contrato import (
    RegistrosRetrato, calcular_snapshot_id, canonico, chave_ordem_chunk,
    checar_tipos_declarados, contagens_para_manifesto,
)


class LeituraLocalRecusada(ValueError):
    """Categoria interna, nao codigo CLI novo. Mensagem nao contem dados da entrada."""

    def __init__(self, categoria: str, verificacao: str):
        self.categoria = categoria
        self.verificacao = verificacao
        super().__init__(f"leitura local recusada: {categoria}/{verificacao}")


def _exigir(condicao: bool, check: str, categoria: str = "inconsistencia") -> None:
    if not condicao:
        raise LeituraLocalRecusada(categoria, check)


def _inteiro(valor: Any) -> bool:
    return type(valor) is int and valor >= 0


def _objeto(pares):
    resultado = {}
    for chave, valor in pares:
        _exigir(chave not in resultado, "json_chave_duplicada")
        resultado[chave] = valor
    return resultado


def _json(dados: bytes) -> Any:
    def constante(_):
        raise LeituraLocalRecusada("inconsistencia", "json_numero_nao_finito")
    def real(texto):
        valor = float(texto)
        _exigir(math.isfinite(valor), "json_numero_nao_finito")
        return valor
    def inteiro(texto):
        try:
            return int(texto)
        except ValueError:
            raise LeituraLocalRecusada("inconsistencia", "json_inteiro") from None

    def unicode_valido(valor):
        if isinstance(valor, str):
            _exigir(not any(0xD800 <= ord(c) <= 0xDFFF for c in valor), "json_unicode")
        elif isinstance(valor, dict):
            for chave, item in valor.items():
                unicode_valido(chave)
                unicode_valido(item)
        elif isinstance(valor, list):
            for item in valor:
                unicode_valido(item)

    try:
        resultado = json.loads(dados.decode("utf-8"), object_pairs_hook=_objeto,
                               parse_constant=constante, parse_float=real, parse_int=inteiro)
        unicode_valido(resultado)
        return resultado
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise LeituraLocalRecusada("inconsistencia", "json_invalido") from None


def _abrir(nome, flags, *, dir_fd=None):
    try:
        return os.open(nome, flags | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except OSError as erro:
        if erro.errno in (errno.ELOOP, errno.ENOTDIR, errno.ENXIO):
            raise LeituraLocalRecusada("caminho", "link_ou_componente_incompativel") from None
        # IO continua IO; nao converter falha de disco em exclusao de dados.
        raise


def _fechar(fd: int) -> None:
    primario = sys.exc_info()[0] is not None
    try:
        os.close(fd)
    except BaseException:
        if not primario:
            raise


def _diretorio(caminho: Path) -> int:
    # abspath nao segue links; '..' e recusado antes de normalizar.
    _exigir(".." not in caminho.parts, "travessia", "caminho")
    absoluto = Path(os.path.abspath(caminho))
    fd = _abrir("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for parte in absoluto.parts[1:]:
            novo = _abrir(parte, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
            anterior, fd = fd, novo
            _fechar(anterior)
        return fd
    except BaseException:
        _fechar(fd)
        raise


def _ler(fd_raiz: int, nome: str, esperado: int | None = None) -> bytes:
    _exigir(isinstance(nome, str) and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,80}", nome)
            and ".." not in nome, "nome_arquivo", "caminho")
    fd = _abrir(nome, os.O_RDONLY, dir_fd=fd_raiz)
    try:
        antes = os.fstat(fd)
        _exigir(stat.S_ISREG(antes.st_mode), "arquivo_nao_regular", "caminho")
        blocos = []
        total = 0
        while True:
            tamanho = 1024 * 1024 if esperado is None else min(1024 * 1024, esperado + 1 - total)
            if tamanho <= 0:
                break
            bloco = os.read(fd, tamanho)
            if not bloco:
                break
            blocos.append(bloco)
            total += len(bloco)
        depois = os.fstat(fd)
        assinatura = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        _exigir(assinatura(antes) == assinatura(depois), "arquivo_alterado")
        return b"".join(blocos)
    finally:
        _fechar(fd)


def _schema_dados(normas, relacoes, temas):
    _exigir(all(isinstance(r, dict) for r in normas + relacoes + temas), "C12")
    for n in normas:
        _exigir(all(k in n for k in ("id_norma", "tipo", "numero", "ano", "orgao", "data", "ementa", "full_text", "chunks", "origem"))
                 and isinstance(n["chunks"], list) and isinstance(n["origem"], dict)
                 and isinstance(n["id_norma"], str) and bool(n["id_norma"]), "C12")
        for c in n["chunks"]:
            _exigir(isinstance(c, dict) and all(k in c for k in ("chunk_id", "texto", "split", "ordem"))
                     and isinstance(c["chunk_id"], str) and bool(c["chunk_id"])
                     and type(c["split"]) is int and _inteiro(c["ordem"]), "C12")
    for grupo, destino in ((relacoes, "id_destino"), (temas, "id_destino_no")):
        for r in grupo:
            _exigir(all(isinstance(r.get(k), str) and bool(r[k]) for k in ("id_origem", destino, "tipo"))
                     and isinstance(r.get("propriedades"), dict)
                     and all(isinstance(r.get(k), list) and all(isinstance(x, str) for x in r[k])
                             for k in ("rotulos_origem", "rotulos_destino")), "C12")
    registros = RegistrosRetrato(normas=normas, relacoes_normativas=relacoes, relacoes_tema=temas)
    _exigir(not checar_tipos_declarados(registros), "C12")
    return registros


def _invariantes(m, registros):
    normas, relacoes, temas = registros.normas, registros.relacoes_normativas, registros.relacoes_tema
    ids = [n["id_norma"] for n in normas]
    ids_unicos = set(ids)
    _exigir(len(ids_unicos) == len(ids), "C1")
    _exigir(all(r["id_origem"] in ids_unicos and r["id_destino"] in ids_unicos for r in relacoes)
             and all(r["id_origem"] in ids_unicos for r in temas), "C4")
    _exigir(all("Norma" in r[k] and "Chunk" not in r[k] for r in relacoes
                 for k in ("rotulos_origem", "rotulos_destino"))
             and all("Norma" in r["rotulos_origem"] and "Chunk" not in r["rotulos_origem"]
                     and not ({"Norma", "Chunk"} & set(r["rotulos_destino"])) for r in temas)
             and all(r.get("rotulo_origem") == "Norma" and r.get("rotulo_destino") == "Norma" for r in relacoes), "C5")
    for n in normas:
        chunks = n["chunks"]
        _exigir(chunks == sorted(chunks, key=lambda c: chave_ordem_chunk(n["id_norma"], c["chunk_id"], c["split"]))
                 and [c["ordem"] for c in chunks] == list(range(len(chunks))), "C9")
    contagens = m.get("contagens")
    _exigir(isinstance(contagens, dict), "contagens")
    for nome in ("rotulos", "prefixos"):
        mapa = contagens.get(nome)
        _exigir(isinstance(mapa, dict) and all(isinstance(k, str) and _inteiro(v) for k, v in mapa.items()), "contagens")
        setattr(registros, nome, mapa)
    inv = contagens.get("inventario_relacoes")
    _exigir(isinstance(inv, list) and all(isinstance(r, dict) and
             all(isinstance(r.get(k), str) for k in ("tipo", "origem", "destino")) and _inteiro(r.get("total")) for r in inv), "C2")
    registros.inventario = inv
    _exigir(len({(r["tipo"], r["origem"], r["destino"]) for r in inv}) == len(inv), "C2")
    esperadas = contagens_para_manifesto(registros)
    for chave, valor in esperadas.items():
        if chave not in ("rotulos", "prefixos"):
            _exigir(chave in contagens and canonico(contagens[chave]) == canonico(valor), "C2_C11")
    inventario = {(r["tipo"], r["origem"], r["destino"]): r["total"] for r in inv}
    for dados, destino in ((relacoes, "Norma"), (temas, "outro")):
        tipos = Counter(r["tipo"] for r in dados)
        _exigir(all(inventario.get((t, "Norma", destino), 0) == tipos.get(t, 0)
                     for t in set(tipos) | {t for t, o, d in inventario if o == "Norma" and d == destino}), "C2")
    _exigir(inventario.get(("BELONGS_TO", "Chunk", "Norma"), 0) == esperadas["chunks_vinculados"], "C2")
    prefixos = Counter(next((p for p in ("not", "pag", "grad") if i.startswith(p + "-")),
                           "numerico" if re.fullmatch(r"\d+", i) else "outro") for i in ids)
    _exigir(sum(registros.prefixos.values()) == len(ids)
             and all(registros.prefixos.get(k, 0) == prefixos.get(k, 0)
                     for k in set(prefixos) | set(registros.prefixos))
             and registros.rotulos.get("Norma") == len(ids), "C8")
    barra = sorted({i for i in ids_unicos if "/" in i})
    _exigir(m.get("ids_nao_canonicos") == barra, "C6")
    _exigir(calcular_snapshot_id(registros) == m["snapshot_id"], "snapshot")
