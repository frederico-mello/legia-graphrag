"""Preparacao opt-in sintetica: produto relido e falhas sem sucesso parcial."""

import csv
import hashlib
import io
import json
import os
from dataclasses import replace

import pytest

from src.normative_cluster import __main__ as cli
from src.normative_cluster import exportacao
from src.normative_cluster.auditoria import auditar_normas, serializar_auditoria_sintetica
from src.normative_cluster.diretorio import DiretorioExecucao

CAMPOS = ["id_norma", "classe_id", "no_u_corpus", "condicoes", "motivos_exclusao"]
AGORA = "2026-11-17T12:00:00+00:00"


def rodar(raiz, capsys, *, extra=(), exec_id="exec", fonte="sintetica"):
    codigo = cli.main(["exportar", "--fonte", fonte, "--exec-id", exec_id,
                       "--raiz", str(raiz), "--agora", AGORA, "--json", *extra])
    saidas = capsys.readouterr()
    return codigo, saidas.out, saidas.err


def pasta(raiz, exec_id="exec"):
    return raiz / "normative-cluster-comparison" / exec_id


def test_operacional_repeticao_e_compatibilidade(tmp_path, capsys):
    raiz = tmp_path / "raiz"
    for id_exec, extra in (("sem", ()), ("a", ("--auditoria",)), ("b", ("--auditoria",))):
        codigo, out, err = rodar(raiz, capsys, extra=extra, exec_id=id_exec)
        assert codigo == 0 and err == ""
        assert set(json.loads(out)) == {"estado", "fonte", "ambiente", "destino"}
    sem, a, b = (pasta(raiz, i) for i in ("sem", "a", "b"))
    assert sorted(p.name for p in sem.iterdir()) == ["manifest.json", "normas.jsonl", "relacoes_normativas.jsonl", "relacoes_tema.jsonl"]
    manifesto = json.loads((a / "manifest.json").read_bytes())
    legado = json.loads((sem / "manifest.json").read_bytes())
    assert "auditoria" not in legado
    assert manifesto["auditoria"] == {"schema_version": "1", "escopo": "identidade_texto", "sintetico": True}
    assert manifesto["acesso"] == legado["acesso"]  # sem nova leitura a fonte
    for nome in ("normas.jsonl", "relacoes_normativas.jsonl", "relacoes_tema.jsonl"):
        assert (sem / nome).read_bytes() == (a / nome).read_bytes() == (b / nome).read_bytes()
        assert legado["arquivos"][nome] == manifesto["arquivos"][nome]
    assert manifesto["congelamento"]["regras"]["versao"] == "v1"
    with (a / "auditoria.csv").open(encoding="utf-8", newline="") as arquivo:
        leitor = csv.DictReader(arquivo)
        assert leitor.fieldnames == CAMPOS
        linhas = list(leitor)
    assert [r["id_norma"] for r in linhas] == ["9001", "9002"]
    for r in linhas:
        assert r["classe_id"] == "numerico" and r["no_u_corpus"] == "false"
        assert json.loads(r["condicoes"]) == ["cabeçalho não reconhecível"]
        assert json.loads(r["motivos_exclusao"]) == ["identidade ausente: cabeçalho não reconhecível ou chunk 0 ausente"]
    resumo = json.loads((a / "resumo_auditoria.json").read_bytes())
    assert resumo == {"schema_version": "1", "sintetico": True, "ambiente": "sintetico", "total_entrada": 2,
                      "u_corpus_n": 0, "excluidos_n": 2, "verificacoes": {
                          "prefixos_fecham_com_total": True, "u_corpus_mais_excluidos_fecha_com_total": True}}
    for nome, quantidade in (("auditoria.csv", 2), ("resumo_auditoria.json", 1)):
        dados = (a / nome).read_bytes()
        assert dados == (b / nome).read_bytes()
        assert manifesto["arquivos"][nome] == {"sha256": hashlib.sha256(dados).hexdigest(), "bytes": len(dados), "registros": quantidade}
        assert manifesto["varredura_credenciais"]["arquivos"][nome] == {"escopo": "sistema", "achados": []}
    assert sorted(p.name for p in raiz.joinpath("normative-cluster-comparison").iterdir()) == ["a", "b", "sem"]
    antes = (a / "manifest.json").read_bytes()
    codigo, out, _ = rodar(raiz, capsys, extra=("--auditoria",), exec_id="a")
    assert codigo == 5 and out == "" and (a / "manifest.json").read_bytes() == antes


