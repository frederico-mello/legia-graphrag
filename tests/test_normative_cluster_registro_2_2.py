"""Tarefa 2.2 (retrabalho para o contrato de regras.md, seção 10): registros derivados com `decisao_de_uso` em
vocabulário fechado, `motivo` pela precedência global, `motivos_observados`, `linha_tabela` e `evidencia.janelas`.

Oráculos O01 a O16 da tabela de oráculos de borda, linha a linha, em fixtures sintéticas literais (o texto indicado é
o campo `full_text` inteiro). A última coluna da tabela (`situacao_no_grafo_induzido`) é da 3.2 e não é testada aqui.
Premissas do Maestro N2 a N5 têm um caso cada. Não há base, rede nem Neo4j.
"""

from __future__ import annotations

import unittest
from unittest import mock

from src.normative_cluster import relacoes as rel
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.janelas import campos_da_norma
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.relacoes import (
    DECISAO_ENTRA,
    DECISAO_FORA,
    DECISAO_NAO_ELEGIVEL,
    MOTIVOS,
    MOTIVOS_DE_FORA,
    contagens_da_2_2,
    derivar_registros,
    violacoes_do_contrato,
)
from src.normative_cluster.tabela import (
    LINHA_PADRAO,
    VOZ_AMBIGUA,
    VOZ_NAO_COBERTA,
    Item,
    avaliar_campo,
    linha_da_tabela,
)

LEXICO = carregar_lexico()
NEUTRO = "Texto sem operação."


def norma(i, cabecalho, corpo, ementa="ementa distinta"):
    return {"id_norma": i, "data": "2000-01-01", "ementa": ementa, "full_text": corpo,
            "chunks": [{"chunk_id": f"{i}-chunk-0000", "split": 0, "texto": cabecalho}]}


def relacao(origem, destino, tipo="REVOGA", **extra):
    return {"id_origem": origem, "id_destino": destino, "tipo": tipo, **extra}


def derivar(normas, relacoes):
    aud = auditar_normas(normas)
    return aud, derivar_registros(normas, aud, relacoes, LEXICO)


def caso(texto_a=NEUTRO, texto_b=NEUTRO, cabecalho_b="LEI Nº 2/2000", extra=()):
    """Fixture base: A, B e C com identificadores "1", "2" e "3", identidades únicas e texto utilizável."""
    return [
        norma("1", "LEI Nº 1/2000", texto_a),
        norma("2", cabecalho_b, texto_b),
        norma("3", "LEI Nº 3/2000", NEUTRO),
        *extra,
    ]


