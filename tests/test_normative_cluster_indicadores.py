"""Tarefa 2.9, parte [S] (regras.md, seções 8 e 9): indicadores sobre quadros julgados, com fixtures sintéticas.

Provam: cálculo só com referência humana aplicável; denominador de itens com escopo lido; Wilson de 95% por quadro e
por estrato; amostra dirigida não vira taxa geral; busca por verbos não vira gabarito de recall global; e toda
estimativa vale para o quadro, nunca para o corpus. Não usa julgamento real, rede, Neo4j nem `.env`.
"""

from __future__ import annotations

import unittest

from src.normative_cluster import indicadores as ind
from src.normative_cluster.indicadores import Julgamento


def _j(item, decisao, escopo="trecho", avaliador="pesquisadora", estrato=None):
    return Julgamento(item_id=item, decisao=decisao, escopo_lido=escopo, avaliador=avaliador, estrato=estrato)


class IntervaloDeWilsonTest(unittest.TestCase):
    def test_valores_de_referencia(self):
        lo, hi = ind.wilson(8, 10)
        self.assertAlmostEqual(lo, 0.4902, places=4)
        self.assertAlmostEqual(hi, 0.9433, places=4)
        self.assertEqual(ind.wilson(0, 10)[0], 0.0)
        self.assertAlmostEqual(ind.wilson(0, 10)[1], 0.2775, places=4)
        self.assertAlmostEqual(ind.wilson(10, 10)[0], 0.7225, places=4)
        self.assertAlmostEqual(ind.wilson(10, 10)[1], 1.0, places=12)  # ponto flutuante: 0,9999999999999999

    def test_simetria_de_k_e_n_menos_k(self):
        lo, hi = ind.wilson(3, 12)
        lo2, hi2 = ind.wilson(9, 12)
        self.assertAlmostEqual(lo, 1 - hi2, places=12)
        self.assertAlmostEqual(hi, 1 - lo2, places=12)

    def test_recusa_n_nao_positivo_e_k_fora_do_intervalo(self):
        with self.assertRaises(ValueError):
            ind.wilson(0, 0)
        with self.assertRaises(ValueError):
            ind.wilson(3, 2)
        with self.assertRaises(ValueError):
            ind.wilson(-1, 2)


class CalculoDoQuadroTest(unittest.TestCase):
    def test_numerador_denominador_e_proporcao(self):
        julgs = [_j("a", "confirmada"), _j("b", "confirmada"), _j("c", "nao_confirmada"), _j("d", "duvidosa")]
        r = ind.indicador("pares_capturados", "pares_capturados", julgs, populacao=10)
        self.assertEqual((r.numerador, r.denominador), (2, 4))
        self.assertEqual(r.proporcao, 0.5)
        self.assertEqual(r.ic95, ind.wilson(2, 4))
        self.assertEqual(r.unidade, "par não ordenado")
        self.assertEqual(r.metodo, ind.METODO_INCERTEZA)

    def test_item_sem_julgamento_fica_fora_do_denominador_e_e_contado(self):
        julgs = [_j("a", "confirmada"), Julgamento(item_id="b", decisao=None, escopo_lido=None, avaliador=None)]
        r = ind.indicador("relacoes", "relacoes_estratificadas", julgs, populacao=5)
        self.assertEqual((r.denominador, r.sem_julgamento), (1, 1))

    def test_item_julgado_sem_escopo_lido_nao_entra_no_denominador(self):
        julgs = [_j("a", "confirmada"), _j("b", "nao_confirmada", escopo=None)]
        r = ind.indicador("relacoes", "relacoes_estratificadas", julgs, populacao=5)
        self.assertEqual((r.denominador, r.sem_escopo, r.numerador), (1, 1, 1))

    def test_populacao_menor_que_os_julgamentos_e_recusada(self):
        julgs = [_j("a", "confirmada"), _j("b", "confirmada")]
        with self.assertRaises(ValueError):
            ind.indicador("relacoes", "relacoes_estratificadas", julgs, populacao=1)


class ReferenciaHumanaTest(unittest.TestCase):
    def test_sem_julgamento_nenhum_recusa_o_calculo(self):
        julgs = [Julgamento(item_id="a", decisao=None)]
        with self.assertRaises(ind.ReferenciaHumanaAusente):
            ind.indicador("relacoes", "relacoes_estratificadas", julgs, populacao=3)

    def test_julgado_sem_avaliador_recusa_o_calculo(self):
        with self.assertRaises(ind.ReferenciaHumanaAusente):
            ind.indicador("relacoes", "relacoes_estratificadas", [_j("a", "confirmada", avaliador=None)], populacao=3)

    def test_so_com_escopo_nulo_recusa_o_calculo(self):
        with self.assertRaises(ind.ReferenciaHumanaAusente):
            ind.indicador("relacoes", "relacoes_estratificadas", [_j("a", "confirmada", escopo=None)], populacao=3)

    def test_lista_vazia_recusa_o_calculo(self):
        with self.assertRaises(ind.ReferenciaHumanaAusente):
            ind.indicador("relacoes", "relacoes_estratificadas", [], populacao=3)