@pytest.mark.parametrize("prefixo", ["=", "+", "-", "@"])
def test_projecao_preserva_escape_e_motivos_acumulados(prefixo):
    normas = [{"id_norma": prefixo + "fixture", "full_text": "", "ementa": "", "chunks": []},
              {"id_norma": "9001", "full_text": "corpo sintetico", "ementa": "ementa",
               "chunks": [{"split": 0, "texto": "LEI Nº 1/2000"}]}]
    resultado = auditar_normas(normas)
    saidas = serializar_auditoria_sintetica(resultado, 2)
    assert saidas == serializar_auditoria_sintetica(auditar_normas(list(reversed(normas))), 2)
    linhas = list(csv.DictReader(io.StringIO(saidas["auditoria.csv"].decode())))
    por_id = {r["id_norma"]: r for r in linhas}
    assert por_id["9001"]["no_u_corpus"] == "true"
    assert json.loads(por_id["'" + prefixo + "fixture"]["motivos_exclusao"]) == [
        "identidade ausente: cabeçalho não reconhecível ou chunk 0 ausente",
        "identificador em formato não canônico", "texto vazio"]
    resumo = json.loads(saidas["resumo_auditoria.json"])
    assert (resumo["total_entrada"], resumo["u_corpus_n"], resumo["excluidos_n"]) == (2, 1, 1)


def test_fonte_real_recusada_antes_de_efeitos(tmp_path, capsys, monkeypatch):
    def proibido(*args, **kwargs):
        pytest.fail("fonte real alcancou exportador")
    monkeypatch.setattr(cli, "exportar_retrato", proibido)
    codigo, out, _ = rodar(tmp_path / "raiz", capsys, fonte="real", extra=("--auditoria",))
    assert codigo == 9 and out == "" and not (tmp_path / "raiz").exists()


@pytest.mark.parametrize("falha", ["argumento", "fechamento", "total"])
def test_auditoria_inconsistente_codigo_quatro(tmp_path, capsys, monkeypatch, falha):
    original = exportacao.auditar_normas
    def injetar(normas):
        if falha == "argumento":
            raise ValueError("dado-sintetico-nao-ecoar")
        resultado = original(normas)
        if falha == "total":
            return replace(resultado, registros=resultado.registros[:-1])
        return replace(resultado, verificacoes={"prefixos_fecham_com_total": False})
    monkeypatch.setattr(exportacao, "auditar_normas", injetar)
    raiz = tmp_path / "raiz"
    codigo, out, err = rodar(raiz, capsys, extra=("--auditoria",))
    assert codigo == 4 and out == "" and "dado-sintetico-nao-ecoar" not in err
    manifesto = json.loads((pasta(raiz) / "manifest.json").read_bytes())
    assert manifesto["estado"] == "falhou"
    assert any(v["id"] == "A1" and v["resultado"] == "falhou" for v in manifesto["detalhes"]["verificacoes"])
    assert not (pasta(raiz) / "auditoria.csv").exists()


@pytest.mark.parametrize("nome", ["auditoria.csv", "resumo_auditoria.json"])
@pytest.mark.parametrize("falha", ["escrita", "integridade", "segredo"])
def test_falhas_de_saida_sem_sucesso(tmp_path, capsys, monkeypatch, nome, falha):
    original = DiretorioExecucao.escrever
    ler = DiretorioExecucao.ler
    instancias = []
    def escrever(dirx, arquivo, dados, **kwargs):
        if arquivo == nome:
            instancias.append(dirx)
            if falha == "escrita":
                original(dirx, arquivo, dados[:4], **kwargs)
                raise OSError("dado-sintetico-nao-ecoar")
            if falha == "segredo":
                dados += b"\npassword: segredo-sintetico123\n"
        return original(dirx, arquivo, dados, **kwargs)
    def leitura(dirx, arquivo):
        dados = ler(dirx, arquivo)
        if arquivo == nome and falha == "integridade":
            return dados + b"alteracao"
        # Segredo e injetado depois da confericao C3, na varredura.
        if arquivo == nome and falha == "segredo" and not getattr(dirx, "_teste_c3", False):
            dirx._teste_c3 = True
            return dados.removesuffix(b"\npassword: segredo-sintetico123\n")
        return dados
    monkeypatch.setattr(DiretorioExecucao, "escrever", escrever)
    monkeypatch.setattr(DiretorioExecucao, "ler", leitura)
    raiz = tmp_path / "raiz"
    sentinela = tmp_path / "sentinela"
    sentinela.write_bytes(b"intacto")
    codigo, out, err = rodar(raiz, capsys, extra=("--auditoria",))
    assert codigo == {"escrita": 1, "integridade": 4, "segredo": 7}[falha]
    assert out == "" and "dado-sintetico-nao-ecoar" not in err and "segredo-sintetico123" not in err
    assert sentinela.read_bytes() == b"intacto"
    dirx = instancias[0]
    if falha == "segredo":
        assert not dirx.publicado and list(dirx.destino.iterdir()) == []
    else:
        assert json.loads((pasta(raiz) / "manifest.json").read_bytes())["estado"] == "falhou"


