"""Preparacao somente sintetica/local sobre bytes validados; sem acesso a origem.

A conclusao usa o diretorio existente: nao promete fsync, snapshot hostil ou
manifesto de falha publicavel quando a propria finalizacao falha.
"""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.contrato import canonico, serializar_jsonl
from src.normative_cluster.diretorio import (
    CaminhoNaoConfinado, DiretorioExecucao, escrever_csv_bytes, preparar_destino,
    serializar_json, sha256_bytes,
)
from src.normative_cluster.janelas import campos_da_norma
from src.normative_cluster.leitura_local import ler_retrato_sintetico
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.relacoes import (
    DECISOES, ContratoDerivadoInvalido, contagens_da_2_2, derivar_registros, violacoes_do_contrato,
)
from src.normative_cluster.tabela import avaliar_campo
from src.normative_cluster.versoes import coletar_versoes

CAMPOS_CSV = (
    "id_origem", "id_destino", "tipo", "elegivel", "decisao_de_uso", "motivo_presente",
    "motivo_json", "motivos_observados_json", "linha_tabela", "alcance", "fonte",
    "metodo", "versao", "regra_resolucao", "revisao", "evidencia_json",
)
NOMES_CHECKS = ("entrada_local", "contrato_derivado", "entradas_locais", "fechamentos", "saidas_relidas")
LIMITACOES = ["historico_nao_reexecutado", "nao_avaliacao_humana", "nao_autenticacao_origem"]


class PreparacaoInconsistente(ValueError):
    """Violacao conhecida do contrato, sem texto da fonte na mensagem."""


def _exigir(condicao, check):
    if not condicao:
        raise PreparacaoInconsistente(check)


def _csv_registros(registros):
    return escrever_csv_bytes(CAMPOS_CSV, [
        [r["id_origem"], r["id_destino"], r["tipo"], str(r["elegivel"]).lower(),
         r["decisao_de_uso"], str("motivo" in r).lower(), canonico(r["motivo"]) if "motivo" in r else "",
         canonico(r["motivos_observados"]), r["linha_tabela"], r["alcance"], r["fonte"],
         r["metodo"], r["versao"], r["regra_resolucao"], r["revisao"], canonico(r["evidencia"])]
        for r in registros
    ])


def _entradas(normas, auditoria, lexico):
    saida = []
    for norma in normas:
        for campo in campos_da_norma(norma):
            resultado = avaliar_campo(norma["id_norma"], campo, auditoria.indice, lexico)
            locais_tipados = set()
            for e in resultado.entradas:
                locais_tipados.add((e.inicio, e.fim))
                saida.append({
                    "norma_do_texto": e.norma, "campo": e.campo, "inicio": e.inicio, "fim": e.fim,
                    "trecho": e.trecho, "tipo_sugerido": e.tipo, "formas": list(e.formas), "voz": e.voz,
                    "cardinalidade": len(e.itens), "desfecho": e.desfecho, "motivo": e.motivo,
                    "par": list(e.par) if e.par is not None else None,
                })
            for j in resultado.janelas:
                if j.forma_partida and (j.inicio, j.fim) not in locais_tipados:
                    saida.append({
                        "norma_do_texto": norma["id_norma"], "campo": j.campo, "inicio": j.inicio,
                        "fim": j.fim, "trecho": j.texto, "tipo_sugerido": None, "formas": [],
                        "voz": None, "cardinalidade": None, "desfecho": None,
                        "motivo": "forma_partida", "par": None,
                    })
    chave = lambda e: (e["norma_do_texto"], e["campo"], e["inicio"], e["fim"], e["tipo_sugerido"] or "")
    saida.sort(key=chave)
    _exigir(len({chave(e) for e in saida}) == len(saida), "entradas_duplicadas")
    return saida


def _fechamentos(registros, entradas, total, linhas_csv):
    c = contagens_da_2_2(registros)
    sem_tipo = sum(e["tipo_sugerido"] is None for e in entradas)
    return {
        "decisoes_fecham_com_entrada": sum(c[d] for d in DECISOES) == total == len(registros),
        "projecoes_fecham_com_entrada": len(linhas_csv) == len(registros) == total,
        "fila_fecha_com_motivos": c["fila_rastreavel"] == sum(c["fila_por_motivo"].values())
            == sum(r["decisao_de_uso"] != "entra_no_grafo_induzido" for r in registros),
        "entradas_fecham_com_total": len(entradas) == sem_tipo + sum(e["tipo_sugerido"] is not None for e in entradas),
    }


def _linhas_csv(dados):
    leitor = csv.DictReader(io.StringIO(dados.decode("utf-8"), newline=""), strict=True)
    _exigir(leitor.fieldnames == list(CAMPOS_CSV), "cabecalho_csv")
    return list(leitor)


def _sobreposicao(entrada, destino):
    # abspath nao resolve links; a leitura A e preparar_destino ja recusam links.
    entrada, destino = entrada.absolute(), destino.absolute()
    if entrada == destino or entrada in destino.parents or destino in entrada.parents:
        raise CaminhoNaoConfinado("entrada e destino sobrepostos")
    # Temporarios sao irmaos com nome aleatorio; nao reservar nenhum dentro da entrada.
    if entrada == destino.parent or entrada in destino.parent.parents:
        raise CaminhoNaoConfinado("temporario dentro da entrada")


