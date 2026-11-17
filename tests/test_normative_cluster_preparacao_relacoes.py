"""B operacional sintetica: contratos relidos, falhas e residuos locais."""
import csv
import hashlib
import io
import json
import os
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.normative_cluster import __main__ as cli
from src.normative_cluster import preparacao_relacoes as p
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.diretorio import DiretorioExecucao
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico

AGORA = datetime(2026, 11, 17, 12, tzinfo=timezone.utc)
PRODUTOS = ("config.json", "proveniencia_relacoes.jsonl", "proveniencia_relacoes.csv", "entradas_janelas.jsonl", "resumo_relacoes.json")


@pytest.fixture
def entrada(tmp_path):
    g = gerar_grafo_sintetico()
    textos = {"9001": "Regulamenta a Lei n. 2/2000.",
              "9002": "Revoga a Lei 1/2000.\nRevoga a Lei 1/2000 e a Lei 3/2000."}
    ns = tuple(dict(n, full_text=textos[n["id_norma"]]) for n in g.normas)
    cs = tuple(dict(c, texto="LEI Nº " + ("1" if c["id_norma"] == "9001" else "2") + "/2000")
               if c["split"] == 0 else c for c in g.chunks)
    g = replace(g, normas=ns, chunks=cs, relacoes_normativas=g.relacoes_normativas * 2)
    a = AcessoLeitura(FakeDriver(g), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    return exportar_retrato(a, tmp_path / "fonte", "entrada", agora=AGORA, versoes={})


def rodar(entrada, raiz, capsys, extra=(), ident="saida"):
    code = cli.main(["preparar-relacoes", "--retrato", str(entrada), "--raiz", str(raiz),
                     "--exec-id", ident, "--agora", AGORA.isoformat(), "--json", *extra])
    captura = capsys.readouterr()
    return code, captura.out, captura.err


def test_vertical_conteudo_repeticao_o16_e_busca_sem_tipo(entrada, tmp_path, capsys):
    antes = {f.name: f.read_bytes() for f in entrada.iterdir()}
    raiz = tmp_path / "saidas"
    for ident in ("a", "b"):
        code, out, err = rodar(entrada, raiz, capsys, ident=ident)
        assert code == 0 and err == ""
        stdout = json.loads(out)
        assert set(stdout) == {"estado", "operacao", "ambiente", "sintetico", "snapshot_id", "destino"}
    a, b = [raiz / "normative-cluster-comparison" / i for i in ("a", "b")]
    assert sorted(f.name for f in a.iterdir()) == sorted((*PRODUTOS, "manifest.json"))
    m = json.loads((a / "manifest.json").read_bytes())
    assert [v["id"] for v in m["verificacoes"]] == ["P1", "P2", "P3", "P4", "P5"]
    assert m["congelamento"]["regras"]["versao"] == "v2"
    assert m["entrada"]["manifesto_sha256"] == hashlib.sha256(antes["manifest.json"]).hexdigest()
    regs = [json.loads(l) for l in (a / "proveniencia_relacoes.jsonl").read_bytes().splitlines()]
    assert len(regs) == 2 and regs[0] == regs[1]
    assert regs[0]["decisao_de_uso"] == "entra_no_grafo_induzido" and "motivo" not in regs[0]
    assert regs[0]["evidencia"]["janelas_que_sustentam"] == 1
    assert regs[0]["evidencia"]["trecho"] == "Revoga a Lei 1/2000.\n"
    es = [json.loads(l) for l in (a / "entradas_janelas.jsonl").read_bytes().splitlines()]
    diagnosticos = [e for e in es if e["norma_do_texto"] == "9001"]
    assert len(diagnosticos) == 2
    assert [e["trecho"] for e in diagnosticos] == ["Regulamenta a Lei n.", " 2/2000."]
    for e in diagnosticos:
        assert e["tipo_sugerido"] is e["voz"] is e["cardinalidade"] is e["desfecho"] is e["par"] is None
        assert e["motivo"] == "forma_partida" and e["formas"] == []
    assert any(e["motivo"] == "multiplas_referencias" for e in es)
    linhas = list(csv.DictReader(io.StringIO((a / "proveniencia_relacoes.csv").read_text())))
    assert list(linhas[0]) == list(p.CAMPOS_CSV)
    assert linhas[0]["motivo_presente"] == "false" and linhas[0]["motivo_json"] == ""
    assert json.loads(linhas[0]["evidencia_json"]) == regs[0]["evidencia"]
    resumo = json.loads((a / "resumo_relacoes.json").read_bytes())
    assert resumo["contagens_relacoes"] == {"registros": 2, "entra_no_grafo_induzido": 2,
        "elegivel_fora_do_grafo_induzido": 0, "nao_elegivel": 0, "fila_rastreavel": 0, "fila_por_motivo": {}}
    assert resumo["diagnosticos_sem_tipo_n"] == 2 and resumo["entradas_janelas_n"] == 4
    assert resumo["recusas_tipadas_por_motivo"] == {"multiplas_referencias": 1}
    assert all(resumo["verificacoes"].values())
    for nome, quantidade in zip(PRODUTOS, (1, 2, 2, 4, 1)):
        dados = (a / nome).read_bytes()
        if nome != "config.json": assert dados == (b / nome).read_bytes()
        assert m["arquivos"][nome] == {"sha256": hashlib.sha256(dados).hexdigest(), "bytes": len(dados), "registros": quantidade}
        assert m["varredura_credenciais"]["arquivos"][nome] == {"escopo": "sistema", "achados": []}
    assert antes == {f.name: f.read_bytes() for f in entrada.iterdir()}
    code, out, _ = rodar(entrada, raiz, capsys, ident="a")
    assert code == 5 and out == ""


@pytest.mark.parametrize("nome", PRODUTOS)
@pytest.mark.parametrize("falha", ["write", "read"])
def test_falha_por_produto(entrada, tmp_path, capsys, monkeypatch, nome, falha):
    escrever, ler = DiretorioExecucao.escrever, DiretorioExecucao.ler
    def escrita(d, n, dados, **kw):
        if n == nome and falha == "write":
            escrever(d, n, dados[:3], **kw)
            raise OSError("segredo-nao-ecoar")
        return escrever(d, n, dados, **kw)
    def leitura(d, n):
        dados = ler(d, n)
        return dados + b"x" if n == nome and falha == "read" else dados
    monkeypatch.setattr(DiretorioExecucao, "escrever", escrita)
    monkeypatch.setattr(DiretorioExecucao, "ler", leitura)
    raiz = tmp_path / "saida"
    code, out, err = rodar(entrada, raiz, capsys)
    assert code == (1 if falha == "write" else 4) and out == "" and "segredo-nao-ecoar" not in err
    manifest = json.loads((raiz / "normative-cluster-comparison" / "saida" / "manifest.json").read_bytes())
    assert manifest["estado"] == "falhou"


@pytest.mark.parametrize("fase", ["manifesto", "scan", "rename"])
def test_finalizacao_residuos(entrada, tmp_path, capsys, monkeypatch, fase):
    escrever = DiretorioExecucao.escrever
    def falhar(*args, **kwargs): raise OSError("falha sintetica")
    def escrita(d, n, dados, **kw):
        if n == "manifest.json" and fase == "manifesto": falhar()
        return escrever(d, n, dados, **kw)
    monkeypatch.setattr(DiretorioExecucao, "escrever", escrita)
    if fase == "scan": monkeypatch.setattr(DiretorioExecucao, "relatorio_varredura", falhar)
    if fase == "rename": monkeypatch.setattr(os, "rename", falhar)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == (5 if fase == "rename" else 1) and out == ""
    base = raiz / "normative-cluster-comparison"
    assert list((base / "saida").iterdir()) == []
    temporario = next(f for f in base.iterdir() if f.name.startswith(".tmp-"))
    assert (temporario / "proveniencia_relacoes.jsonl").exists()


def test_pre_reserva_real_guarda_argumentos_e_sobreposicao(entrada, tmp_path, capsys, monkeypatch):
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys, extra=("--agora", "sem-fuso"))
    assert code == 1 and out == "" and not raiz.exists()
    m = json.loads((entrada / "manifest.json").read_bytes()); m["ambiente"] = "real"
    (entrada / "manifest.json").write_text(json.dumps(m))
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 9 and out == "" and not raiz.exists()
    def guarda(): raise cli.cg.CongelamentoDivergente("segredo")
    monkeypatch.setattr(p, "bloco_congelamento", guarda)
    code, out, err = rodar(entrada, raiz, capsys)
    assert code == 3 and out == "" and "segredo" not in err and not raiz.exists()