def test_rename_falha_preserva_residuos_sem_sucesso(tmp_path, capsys, monkeypatch):
    def falhar(*args):
        raise OSError("falha sintetica rename")
    monkeypatch.setattr(os, "rename", falhar)
    raiz = tmp_path / "raiz"
    codigo, out, _ = rodar(raiz, capsys, extra=("--auditoria",))
    assert codigo == 5 and out == "" and list(pasta(raiz).iterdir()) == []
    temporario = next(p for p in pasta(raiz).parent.iterdir() if p.name.startswith(".tmp-"))
    assert json.loads((temporario / "manifest.json").read_bytes())["estado"] == "falhou"
    assert (temporario / "auditoria.csv").exists()


def test_json_em_csv_preserva_aspas_virgulas_e_quebras():
    resultado = auditar_normas([{"id_norma": "9001", "chunks": []}])
    registros = [dict(resultado.registros[0], condicoes=['texto, "aspas"\nlinha'])]
    dados = serializar_auditoria_sintetica(replace(resultado, registros=registros), 1)
    linha = next(csv.DictReader(io.StringIO(dados["auditoria.csv"].decode())))
    assert json.loads(linha["condicoes"]) == ['texto, "aspas"\nlinha']
    assert linha["condicoes"] == '["texto, \\"aspas\\"\\nlinha"]'


def test_congelamento_recusado_sem_reserva(tmp_path, capsys, monkeypatch):
    def recusar(*args):
        raise cli.cg.CongelamentoDivergente("recusa sintetica")
    monkeypatch.setattr(exportacao, "bloco_congelamento", recusar)
    raiz = tmp_path / "raiz"
    codigo, out, _ = rodar(raiz, capsys, extra=("--auditoria",))
    assert codigo == 3 and out == "" and not raiz.exists()


def test_erro_programacao_nao_vira_exclusao(tmp_path, capsys, monkeypatch):
    def falhar(*args):
        raise TypeError("dado-sintetico-nao-ecoar")
    monkeypatch.setattr(exportacao, "auditar_normas", falhar)
    raiz = tmp_path / "raiz"
    codigo, out, err = rodar(raiz, capsys, extra=("--auditoria",))
    assert codigo == 1 and out == "" and "dado-sintetico-nao-ecoar" not in err
    assert json.loads((pasta(raiz) / "manifest.json").read_bytes())["estado"] == "falhou"


@pytest.mark.parametrize("fase", ["manifesto", "scan"])
def test_finalizacao_falha_preserva_residuo(tmp_path, capsys, monkeypatch, fase):
    escrever = DiretorioExecucao.escrever
    scan = DiretorioExecucao.varrer_credenciais
    instancias = []
    def falhar_escrita(dirx, nome, dados, **kwargs):
        if nome == "manifest.json" and fase == "manifesto":
            instancias.append(dirx)
            raise OSError("falha sintetica manifesto")
        return escrever(dirx, nome, dados, **kwargs)
    def falhar_scan(dirx):
        if fase == "scan":
            instancias.append(dirx)
            raise OSError("falha sintetica scan")
        return scan(dirx)
    monkeypatch.setattr(DiretorioExecucao, "escrever", falhar_escrita)
    monkeypatch.setattr(DiretorioExecucao, "varrer_credenciais", falhar_scan)
    codigo, out, _ = rodar(tmp_path / "raiz", capsys, extra=("--auditoria",))
    assert codigo == 1 and out == ""
    dirx = instancias[0]
    assert not dirx.publicado and list(dirx.destino.iterdir()) == []
    assert (dirx.temporario / "auditoria.csv").exists()