class OraculosDeBordaO01aO16Test(unittest.TestCase):
    """Cada linha é um caso da tabela de oráculos de regras.md, seção 10, verificado sem alterar o resultado
    esperado."""

    CASOS = [
        # nome, normas, origem, destino, decisão, motivo (None = ausente), motivos_observados, linha_tabela
        ("O01", caso(texto_a="Revoga a Lei 2/1999."), "1", "2",
         DECISAO_NAO_ELEGIVEL, "referencia_nao_resolvida", ["referencia_nao_resolvida"],
         "ativa | 1, não resolvida | origem (O)"),
        ("O02", caso(texto_a="Revoga o anexo desta Lei."), "1", "2",
         DECISAO_NAO_ELEGIVEL, "sem_referencia", ["sem_referencia"], "ativa | 0 | origem (O)"),
        ("O03", caso(texto_a="Revoga a Instrução Normativa 5/2010."), "1", "2",
         DECISAO_NAO_ELEGIVEL, "referencia_nao_resolvida", ["referencia_nao_resolvida"],
         "ativa | 1, não resolvida | origem (O)"),
        ("O04", caso(texto_a="Revoga a Lei 1/2000 e a Lei 2/2000."), "1", "2",
         DECISAO_NAO_ELEGIVEL, "multiplas_referencias", ["multiplas_referencias"],
         "ativa | 2 ou mais, distintas | origem (O)"),
        ("O05", caso(texto_a="Revoga a Lei 2/2000.", cabecalho_b="Artigo 5º"), "1", "2",
         DECISAO_NAO_ELEGIVEL, "destino_nao_resolvido", ["destino_nao_resolvido", "referencia_nao_resolvida"],
         "ativa | 1, não resolvida | origem (O)"),
        ("O06", caso(texto_a="Revoga a Lei 2/2000.", extra=[norma("X/AAAA", "LEI Nº 9/2000", NEUTRO)]), "1", "X/AAAA",
         DECISAO_NAO_ELEGIVEL, "extremo_fora_do_universo", ["extremo_fora_do_universo"], ""),
        ("O07", caso(texto_a="Revoga a Lei 3/2000."), "1", "2",
         DECISAO_NAO_ELEGIVEL, "sem_evidencia_textual", ["sem_evidencia_textual"], ""),
        ("O08", caso(texto_a="Revoga a Lei 2/2000 e a Lei 2/2000."), "1", "2",
         DECISAO_ENTRA, None, [], ""),
        ("O09", caso(texto_b="Revoga a Lei 1/2000."), "1", "2",
         DECISAO_NAO_ELEGIVEL, "sem_evidencia_textual", ["sem_evidencia_textual"], ""),
        ("O10", caso(texto_b="Revoga a Lei 1/2000."), "2", "1",
         DECISAO_ENTRA, None, [], ""),
        ("O11", caso(texto_a="Revoga a Lei 2/2000.", texto_b="Revoga a Lei 1/2000."), "1", "2",
         DECISAO_ENTRA, None, [], ""),
        ("O12", caso(texto_a="Revoga a Lei 2/2000.", texto_b="Revoga a Lei 1/2000."), "2", "1",
         DECISAO_ENTRA, None, [], ""),
        ("O13", caso(texto_a="Revoga a Lei 1/2000."), "1", "2",
         DECISAO_NAO_ELEGIVEL, "autorrelacao", ["autorrelacao"],
         "ativa | 1, resolvida, igual à norma do texto | origem (O)"),
        ("O14", caso(texto_a="Revoga a Lei 2/2000."), "1", "1",
         DECISAO_NAO_ELEGIVEL, "autorrelacao", ["autorrelacao", "sem_evidencia_textual"], ""),
        ("O15", caso(texto_b="Revoga a Lei 1/2000.", cabecalho_b="Artigo 5º"), "2", "2",
         DECISAO_NAO_ELEGIVEL, "autorrelacao", ["autorrelacao", "destino_nao_resolvido", "sem_evidencia_textual"], ""),
        ("O16", caso(texto_a="Revoga a Lei 2/2000.\nRevoga a Lei 2/2000 e a Lei 3/2000."), "1", "2",
         DECISAO_ENTRA, None, [], ""),
    ]

    def test_cada_oraculo_tem_o_resultado_declarado(self):
        for nome, normas, origem, destino, decisao, motivo, observados, linha in self.CASOS:
            with self.subTest(caso=nome):
                _, regs = derivar(normas, [relacao(origem, destino)])
                r = regs[0]
                self.assertEqual(r["decisao_de_uso"], decisao)
                if motivo is None:
                    self.assertNotIn("motivo", r)
                else:
                    self.assertEqual(r["motivo"], motivo)
                self.assertEqual(r["motivos_observados"], observados)
                self.assertEqual(r["linha_tabela"], linha)
                self.assertEqual(r["elegivel"], decisao != DECISAO_NAO_ELEGIVEL)

    def test_o16_sustenta_so_a_primeira_janela_e_a_recusa_nao_entra_no_registro(self):
        normas = self.CASOS[-1][1]
        _, regs = derivar(normas, [relacao("1", "2")])
        ev = regs[0]["evidencia"]
        self.assertEqual(ev["janelas_que_sustentam"], 1)
        self.assertEqual((ev["norma_do_texto"], ev["campo"], ev["inicio"], ev["fim"]), ("1", "full_text", 0, 21))
        self.assertEqual(ev["trecho"], "Revoga a Lei 2/2000.\n")
        self.assertEqual(ev["janelas"][0]["par"], ["1", "2"])
        self.assertEqual(regs[0]["alcance"], "nao_determinado")

    def test_todos_os_oraculos_passam_no_teste_de_conjunto_fechado(self):
        for nome, normas, origem, destino, *_ in self.CASOS:
            with self.subTest(caso=nome):
                _, regs = derivar(normas, [relacao(origem, destino)])
                self.assertEqual(violacoes_do_contrato(regs[0]), [])