class ConjuntosFechadosTest(unittest.TestCase):
    def test_decisao_fora_do_conjunto_e_recusada(self):
        with self.assertRaises(ind.JulgamentoInvalido):
            ind.indicador("relacoes", "relacoes_estratificadas", [_j("a", "talvez")], populacao=3)

    def test_escopo_fora_do_conjunto_e_recusado(self):
        with self.assertRaises(ind.JulgamentoInvalido):
            ind.indicador("relacoes", "relacoes_estratificadas", [_j("a", "confirmada", escopo="parcial")], populacao=3)

    def test_tipo_de_quadro_desconhecido_e_recusado(self):
        with self.assertRaises(ValueError):
            ind.indicador("x", "corpus_inteiro", [_j("a", "confirmada")], populacao=3)


class AmostraDirigidaTest(unittest.TestCase):
    """Autorrelações são inspeção dirigida: a proporção é descritiva do quadro, nunca taxa geral."""

    def test_autorrelacoes_nao_tem_intervalo_e_declara_que_nao_e_taxa_geral(self):
        julgs = [_j("a", "confirmada"), _j("b", "nao_confirmada")]
        r = ind.indicador("autorrelacoes", "autorrelacoes", julgs, populacao=25)
        self.assertEqual(r.natureza, "inspecao_dirigida")
        self.assertIsNone(r.ic95)
        self.assertTrue(any("não taxa geral" in lim for lim in r.limitacoes))

    def test_amostra_estratificada_tem_intervalo_sem_essa_restricao(self):
        julgs = [_j("a", "confirmada"), _j("b", "confirmada")]
        r = ind.indicador("relacoes", "relacoes_estratificadas", julgs, populacao=30)
        self.assertIsNotNone(r.ic95)
        self.assertFalse(any("não taxa geral" in lim for lim in r.limitacoes))


class BuscaNaoEGabaritoTest(unittest.TestCase):
    """Busca por verbos é amostra de omissões: não é gabarito de recall global, nem recuperação do corpus."""

    def test_quadro_de_omissoes_declara_que_nao_e_recall_global(self):
        julgs = [_j("p1", "confirmada"), _j("p2", "nao_confirmada")]
        r = ind.indicador("pares_nao_capturados", "pares_nao_capturados", julgs, populacao=40)
        self.assertEqual(r.natureza, "quadro_de_busca_nao_capturado")
        self.assertIn(ind.LIMITACOES_DE_BUSCA[0], r.limitacoes)
        self.assertIn(ind.LIMITACOES_DE_BUSCA[1], r.limitacoes)

    def test_quadro_capturado_tambem_declara_a_limitacao_de_busca(self):
        r = ind.indicador("pares_capturados", "pares_capturados", [_j("p1", "confirmada")], populacao=5)
        self.assertIn(ind.LIMITACOES_DE_BUSCA[0], r.limitacoes)


class EstimativaValeParaOQuadroTest(unittest.TestCase):
    def test_todo_indicador_declara_escopo_quadro(self):
        for tipo in ind.TIPOS_QUADRO:
            with self.subTest(tipo=tipo):
                r = ind.indicador("q", tipo, [_j("a", "confirmada")], populacao=2)
                self.assertEqual(r.escopo_estimativa, "quadro")

    def test_estratos_saem_separados_sem_agregado_global(self):
        julgs = [
            _j("a", "confirmada", estrato="REVOGA"),
            _j("b", "nao_confirmada", estrato="REVOGA"),
            _j("c", "confirmada", estrato="ALTERA"),
        ]
        por_estrato = ind.indicadores_por_estrato(
            "relacoes", "relacoes_estratificadas", julgs, {"REVOGA": 104, "ALTERA": 2}
        )
        self.assertEqual(set(por_estrato), {"REVOGA", "ALTERA"})
        self.assertEqual((por_estrato["REVOGA"].numerador, por_estrato["REVOGA"].denominador), (1, 2))
        self.assertEqual((por_estrato["ALTERA"].numerador, por_estrato["ALTERA"].denominador), (1, 1))
        self.assertTrue(all(r.estrato in {"REVOGA", "ALTERA"} for r in por_estrato.values()))

    def test_item_fora_dos_estratos_declarados_e_recusado(self):
        with self.assertRaises(ValueError):
            ind.indicadores_por_estrato(
                "relacoes", "relacoes_estratificadas",
                [_j("a", "confirmada", estrato="OUTRO")], {"REVOGA": 104},
            )

    def test_estratos_nao_declarados_sao_recusados(self):
        with self.assertRaises(ValueError):
            ind.indicadores_por_estrato("relacoes", "relacoes_estratificadas", [_j("a", "confirmada", estrato="REVOGA")], {})


if __name__ == "__main__":
    unittest.main()
