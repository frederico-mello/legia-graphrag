"""Leitor interno de retrato sintetico, sem CLI, consulta ou escrita.

Retem os bytes usados em hash/parse/snapshot. Frozen e raso: os objetos JSON
retornados nao sao imutaveis profundamente. Nao autentica a origem, nao revalida
privilegios/transacao, nao oferece snapshot contra escritor hostil nem teto RAM.
Restrito a fixtures/retratos sinteticos locais confiaveis: nao protege contra
exaustao de RAM e nao e apto a entrada nao confiavel sem politica futura.
MemoryError e erros de IO/programacao preservam sua natureza, sem conversao generica.
"""

from __future__ import annotations

import csv
import errno
import io
import json
import math
import os
import re
import stat
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.normative_cluster.acesso import CONSULTAS, MODO_LEITURA, PERFIL_LEITURA
from src.normative_cluster.auditoria import auditar_normas, serializar_auditoria_sintetica
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.contrato import (
    RegistrosRetrato, calcular_snapshot_id, canonico, chave_ordem_chunk,
    checar_tipos_declarados, contagens_para_manifesto,
)
from src.normative_cluster.diretorio import sha256_bytes

BASE = ("normas.jsonl", "relacoes_normativas.jsonl", "relacoes_tema.jsonl")
OPCIONAIS = ("auditoria.csv", "resumo_auditoria.json")
NOMES_C = (
    "identificadores_unicos", "contagens_conferidas", "hash_dos_arquivos",
    "alvos_existem_no_retrato", "alvo_com_rotulo_norma", "ids_nao_canonicos_listados",
    "escrita_inalcancavel", "snapshot_coerente", "ordem_dos_chunks",
    "privilegio_somente_leitura", "isolamento_subgrafo_normativo", "tipos_declarados",
)
CAMPOS_CSV = ["id_norma", "classe_id", "no_u_corpus", "condicoes", "motivos_exclusao"]


class LeituraLocalRecusada(ValueError):
    """Categoria interna, nao codigo CLI novo. Mensagem nao contem dados da entrada."""

    def __init__(self, categoria: str, verificacao: str):
        self.categoria = categoria
        self.verificacao = verificacao
        super().__init__(f"leitura local recusada: {categoria}/{verificacao}")


@dataclass(frozen=True)
class RetratoLocalValidado:
    snapshot_id: str
    manifesto: dict[str, Any]
    normas: tuple[dict[str, Any], ...]
    relacoes_normativas: tuple[dict[str, Any], ...]
    relacoes_tema: tuple[dict[str, Any], ...]
    declaracoes_historicas: tuple[str, ...]
    _bytes: dict[str, bytes] = field(repr=False)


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


def _declaracoes(m):
    vs = m.get("verificacoes")
    _exigir(isinstance(vs, list), "declaracoes")
    vistos = set()
    for v in vs:
        _exigir(isinstance(v, dict) and all(isinstance(v.get(k), str) for k in
                 ("id", "nome", "resultado", "detalhe")), "declaracoes")
        _exigir(v["id"] not in vistos and v["resultado"] == "ok", "declaracoes")
        vistos.add(v["id"])
        if v["id"] in {f"C{i}" for i in range(1, 13)}:
            _exigir(v["nome"] == NOMES_C[int(v["id"][1:]) - 1], "declaracoes")
    _exigir({f"C{i}" for i in range(1, 13)} <= vistos, "declaracoes")
    origem, acesso = m.get("origem"), m.get("acesso")
    _exigir(isinstance(origem, dict) and isinstance(acesso, dict), "historico")
    papeis = origem.get("papeis")
    _exigir(origem.get("usuario_leitura") == PERFIL_LEITURA and isinstance(papeis, list)
             and all(isinstance(p, str) for p in papeis) and "reader" in papeis
             and set(papeis) <= {"reader", "PUBLIC"}, "historico_perfil")
    consultas = acesso.get("consultas_executadas")
    _exigir(acesso.get("modo_solicitado_ao_driver") == MODO_LEITURA
             and _inteiro(acesso.get("sessoes")) and acesso["sessoes"] > 0
             and _inteiro(acesso.get("transacoes_de_leitura")) and acesso["transacoes_de_leitura"] > 0
             and isinstance(consultas, list) and all(isinstance(c, str) and c in CONSULTAS for c in consultas)
             and len(consultas) == len(set(consultas)), "historico_acesso")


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
    _exigir(len(set(ids)) == len(ids), "C1")
    _exigir(all(r["id_origem"] in ids and r["id_destino"] in ids for r in relacoes)
             and all(r["id_origem"] in ids for r in temas), "C4")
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
    barra = sorted({i for i in ids if "/" in i})
    _exigir(m.get("ids_nao_canonicos") == barra, "C6")
    _exigir(calcular_snapshot_id(registros) == m["snapshot_id"], "snapshot")


def _csv(dados: bytes):
    try:
        leitor = csv.DictReader(io.StringIO(dados.decode("utf-8"), newline=""), strict=True)
        _exigir(leitor.fieldnames == CAMPOS_CSV, "csv")
        linhas = list(leitor)
    except (UnicodeDecodeError, csv.Error):
        raise LeituraLocalRecusada("inconsistencia", "csv") from None
    for r in linhas:
        _exigir(set(r) == set(CAMPOS_CSV) and all(isinstance(v, str) for v in r.values())
                 and r["no_u_corpus"] in ("true", "false"), "csv")
        for k in ("condicoes", "motivos_exclusao"):
            lista = _json(r[k].encode("utf-8"))
            _exigir(isinstance(lista, list) and all(isinstance(v, str) for v in lista), "csv")
    return linhas