class ConjuntoFechadoDoRegistroTest(unittest.TestCase):
    """Teste de conjunto fechado (regras.md, seção 10): o registro falha com valor fora dos conjuntos, texto livre
    no lugar do código, motivo presente quando entra ou ausente quando não entra, e `*_fora_do_universo_corpus`
    em nao_elegivel."""

    def registro_base(self):
        _, regs = derivar(caso(texto_a="Revoga a Lei 2/1999."), [relacao("1", "2")])
        return dict(regs[0])

    def test_registro_valido_nao_tem_violacoes(self):
        self.assertEqual(violacoes_do_contrato(self.registro_base()), [])

    def test_decisao_fora_do_conjunto_falha(self):
        r = self.registro_base()
        r["decisao_de_uso"] = "excluida"
        self.assertTrue(violacoes_do_contrato(r))

    def test_motivo_em_texto_livre_no_lugar_do_codigo_falha(self):
        r = self.registro_base()
        r["motivo"] = "referência fora_do_corpus"
        r["motivos_observados"] = [r["motivo"]]
        self.assertTrue(any("fora do conjunto" in v for v in violacoes_do_contrato(r)))

    def test_motivo_presente_quando_o_registro_entra_falha(self):
        _, regs = derivar(caso(texto_a="Revoga a Lei 2/2000."), [relacao("1", "2")])
        r = dict(regs[0])
        self.assertEqual(r["decisao_de_uso"], DECISAO_ENTRA)
        r["motivo"] = "sem_evidencia_textual"
        self.assertTrue(any("presente quando" in v for v in violacoes_do_contrato(r)))

    def test_motivo_ausente_quando_o_registro_nao_entra_falha(self):
        r = self.registro_base()
        del r["motivo"]
        self.assertTrue(any("ausente quando" in v for v in violacoes_do_contrato(r)))

    def test_codigo_de_fora_do_universo_em_nao_elegivel_falha(self):
        r = self.registro_base()
        r["motivo"] = "origem_fora_do_universo_corpus"
        r["motivos_observados"] = [r["motivo"]]
        self.assertTrue(any("nao_elegivel" in v for v in violacoes_do_contrato(r)))

    def test_codigo_de_fora_do_universo_em_elegivel_fora_e_aceito(self):
        r = self.registro_base()
        r.update({"decisao_de_uso": DECISAO_FORA, "elegivel": True, "motivo": "origem_fora_do_universo_corpus",
                  "motivos_observados": ["origem_fora_do_universo_corpus"]})
        self.assertEqual(violacoes_do_contrato(r), [])

    def test_codigo_fora_do_conjunto_de_quinze_falha_em_motivos_observados(self):
        r = self.registro_base()
        r["motivos_observados"] = ["referencia_nao_resolvida", "texto livre"]
        self.assertTrue(any("motivos_observados fora" in v for v in violacoes_do_contrato(r)))

    def test_conjunto_de_motivos_tem_os_quinze_codigos_da_secao_10(self):
        self.assertEqual(len(MOTIVOS), 15)
        self.assertEqual(len(set(MOTIVOS)), 15)

    def test_derivacao_recusa_registro_fora_do_contrato(self):
        registro_invalido = {"id_origem": "1", "id_destino": "2", "tipo": "REVOGA", "decisao_de_uso": "excluida"}
        aud = auditar_normas(caso())
        with mock.patch.object(rel, "_registro", return_value=registro_invalido):
            with self.assertRaises(ValueError):
                derivar_registros(caso(), aud, [relacao("1", "2")], LEXICO)