def test_sobreposicao_antes_de_reserva(entrada, capsys):
    antes = sorted(f.name for f in entrada.iterdir())
    code, out, _ = rodar(entrada, entrada, capsys)
    assert code == 6 and out == "" and sorted(f.name for f in entrada.iterdir()) == antes


@pytest.mark.parametrize("nome", PRODUTOS)
def test_segredo_em_produto_sistema_sem_publicacao(entrada, tmp_path, capsys, monkeypatch, nome):
    scan = DiretorioExecucao.relatorio_varredura
    instancias = []
    def injetar(d):
        if not instancias:
            instancias.append(d)
            with (d.temporario / nome).open("ab") as arquivo:
                arquivo.write(b"\npassword: segredo-sintetico-91723\n")
        return scan(d)
    monkeypatch.setattr(DiretorioExecucao, "relatorio_varredura", injetar)
    code, out, err = rodar(entrada, tmp_path / "saida", capsys)
    assert code == 7 and out == "" and "segredo-sintetico-91723" not in err
    d = instancias[0]
    assert not d.publicado and list(d.destino.iterdir()) == []
    assert d.temporario.exists()


@pytest.mark.parametrize("optin", [False, True])
def test_entrada_padrao_optin_ausencia_null(tmp_path, capsys, optin):
    a = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    fonte = exportar_retrato(a, tmp_path / "fonte", "entrada", agora=AGORA, versoes={}, auditoria=optin)
    raiz = tmp_path / "saida"
    code, out, err = rodar(fonte, raiz, capsys)
    assert code == 0 and err == ""
    destino = Path(json.loads(out)["destino"])
    regs = [json.loads(l) for l in (destino / "proveniencia_relacoes.jsonl").read_bytes().splitlines()]
    assert regs[0]["decisao_de_uso"] == "nao_elegivel" and regs[0]["motivo"] == "destino_nao_resolvido"
    assert regs[0]["evidencia"] is None
    linha = next(csv.DictReader(io.StringIO((destino / "proveniencia_relacoes.csv").read_text())))
    assert linha["motivo_presente"] == "true" and linha["motivo_json"] == '"destino_nao_resolvido"'
    assert linha["evidencia_json"] == "null"


