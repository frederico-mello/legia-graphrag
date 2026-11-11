"""Tarefa 3.2: grafo induzido elegível com `situacao_no_grafo_induzido` (regras.md §2 e §10).

Os registros são fixtures no formato derivado da 2.2 (regras.md §10): `id_origem`, `id_destino`, `tipo`,
`decisao_de_uso` e `motivo` (ausente quando a decisão é `entra_no_grafo_induzido`). Os oráculos O09 a O16 são
os da tabela de oráculos de borda (2.2 → 3.2), com a fixture base: identificadores "1", "2" e "3" em U_corpus.

Nada aqui lê a base nem o retrato real.
"""

from __future__ import annotations

import copy
import itertools
import unittest

from src.normative_cluster.grafo import construir_grafo_induzido

# Valores literais do contrato: decisao_de_uso (entrada, 2.2) e situacao_no_grafo_induzido (saída, 3.2).
DECISAO_ENTRA = "entra_no_grafo_induzido"
DECISAO_FORA = "elegivel_fora_do_grafo_induzido"
DECISAO_NAO = "nao_elegivel"
INCLUIDA = "incluida"
CONSOLIDADA = "consolidada_em_aresta_existente"
AUTORRELACAO = "autorrelacao_excluida"
NAO_ELEGIVEL = "nao_elegivel"
EXTREMO_FORA = "extremo_fora_de_u_corpus"
VOCABULARIO = (INCLUIDA, CONSOLIDADA, AUTORRELACAO, NAO_ELEGIVEL, EXTREMO_FORA)


def rel(origem, destino, tipo="REVOGA", elegivel=True, motivo=None, decisao=None):
    """Registro da 2.2. `elegivel` é o atalho dos testes antigos (True = entra, False = nao_elegivel); `decisao`,
    quando informado, tem precedência e permite `elegivel_fora_do_grafo_induzido`."""
    if decisao is None:
        decisao = DECISAO_ENTRA if elegivel else DECISAO_NAO
    registro = {"id_origem": origem, "id_destino": destino, "tipo": tipo, "decisao_de_uso": decisao}
    if motivo is not None:
        registro["motivo"] = motivo
    return registro


def oraculo(origem, destino, decisao, motivo=None, motivos_observados=(), linha_tabela="", tipo="REVOGA"):
    """Registro da 2.2 como a tabela de oráculos o descreve, com os campos que a 3.2 preserva."""
    registro = {
        "id_origem": origem,
        "id_destino": destino,
        "tipo": tipo,
        "elegivel": decisao != DECISAO_NAO,
        "decisao_de_uso": decisao,
        "motivos_observados": list(motivos_observados),
        "linha_tabela": linha_tabela,
    }
    if motivo is not None:
        registro["motivo"] = motivo
    return registro


def situacao_do(grafo, origem, destino, tipo=None):
    return [
        r["situacao_no_grafo_induzido"]
        for r in grafo.registros
        if (r["id_origem"], r["id_destino"]) == (origem, destino) and (tipo is None or r["tipo"] == tipo)
    ]