def preparar_relacoes(retrato: Path, raiz: Path, exec_id: str, *, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    if agora.tzinfo is None:
        raise ValueError("instante exige fuso")
    agora = agora.astimezone(timezone.utc)
    instante = agora.strftime("%Y-%m-%dT%H:%M:%SZ")
    congelamento = bloco_congelamento()
    destino = preparar_destino(Path(raiz), exec_id)
    entrada = ler_retrato_sintetico(Path(retrato))
    _sobreposicao(Path(retrato), destino)
    checks = []
    def aprovado(numero):
        checks.append({"id": f"P{numero}", "nome": NOMES_CHECKS[numero - 1],
                       "resultado": "ok", "detalhe": "conferencia local concluida"})
    aprovado(1)
    aud = auditar_normas(entrada.normas)
    _exigir(bool(aud.verificacoes) and all(aud.verificacoes.values()), "auditoria_fechamento")
    try:
        registros = derivar_registros(entrada.normas, aud, entrada.relacoes_normativas, carregar_lexico())
    except ContratoDerivadoInvalido:
        raise PreparacaoInconsistente("contrato_derivado") from None
    _exigir(all(not violacoes_do_contrato(r) for r in registros), "contrato_derivado")
    aprovado(2)
    entradas = _entradas(entrada.normas, aud, carregar_lexico())
    aprovado(3)
    csv_bytes = _csv_registros(registros)
    verificacoes = _fechamentos(registros, entradas, len(entrada.relacoes_normativas), _linhas_csv(csv_bytes))
    _exigir(all(verificacoes.values()), "fechamentos")
    aprovado(4)
    resumo = {
        "schema_version": "1", "sintetico": True, "ambiente": "sintetico", "snapshot_id": entrada.snapshot_id,
        "normas_n": len(entrada.normas), "u_corpus_n": len(aud.u_corpus),
        "relacoes_entrada_n": len(entrada.relacoes_normativas), "contagens_relacoes": contagens_da_2_2(registros),
        "entradas_janelas_n": len(entradas), "diagnosticos_sem_tipo_n": sum(e["tipo_sugerido"] is None for e in entradas),
        "recusas_tipadas_por_motivo": dict(sorted(Counter(e["motivo"] for e in entradas
            if e["tipo_sugerido"] is not None and e["motivo"] is not None).items())),
        "verificacoes": verificacoes,
    }
    config = {"schema_version": "1", "operacao": "preparar-relacoes", "ambiente": "sintetico",
              "sintetico": True, "exec_id": exec_id, "data_utc": instante}
    conteudos = {"config.json": serializar_json(config), "proveniencia_relacoes.jsonl": serializar_jsonl(registros),
                 "proveniencia_relacoes.csv": csv_bytes, "entradas_janelas.jsonl": serializar_jsonl(entradas),
                 "resumo_relacoes.json": serializar_json(resumo)}
    quantidades = dict(zip(conteudos, (1, len(registros), len(registros), len(entradas), 1)))
    arquivos = {nome: {"sha256": sha256_bytes(b), "bytes": len(b), "registros": quantidades[nome]}
                for nome, b in conteudos.items()}
    origem = {"snapshot_id": entrada.snapshot_id, "manifesto_sha256": sha256_bytes(entrada._bytes["manifest.json"]),
              "arquivos": {n: {"sha256": sha256_bytes(b), "bytes": len(b),
                  "registros": entrada.manifesto["arquivos"][n]["registros"]}
                  for n, b in entrada._bytes.items() if n != "manifest.json"}}
    with DiretorioExecucao(Path(raiz), exec_id, agora=agora) as dirx:
        dirx.detalhes_falha.update(operacao="preparar-relacoes", ambiente="sintetico", sintetico=True,
                                 congelamento=congelamento, entrada=origem, verificacoes=checks)
        _sobreposicao(Path(retrato), dirx.temporario)
        for nome, dados in conteudos.items():
            dirx.escrever(nome, dados)
        relidos = {nome: dirx.ler(nome) for nome in conteudos}
        _exigir(all(relidos[n] == conteudos[n] and sha256_bytes(relidos[n]) == arquivos[n]["sha256"]
                     and len(relidos[n]) == arquivos[n]["bytes"] for n in conteudos), "integridade_saida")
        r_regs = [json.loads(l) for l in relidos["proveniencia_relacoes.jsonl"].splitlines()]
        r_entradas = [json.loads(l) for l in relidos["entradas_janelas.jsonl"].splitlines()]
        r_csv = _linhas_csv(relidos["proveniencia_relacoes.csv"])
        _exigir(r_csv == _linhas_csv(_csv_registros(r_regs)) and all(_fechamentos(
            r_regs, r_entradas, len(entrada.relacoes_normativas), r_csv).values())
            and len(r_entradas) == quantidades["entradas_janelas.jsonl"]
            and json.loads(relidos["config.json"]) == config and json.loads(relidos["resumo_relacoes.json"]) == resumo,
            "correspondencia_saida")
        aprovado(5)
        varredura = dirx.relatorio_varredura()
        manifesto = {"schema_version": "1", "operacao": "preparar-relacoes", "estado": "concluido",
            "data_utc": instante, "ambiente": "sintetico", "sintetico": True, "snapshot_id": entrada.snapshot_id,
            "versoes": coletar_versoes(), "congelamento": congelamento, "entrada": origem,
            "arquivos": arquivos, "verificacoes": checks, "varredura_credenciais": {
                **varredura, "escopo_final": "manifesto varrido em concluir antes da publicacao"}, "limitacoes": LIMITACOES}
        dirx.concluir(manifesto)
    return {"estado": "concluido", "operacao": "preparar-relacoes", "ambiente": "sintetico", "sintetico": True,
            "snapshot_id": entrada.snapshot_id, "destino": str(destino)}
