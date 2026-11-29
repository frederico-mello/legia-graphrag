"""Integração L1 assinada e reprodutibilidade do diagnóstico offline."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import os
import shutil
import socket
import subprocess
import sys

import neo4j
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer

from tests.stage1_l1_fixtures import assinar, criar_emissor, gpg, pacote_fixture, reassinar
from src.normative_cluster import agrupamento, comparacao, congelamento, diagnostico_normativo, stage1
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.entrada_l1 import ler_l1
from src.normative_cluster.leitura_local import LeituraLocalRecusada, ler_retrato_sintetico
from src.normative_cluster.preparacao_vetores import ler_csr

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def chave(tmp_path_factory):
    publico = tmp_path_factory.mktemp("publico") / "emissor.asc"
    with TemporaryDirectory(prefix="rq1gpg-") as pasta:
        home = Path(pasta)
        try:
            fingerprint = criar_emissor(home, publico, subchave=True)
            yield home, publico, fingerprint
        finally:
            subprocess.run(["gpgconf", "--homedir", pasta, "--kill", "gpg-agent"], check=True)


@pytest.fixture(scope="module")
def l1(tmp_path_factory, chave):
    return pacote_fixture(tmp_path_factory.mktemp("l1") / "fonte", chave[0], chave[2])


def opcoes(chave, base_sha256):
    return dict(chave_publica=chave[1], fingerprint=chave[2], base_sha256=base_sha256, perfil="fixture")


def objeto(caminho):
    return json.loads(caminho.read_bytes())


def falhar(*args, **kwargs):
    pytest.fail("chamada fora da fronteira offline/D5")


def test_l1_autenticado_preserva_contrato_do_exportador(l1, chave):
    pacote, base = l1
    recebido = ler_l1(pacote, **opcoes(chave, base))
    sintetico = ler_retrato_sintetico(pacote)
    assert recebido.registros.normas == list(sintetico.normas)
    assert recebido.registros.relacoes_normativas == list(sintetico.relacoes_normativas)
    assert recebido.registros.relacoes_tema == list(sintetico.relacoes_tema)
    assert recebido.registros.snapshot_id == sintetico.snapshot_id == recebido.proveniencia["c2"]["snapshot_id"]
    assert recebido.proveniencia["l0"]["sha256"] == recebido.proveniencia["c2"]["l0_sha256"]
    assert recebido.proveniencia["fingerprint_primario"] == chave[2] != recebido.proveniencia["fingerprint_assinante"]
    assert recebido.proveniencia["assinatura_sha256"] == sha256_bytes((pacote / "l1.json.sig").read_bytes())
    assert recebido.congelados["regras"]["sha256"] == congelamento.REGRAS_V2_SHA256
    assert recebido.congelados["regras_historicas"]["sha256"] == congelamento.REGRAS_V1_SHA256


def test_exportacao_canonica_com_ordem_invertida(l1, chave, tmp_path):
    primeiro, base = l1
    segundo, base_invertida = pacote_fixture(tmp_path / "fonte", chave[0], chave[2], inverter=True)
    assert base == base_invertida
    for nome in ("l1.json", "manifest.json", "normas.jsonl", "relacoes_normativas.jsonl", "relacoes_tema.jsonl"):
        assert (primeiro / nome).read_bytes() == (segundo / nome).read_bytes()


def test_d3_recusa_pacote_assinado_com_base_pequena(l1, chave, tmp_path):
    original, base = l1
    pacote = tmp_path / "pacote"
    shutil.copytree(original, pacote)
    manifesto = pacote / "manifest.json"
    manifesto.write_bytes(serializar_json({**objeto(manifesto), "ambiente": "origem"}))
    assinar(pacote, chave[0], chave[2])
    envelope = pacote / "l1.json"
    envelope.write_bytes(serializar_json({**objeto(envelope), "perfil": "d3"}))
    reassinar(pacote, chave[0], chave[2])
    with pytest.raises(LeituraLocalRecusada, match="base_numerica_d11"):
        ler_l1(pacote, **{**opcoes(chave, base), "perfil": "d3"})


@pytest.mark.parametrize("falha,verificacao", [
    ("assinatura", "assinatura_ausente"),
    ("emissor", "emissor_nao_confiavel"),
    ("proveniencia", "proveniencia_c2"),
])
def test_d3_recusa_antes_da_normalizacao(l1, chave, tmp_path, monkeypatch, falha, verificacao):
    original, base = l1
    pacote = tmp_path / "pacote"
    shutil.copytree(original, pacote)
    envelope = pacote / "l1.json"
    dados = {**objeto(envelope), "perfil": "d3"}
    if falha == "proveniencia":
        dados["c2"]["l0_sha256"] = "0" * 64
    envelope.write_bytes(serializar_json(dados))
    reassinar(pacote, chave[0], chave[2])
    if falha == "assinatura":
        (pacote / "l1.json.sig").unlink()
    args = {**opcoes(chave, base), "perfil": "d3"}
    if falha == "emissor":
        args["fingerprint"] = "A" * 40
    monkeypatch.setattr(diagnostico_normativo, "normalizar_direcao_relacoes", falhar)
    with pytest.raises(LeituraLocalRecusada, match=verificacao):
        stage1.executar(pacote, tmp_path / "saida", "recusada", **args)
    assert not (tmp_path / "saida").exists()


@pytest.mark.parametrize("alteracao,verificacao", [
    ("sem_assinatura", "assinatura_ausente"), ("assinatura_invalida", "assinatura_invalida"),
    ("assinatura_texto", "assinatura_deve_ser_binaria"),
    ("emissor", "emissor_nao_confiavel"), ("payload", "hash_normas.jsonl"),
    ("envelope", "assinatura_invalida"), ("manifesto", "hash_manifest.json"), ("snapshot", "snapshot"),
    ("proveniencia", "proveniencia_c2"), ("base", "base_numerica_d11"), ("perfil", "envelope_l1"),
    ("congelamento", "referencia_congelamento"), ("schema", "C12"), ("inventario", "inventario_l1"),
])
def test_recusas_antes_da_analise(chave, l1, tmp_path, monkeypatch, alteracao, verificacao):
    monkeypatch.setattr(stage1, "analisar_l1", falhar)
    monkeypatch.setattr(neo4j.GraphDatabase, "driver", falhar)
    original, base = l1
    pacote = tmp_path / "pacote"
    shutil.copytree(original, pacote)
    args = opcoes(chave, base)
    envelope, manifesto = pacote / "l1.json", pacote / "manifest.json"
    if alteracao == "sem_assinatura":
        (pacote / "l1.json.sig").unlink()
    elif alteracao == "assinatura_invalida":
        (pacote / "l1.json.sig").write_bytes(b"assinatura invalida")
    elif alteracao == "assinatura_texto":
        gpg(chave[0], "--yes", "--local-user", chave[2], "--textmode", "--detach-sign",
            "--output", str(pacote / "l1.json.sig"), str(envelope))
    elif alteracao == "emissor":
        args["fingerprint"] = "A" * 40
    elif alteracao == "payload":
        (pacote / "normas.jsonl").write_bytes(b"{}")
    elif alteracao == "envelope":
        envelope.write_bytes(envelope.read_bytes() + b" ")
    elif alteracao == "manifesto":
        manifesto.write_bytes(manifesto.read_bytes() + b" ")
    elif alteracao == "proveniencia":
        m = objeto(envelope)
        m["c2"]["l0_sha256"] = "0" * 64
        envelope.write_bytes(serializar_json(m))
        reassinar(pacote, chave[0], chave[2])
    elif alteracao in ("snapshot", "congelamento", "schema", "inventario"):
        m = objeto(manifesto)
        if alteracao == "snapshot":
            m["snapshot_id"] = "snap-" + "0" * 16
        elif alteracao == "congelamento":
            m["congelamento"]["regras"]["sha256"] = "0" * 64
        elif alteracao == "schema":
            payload = pacote / "normas.jsonl"
            linhas = payload.read_bytes().splitlines()
            linhas[0] = b"{}"
            dados = b"\n".join(linhas) + b"\n"
            payload.write_bytes(dados)
            m["arquivos"][payload.name].update(bytes=len(dados), sha256=sha256_bytes(dados))
        else:
            m["arquivos"]["nao-declarado"] = {}
        manifesto.write_bytes(serializar_json(m))
        assinar(pacote, chave[0], chave[2])
    elif alteracao == "base":
        args["base_sha256"] = "0" * 64
    else:
        args["perfil"] = "d3"
    with pytest.raises(LeituraLocalRecusada, match=verificacao):
        stage1.executar(pacote, tmp_path / "saida", "recusada", **args)
    assert not (tmp_path / "saida").exists()


@pytest.mark.parametrize("alvo", ["v1_ausente", "v1_adulterada", "v2_ausente", "v2_adulterada", "lexico", "stopwords"])
def test_congelados_recusados(chave, l1, tmp_path, monkeypatch, alvo):
    copia = tmp_path / "congelado"
    if alvo == "v1_adulterada":
        copia.write_bytes(b"regras alteradas")
    if alvo.startswith("v1"):
        monkeypatch.setattr(congelamento, "CAMINHO_REGRAS_V1", copia)
    elif alvo.startswith("v2"):
        if alvo == "v2_adulterada":
            copia.write_bytes(b"regras alteradas")
        monkeypatch.setattr(congelamento, "CAMINHO_REGRAS_V2", copia)
        monkeypatch.setattr(congelamento, "_caminho_v2", lambda: copia)
    elif alvo == "lexico":
        copia.write_bytes(congelamento.ler_lexico() + b"\n")
        monkeypatch.setattr(congelamento, "ARQUIVO_LEXICO", copia)
    else:
        monkeypatch.setattr(congelamento, "conteudo_stopwords_efetivas", lambda: b"lista alterada\n")
    monkeypatch.setattr(stage1, "analisar_l1", falhar)
    pacote, base = l1
    antes = copia.read_bytes() if copia.exists() else None
    with pytest.raises(ValueError, match="cópia|copia|léxico|stopwords"):
        stage1.executar(pacote, tmp_path / "saida", "recusada", **opcoes(chave, base))
    assert (copia.read_bytes() if copia.exists() else None) == antes
    assert not (tmp_path / "saida").exists()


def test_analise_integrada_offline(l1, chave, tmp_path, monkeypatch):
    pacote, base = l1
    monkeypatch.setattr(socket, "getaddrinfo", falhar)
    monkeypatch.setattr(socket, "create_connection", falhar)
    monkeypatch.setattr(socket.socket, "connect", falhar)
    monkeypatch.setattr(neo4j.GraphDatabase, "driver", falhar)
    monkeypatch.setattr(neo4j.AsyncGraphDatabase, "driver", falhar)
    ajuste_original = TfidfVectorizer.fit_transform
    chamadas = []

    def ajuste(vetor, documentos, *args, **kwargs):
        chamadas.append(tuple(documentos))
        return ajuste_original(vetor, documentos, *args, **kwargs)

    comparar_original = diagnostico_normativo.comparar_particoes
    chamadas_comparacao = []

    def comparar(textual, comunidades):
        chamadas_comparacao.append((dict(textual), dict(comunidades)))
        return comparar_original(textual, comunidades)

    monkeypatch.setattr(TfidfVectorizer, "fit_transform", ajuste)
    monkeypatch.setattr(diagnostico_normativo, "comparar_particoes", comparar)
    entrada_antes = {p.name: p.read_bytes() for p in pacote.iterdir()}
    destino = stage1.executar(pacote, tmp_path / "saida", "ensaio", **opcoes(chave, base))
    assert {p.name: p.read_bytes() for p in pacote.iterdir()} == entrada_antes
    u = objeto(destino / "universos.json")
    a = objeto(destino / "auditoria.json")
    g = objeto(destino / "grafo.json")
    v = objeto(destino / "vetores.json")
    n = objeto(destino / "nulo_permutacao.json")
    metricas = objeto(destino / "metricas.json")
    manifesto = objeto(destino / "manifest.json")

    assert u["unidade"] == "norma" and u["base_numerica_referencia_n"] == 8764
    assert u["base_numerica_n"] == 40 and len(u["u_cmp"]) == 30
    assert sorted(u["u_corpus"]) == u["u_corpus"]
    assert u["cobertura"] == dict(numerador=30, denominador=len(u["u_corpus"]), valor=30 / len(u["u_corpus"]))
    assert all(a["composicao_prefixo"][p] == 1 for p in ("not-", "pag-", "grad-"))
    assert a["exclusoes_por_motivo"]["texto igual à ementa (D13)"] == 1
    assert a["exclusoes_por_motivo"]["texto vazio"] == 1
    assert a["colisoes"] and all(a["verificacoes"].values())
    assert a["total_entrada"] == a["u_corpus_n"] + a["excluidos_n"]
    assert g["contagens"]["arestas_simples"] == 15
    normalizacao = objeto(destino / "normalizacao_direcao.json")
    assert normalizacao["invertidas"] == 1
    assert normalizacao["total"] == sum(v for k, v in normalizacao.items() if k != "total")
    assert ["3", "4"] in g["arestas"]
    assert not g["direcionado"] and not g["ponderado"]
    assert g["contagens"]["autorrelacoes_excluidas"] == g["contagens"]["relacoes_consolidadas"] == 1
    h11 = objeto(destino / "concordancia_extratores.json")
    assert (h11["derivado_e_presente"], h11["derivado_e_ausente"], h11["presente_e_nao_derivado"]) == (16, 1, 1)
    assert h11["concordancia_extratores"] == 16 / 17
    assert g["contagens_pre_zero"]["arestas_simples"] == 16
    assert "40" in u["u_cmp_pre_zero"] and "40" not in u["u_cmp"] and "40" not in v["linhas_fit"]
    # Dois ajustes: o do corpus original e o da vetorização mascarada (8.1), que não vê as menções.
    assert len(chamadas) == 2 and "jabuticabaisolada" in chamadas[0]
    assert any("revoga" in d for d in chamadas[0]) and not any("revoga" in d or "altera" in d for d in chamadas[1])
    corpus, selecao = ler_csr(v["corpus_csr"]), ler_csr(v["comparacao_csr"])
    for ident, linha in v["linhas_comparacao"].items():
        assert (selecao[linha] - corpus[v["linhas_fit"][ident]]).nnz == 0
    assert metricas["estado_principal"]["estado"] == "ok"
    assert n["estado"] == "ok" and n["seed"] == 42 and len(n["distribuicao"]) == 1000
    assert n["metodo_percentil"] == "linear" and n["frac_comunidades_tam2"] == 1
    assert set(n["resumo"]["ari"]) == {"P2,5", "P50", "P97,5", "observado", "posicao_observada"}
    # Observado + nulo simples + nulo estratificado (8.2) + observado mascarado + nulo mascarado (8.1).
    assert len(chamadas_comparacao) == 3002
    textual, estrutural = chamadas_comparacao[0]
    mascarado = chamadas_comparacao[2001][0]
    for referencia, bloco in ((textual, chamadas_comparacao[1:2001]), (mascarado, chamadas_comparacao[2001:])):
        for permutada, fixa in bloco:
            assert permutada.keys() == referencia.keys() == estrutural.keys()
            assert Counter(permutada.values()) == Counter(referencia.values())
            assert fixa == estrutural
    assert manifesto["codigo"]["git_sha"]
    assert all(b["num_threads"] == 1 for b in manifesto["ambiente_numerico"]["bibliotecas"])
    assert manifesto["proveniencia"]["base_numerica_sha256"] == base
    assert set(manifesto["arquivos"]) == stage1.PRODUTOS
    relatorio = (destino / "relatorio.md").read_text()
    assert relatorio.index("## Causa de granularidade") < relatorio.index("## Métricas")
    assert all(x in relatorio for x in ("hipóteses automáticas", "captura-2026-11-26f", "OQ 7: não", "OQ 3", "evidência"))


@pytest.mark.parametrize("minimo,valores", [("normas", (29, 30)), ("arestas", (9, 10))])
def test_limites_d5(minimo, valores):
    pares = ((n, 10) if minimo == "normas" else (30, n) for n in valores)
    assert [agrupamento.avaliar_viabilidade(n, a).viavel for n, a in pares] == [False, True]


def test_as_particoes_precisam_conter_exatamente_u_cmp():
    s = SimpleNamespace(rotulos_textuais={"2": 0, "3": 1})
    c = SimpleNamespace(particao={"2": 0, "3": 1})
    with pytest.raises(comparacao.ParticoesIncompativeis, match="exatamente U_cmp"):
        diagnostico_normativo._comparar_u_cmp(("1", "2"), s, c)


def test_sem_k_avaliavel_omite_metricas(l1, chave, tmp_path, monkeypatch):
    pacote, base = l1
    sem_k = agrupamento.ResultadoSelecaoK("inconclusivo", "nenhum k avaliável", None, {}, (), None)
    monkeypatch.setattr(diagnostico_normativo, "selecionar_k", lambda *a, **kw: sem_k)
    monkeypatch.setattr(diagnostico_normativo, "comparar_particoes", falhar)
    destino = stage1.executar(pacote, tmp_path / "saida", "sem-k", **opcoes(chave, base))
    esperado = {"estado": "inconclusivo", "motivo": "nenhum k avaliável"}
    assert objeto(destino / "metricas.json")["estado_principal"] == esperado
    assert objeto(destino / "nulo_permutacao.json") == esperado


@pytest.mark.parametrize("pares", [0, 9, 14])
def test_d5_recusa_metricas_e_nulo(chave, tmp_path, monkeypatch, pares):
    pacote, base = pacote_fixture(tmp_path / "fonte", chave[0], chave[2], pares=pares)
    monkeypatch.setattr(diagnostico_normativo, "comparar_particoes", falhar)
    destino = stage1.executar(pacote, tmp_path / "saida", "d5", **opcoes(chave, base))
    m = objeto(destino / "metricas.json")
    assert m["ari"] is m["nmi_aritmetico"] is None
    assert m["estado_principal"] == objeto(destino / "nulo_permutacao.json")
    assert m["estado_principal"]["estado"] == "inconclusivo"
    assert (m["modularidade"] is None) == (pares == 0)
    texto = (destino / "relatorio.md").read_text()
    assert "ARI e NMI não produzidos" in texto and "inconclusivo" in texto


def test_reensaio_processos_distintos(l1, chave, tmp_path):
    pacote, base = l1
    env = dict(os.environ, PYTHONPATH=str(REPO), OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    saidas = []
    # Sentinela Python para qualquer tentativa de conexão ou DNS, incluindo clientes futuros.
    cmd = [
        sys.executable, "-c",
        "import runpy, sys\n"
        "class SemClientes:\n"
        "    def find_spec(self, nome, *_):\n"
        "        if nome in ('src.graph_analysis', 'src.enrich', 'src.llm_factory',"
        "                    'src.embeddings_factory', 'src.embedder', 'neo4j', 'openai', 'anthropic'):\n"
        "            raise AssertionError(nome)\n"
        "sys.meta_path.insert(0, SemClientes())\n"
        "def checar(evento, _):\n"
        "    if evento in ('socket.connect', 'socket.getaddrinfo', 'socket.gethostbyname'):\n"
        "        raise AssertionError(evento)\n"
        "sys.addaudithook(checar)\n"
        "runpy.run_module('src.normative_cluster.stage1', run_name='__main__')\n",
    ]
    for i in (1, 2):
        cwd = tmp_path / f"processo{i}"
        cwd.mkdir()
        r = subprocess.run([
            *cmd, "executar", str(pacote), str(cwd / "saida"), f"ensaio{i}", "--perfil", "fixture",
            "--chave-publica", str(chave[1]), "--fingerprint", chave[2], "--base-sha256", base,
        ], cwd=cwd, env={**env, "PYTHONHASHSEED": str(i)}, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        saidas.append(Path(r.stdout.strip()))

    primeiro, segundo = saidas
    assert objeto(primeiro / "recibo.json")["pid"] != objeto(segundo / "recibo.json")["pid"]
    assert objeto(primeiro / "recibo.json")["inicio_utc"] != objeto(segundo / "recibo.json")["inicio_utc"]
    hashes = stage1.comparar_reensaios(primeiro, segundo)
    assert set(hashes) == stage1.PRODUTOS | {"manifest.json"}
    for nome, digest in hashes.items():
        print(f"{digest}  {nome}")

    produto = segundo / "auditoria.json"
    produto.write_bytes(produto.read_bytes() + b"\n")
    with pytest.raises(stage1.ReensaioDivergente, match="integridade divergente em auditoria.json"):
        stage1.comparar_reensaios(primeiro, segundo)
    manifesto = objeto(segundo / "manifest.json")
    dados = produto.read_bytes()
    manifesto["arquivos"][produto.name] = dict(bytes=len(dados), sha256=sha256_bytes(dados))
    dados_manifesto = serializar_json(manifesto)
    (segundo / "manifest.json").write_bytes(dados_manifesto)
    (segundo / "manifest.sha256").write_bytes(stage1._checksum(sha256_bytes(dados_manifesto)))
    with pytest.raises(stage1.ReensaioDivergente, match="SHA-256 divergente: auditoria.json, manifest.json"):
        stage1.comparar_reensaios(primeiro, segundo)