class GrafoInduzidoTest(unittest.TestCase):
    def test_a_para_b_e_b_para_a_viram_uma_aresta_simples_e_a_segunda_fica_consolidada(self):
        grafo = construir_grafo_induzido(["A", "B"], [rel("A", "B"), rel("B", "A", tipo="ALTERA")])
        self.assertEqual(grafo.arestas, (("A", "B"),))
        self.assertEqual([r["situacao_no_grafo_induzido"] for r in grafo.registros], [INCLUIDA, CONSOLIDADA])
        self.assertEqual(grafo.contagens["arestas_simples"], 1)
        self.assertEqual(grafo.contagens["relacoes_registradas"], 2)
        self.assertEqual(grafo.contagens["relacoes_consolidadas"], 1)

    def test_par_com_tipos_distintos_no_mesmo_sentido_tambem_vira_uma_aresta(self):
        grafo = construir_grafo_induzido(["A", "B"], [rel("A", "B", tipo="ALTERA"), rel("A", "B", tipo="REVOGA")])
        self.assertEqual(grafo.arestas, (("A", "B"),))
        self.assertEqual(grafo.contagens["relacoes_consolidadas"], 1)

    def test_registros_originais_sao_preservados_com_direcao_e_nao_sao_mutados(self):
        originais = [rel("B", "A")]
        copia = copy.deepcopy(originais)
        grafo = construir_grafo_induzido(["A", "B"], originais)
        self.assertEqual(originais, copia)
        self.assertEqual(grafo.registros[0]["id_origem"], "B")
        self.assertEqual(grafo.registros[0]["id_destino"], "A")
        self.assertEqual(grafo.registros[0]["tipo"], "REVOGA")
        self.assertEqual(grafo.registros[0]["decisao_de_uso"], DECISAO_ENTRA)
        self.assertEqual(grafo.registros[0]["aresta"], ["A", "B"])

    def test_autorrelacao_nao_elegivel_e_excluida_e_e_contada(self):
        grafo = construir_grafo_induzido(["A", "B"], [rel("A", "A", decisao=DECISAO_NAO, motivo="autorrelacao"), rel("A", "B")])
        self.assertEqual(grafo.arestas, (("A", "B"),))
        self.assertEqual(grafo.registros[0]["situacao_no_grafo_induzido"], AUTORRELACAO)
        self.assertIsNone(grafo.registros[0]["aresta"])
        self.assertEqual(grafo.contagens["autorrelacoes_excluidas"], 1)

    def test_nos_e_isolados_sao_registrados_antes_da_exclusao_e_u_cmp_exclui_os_isolados(self):
        grafo = construir_grafo_induzido(["D", "C", "B", "A"], [rel("A", "B")])
        self.assertEqual(grafo.nos, ("A", "B", "C", "D"))
        self.assertEqual(grafo.isolados, ("C", "D"))
        self.assertEqual(grafo.u_cmp, ("A", "B"))
        self.assertEqual(grafo.contagens["nos_corpus"], 4)
        self.assertEqual(grafo.contagens["isolados_antes_da_exclusao"], 2)
        self.assertEqual(grafo.contagens["u_cmp"], 2)

    def test_aresta_elegivel_com_extremo_fora_do_universo_fica_fora_com_motivo_e_nao_conta(self):
        grafo = construir_grafo_induzido(["A", "B"], [rel("A", "Z")])
        self.assertEqual(grafo.arestas, ())
        self.assertEqual(grafo.registros[0]["situacao_no_grafo_induzido"], EXTREMO_FORA)
        self.assertIn("Z", grafo.registros[0]["motivo_grafo"])
        self.assertEqual(grafo.contagens["arestas_simples"], 0)
        self.assertEqual(grafo.contagens["extremo_fora_de_u_corpus"], 1)

    def test_relacao_nao_elegivel_fica_fora_com_motivo_e_sem_motivo_e_recusada(self):
        grafo = construir_grafo_induzido(["A", "B"], [rel("A", "B", elegivel=False, motivo="tipo fora do marco")])
        self.assertEqual(grafo.arestas, ())
        self.assertEqual(grafo.registros[0]["situacao_no_grafo_induzido"], NAO_ELEGIVEL)
        self.assertEqual(grafo.registros[0]["motivo_grafo"], "tipo fora do marco")
        with self.assertRaises(ValueError):
            construir_grafo_induzido(["A", "B"], [rel("A", "B", elegivel=False, motivo=None)])

    def test_recalculo_apos_excluir_um_no_remove_arestas_e_recalcula_isolados(self):
        registros = [rel("A", "B"), rel("B", "C")]
        completo = construir_grafo_induzido(["A", "B", "C"], registros)
        self.assertEqual(completo.arestas, (("A", "B"), ("B", "C")))
        self.assertEqual(completo.u_cmp, ("A", "B", "C"))

        # B sai do universo (por exemplo, texto igual à ementa): as duas arestas viram extremo fora
        reduzido = construir_grafo_induzido(["A", "C"], registros)
        self.assertEqual(reduzido.arestas, ())
        self.assertEqual(reduzido.isolados, ("A", "C"))
        self.assertEqual(reduzido.u_cmp, ())
        self.assertEqual(reduzido.contagens["extremo_fora_de_u_corpus"], 2)
        self.assertEqual(reduzido.contagens["arestas_simples"], 0)

    def test_entrada_reordenada_gera_o_mesmo_grafo_por_identificador(self):
        registros = [rel("A", "B"), rel("C", "D"), rel("D", "C", tipo="ALTERA"), rel("B", "E")]
        primeiro = construir_grafo_induzido(["A", "B", "C", "D", "E"], registros)
        segundo = construir_grafo_induzido(["E", "D", "C", "B", "A"], list(reversed(registros)))
        self.assertEqual(primeiro.nos, segundo.nos)
        self.assertEqual(primeiro.arestas, segundo.arestas)
        self.assertEqual(primeiro.isolados, segundo.isolados)
        self.assertEqual(primeiro.contagens, segundo.contagens)

    def test_contagens_fecham_com_as_decisoes_registradas(self):
        registros = [
            rel("A", "B"),
            rel("B", "A", tipo="ALTERA"),
            rel("A", "A", decisao=DECISAO_NAO, motivo="autorrelacao"),
            rel("A", "Z"),
            rel("C", "D", elegivel=False, motivo="fora do marco"),
        ]
        grafo = construir_grafo_induzido(["A", "B", "C", "D"], registros)
        c = grafo.contagens
        self.assertEqual(c["relacoes_incluidas"] + c["relacoes_consolidadas"] + c["autorrelacoes_excluidas"]
                         + c["nao_elegiveis"] + c["extremo_fora_de_u_corpus"], c["relacoes_registradas"])
        self.assertEqual(c["relacoes_incluidas"], c["arestas_simples"])

    def test_identificador_nulo_ou_universo_com_duplicado_e_recusado(self):
        with self.assertRaises(ValueError):
            construir_grafo_induzido(["A", "A"], [])
        with self.assertRaises(ValueError):
            construir_grafo_induzido(["A"], [rel(None, "A")])
        with self.assertRaises(ValueError):
            construir_grafo_induzido(["A", ""], [])

    def test_decide_so_por_decisao_de_uso_e_ignora_o_campo_elegivel(self):
        # elegivel=True com decisao nao_elegivel: nao_elegivel, sem recusa; elegivel=False com entra: incluida.
        nao = dict(rel("A", "B", decisao=DECISAO_NAO, motivo="tipo_nao_elegivel"), elegivel=True)
        grafo_nao = construir_grafo_induzido(["A", "B"], [nao])
        self.assertEqual(situacao_do(grafo_nao, "A", "B"), [NAO_ELEGIVEL])
        self.assertEqual(grafo_nao.arestas, ())
        entra = dict(rel("A", "B"), elegivel=False)
        grafo_entra = construir_grafo_induzido(["A", "B"], [entra])
        self.assertEqual(situacao_do(grafo_entra, "A", "B"), [INCLUIDA])
        self.assertEqual(grafo_entra.arestas, (("A", "B"),))