def test_contrato_derivado_recusado_antes_reserva(entrada, tmp_path, capsys, monkeypatch):
    original = p.derivar_registros
    def invalido(*args):
        rs = original(*args)
        rs[0]["decisao_de_uso"] = "fora_conjunto"
        return rs
    monkeypatch.setattr(p, "derivar_registros", invalido)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 4 and out == "" and not raiz.exists()


def test_bug_nao_vira_inconsistencia(entrada, tmp_path, capsys, monkeypatch):
    def falhar(*args): raise ValueError("bug-sintetico-nao-ecoar")
    monkeypatch.setattr(p, "_entradas", falhar)
    raiz = tmp_path / "saida"
    code, out, err = rodar(entrada, raiz, capsys)
    assert code == 1 and out == "" and "bug-sintetico-nao-ecoar" not in err and not raiz.exists()


@pytest.mark.parametrize("dados", [b'"\\ud800"', b'{"\\udfff":1}', b"1" * (__import__("sys").get_int_max_str_digits() + 1)])
def test_json_formato_codigo_quatro_antes_reserva(entrada, tmp_path, capsys, dados):
    (entrada / "manifest.json").write_bytes(dados)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 4 and out == "" and not raiz.exists()


def test_caminho_precede_leitura_e_congelamento_precede_caminho(entrada, tmp_path, capsys, monkeypatch):
    raiz = tmp_path / "link"
    raiz.symlink_to(tmp_path / "fora", target_is_directory=True)
    (entrada / "manifest.json").write_bytes(b"{")
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 6 and out == ""
    def falhar(): raise cli.cg.CongelamentoDivergente("sintetico")
    monkeypatch.setattr(p, "bloco_congelamento", falhar)
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 3 and out == ""


