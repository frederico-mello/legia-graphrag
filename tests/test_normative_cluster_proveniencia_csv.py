"""Transporte interno da 2.2 via CSV; nao e exportador nem schema publico."""

import csv
import json

import pytest

from src.normative_cluster import relacoes as rel
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.diretorio import escrever_csv_bytes
from src.normative_cluster.janelas import Campo
from src.normative_cluster.lexico import LEXICO_SHA256, carregar_lexico
from src.normative_cluster.tabela import avaliar_campo

CAMPOS = ["id_origem", "id_destino", "tipo", "registro_json"]


def norma(i, texto, *, ementa="ementa sintetica distinta"):
    return {"id_norma": i, "data": "2000-01-01", "full_text": texto, "ementa": ementa,
            "chunks": [{"chunk_id": i + "-chunk-0000", "split": 0, "texto": "LEI Nº " + i + "/2000"}]}


def fixtures():
    # O08, O01 e O14 da secao 10; destino 4 excluido somente por texto igual a ementa.
    normas = [norma("1", "Revoga a Lei 2/2000 e a Lei 2/2000."),
              norma("2", "Corpo sintetico neutro."),
              norma("3", "Revoga a Lei 2/1999."),
              norma("4", "Corpo sintetico excluido.", ementa="Corpo sintetico excluido."),
              norma("5", "Revoga a Lei 4/2000.")]
    arestas = [{"id_origem": o, "id_destino": d, "tipo": "REVOGA"}
               for o, d in [("5", "4"), ("3", "2"), ("1", "2"), ("1", "1"), ("1", "2")]]
    return normas, arestas


def projetar(registros):
    # Sem validacao, filtragem ou politica de escrita: apenas transporte interno.
    return escrever_csv_bytes(CAMPOS, [
        [r["id_origem"], r["id_destino"], r["tipo"],
         json.dumps(r, ensure_ascii=False, separators=(",", ":"))] for r in registros
    ])


def reler(caminho):
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        leitor = csv.DictReader(arquivo)
        assert leitor.fieldnames == CAMPOS
        linhas = list(leitor)
    registros = [json.loads(linha["registro_json"]) for linha in linhas]
    assert [(l["id_origem"], l["id_destino"], l["tipo"]) for l in linhas] == [
        (r["id_origem"], r["id_destino"], r["tipo"]) for r in registros]
    return registros


def test_vertical_registros_e_fila_preservados(tmp_path):
    normas, arestas = fixtures()
    lexico = carregar_lexico()
    assert lexico.sha256 == LEXICO_SHA256
    auditoria = auditar_normas(normas)
    registros = rel.derivar_registros(normas, auditoria, arestas, lexico)
    assert all(rel.violacoes_do_contrato(r) == [] for r in registros)
    caminho = tmp_path / "interno.csv"
    sentinela = tmp_path / "sentinela"
    sentinela.write_bytes(b"intacto")
    with caminho.open("xb") as arquivo:
        arquivo.write(projetar(registros))
    recebidos = reler(caminho)
    assert recebidos == registros
    assert [(r["id_origem"], r["id_destino"]) for r in recebidos] == [
        ("1", "1"), ("1", "2"), ("1", "2"), ("3", "2"), ("5", "4")]
    assert [r["decisao_de_uso"] for r in recebidos] == [
        "nao_elegivel", "entra_no_grafo_induzido", "entra_no_grafo_induzido",
        "nao_elegivel", "elegivel_fora_do_grafo_induzido"]
    assert recebidos[0]["motivo"] == "autorrelacao"
    assert recebidos[0]["motivos_observados"] == ["autorrelacao", "sem_evidencia_textual"]
    assert recebidos[3]["motivo"] == "referencia_nao_resolvida"
    assert recebidos[3]["linha_tabela"] == "ativa | 1, não resolvida | origem (O)"
    assert recebidos[4]["motivo"] == "destino_fora_do_universo_corpus"
    for r in recebidos[1:3]:
        assert "motivo" not in r and r["motivos_observados"] == [] and r["elegivel"] is True
        assert r["linha_tabela"] == "" and r["alcance"] == "nao_determinado"
        assert r["revisao"] == "nao_revisada" and r["fonte"] == "grafo_existente"
        assert r["metodo"] == "tabela_de_decisao_regras_v1" and r["versao"] == "regras-v1"
        assert r["regra_resolucao"] == "cabecalho_chunk0_chave_canonica_indice_unico"
        janela = r["evidencia"]["janelas"][0]
        assert janela == {"norma_do_texto": "1", "campo": "full_text", "inicio": 0,
                          "fim": len(normas[0]["full_text"]), "trecho": normas[0]["full_text"],
                          "par": ["1", "2"], "voz": "ativa", "cardinalidade": 1, "tipo_sugerido": "REVOGA"}
    assert rel.contagens_da_2_2(recebidos) == {
        "registros": 5, "entra_no_grafo_induzido": 2, "elegivel_fora_do_grafo_induzido": 1,
        "nao_elegivel": 2, "fila_rastreavel": 3, "fila_por_motivo": {
            "autorrelacao": 1, "destino_fora_do_universo_corpus": 1, "referencia_nao_resolvida": 1}}
    assert rel.fila_por_motivo(recebidos) == rel.contagens_da_2_2(recebidos)["fila_por_motivo"]
    assert sentinela.read_bytes() == b"intacto"
    outros = rel.derivar_registros(list(reversed(normas)), auditar_normas(list(reversed(normas))),
                                  list(reversed(arestas)), lexico)
    assert projetar(outros) == caminho.read_bytes()  # empates aqui sao registros identicos


