"""Oráculos literais adicionais de 2.4 e auditoria das premissas N2/N5."""

import pytest

from src.normative_cluster.agrupamento import avaliar_viabilidade
from src.normative_cluster.caracterizacao import caracterizar
from src.normative_cluster.comunidades import detectar_comunidades
from src.normative_cluster.grafo import construir_grafo_induzido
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


@pytest.mark.parametrize("texto,alcance,trechos", [
    ("Revoga o artigo 3 da Lei 2/2000.\nRevoga a Lei 2/2000.", "nao_determinado",
     ["Revoga o artigo 3 da Lei 2/2000.\n", "Revoga a Lei 2/2000."]),
    ("Revoga o artigo 3 da Lei 2/2000.\nRevoga o inciso 2 da Lei 2/2000.", "dispositivo_especifico",
     ["Revoga o artigo 3 da Lei 2/2000.\n", "Revoga o inciso 2 da Lei 2/2000."]),
    ("Revoga a Lei 2/2000.\nRevoga a Lei 2/2000 e a Lei 3/2000.", "nao_determinado",
     ["Revoga a Lei 2/2000.\n"]),
])
def test_integracao_alcance_e_evidencia_ate_caracterizacao(texto, alcance, trechos):
    normas = caso(texto_a=texto)
    _, registros = derivar(normas, [relacao("1", "2"), relacao("1", "3")])
    aceito, recusado = registros
    assert aceito["decisao_de_uso"] == "entra_no_grafo_induzido"
    assert aceito["alcance"] == alcance
    assert recusado["decisao_de_uso"] == "nao_elegivel"
    assert recusado["evidencia"]["janelas"] == []
    assert recusado["evidencia"]["janelas_que_sustentam"] == 0

    esperado = []
    inicio = 0
    for trecho in trechos:
        esperado.append({"norma_do_texto": "1", "campo": "full_text", "inicio": inicio,
                         "fim": inicio + len(trecho), "trecho": trecho, "par": ["1", "2"],
                         "voz": "ativa", "cardinalidade": 1, "tipo_sugerido": "REVOGA"})
        inicio += len(trecho)
    evidencia = aceito["evidencia"]
    assert evidencia["janelas"] == esperado
    assert evidencia["janelas_que_sustentam"] == len(esperado)
    assert all(evidencia[k] == esperado[0][k] for k in ("norma_do_texto", "campo", "inicio", "fim", "trecho"))
    assert "alcance" not in evidencia

    grafo = construir_grafo_induzido(["1", "2", "3"], registros)
    assert grafo.contagens["arestas_simples"] == 1
    comunidades = detectar_comunidades(grafo, k_efetivo=2, k_maximo_testado=2)
    resultado = caracterizar(u_corpus=3, u_cmp=len(grafo.u_cmp), arestas_elegiveis=grafo.contagens["arestas_simples"],
                            viabilidade=avaliar_viabilidade(len(grafo.u_cmp), grafo.contagens["arestas_simples"]),
                            selecao_k=None, comunidades=comunidades, comparacao=None, vetorizacao=None,
                            registros_grafo=grafo.registros, anos={})
    assert {c["id_norma"] for c in resultado["casos"]} == {"1", "2"}
    for c in resultado["casos"]:
        assert len(c["vinculos"]) == 1
        vinculo = c["vinculos"][0]
        assert vinculo["par"] == ["1", "2"]
        assert vinculo["evidencia"] == evidencia
        assert vinculo["evidencia"]["janelas"] == esperado
        assert vinculo["evidencia"]["janelas_que_sustentam"] == len(esperado)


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