class CasosExplicitosDa22Test(unittest.TestCase):
    def test_extremo_com_prefixo_de_nao_norma_ou_identificador_nao_numerico_e_extremo_fora(self):
        for id_ruim in ("not-7", "pag-7", "grad-7", "X/AAAA"):
            with self.subTest(id=id_ruim):
                normas = caso(texto_a="Revoga a Lei 7/2000.", extra=[norma(id_ruim, "LEI Nº 7/2000", NEUTRO)])
                _, regs = derivar(normas, [relacao("1", id_ruim)])
                self.assertEqual(regs[0]["motivo"], "extremo_fora_do_universo")
                self.assertEqual(regs[0]["motivos_observados"], ["extremo_fora_do_universo"])
                _, regs = derivar(normas, [relacao(id_ruim, "2")])
                self.assertEqual(regs[0]["motivo"], "extremo_fora_do_universo")

    def test_rotulo_do_alvo_diferente_de_norma_e_extremo_fora(self):
        _, regs = derivar(caso(texto_a="Revoga a Lei 2/2000."), [relacao("1", "2", rotulo_destino="Tema")])
        self.assertEqual(regs[0]["motivo"], "extremo_fora_do_universo")

    def test_identidade_de_cabecalho_ausente_ou_nao_canonica_e_destino_nao_resolvido(self):
        for cabecalho in ("", "Artigo 5º", "LEI Nº 7"):
            with self.subTest(cabecalho=cabecalho):
                normas = caso(texto_a="Revoga a Lei 7/2000.", extra=[norma("7", cabecalho, NEUTRO)])
                _, regs = derivar(normas, [relacao("1", "7")])
                self.assertEqual(regs[0]["decisao_de_uso"], DECISAO_NAO_ELEGIVEL)
                self.assertEqual(regs[0]["motivo"], "destino_nao_resolvido")
                self.assertIn("destino_nao_resolvido", regs[0]["motivos_observados"])

    def test_colisao_de_chave_no_destino_e_destino_nao_resolvido(self):
        normas = caso(texto_a="Revoga a Lei 8/2000.", extra=[norma("8", "LEI Nº 8/2000", NEUTRO),
                                                              norma("9", "LEI Nº 8/2000", NEUTRO)])
        _, regs = derivar(normas, [relacao("1", "8")])
        self.assertEqual(regs[0]["motivo"], "destino_nao_resolvido")

    def test_origem_fora_de_u_corpus_com_criterios_satisfeitos_e_origem_fora(self):
        normas = [norma("1", "Artigo 5º", "Revoga a Lei 2/2000."), norma("2", "LEI Nº 2/2000", NEUTRO)]
        aud, regs = derivar(normas, [relacao("1", "2")])
        self.assertNotIn("1", aud.u_corpus)
        self.assertEqual((regs[0]["elegivel"], regs[0]["decisao_de_uso"], regs[0]["motivo"]),
                         (True, DECISAO_FORA, "origem_fora_do_universo_corpus"))
        self.assertEqual(regs[0]["motivos_observados"], ["origem_fora_do_universo_corpus"])

    def test_destino_fora_de_u_corpus_por_texto_e_destino_fora(self):
        ementa = "LEI Nº 5/2000 texto da ementa"
        normas = [norma("1", "LEI Nº 1/2000", "Revoga a Lei 5/2000."),
                  norma("5", "LEI Nº 5/2000", ementa, ementa=ementa)]
        aud, regs = derivar(normas, [relacao("1", "5")])
        self.assertNotIn("5", aud.u_corpus)
        self.assertEqual((regs[0]["decisao_de_uso"], regs[0]["motivo"]),
                         (DECISAO_FORA, "destino_fora_do_universo_corpus"))

    def test_origem_e_destino_fora_de_u_corpus_e_ambos_fora(self):
        ementa = "LEI Nº 5/2000 texto da ementa"
        normas = [norma("1", "Artigo 5º", "Revoga a Lei 5/2000."),
                  norma("5", "LEI Nº 5/2000", ementa, ementa=ementa)]
        _, regs = derivar(normas, [relacao("1", "5")])
        self.assertEqual((regs[0]["decisao_de_uso"], regs[0]["motivo"]),
                         (DECISAO_FORA, "ambos_fora_do_universo_corpus"))
        self.assertEqual(regs[0]["motivos_observados"], ["ambos_fora_do_universo_corpus"])