def _opcionais(buffers, m, normas):
    if not any(n in buffers for n in OPCIONAIS):
        _exigir("auditoria" not in m, "opcionais")
        return
    _exigir(all(n in buffers for n in OPCIONAIS) and m.get("auditoria") == {
        "schema_version": "1", "escopo": "identidade_texto", "sintetico": True}, "opcionais")
    linhas = _csv(buffers["auditoria.csv"])
    _exigir(len(linhas) == m["arquivos"]["auditoria.csv"]["registros"], "quantidade_csv")
    esperados = serializar_auditoria_sintetica(auditar_normas(normas), len(normas))
    esperado_csv = list(csv.DictReader(io.StringIO(esperados["auditoria.csv"].decode("utf-8"), newline="")))
    _exigir(linhas == esperado_csv, "conteudo_auditoria")
    resumo = _json(buffers["resumo_auditoria.json"])
    _exigir(canonico(resumo) == canonico(_json(esperados["resumo_auditoria.json"])), "conteudo_resumo")
    _exigir(isinstance(resumo, dict) and resumo.get("schema_version") == "1"
             and resumo.get("sintetico") is True and resumo.get("ambiente") == "sintetico"
             and all(_inteiro(resumo.get(k)) for k in ("total_entrada", "u_corpus_n", "excluidos_n"))
             and resumo["total_entrada"] == len(linhas) == m["arquivos"]["normas.jsonl"]["registros"]
             and resumo["u_corpus_n"] == sum(r["no_u_corpus"] == "true" for r in linhas)
             and resumo["u_corpus_n"] + resumo["excluidos_n"] == len(linhas)
             and resumo.get("verificacoes") == {"prefixos_fecham_com_total": True,
                 "u_corpus_mais_excluidos_fecha_com_total": True}
             and m["arquivos"]["resumo_auditoria.json"]["registros"] == 1, "resumo_auditoria")


def ler_retrato_sintetico(caminho: Path) -> RetratoLocalValidado:
    """Le somente arquivos declarados suportados; relativos sao aceitos sem resolve().

    Precedencia: envelope -> ambiente -> congelamento -> declaracoes -> arquivos
    lexicograficos -> tipos/invariantes/snapshot. IO/bugs mantem suas excecoes;
    erros de formato conhecidos usam LeituraLocalRecusada sem valores da fonte.
    """
    fd = _diretorio(Path(caminho))
    try:
        buffers = {"manifest.json": _ler(fd, "manifest.json")}
        m = _json(buffers["manifest.json"])
        _exigir(isinstance(m, dict) and m.get("schema_version") == "1" and m.get("estado") == "concluido"
                 and isinstance(m.get("ambiente"), str), "envelope")
        _exigir(m["ambiente"] == "sintetico", "ambiente", "fonte_nao_habilitada")
        congelamento = bloco_congelamento()
        ref = m.get("congelamento")
        _exigir(isinstance(ref, dict) and all(isinstance(ref.get(k), dict) for k in
                 ("regras", "stopwords_efetivas", "lexico")), "referencia_congelamento")
        for k in ("regras", "stopwords_efetivas", "lexico"):
            _exigir(isinstance(ref[k].get("sha256"), str)
                     and re.fullmatch(r"[0-9a-f]{64}", ref[k]["sha256"]) is not None, "referencia_congelamento")
            _exigir(ref[k]["sha256"] == congelamento[k]["sha256"], "referencia_congelamento", "congelamento")
        _exigir(ref["regras"].get("versao") == congelamento["regras"]["versao"], "referencia_congelamento", "congelamento")
        _declaracoes(m)
        _exigir(isinstance(m.get("snapshot_id"), str) and bool(m["snapshot_id"]), "snapshot_declarado")
        arquivos = m.get("arquivos")
        _exigir(isinstance(arquivos, dict) and all(n in arquivos for n in BASE), "arquivos")
        dados = {}
        for nome in sorted(arquivos):
            _exigir(re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,80}", nome) is not None and ".." not in nome,
                     "nome_arquivo", "caminho")
            _exigir(nome in BASE + OPCIONAIS, "arquivo_declarado", "formato_nao_suportado")
            meta = arquivos[nome]
            _exigir(isinstance(meta, dict) and _inteiro(meta.get("bytes")) and _inteiro(meta.get("registros"))
                     and isinstance(meta.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", meta["sha256"]) is not None, "metadados_arquivo")
            buffer = _ler(fd, nome, meta["bytes"])
            buffers[nome] = buffer
            _exigir(len(buffer) == meta["bytes"] and sha256_bytes(buffer) == meta["sha256"], "hash_bytes")
            if nome in BASE:
                linhas = buffer.splitlines()
                dados[nome] = [_json(linha) for linha in linhas]
                _exigir(len(linhas) == meta["registros"], "quantidade_jsonl")
            elif nome == "auditoria.csv":
                _exigir(len(_csv(buffer)) == meta["registros"], "quantidade_csv")
            else:
                _exigir(isinstance(_json(buffer), dict) and meta["registros"] == 1, "resumo_auditoria")
        registros = _schema_dados(*(dados[n] for n in BASE))
        _invariantes(m, registros)
        _opcionais(buffers, m, registros.normas)
        return RetratoLocalValidado(m["snapshot_id"], m, tuple(registros.normas), tuple(registros.relacoes_normativas),
                                   tuple(registros.relacoes_tema), ("C1_constraint", "C7_acesso", "C10_perfil", "C9_NEXT_CHUNK"), buffers)
    finally:
        _fechar(fd)
