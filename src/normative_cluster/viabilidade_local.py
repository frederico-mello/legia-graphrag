"""Diagnostico preliminar sintetico; nao executa ou libera etapas do estudo."""
from __future__ import annotations

import json
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path

from src.normative_cluster.agrupamento import avaliar_viabilidade
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.diretorio import (
    CaminhoNaoConfinado, DiretorioExecucao, preparar_destino, serializar_json, sha256_bytes,
)
from src.normative_cluster.grafo import ContratoGrafoInvalido, construir_grafo_induzido
from src.normative_cluster.leitura_local import ler_retrato_sintetico
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO
from src.normative_cluster.relacoes import ContratoDerivadoInvalido, derivar_registros, violacoes_do_contrato
from src.normative_cluster.versoes import coletar_versoes

BLOQUEIOS = ["vetorizacao_e_etapas_analiticas_nao_executadas", "execucao_empirica_nao_autorizada"]
LIMITACOES = ["historico_nao_reexecutado", "nao_avaliacao_humana", "nao_autenticacao_origem",
              "viabilidade_preliminar_antes_vetores_zero"]
CHECKS = ("entrada_local", "contrato_derivado_e_grafo", "limiar_preliminar", "fechamentos", "saidas_relidas")


class ViabilidadeInconsistente(ValueError):
    """Falha conhecida de contrato/fechamento, nao insuficiencia valida."""


@dataclass(frozen=True)
class ResultadoDiagnostico:
    resumo: dict
    motivos: tuple[str, ...]


def _mesmo_schema_valor(valor, esperado):
    if type(valor) is not type(esperado):
        return False
    if isinstance(esperado, dict):
        return valor.keys() == esperado.keys() and all(_mesmo_schema_valor(valor[k], v) for k, v in esperado.items())
    if isinstance(esperado, list):
        return len(valor) == len(esperado) and all(_mesmo_schema_valor(a, b) for a, b in zip(valor, esperado))
    return valor == esperado


def _exigir(condicao, check):
    if not condicao:
        raise ViabilidadeInconsistente(check)


def _validar_grafo(universo, registros, g):
    """Reconcilia listas/situacoes com entradas, nao apenas contagens entre si."""
    nos = tuple(sorted(universo))
    pares = {}
    for i, r in enumerate(registros):
        if r["decisao_de_uso"] == "entra_no_grafo_induzido" and r["id_origem"] != r["id_destino"] \
                and r["id_origem"] in nos and r["id_destino"] in nos:
            par = tuple(sorted((r["id_origem"], r["id_destino"])))
            pares.setdefault(par, []).append(i)
    arestas = tuple(sorted(pares))
    incidentes = {i for a in arestas for i in a}
    cmp = tuple(i for i in nos if i in incidentes)
    isolados = tuple(i for i in nos if i not in incidentes)
    _exigir(g.nos == nos and g.arestas == arestas and g.u_cmp == cmp and g.isolados == isolados, "listas_grafo")
    _exigir(not (set(g.u_cmp) & set(g.isolados)) and set(g.u_cmp) | set(g.isolados) == set(nos), "universos")
    representantes = {min(indices, key=lambda i: (registros[i]["id_origem"], registros[i]["id_destino"],
                        registros[i]["tipo"], i)) for indices in pares.values()}
    _exigir(len(g.registros) == len(registros), "registros_grafo")
    situacoes = []
    for i, (r, saida) in enumerate(zip(registros, g.registros)):
        if r["id_origem"] == r["id_destino"]:
            situacao = "autorrelacao_excluida"
        elif r["decisao_de_uso"] == "nao_elegivel":
            situacao = "nao_elegivel"
        elif r["decisao_de_uso"] == "elegivel_fora_do_grafo_induzido" or any(r[k] not in nos for k in ("id_origem", "id_destino")):
            situacao = "extremo_fora_de_u_corpus"
        else:
            situacao = "incluida" if i in representantes else "consolidada_em_aresta_existente"
        situacoes.append(situacao)
        par = list(sorted((r["id_origem"], r["id_destino"]))) if situacao in ("incluida", "consolidada_em_aresta_existente") else None
        if situacao == "autorrelacao_excluida":
            motivo_grafo = "autorrelação não relaciona duas normas distintas"
        elif situacao == "nao_elegivel":
            motivo_grafo = str(r["motivo"])
        elif situacao == "extremo_fora_de_u_corpus":
            fora = [r[k] for k in ("id_origem", "id_destino") if r[k] not in nos]
            motivo_grafo = ("extremo fora de U_corpus: " + ", ".join(fora) if fora
                            else "2.2 classificou como elegivel_fora_do_grafo_induzido")
        elif situacao == "consolidada_em_aresta_existente":
            motivo_grafo = "par já presente como aresta simples"
        else:
            motivo_grafo = None
        esperado_registro = dict(r, situacao_no_grafo_induzido=situacao, aresta=par, motivo_grafo=motivo_grafo)
        _exigir(_mesmo_schema_valor(saida, esperado_registro), "registro_estendido")
    s = Counter(situacoes)
    esperado = {"nos_corpus": len(nos), "isolados_antes_da_exclusao": len(isolados), "u_cmp": len(cmp),
        "arestas_simples": len(arestas), "registros_que_entram": sum(r["decisao_de_uso"] == "entra_no_grafo_induzido" for r in registros),
        "relacoes_registradas": len(registros), "relacoes_incluidas": s["incluida"],
        "relacoes_consolidadas": s["consolidada_em_aresta_existente"], "autorrelacoes_excluidas": s["autorrelacao_excluida"],
        "nao_elegiveis": s["nao_elegivel"], "extremo_fora_de_u_corpus": s["extremo_fora_de_u_corpus"]}
    _exigir(g.contagens == esperado and all(type(v) is int and v >= 0 for v in g.contagens.values()), "contagens_grafo")