def test_o16_recusa_local_separada_do_registro(tmp_path):
    texto = "Revoga a Lei 2/2000.\nRevoga a Lei 2/2000 e a Lei 3/2000."
    normas = [norma("1", texto), norma("2", "Corpo sintetico B."), norma("3", "Corpo sintetico C.")]
    aud = auditar_normas(normas)
    lexico = carregar_lexico()
    registros = rel.derivar_registros(normas, aud, [{"id_origem": "1", "id_destino": "2", "tipo": "REVOGA"}], lexico)
    caminho = tmp_path / "o16.csv"
    caminho.write_bytes(projetar(registros))
    r = reler(caminho)[0]
    assert "motivo" not in r and r["motivos_observados"] == [] and r["linha_tabela"] == ""
    ev = r["evidencia"]
    assert ev["janelas_que_sustentam"] == len(ev["janelas"]) == 1
    assert (ev["inicio"], ev["fim"], ev["trecho"]) == (0, 21, "Revoga a Lei 2/2000.\n")
    entradas = avaliar_campo("1", Campo("full_text", texto), aud.indice, lexico).entradas
    recusada = next(e for e in entradas if e.motivo == "multiplas_referencias")
    assert (recusada.inicio, recusada.fim, recusada.trecho) == (21, len(texto), texto[21:])
    assert all(j["inicio"] != recusada.inicio for j in ev["janelas"])


def test_empates_preservam_ordem_da_api(tmp_path, monkeypatch):
    normas, arestas = fixtures()
    lexico = carregar_lexico()
    aud = auditar_normas(normas)
    original = rel._registro
    # Marcadores de teste tornam observavel a estabilidade de empates, sem campo publico novo.
    def marcado(aresta, contexto):
        return dict(original(aresta, contexto), marcador_fixture=aresta["marcador_fixture"])
    monkeypatch.setattr(rel, "_registro", marcado)
    empatadas = [dict(arestas[2], marcador_fixture=m) for m in ("segundo", "primeiro")]
    registros = rel.derivar_registros(normas, aud, empatadas, lexico)
    caminho = tmp_path / "empates.csv"
    caminho.write_bytes(projetar(registros))
    assert [r["marcador_fixture"] for r in reler(caminho)] == ["segundo", "primeiro"]


def test_violacao_aborta_derivacao_sem_lista_parcial(monkeypatch):
    normas, arestas = fixtures()
    original = rel._registro
    def invalido(aresta, contexto):
        r = original(aresta, contexto)
        if aresta["id_origem"] == "3":
            r["decisao_de_uso"] = "fora_do_conjunto"
        return r
    monkeypatch.setattr(rel, "_registro", invalido)
    with pytest.raises(ValueError, match="decisao_de_uso fora do conjunto"):
        rel.derivar_registros(normas, auditar_normas(normas), arestas, carregar_lexico())
    # A API nao escreve arquivos; este teste nao promete aborto atomico de um exportador.


def test_ausencia_null_escape_e_erro_de_escritor_existente(tmp_path):
    normas = [norma("=fixture", "Corpo sintetico."), norma("2", "Corpo sintetico B.")]
    registros = rel.derivar_registros(normas, auditar_normas(normas),
                                     [{"id_origem": "=fixture", "id_destino": "2", "tipo": "REVOGA"}], carregar_lexico())
    caminho = tmp_path / "escape.csv"
    caminho.write_bytes(projetar(registros))
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        linha = next(csv.DictReader(arquivo))
    assert linha["id_origem"] == "'=fixture"
    r = json.loads(linha["registro_json"])
    assert r["id_origem"] == "=fixture" and "evidencia" in r and r["evidencia"] is None
    assert r["motivo"] == "extremo_fora_do_universo" and r["elegivel"] is False
    antes = caminho.read_bytes()
    with pytest.raises(FileExistsError):
        with caminho.open("xb"):
            pytest.fail("arquivo existente foi aberto para sobrescrita")
    assert caminho.read_bytes() == antes
    with pytest.raises(RuntimeError, match="conversao sintetica"):
        escrever_csv_bytes(CAMPOS, [["1", "2", "REVOGA", ValorInconvertivel()]])


class ValorInconvertivel:
    def __str__(self):
        raise RuntimeError("conversao sintetica")
