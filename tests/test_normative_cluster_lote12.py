"""Oráculos literais adicionais de 2.4 e auditoria das premissas N2/N5."""

import pytest

from src.normative_cluster.detectores import mencoes_no_campo
from src.normative_cluster.extrator import extrair, formas_longas_sem_ano_do_campo
from src.normative_cluster.janelas import Campo, campos_da_norma, janelas_do_campo
from src.normative_cluster.tabela import avaliar_campo
from tests.test_normative_cluster_registro_2_2 import LEXICO, caso, derivar, relacao


@pytest.mark.parametrize("forma", (
    "Por. 50/24", "Por UNESP 50/24", "Por. UNESP 50/24", "Por unesp 50/24",
    "Por nº 50, de 2024", "Por n. 50, de 2024", "Por n 50, de 2024",
    "Por Normativa nº 50, de 2024", "Por CAPES nº 50, de 2024",
    "Por UNESP nº 50, de 2024", "Por nº 50/2024, de 2024", "Por nº 1.234, de 2024",
))
def test_silencio_das_familias_perdidas(forma):
    assert not extrair(forma).referencias
    assert not mencoes_no_campo(forma)
    assert not formas_longas_sem_ano_do_campo(forma)
    for texto in (forma, f"Revoga a {forma}."):
        resultado = avaliar_campo("1", Campo("full_text", texto), {}, LEXICO)
        assert all(e.par is None for e in resultado.entradas)


def test_lei_n_ponto_partida():
    texto = "Revoga a Lei n. 10.261/1968."
    campo = Campo("full_text", texto)
    assert [(j.texto, j.forma_partida) for j in janelas_do_campo(campo)] == [
        ("Revoga a Lei n.", True), (" 10.261/1968.", True)]
    resultado = avaliar_campo("1", campo, {}, LEXICO)
    assert resultado.forma_partida == {"REVOGA": 1, "ALTERA": 0}
    assert [(e.motivo, e.par) for e in resultado.entradas] == [("forma_partida", None)]
    assert not [m for m in mencoes_no_campo(texto) if m.contador == "mencao_lei_numeracao_nao_suportada"]


def test_alcance_repeticao_e_janelas():
    casos = [
        (["Revoga a Lei 2/2000 e o artigo 3 da Lei 2/2000."], "nao_determinado"),
        (["Revoga o artigo 3 da Lei 2/2000.\n", "Revoga a Lei 2/2000."], "nao_determinado"),
        (["Revoga o artigo 3 da Lei 2/2000.\n", "Revoga o inciso 2 da Lei 2/2000."], "dispositivo_especifico"),
        (["Revoga o artigo 3 da Lei 2/2000 e o inciso 2 da Lei 2/2000."], "dispositivo_especifico"),
        (["Revoga o artigo 3 da Lei 2/2000 e a Lei 2/2000."], "dispositivo_especifico"),
    ]
    for trechos, alcance in casos:
        texto = "".join(trechos)
        _, regs = derivar(caso(texto_a=texto), [relacao("1", "2")])
        r = regs[0]
        assert r["alcance"] == alcance
        ev = r["evidencia"]
        assert ev["janelas_que_sustentam"] == len(trechos)
        assert [j["trecho"] for j in ev["janelas"]] == trechos
        for j in ev["janelas"]:
            assert texto[j["inicio"]:j["fim"]] == j["trecho"]
            assert (j["par"], j["voz"], j["cardinalidade"], j["tipo_sugerido"]) == (["1", "2"], "ativa", 1, "REVOGA")
        for chave in ("norma_do_texto", "campo", "inicio", "fim", "trecho"):
            assert ev[chave] == ev["janelas"][0][chave]


def test_n2_precedencia_independe_da_ordem_das_janelas():
    for texto in ("Revoga o anexo desta Lei.\nRevoga a Lei 2/2000 e a Lei 3/2000.",
                  "Revoga a Lei 2/2000 e a Lei 3/2000.\nRevoga o anexo desta Lei."):
        _, regs = derivar(caso(texto_a=texto), [relacao("1", "2")])
        r = regs[0]
        assert r["motivo"] == "sem_referencia"
        assert r["motivos_observados"] == ["sem_referencia", "multiplas_referencias"]
        assert r["linha_tabela"] == "ativa | 0 | origem (O)"
        ev = r["evidencia"]
        inicio = texto.index("Revoga o anexo")
        trecho = "Revoga o anexo desta Lei." + ("\n" if inicio == 0 else "")
        assert (ev["norma_do_texto"], ev["campo"], ev["inicio"], ev["fim"], ev["trecho"]) == (
            "1", "full_text", inicio, inicio + len(trecho), trecho)


def test_n5_recusa_o16_permanece_na_auditoria_por_janela():
    texto = "Revoga a Lei 2/2000.\nRevoga a Lei 2/2000 e a Lei 3/2000."
    normas = caso(texto_a=texto)
    aud, regs = derivar(normas, [relacao("1", "2")])
    assert regs[0]["decisao_de_uso"] == "entra_no_grafo_induzido"
    ev = regs[0]["evidencia"]
    assert ev["janelas_que_sustentam"] == 1
    item = ev["janelas"][0]
    assert (item["par"], item["voz"], item["cardinalidade"], item["tipo_sugerido"]) == (["1", "2"], "ativa", 1, "REVOGA")
    entradas = avaliar_campo("1", campos_da_norma(normas[0])[0], aud.indice, LEXICO).entradas
    w2 = entradas[1]
    assert (w2.norma, w2.campo, w2.inicio, w2.fim, w2.trecho) == ("1", "full_text", 21, 56, "Revoga a Lei 2/2000 e a Lei 3/2000.")
    assert (w2.motivo, w2.par, w2.voz, w2.tipo, len(w2.itens)) == ("multiplas_referencias", None, "ativa", "REVOGA", 2)
