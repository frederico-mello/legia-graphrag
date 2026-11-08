"""Tarefa 3.6 (parte [S]): ARI e NMI aritmético com classificação não informativa.

Os rótulos são fixtures sintéticas. Nenhum teste lê a base ou o retrato real.
"""

from __future__ import annotations

import unittest

from src.normative_cluster.comparacao import ESTADO_INCONCLUSIVO, ESTADO_OK, comparar_particoes


class ComparacaoDeParticoesTest(unittest.TestCase):
    def test_rotulos_renomeados_dao_ari_e_nmi_iguais_a_um(self):
        textual = {"a": 0, "b": 0, "c": 1, "d": 1, "e": 2, "f": 2}
        comunidades = {"a": "x", "b": "x", "c": "y", "d": "y", "e": "z", "f": "z"}
        resultado = comparar_particoes(textual, comunidades)
        self.assertEqual(resultado.estado, ESTADO_OK)
        self.assertTrue(resultado.metrica_informativa)
        self.assertAlmostEqual(resultado.ari, 1.0)
        self.assertAlmostEqual(resultado.nmi_aritmetico, 1.0)

    def test_exemplo_cruzado_dá_ari_menos_meio_e_nmi_zero(self):
        ids = ["a", "b", "c", "d"]
        resultado = comparar_particoes(dict(zip(ids, [0, 0, 1, 1])), dict(zip(ids, [0, 1, 0, 1])))
        self.assertEqual(resultado.estado, ESTADO_OK)
        self.assertAlmostEqual(resultado.ari, -0.5)
        self.assertAlmostEqual(resultado.nmi_aritmetico, 0.0)

    def test_particao_constante_nao_produz_metrica_mesmo_que_a_biblioteca_devolveria_um(self):
        resultado = comparar_particoes({"a": 0, "b": 0, "c": 0}, {"a": 1, "b": 1, "c": 1})
        self.assertIsNone(resultado.ari)
        self.assertIsNone(resultado.nmi_aritmetico)
        self.assertFalse(resultado.metrica_informativa)
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIn("partição textual: partição com uma única classe", resultado.motivo)

    def test_constante_na_partição_de_comunidades_tambem_torna_o_principal_inconclusivo(self):
        resultado = comparar_particoes({"a": 0, "b": 1, "c": 0, "d": 1}, {"a": 0, "b": 0, "c": 0, "d": 0})
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIsNone(resultado.ari)
        self.assertIn("partição de comunidades: partição com uma única classe", resultado.motivo)

    def test_particao_toda_unitaria_e_nao_informativa(self):
        resultado = comparar_particoes({"a": 0, "b": 1, "c": 2}, {"a": 0, "b": 0, "c": 1})
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIsNone(resultado.ari)
        self.assertIsNone(resultado.nmi_aritmetico)
        self.assertIn("todas as classes unitárias", resultado.motivo)

    def test_conjuntos_de_identificadores_diferentes_sao_rejeitados(self):
        with self.assertRaisesRegex(ValueError, "conjuntos de identificadores diferentes"):
            comparar_particoes({"a": 0, "b": 1}, {"a": 0, "c": 1})

    def test_alinhamento_e_por_identificador_e_nao_pela_ordem_de_apresentacao(self):
        textual = {"a": 0, "b": 0, "c": 1, "d": 1}
        ordem_invertida = {"d": 1, "c": 1, "b": 0, "a": 0}
        self.assertAlmostEqual(comparar_particoes(textual, ordem_invertida).ari, 1.0)
        trocada = {"a": 1, "b": 1, "c": 0, "d": 0}
        self.assertAlmostEqual(comparar_particoes(textual, trocada).ari, 1.0)  # rótulos trocados não mudam a partição

    def test_contingencia_fecha_no_total_e_marginais_batem_com_os_tamanhos(self):
        textual = {"a": 0, "b": 0, "c": 1, "d": 1, "e": 1}
        comunidades = {"a": "x", "b": "y", "c": "x", "d": "x", "e": "y"}
        resultado = comparar_particoes(textual, comunidades)
        self.assertEqual(sum(linha["contagem"] for linha in resultado.contingencia), len(textual))
        por_textual: dict = {}
        por_comunidade: dict = {}
        for linha in resultado.contingencia:
            por_textual[linha["rotulo_textual"]] = por_textual.get(linha["rotulo_textual"], 0) + linha["contagem"]
            por_comunidade[linha["rotulo_comunidade"]] = por_comunidade.get(linha["rotulo_comunidade"], 0) + linha["contagem"]
        self.assertEqual(por_textual, resultado.tamanhos_textual)
        self.assertEqual(por_comunidade, resultado.tamanhos_comunidades)

    def test_numero_de_grupos_de_cada_particao_acompanha_o_resultado(self):
        resultado = comparar_particoes({"a": 0, "b": 1, "c": 2, "d": 2}, {"a": "x", "b": "x", "c": "y", "d": "y"})
        self.assertEqual(resultado.grupos_textual, 3)
        self.assertEqual(resultado.grupos_comunidades, 2)

    def test_particao_vazia_e_inconclusiva_sem_metrica(self):
        resultado = comparar_particoes({}, {})
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIsNone(resultado.ari)
        self.assertIn("partição vazia", resultado.motivo)


if __name__ == "__main__":
    unittest.main()