def _diagnostico(snapshot_id, g):
    resultado = avaliar_viabilidade(len(g.u_cmp), len(g.arestas))
    return {"schema_version": "1", "sintetico": True, "ambiente": "sintetico", "snapshot_id": snapshot_id,
        "fase": "anterior_vetorizacao", "estado": "limiar_atendido" if resultado.viavel else "inconclusivo",
        "viavel": resultado.viavel, "motivos": list(resultado.motivos),
        "limiares": dict(PARAMETROS_DO_ESTUDO["viabilidade"]),
        "unidades": {"arestas": "aresta_simples_induzida", "registros": "informativa"},
        "universos_preliminares": {"u_corpus": list(g.nos), "u_cmp": list(g.u_cmp), "isolados": list(g.isolados)},
        "arestas": [list(a) for a in g.arestas], "contagens": dict(g.contagens),
        "cobertura": {"numerador": len(g.u_cmp), "denominador": len(g.nos),
                       "percentual": 100 * len(g.u_cmp) / len(g.nos) if g.nos else None},
        "resultado_principal": "nao_executado", "decisao_humana_necessaria": not resultado.viavel,
        "bloqueios": list(BLOQUEIOS)}


def _sobreposicao(entrada, destino):
    entrada, destino = entrada.absolute(), destino.absolute()
    if entrada == destino or entrada in destino.parents or destino in entrada.parents:
        raise CaminhoNaoConfinado("entrada e saida sobrepostas")


@contextmanager
def _saida(raiz, exec_id, agora):
    try:
        with DiretorioExecucao(raiz, exec_id, agora=agora) as diretorio:
            yield diretorio
    except PermissionError:
        raise CaminhoNaoConfinado("permissao de saida recusada") from None