class PremissasN2aN5Test(unittest.TestCase):
    def test_n2_recusa_usa_a_janela_do_motivo_escolhido_pela_precedencia(self):
        """N2: W1 tem multiplas_referencias (posição 11) e W2 tem referencia_nao_resolvida (posição 10). A precedência
        escolhe referencia_nao_resolvida, então linha_tabela e a janela singular são as de W2, e não as da primeira."""
        texto = "Revoga a Lei 3/2000 e a Lei 4/2000. Revoga a Lei 9/1999."
        _, regs = derivar(caso(texto_a=texto), [relacao("1", "2")])
        r = regs[0]
        self.assertEqual(r["motivo"], "referencia_nao_resolvida")
        self.assertEqual(r["motivos_observados"], ["referencia_nao_resolvida", "multiplas_referencias"])
        self.assertEqual(r["linha_tabela"], "ativa | 1, não resolvida | origem (O)")
        self.assertIn("9/1999", r["evidencia"]["trecho"])
        self.assertNotIn("4/2000", r["evidencia"]["trecho"])

    def test_n2_empate_de_motivo_desempata_pela_primeira_janela_em_ordem(self):
        texto = "Revoga a Lei 9/1999. Revoga a Lei 8/1999."
        _, regs = derivar(caso(texto_a=texto), [relacao("1", "2")])
        self.assertEqual(regs[0]["motivo"], "referencia_nao_resolvida")
        self.assertIn("9/1999", regs[0]["evidencia"]["trecho"])
        self.assertNotIn("8/1999", regs[0]["evidencia"]["trecho"])

    def test_n3_janela_que_sustenta_torna_recusa_de_outra_janela_irrelevante(self):
        """N3: W1 sustenta (1, 2), e W2 é recusada por referência não resolvida. O registro entra sem motivo, e a recusa
        de W2 fica nas entradas por janela da avaliação (N5), e não no registro."""
        normas = caso(texto_a="Revoga a Lei 2/2000. Revoga a Lei 9/1999.")
        aud, regs = derivar(normas, [relacao("1", "2")])
        r = regs[0]
        self.assertEqual(r["decisao_de_uso"], DECISAO_ENTRA)
        self.assertEqual((r["motivos_observados"], r["linha_tabela"]), ([], ""))
        self.assertEqual(r["evidencia"]["janelas_que_sustentam"], 1)
        campo = campos_da_norma(normas[0])[0]
        entradas = avaliar_campo("1", campo, aud.indice, LEXICO).entradas
        recusadas = [e.motivo for e in entradas if e.motivo]
        self.assertEqual(recusadas, ["referencia_nao_resolvida"])

    def test_n4_alcance_concordante_em_todas_as_ocorrencias_e_dispositivo(self):
        """N4: as duas ocorrências de Lei 2/2000 têm termo de dispositivo antes delas, na mesma janela."""
        _, regs = derivar(caso(texto_a="Revoga o artigo 3 da Lei 2/2000 e a Lei 2/2000."), [relacao("1", "2")])
        self.assertEqual(regs[0]["alcance"], "dispositivo_especifico")

    def test_n4_trecho_anterior_comeca_no_inicio_da_propria_janela(self):
        """N4: W2 não enxerga 'artigo' de W1. A janela W2 não tem termo, então o alcance agregado é nao_determinado."""
        normas = caso(texto_a="Revoga o artigo 3 da Lei 2/2000.\nRevoga a Lei 2/2000.")
        aud, regs = derivar(normas, [relacao("1", "2")])
        self.assertEqual(regs[0]["alcance"], "nao_determinado")
        campo = campos_da_norma(normas[0])[0]
        alcances = [e.alcance for e in avaliar_campo("1", campo, aud.indice, LEXICO).entradas if e.par == ("1", "2")]
        self.assertEqual(alcances, ["dispositivo_especifico", "nao_determinado"])

    def test_n5_cada_item_de_janelas_tem_par_voz_cardinalidade_e_tipo(self):
        normas = caso(texto_a="Revoga a Lei 2/2000. Revoga a Lei 2/2000 e a Lei 3/2000.")
        _, regs = derivar(normas, [relacao("1", "2")])
        ev = regs[0]["evidencia"]
        self.assertEqual(ev["janelas_que_sustentam"], len(ev["janelas"]))
        for item in ev["janelas"]:
            with self.subTest(item=item["trecho"]):
                self.assertEqual(item["par"], ["1", "2"])
                self.assertEqual(item["voz"], "ativa")
                self.assertEqual(item["cardinalidade"], 1)
                self.assertEqual(item["tipo_sugerido"], "REVOGA")
        self.assertNotIn("alcance", ev)
        self.assertNotIn("voz", ev)