def test_raiz_link_recusada_sem_tocar_sentinela(tmp_path, capsys):
    externo = tmp_path / "externo"
    externo.mkdir(mode=0o700)
    (externo / "sentinela").write_bytes(b"intacto")
    raiz = tmp_path / "raiz"
    raiz.symlink_to(externo, target_is_directory=True)
    codigo, out, _ = rodar(raiz, capsys, extra=("--auditoria",))
    assert codigo == 6 and out == ""
    assert sorted(p.name for p in externo.iterdir()) == ["sentinela"]
    assert (externo / "sentinela").read_bytes() == b"intacto"


def test_api_ambiente_nao_sintetico_recusada_antes_de_transacao(tmp_path):
    class AcessoProibido:
        ambiente = "real"

        def transacao_unica(self, *args):
            pytest.fail("transacao alcancada")

    raiz = tmp_path / "raiz"
    with pytest.raises(ValueError, match="somente para ambiente sintetico"):
        exportacao.exportar_retrato(AcessoProibido(), raiz, "exec", auditoria=True)
    assert not raiz.exists()


def test_vertical_com_norma_incluida_em_fixture_separada(tmp_path, capsys, monkeypatch):
    gerar_padrao = cli.gerar_grafo_sintetico
    padrao = gerar_padrao()
    texto = "LEI Nº 1/2000\nCorpo exclusivamente sintetico para teste de integracao."
    normas = tuple(dict(n, full_text=texto) if n["id_norma"] == "9001" else dict(n) for n in padrao.normas)
    chunks = tuple(dict(c, texto="LEI Nº 1/2000" if c["split"] == 0 else "Corpo sintetico de teste.")
                   if c["id_norma"] == "9001" else dict(c) for c in padrao.chunks)
    fixture = replace(padrao, normas=normas, chunks=chunks)
    monkeypatch.setattr(cli, "gerar_grafo_sintetico", lambda semente: fixture)
    raiz = tmp_path / "raiz"
    codigo, out, err = rodar(raiz, capsys, extra=("--auditoria",))
    assert codigo == 0 and err == "" and json.loads(out)["estado"] == "concluido"
    destino = pasta(raiz)
    with (destino / "auditoria.csv").open(encoding="utf-8", newline="") as arquivo:
        leitor = csv.DictReader(arquivo)
        assert leitor.fieldnames == CAMPOS
        linhas = list(leitor)
    assert linhas == [
        {"id_norma": "9001", "classe_id": "numerico", "no_u_corpus": "true",
         "condicoes": "[]", "motivos_exclusao": "[]"},
        {"id_norma": "9002", "classe_id": "numerico", "no_u_corpus": "false",
         "condicoes": '["cabeçalho não reconhecível"]',
         "motivos_exclusao": '["identidade ausente: cabeçalho não reconhecível ou chunk 0 ausente"]'},
    ]
    resumo = json.loads((destino / "resumo_auditoria.json").read_bytes())
    assert resumo == {"schema_version": "1", "sintetico": True, "ambiente": "sintetico", "total_entrada": 2,
                      "u_corpus_n": 1, "excluidos_n": 1, "verificacoes": {
                          "prefixos_fecham_com_total": True, "u_corpus_mais_excluidos_fecha_com_total": True}}
    manifesto = json.loads((destino / "manifest.json").read_bytes())
    assert manifesto["contagens"]["nos_norma"] == len(linhas) == resumo["total_entrada"]
    for nome, quantidade in (("auditoria.csv", len(linhas)), ("resumo_auditoria.json", 1)):
        dados = (destino / nome).read_bytes()
        assert manifesto["arquivos"][nome] == {"sha256": hashlib.sha256(dados).hexdigest(),
                                               "bytes": len(dados), "registros": quantidade}
    retrato = [json.loads(linha) for linha in (destino / "normas.jsonl").read_text().splitlines()]
    assert next(n for n in retrato if n["id_norma"] == "9001")["full_text"] == texto
    assert gerar_padrao() == padrao  # gerador e fixture originais preservados