class GrafoInduzidoContratoTest(unittest.TestCase):
    """Regra fixa de atribuição, desempate, recusa fail-closed, vocabulário e oráculos O09 a O16 (regras.md §10)."""

    UNIVERSO = ["1", "2", "3"]

    def test_representante_do_par_nao_depende_da_ordem_de_entrada(self):
        b_a = rel("B", "A", tipo="ALTERA")
        a_b = rel("A", "B", tipo="REVOGA")
        ida = construir_grafo_induzido(["A", "B"], [b_a, a_b])
        volta = construir_grafo_induzido(["A", "B"], [a_b, b_a])
        self.assertEqual(situacao_do(ida, "A", "B"), [INCLUIDA])
        self.assertEqual(situacao_do(volta, "A", "B"), [INCLUIDA])
        self.assertEqual(situacao_do(ida, "B", "A"), [CONSOLIDADA])
        self.assertEqual(situacao_do(volta, "B", "A"), [CONSOLIDADA])

    def test_todas_as_ordens_de_entrada_dao_as_mesmas_situacoes_e_o_mesmo_grafo(self):
        registros = [
            rel("1", "2"),
            rel("2", "1", tipo="ALTERA"),
            rel("2", "3", decisao=DECISAO_NAO, motivo="tipo_nao_elegivel"),
            rel("3", "2"),
        ]
        esperado = {
            ("1", "2", "REVOGA"): INCLUIDA,
            ("2", "1", "ALTERA"): CONSOLIDADA,
            ("2", "3", "REVOGA"): NAO_ELEGIVEL,
            ("3", "2", "REVOGA"): INCLUIDA,
        }
        referencia = construir_grafo_induzido(self.UNIVERSO, registros)
        for ordem in itertools.permutations(registros):
            with self.subTest(ordem=[(r["id_origem"], r["id_destino"]) for r in ordem]):
                grafo = construir_grafo_induzido(self.UNIVERSO, list(ordem))
                situacoes = {
                    (r["id_origem"], r["id_destino"], r["tipo"]): r["situacao_no_grafo_induzido"]
                    for r in grafo.registros
                }
                self.assertEqual(situacoes, esperado)
                self.assertEqual(grafo.arestas, referencia.arestas)
                self.assertEqual(grafo.u_cmp, referencia.u_cmp)
                self.assertEqual(grafo.contagens, referencia.contagens)
                self.assertTrue(all(r["decisao_de_uso"] in (DECISAO_ENTRA, DECISAO_NAO) for r in grafo.registros))

    def test_duplicatas_exatas_marcam_uma_incluida_e_o_resto_consolidada_sem_mudar_as_arestas(self):
        grafo = construir_grafo_induzido(self.UNIVERSO, [rel("1", "2"), rel("1", "2")])
        self.assertEqual(sorted(situacao_do(grafo, "1", "2")), [CONSOLIDADA, INCLUIDA])
        self.assertEqual(grafo.arestas, (("1", "2"),))
        invertido = construir_grafo_induzido(self.UNIVERSO, [rel("1", "2"), rel("1", "2")][::-1])
        self.assertEqual(sorted(situacao_do(invertido, "1", "2")), [CONSOLIDADA, INCLUIDA])
        self.assertEqual(invertido.arestas, grafo.arestas)

    def test_mesmo_par_ordenado_desempata_pelo_tipo_em_qualquer_ordem(self):
        altera = rel("1", "2", tipo="ALTERA")
        revoga = rel("1", "2", tipo="REVOGA")
        for ordem in ([altera, revoga], [revoga, altera]):
            grafo = construir_grafo_induzido(self.UNIVERSO, ordem)
            self.assertEqual(situacao_do(grafo, "1", "2", "ALTERA"), [INCLUIDA])
            self.assertEqual(situacao_do(grafo, "1", "2", "REVOGA"), [CONSOLIDADA])

    def test_par_misto_nao_elegivel_nao_participa_do_desempate_em_qualquer_ordem(self):
        # O09 e O10: o mesmo par nos dois sentidos; só B→A entra. O09 não compete com O10.
        o09 = oraculo("1", "2", DECISAO_NAO, "sem_evidencia_textual", ["sem_evidencia_textual"])
        o10 = oraculo("2", "1", DECISAO_ENTRA)
        for ordem in ([o09, o10], [o10, o09]):
            with self.subTest(ordem=[(r["id_origem"], r["id_destino"]) for r in ordem]):
                grafo = construir_grafo_induzido(self.UNIVERSO, ordem)
                self.assertEqual(situacao_do(grafo, "1", "2"), [NAO_ELEGIVEL])
                self.assertEqual(situacao_do(grafo, "2", "1"), [INCLUIDA])
                self.assertEqual(grafo.arestas, (("1", "2"),))
                self.assertEqual(grafo.contagens["arestas_simples"], 1)
                self.assertEqual(grafo.contagens["registros_que_entram"], 1)
                self.assertEqual(grafo.contagens["relacoes_incluidas"], 1)
                self.assertEqual(grafo.contagens["relacoes_consolidadas"], 0)
                preservado = next(r for r in grafo.registros if r["id_origem"] == "1")
                self.assertEqual(preservado["motivo"], "sem_evidencia_textual")
                self.assertEqual(preservado["motivos_observados"], ["sem_evidencia_textual"])

    def test_oraculo_o09_o10_literais(self):
        o09 = oraculo("1", "2", DECISAO_NAO, "sem_evidencia_textual", ["sem_evidencia_textual"], "")
        o10 = oraculo("2", "1", DECISAO_ENTRA, None, [], "")
        grafo = construir_grafo_induzido(self.UNIVERSO, [o09, o10])
        self.assertEqual(
            [(r["decisao_de_uso"], r["situacao_no_grafo_induzido"]) for r in grafo.registros],
            [(DECISAO_NAO, NAO_ELEGIVEL), (DECISAO_ENTRA, INCLUIDA)],
        )

    def test_oraculo_o11_o12_literais_com_os_dois_sentidos_sustentados(self):
        o11 = oraculo("1", "2", DECISAO_ENTRA, None, [], "")
        o12 = oraculo("2", "1", DECISAO_ENTRA, None, [], "")
        for ordem in ([o11, o12], [o12, o11]):
            with self.subTest(ordem=[(r["id_origem"], r["id_destino"]) for r in ordem]):
                grafo = construir_grafo_induzido(self.UNIVERSO, ordem)
                self.assertEqual(situacao_do(grafo, "1", "2"), [INCLUIDA])
                self.assertEqual(situacao_do(grafo, "2", "1"), [CONSOLIDADA])
                self.assertEqual(grafo.arestas, (("1", "2"),))

    def test_oraculo_o13_autorrelacao_so_da_janela_nao_e_recusada_e_fica_nao_elegivel(self):
        o13 = oraculo(
            "1", "2", DECISAO_NAO, "autorrelacao", ["autorrelacao"],
            "ativa | 1, resolvida, igual à norma do texto | origem (O)",
        )
        grafo = construir_grafo_induzido(self.UNIVERSO, [o13])
        self.assertEqual(situacao_do(grafo, "1", "2"), [NAO_ELEGIVEL])
        self.assertEqual(grafo.arestas, ())

    def test_oraculo_o14_o15_autorrelacao_por_igualdade_dos_extremos_e_excluida(self):
        o14 = oraculo("1", "1", DECISAO_NAO, "autorrelacao", ["autorrelacao", "sem_evidencia_textual"], "")
        o15 = oraculo(
            "2", "2", DECISAO_NAO, "autorrelacao",
            ["autorrelacao", "destino_nao_resolvido", "sem_evidencia_textual"], "",
        )
        grafo = construir_grafo_induzido(self.UNIVERSO, [o14, o15])
        self.assertEqual([r["situacao_no_grafo_induzido"] for r in grafo.registros], [AUTORRELACAO, AUTORRELACAO])
        self.assertEqual(grafo.arestas, ())
        self.assertEqual(grafo.contagens["autorrelacoes_excluidas"], 2)
        self.assertEqual(grafo.registros[1]["motivos_observados"],
                         ["autorrelacao", "destino_nao_resolvido", "sem_evidencia_textual"])

    def test_oraculo_o16_janela_recusada_nao_altera_o_registro_que_entra(self):
        o16 = oraculo("1", "2", DECISAO_ENTRA, None, [], "")
        grafo = construir_grafo_induzido(self.UNIVERSO, [o16])
        self.assertEqual([r["situacao_no_grafo_induzido"] for r in grafo.registros], [INCLUIDA])
        self.assertEqual(grafo.arestas, (("1", "2"),))
        self.assertEqual(grafo.contagens["registros_que_entram"], 1)

    def test_autorrelacao_marcada_como_entra_e_recusada_com_diagnostico(self):
        with self.assertRaisesRegex(ValueError, r"registro 0 \(1->1\)"):
            construir_grafo_induzido(self.UNIVERSO, [rel("1", "1")])

    def test_autorrelacao_marcada_como_elegivel_fora_e_recusada(self):
        with self.assertRaisesRegex(ValueError, r"registro 0 \(1->1\)"):
            construir_grafo_induzido(
                self.UNIVERSO, [rel("1", "1", decisao=DECISAO_FORA, motivo="destino_fora_do_universo_corpus")])

    def test_autorrelacao_com_motivo_que_nao_a_precede_e_recusada(self):
        for motivo in ("sem_evidencia_textual", "referencia_nao_resolvida", "destino_nao_resolvido",
                       "destino_fora_do_universo_corpus", None):
            with self.subTest(motivo=motivo):
                with self.assertRaisesRegex(ValueError, r"registro 0 \(1->1\)"):
                    construir_grafo_induzido(self.UNIVERSO, [rel("1", "1", decisao=DECISAO_NAO, motivo=motivo)])

    def test_autorrelacao_com_motivo_de_criterio_que_a_precede_ou_a_propria_e_aceita(self):
        for motivo in ("autorrelacao", "tipo_nao_elegivel", "extremo_fora_do_universo"):
            with self.subTest(motivo=motivo):
                grafo = construir_grafo_induzido(self.UNIVERSO, [rel("1", "1", decisao=DECISAO_NAO, motivo=motivo)])
                self.assertEqual(situacao_do(grafo, "1", "1"), [AUTORRELACAO])

    def test_nao_autorrelacao_com_motivo_autorrelacao_nao_e_recusada(self):
        grafo = construir_grafo_induzido(self.UNIVERSO, [rel("1", "2", decisao=DECISAO_NAO, motivo="autorrelacao")])
        self.assertEqual(situacao_do(grafo, "1", "2"), [NAO_ELEGIVEL])

    def test_registro_de_entrada_com_situacao_no_grafo_induzido_aborta_o_lote(self):
        entrada = [rel("1", "2"), dict(rel("2", "3"), situacao_no_grafo_induzido=INCLUIDA)]
        with self.assertRaisesRegex(ValueError, "registro 1"):
            construir_grafo_induzido(self.UNIVERSO, entrada)

    def test_decisao_de_uso_fora_do_conjunto_e_recusada(self):
        with self.assertRaisesRegex(ValueError, "decisao_de_uso"):
            construir_grafo_induzido(self.UNIVERSO, [rel("1", "2", decisao="talvez")])

    def test_tipo_vazio_e_recusado(self):
        with self.assertRaisesRegex(ValueError, "tipo"):
            construir_grafo_induzido(self.UNIVERSO, [rel("1", "2", tipo="")])

    def test_situacao_pertence_ao_vocabulario_fechado_de_cinco_valores(self):
        from src.normative_cluster.grafo import VOCABULARIO_SITUACAO

        self.assertEqual(sorted(VOCABULARIO_SITUACAO), sorted(VOCABULARIO))
        grafo = construir_grafo_induzido(self.UNIVERSO, [
            rel("1", "2"),
            rel("2", "1", tipo="ALTERA"),
            rel("3", "3", decisao=DECISAO_NAO, motivo="autorrelacao"),
            rel("1", "3", decisao=DECISAO_NAO, motivo="tipo_nao_elegivel"),
            rel("1", "9"),
        ])
        produzidas = set(r["situacao_no_grafo_induzido"] for r in grafo.registros)
        self.assertEqual(produzidas, set(VOCABULARIO))
        self.assertTrue(produzidas <= set(VOCABULARIO_SITUACAO))

    def test_elegivel_fora_do_grafo_induzido_nunca_entra_mesmo_com_extremos_no_universo_recebido(self):
        registro = rel("1", "2", decisao=DECISAO_FORA, motivo="destino_fora_do_universo_corpus")
        grafo = construir_grafo_induzido(["1", "2"], [registro])
        self.assertEqual(situacao_do(grafo, "1", "2"), [EXTREMO_FORA])
        self.assertEqual(grafo.arestas, ())

    def test_contagem_de_arestas_simples_e_separada_dos_registros_que_entram(self):
        registros = [rel("1", "2"), rel("2", "1", tipo="ALTERA"), rel("1", "2", tipo="ALTERA"), rel("2", "3")]
        grafo = construir_grafo_induzido(["1", "2", "3", "4"], registros)
        self.assertEqual(grafo.arestas, (("1", "2"), ("2", "3")))
        self.assertEqual(
            [r["situacao_no_grafo_induzido"] for r in grafo.registros],
            [CONSOLIDADA, CONSOLIDADA, INCLUIDA, INCLUIDA],
        )
        c = grafo.contagens
        self.assertEqual(c["arestas_simples"], 2)
        self.assertEqual(c["registros_que_entram"], 4)
        self.assertEqual(c["relacoes_incluidas"], c["arestas_simples"])
        self.assertEqual(c["relacoes_consolidadas"], c["registros_que_entram"] - c["arestas_simples"])
        self.assertEqual(c["nos_corpus"], 4)
        self.assertEqual(c["isolados_antes_da_exclusao"], 1)
        self.assertEqual(c["u_cmp"], 3)

    def test_u_cmp_so_tem_nos_incidentes_a_aresta_do_grafo_induzido(self):
        grafo = construir_grafo_induzido(["1", "2", "3", "4"], [
            rel("1", "2", decisao=DECISAO_NAO, motivo="tipo_nao_elegivel"),
            rel("3", "4"),
            rel("2", "9"),
        ])
        self.assertEqual(grafo.arestas, (("3", "4"),))
        self.assertEqual(grafo.u_cmp, ("3", "4"))
        self.assertEqual(grafo.isolados, ("1", "2"))

    def test_constantes_de_entrada_coincidem_com_o_registro_derivado_da_2_2(self):
        from src.normative_cluster import grafo, relacoes

        self.assertEqual(grafo.DECISAO_ENTRA, relacoes.DECISAO_ENTRA)
        self.assertEqual(grafo.DECISAO_FORA, relacoes.DECISAO_FORA)
        self.assertEqual(grafo.DECISAO_NAO_ELEGIVEL, relacoes.DECISAO_NAO_ELEGIVEL)
        self.assertTrue(set(grafo.MOTIVOS_DE_AUTORRELACAO_ADMITIDOS) <= set(relacoes.MOTIVOS))


if __name__ == "__main__":
    unittest.main()