def test_decisoes_e_multiplas_sustentadoras_ordenadas(tmp_path, capsys):
    g = gerar_grafo_sintetico()
    corpos = {
        "9001": "Revoga a Lei 2/2000.\nRevoga e altera a Lei 2/2000.",
        "9002": "Corpo sintetico neutro.",
        "9003": "Revoga a Lei 2/1999.",
        "9004": "Revoga a Lei 2/2000.",
    }
    ns = tuple(dict(g.normas[0], id_norma=i, full_text=t) for i, t in corpos.items())
    cs = tuple({"id_norma": i, "chunk_id": i + "-chunk-0000", "split": 0,
                "texto": "Artigo 5º" if i == "9004" else "LEI Nº " + i[-1] + "/2000"} for i in corpos)
    pares = [("9004", "9002", "REVOGA"), ("9003", "9002", "REVOGA"),
             ("9001", "9002", "REVOGA"), ("9001", "9001", "REVOGA"), ("9001", "9002", "ALTERA")]
    rs = tuple({"id_origem": o, "id_destino": d, "tipo": t, "propriedades": {}} for o, d, t in pares)
    g = replace(g, normas=ns, chunks=cs, next_chunk=(), relacoes_normativas=rs)
    a = AcessoLeitura(FakeDriver(g), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    fonte = exportar_retrato(a, tmp_path / "fonte", "entrada", agora=AGORA, versoes={})
    code, out, err = rodar(fonte, tmp_path / "saida", capsys)
    assert code == 0 and err == ""
    destino = Path(json.loads(out)["destino"])
    regs = [json.loads(l) for l in (destino / "proveniencia_relacoes.jsonl").read_bytes().splitlines()]
    assert [(r["id_origem"], r["id_destino"], r["tipo"]) for r in regs] == sorted(pares)
    assert [r.get("motivo") for r in regs] == ["autorrelacao", None, None, "referencia_nao_resolvida", "origem_fora_do_universo_corpus"]
    assert regs[-1]["decisao_de_uso"] == "elegivel_fora_do_grafo_induzido"
    revoga = regs[2]
    assert revoga["evidencia"]["janelas_que_sustentam"] == len(revoga["evidencia"]["janelas"]) == 2
    assert "alcance" not in revoga["evidencia"] and revoga["alcance"] == "nao_determinado"
    assert [j["inicio"] for j in revoga["evidencia"]["janelas"]] == [0, 21]
    resumo = json.loads((destino / "resumo_relacoes.json").read_bytes())
    assert resumo["contagens_relacoes"] == {"registros": 5, "entra_no_grafo_induzido": 2,
        "elegivel_fora_do_grafo_induzido": 1, "nao_elegivel": 2, "fila_rastreavel": 3,
        "fila_por_motivo": {"autorrelacao": 1, "origem_fora_do_universo_corpus": 1, "referencia_nao_resolvida": 1}}


def test_b1_tipado_sem_diagnostico_adicional(entrada, tmp_path, capsys):
    # Fixture separada produzida do zero, sem editar hashes para aceitar texto divergente.
    g = gerar_grafo_sintetico()
    ns = tuple(dict(n, full_text="Revoga a Lei n. 1/2000.") if n["id_norma"] == "9002" else n for n in g.normas)
    g = replace(g, normas=ns)
    a = AcessoLeitura(FakeDriver(g), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    fonte = exportar_retrato(a, tmp_path / "outra", "entrada", agora=AGORA, versoes={})
    code, out, _ = rodar(fonte, tmp_path / "saida", capsys)
    assert code == 0
    es = [json.loads(l) for l in (Path(json.loads(out)["destino"]) / "entradas_janelas.jsonl").read_bytes().splitlines()]
    assert len(es) == 2
    assert es[0]["tipo_sugerido"] == "REVOGA" and es[0]["motivo"] == "forma_partida"
    assert es[1]["tipo_sugerido"] is None and es[1]["motivo"] == "forma_partida"


def test_entrada_ausente_io_sem_reserva(tmp_path, capsys):
    raiz = tmp_path / "saida"
    code, out, _ = rodar(tmp_path / "ausente", raiz, capsys)
    assert code == 1 and out == "" and not raiz.exists()


def test_zero_relacoes_e_entradas_valido(tmp_path, capsys):
    g = replace(gerar_grafo_sintetico(), relacoes_normativas=())
    a = AcessoLeitura(FakeDriver(g), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    fonte = exportar_retrato(a, tmp_path / "fonte", "entrada", agora=AGORA, versoes={})
    code, out, _ = rodar(fonte, tmp_path / "saida", capsys)
    assert code == 0
    destino = Path(json.loads(out)["destino"])
    assert (destino / "proveniencia_relacoes.jsonl").read_bytes() == b""
    assert (destino / "entradas_janelas.jsonl").read_bytes() == b""
    r = json.loads((destino / "resumo_relacoes.json").read_bytes())
    assert r["relacoes_entrada_n"] == r["entradas_janelas_n"] == 0
    assert all(r["verificacoes"].values())


def test_recusa_contratual_do_derivador_real_codigo_quatro(entrada, tmp_path, capsys, monkeypatch):
    from src.normative_cluster import relacoes
    original = relacoes._registro
    def invalido(aresta, contexto):
        registro = original(aresta, contexto)
        registro["decisao_de_uso"] = "fora_do_conjunto"
        return registro
    monkeypatch.setattr(relacoes, "_registro", invalido)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 4 and out == "" and not raiz.exists()