def avaliar_retrato(retrato: Path, raiz: Path, exec_id: str, *, agora: datetime | None = None) -> ResultadoDiagnostico:
    agora = agora or datetime.now(timezone.utc)
    if agora.tzinfo is None:
        raise ValueError("instante exige fuso")
    agora = agora.astimezone(timezone.utc)
    instante = agora.strftime("%Y-%m-%dT%H:%M:%SZ")
    congelamento = bloco_congelamento()
    try:
        destino = preparar_destino(Path(raiz), exec_id)
    except PermissionError:
        raise CaminhoNaoConfinado("permissao de validacao da saida recusada") from None
    entrada = ler_retrato_sintetico(Path(retrato))
    _sobreposicao(Path(retrato), destino)
    checks = []
    def ok(i):
        checks.append({"id": f"V{i}", "nome": CHECKS[i-1], "resultado": "ok", "detalhe": "conferencia local concluida"})
    ok(1)
    aud = auditar_normas(entrada.normas)
    _exigir(bool(aud.verificacoes) and all(aud.verificacoes.values()), "auditoria")
    try:
        registros = derivar_registros(entrada.normas, aud, entrada.relacoes_normativas, carregar_lexico())
        _exigir(all(not violacoes_do_contrato(r) for r in registros), "derivados")
        g = construir_grafo_induzido(aud.u_corpus, registros)
    except (ContratoDerivadoInvalido, ContratoGrafoInvalido):
        raise ViabilidadeInconsistente("contrato_derivado_e_grafo") from None
    ok(2)
    diagnostico = _diagnostico(entrada.snapshot_id, g)
    ok(3)
    _validar_grafo(aud.u_corpus, registros, g)
    limites = PARAMETROS_DO_ESTUDO["viabilidade"]
    motivos = []
    if len(g.u_cmp) < limites["min_u_cmp"]:
        motivos.append(f"|U_cmp| = {len(g.u_cmp)} abaixo do mínimo de {limites['min_u_cmp']}")
    if len(g.arestas) < limites["min_arestas_elegiveis"]:
        motivos.append(f"arestas elegíveis do grafo induzido = {len(g.arestas)} abaixo do mínimo de {limites['min_arestas_elegiveis']}")
    esperado = {
        "schema_version": "1", "sintetico": True, "ambiente": "sintetico", "snapshot_id": entrada.snapshot_id,
        "fase": "anterior_vetorizacao", "estado": "inconclusivo" if motivos else "limiar_atendido",
        "viavel": not motivos, "motivos": motivos, "limiares": dict(limites),
        "unidades": {"arestas": "aresta_simples_induzida", "registros": "informativa"},
        "universos_preliminares": {"u_corpus": list(g.nos), "u_cmp": list(g.u_cmp), "isolados": list(g.isolados)},
        "arestas": [list(a) for a in g.arestas], "contagens": dict(g.contagens),
        "cobertura": {"numerador": len(g.u_cmp), "denominador": len(g.nos),
            "percentual": 100 * len(g.u_cmp) / len(g.nos) if g.nos else None},
        "resultado_principal": "nao_executado", "decisao_humana_necessaria": bool(motivos),
        "bloqueios": list(BLOQUEIOS),
    }
    _exigir(_mesmo_schema_valor(diagnostico, esperado), "diagnostico")
    ok(4)
    config = {"schema_version": "1", "operacao": "avaliar-viabilidade", "ambiente": "sintetico", "sintetico": True,
              "exec_id": exec_id, "data_utc": instante}
    conteudos = {"config.json": serializar_json(config), "viabilidade.json": serializar_json(diagnostico)}
    arquivos = {n: {"sha256": sha256_bytes(b), "bytes": len(b), "registros": 1} for n, b in conteudos.items()}
    origem = {"snapshot_id": entrada.snapshot_id, "manifesto_sha256": sha256_bytes(entrada._bytes["manifest.json"]),
              "arquivos": {n: {"sha256": sha256_bytes(b), "bytes": len(b), "registros": entrada.manifesto["arquivos"][n]["registros"]}
                            for n, b in entrada._bytes.items() if n != "manifest.json"}}
    with _saida(Path(raiz), exec_id, agora) as d:
        d.detalhes_falha.update(operacao="avaliar-viabilidade", ambiente="sintetico", sintetico=True,
                              congelamento=congelamento, entrada=origem, verificacoes=checks)
        _sobreposicao(Path(retrato), d.temporario)
        for nome, dados in conteudos.items(): d.escrever(nome, dados)
        for nome, esperado in conteudos.items():
            dados = d.ler(nome)
            _exigir(dados == esperado and len(dados) == arquivos[nome]["bytes"]
                     and sha256_bytes(dados) == arquivos[nome]["sha256"]
                     and isinstance(json.loads(dados), dict), "saida_relida")
        ok(5)
        scan = d.relatorio_varredura()
        manifesto = {"schema_version": "1", "operacao": "avaliar-viabilidade", "estado": "concluido", "data_utc": instante,
            "ambiente": "sintetico", "sintetico": True, "snapshot_id": entrada.snapshot_id,
            "versoes": coletar_versoes(), "congelamento": congelamento, "entrada": origem, "arquivos": arquivos,
            "verificacoes": checks, "varredura_credenciais": {**scan, "escopo_final": "manifesto varrido em concluir antes da publicacao"},
            "limitacoes": LIMITACOES}
        d.concluir(manifesto)
    resumo = {"estado": "concluido", "operacao": "avaliar-viabilidade", "ambiente": "sintetico", "sintetico": True,
        "snapshot_id": entrada.snapshot_id, "fase": "anterior_vetorizacao", "estado_viabilidade": diagnostico["estado"],
        "resultado_principal": "nao_executado", "destino": str(destino)}

    return ResultadoDiagnostico(resumo, tuple(motivos))
