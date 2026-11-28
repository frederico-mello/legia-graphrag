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
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.normative_cluster.acesso import CONSULTAS, MODO_LEITURA, PERFIL_LEITURA
from src.normative_cluster.auditoria import auditar_normas, serializar_auditoria_sintetica
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.contrato import ARQUIVOS_DADOS, canonico
from src.normative_cluster.diretorio import sha256_bytes

from src.normative_cluster.validacao_retrato import (
    LeituraLocalRecusada, _diretorio, _exigir, _fechar, _inteiro, _invariantes, _json, _ler, _schema_dados,
)

BASE = ARQUIVOS_DADOS
OPCIONAIS = ("auditoria.csv", "resumo_auditoria.json")
NOMES_C = (
    "identificadores_unicos", "contagens_conferidas", "hash_dos_arquivos",
    "alvos_existem_no_retrato", "alvo_com_rotulo_norma", "ids_nao_canonicos_listados",
    "escrita_inalcancavel", "snapshot_coerente", "ordem_dos_chunks",
    "privilegio_somente_leitura", "isolamento_subgrafo_normativo", "tipos_declarados",
)
CAMPOS_CSV = ["id_norma", "classe_id", "no_u_corpus", "condicoes", "motivos_exclusao"]


@dataclass(frozen=True)
class RetratoLocalValidado:
    snapshot_id: str
    manifesto: dict[str, Any]
    normas: tuple[dict[str, Any], ...]
    relacoes_normativas: tuple[dict[str, Any], ...]
    relacoes_tema: tuple[dict[str, Any], ...]
    declaracoes_historicas: tuple[str, ...]
    _bytes: dict[str, bytes] = field(repr=False)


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