class LinhaDaTabelaTest(unittest.TestCase):
    def test_linhas_da_tabela_de_decisao_com_os_rotulos_de_regras_md(self):
        resolvida = Item("referencia", ("referencia", "REVOGA", "2", 2000), "Lei 2/2000", "resolvida", "2")
        igual = Item("referencia", ("referencia", "REVOGA", "1", 2000), "Lei 1/2000", "resolvida", "1")
        nao = Item("referencia", ("referencia", "REVOGA", "9", 1999), "Lei 9/1999", "fora_do_corpus", None)
        casos = [
            (("ativa", (), "1"), "ativa | 0 | origem (O)"),
            (("ativa", (resolvida,), "1"), "ativa | 1, resolvida, distinta | origem (O)"),
            (("ativa", (igual,), "1"), "ativa | 1, resolvida, igual à norma do texto | origem (O)"),
            (("passiva", (nao,), "1"), "passiva | 1, não resolvida | destino (D)"),
            ((VOZ_AMBIGUA, (resolvida, nao), "1"), "ambígua | 2 ou mais, distintas | nenhum"),
            ((VOZ_NAO_COBERTA, (resolvida,), "1"), "não coberta | 1, resolvida, distinta | nenhum"),
            (("", (resolvida,), "1"), LINHA_PADRAO),
        ]
        for (voz, itens, n_id), esperado in casos:
            with self.subTest(voz=voz):
                self.assertEqual(linha_da_tabela(voz, itens, n_id), esperado)


class ForaDaTabelaPorInjecaoTest(unittest.TestCase):
    def test_voz_fora_do_dominio_cai_na_linha_padrao_e_no_motivo_fora_da_tabela(self):
        """Injeção: a voz de fora do domínio declarado só é alcançada por fixture (regras.md, seção 3)."""
        with mock.patch("src.normative_cluster.tabela.classificar_voz", return_value=""):
            _, regs = derivar(caso(texto_a="Revoga a Lei 2/2000."), [relacao("1", "2")])
        self.assertEqual(regs[0]["motivo"], "fora_da_tabela")
        self.assertEqual(regs[0]["linha_tabela"], LINHA_PADRAO)


class FilaRastreavelTest(unittest.TestCase):
    def test_contagem_da_fila_por_motivo_e_da_2_2(self):
        normas = caso(texto_a="Revoga a Lei 2/1999.", texto_b="Revoga a Lei 1/2000.",
                      extra=[norma("X/AAAA", "LEI Nº 9/2000", NEUTRO)])
        relacoes = [relacao("1", "2"), relacao("2", "1"), relacao("1", "3"), relacao("1", "X/AAAA")]
        _, regs = derivar(normas, relacoes)
        c = contagens_da_2_2(regs)
        self.assertEqual(c["registros"], 4)
        self.assertEqual(c[DECISAO_ENTRA], 1)
        self.assertEqual(c[DECISAO_NAO_ELEGIVEL], 3)
        self.assertEqual(c["fila_rastreavel"], 3)
        # 1->3 recusa por referência não resolvida (Lei 2/1999 do texto de A); 1->2 idem; 1->X/AAAA é extremo.
        self.assertEqual(c["fila_por_motivo"], {"extremo_fora_do_universo": 1, "referencia_nao_resolvida": 2})

    def test_saida_ordenada_por_origem_destino_e_tipo(self):
        normas = caso(texto_a="Revoga a Lei 2/2000.", texto_b="Revoga a Lei 1/2000.")
        _, regs = derivar(normas, [relacao("2", "1"), relacao("1", "2", tipo="ALTERA"), relacao("1", "2")])
        chaves = [(r["id_origem"], r["id_destino"], r["tipo"]) for r in regs]
        self.assertEqual(chaves, sorted(chaves))


if __name__ == "__main__":
    unittest.main()
