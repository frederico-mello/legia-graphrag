"""Tarefa 3.5 (parte [S]): comunidades com parâmetros fixos, guarda m == 0 e partições degeneradas.

Grafos sintéticos montados pelo módulo de grafo (3.2). O teste de guarda prova que a biblioteca de
modularidade não é chamada quando não há arestas.
"""

from __future__ import annotations

import unittest
from unittest import mock

import networkx as nx
from networkx.algorithms import community as nxc

from src.normative_cluster import comunidades as modulo
from src.normative_cluster.comparacao import ESTADO_INCONCLUSIVO as COMPARACAO_INCONCLUSIVA, comparar_particoes
from src.normative_cluster.comunidades import (
    ESTADO_INCONCLUSIVO,
    ESTADO_OK,
    MOTIVO_K_EFETIVO,
    MOTIVO_TODAS_UNITARIAS,
    MOTIVO_UMA_COMUNIDADE,
    classificar_particao,
    detectar_comunidades,
)
from src.normative_cluster.grafo import construir_grafo_induzido


def cliques(*grupos):
    """Registros elegíveis formando um ciclo em cada grupo (um grupo é uma componente)."""
    registros = []
    for grupo in grupos:
        for origem, destino in zip(grupo, grupo[1:] + grupo[:1]):
            registros.append({"id_origem": origem, "id_destino": destino, "tipo": "REVOGA", "decisao_de_uso": "entra_no_grafo_induzido"})
    return registros


DOIS_GRUPOS = (["a1", "a2", "a3", "a4"], ["b1", "b2", "b3", "b4", "b5"])
UNIVERSO = [*DOIS_GRUPOS[0], *DOIS_GRUPOS[1], "isolado"]


class GrafoSemArestasTest(unittest.TestCase):
    def test_grafo_sem_arestas_e_inconclusivo_com_modularidade_none(self):
        grafo = construir_grafo_induzido(["x", "y"], [])
        resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIsNone(resultado.modularidade)
        self.assertIsNone(resultado.particao)
        self.assertEqual(resultado.n_comunidades, 0)

    def test_guarda_m_zero_impede_a_chamada_a_modularidade_e_louvain(self):
        grafo = construir_grafo_induzido(["x", "y"], [])
        with mock.patch.object(nxc, "modularity", side_effect=AssertionError("não deve ser chamada")) as mod, \
                mock.patch.object(nxc, "louvain_communities", side_effect=AssertionError("não deve ser chamada")) as lou:
            resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        mod.assert_not_called()
        lou.assert_not_called()
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)

    def test_guarda_sem_arestas_independe_do_comportamento_da_biblioteca(self):
        grafo_vazio = construir_grafo_induzido(["x", "y"], [])
        # A biblioteca pode mudar o resultado degenerado entre versoes >=3.0.
        # O estudo nao pode consultar modularidade/Louvain com m=0.
        for valor in (0.0, 1.0, float("nan")):
            with self.subTest(modularidade=valor):
                with mock.patch.object(nxc, "modularity", return_value=valor) as mod, \
                        mock.patch.object(nxc, "louvain_communities", side_effect=ZeroDivisionError) as lou:
                    resultado = detectar_comunidades(grafo_vazio, k_efetivo=3, k_maximo_testado=10)
                mod.assert_not_called()
                lou.assert_not_called()
                self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)


class DetectarComunidadesTest(unittest.TestCase):
    def test_dois_grupos_viram_duas_comunidades_com_modularidade_positiva(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertEqual(resultado.estado, ESTADO_OK)
        self.assertEqual(resultado.n_comunidades, 2)
        self.assertEqual(resultado.tamanhos, (5, 4))
        self.assertGreater(resultado.modularidade, 0)
        self.assertEqual(resultado.n_componentes, 2)
        self.assertEqual(resultado.n_componentes_nao_unitarios, 2)
        self.assertEqual(resultado.isolados_no_corpus, 1)
        self.assertNotIn("isolado", resultado.particao)

    def test_louvain_e_deterministico_com_semente_fixa(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        primeira = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        segunda = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertEqual(primeira.particao, segunda.particao)

    def test_weight_none_e_passado_explicitamente_as_duas_chamadas(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        with mock.patch.object(modulo.nxc, "louvain_communities", wraps=nxc.louvain_communities) as lou, \
                mock.patch.object(modulo.nxc, "modularity", wraps=nxc.modularity) as mod:
            detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertIsNone(lou.call_args.kwargs["weight"])
        self.assertIsNone(mod.call_args.kwargs["weight"])
        self.assertEqual(lou.call_args.kwargs["seed"], 42)
        self.assertEqual(lou.call_args.kwargs["resolution"], 1.0)

    def test_coincidencia_com_componentes_e_trivial_quando_os_numeros_iguais(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertIs(resultado.coincidencia_com_componentes, True)
        self.assertIs(resultado.coincidencia_trivial_por_construcao, True)

    def test_coincidencia_trivial_nao_e_rejeicao_nem_concordancia_substantiva(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertIs(resultado.tratada_como_rejeicao_automatica, False)
        self.assertIs(resultado.tratada_como_concordancia_substantiva, False)

    def test_granularidade_e_declarada_quando_comunidades_excedem_o_k_maximo(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        acima = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=1)
        self.assertIsNotNone(acima.causa_granularidade)
        self.assertIn("(2)", acima.causa_granularidade)
        self.assertIn("(1)", acima.causa_granularidade)
        abaixo = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertIsNone(abaixo.causa_granularidade)

    def test_k_efetivo_menor_que_2_deixa_o_resultado_inconclusivo(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        resultado = detectar_comunidades(grafo, k_efetivo=1, k_maximo_testado=10)
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIn(MOTIVO_K_EFETIVO, resultado.motivo)



class FronteirasDeComunidadesTest(unittest.TestCase):
    def test_causa_de_granularidade_so_quando_as_comunidades_superam_o_k_maximo(self):
        # N6: fronteira estrita. Igual ao k máximo não é causa; uma a mais é.
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        igual = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=2)
        self.assertEqual(igual.n_comunidades, 2)
        self.assertIsNone(igual.causa_granularidade)
        acima = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=1)
        self.assertIsNotNone(acima.causa_granularidade)

    def test_numeros_iguais_com_conjuntos_diferentes_sao_trivial_mas_nao_coincidem(self):
        # N6 (regras.md §7): a trivialidade segue a igualdade dos números; a coincidência segue a igualdade dos
        # conjuntos, e as duas são reportadas à parte. O Louvain real não cruza componentes; por isso a partição
        # é simulada, com duas comunidades e dois componentes não unitários, e os conjuntos diferentes.
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        cruzada = [{"a1", "a2", "b1"}, {"a3", "a4", "b2", "b3", "b4", "b5"}]
        with mock.patch.object(modulo.nxc, "louvain_communities", return_value=cruzada):
            resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertEqual(resultado.n_comunidades, 2)
        self.assertEqual(resultado.n_componentes_nao_unitarios, 2)
        self.assertIs(resultado.coincidencia_trivial_por_construcao, True)
        self.assertIs(resultado.coincidencia_com_componentes, False)

    def test_coincidencia_falsa_com_numeros_diferentes_nao_e_trivial(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        tres = [{"a1", "a2"}, {"a3", "a4"}, {"b1", "b2", "b3", "b4", "b5"}]
        with mock.patch.object(modulo.nxc, "louvain_communities", return_value=tres):
            resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        self.assertIs(resultado.coincidencia_trivial_por_construcao, False)
        self.assertIs(resultado.coincidencia_com_componentes, False)

class ParticaoDegeneradaTest(unittest.TestCase):
    def test_partição_com_uma_unica_comunidade_e_degenerada(self):
        self.assertEqual(classificar_particao({"a": 0, "b": 0, "c": 0}), [MOTIVO_UMA_COMUNIDADE])

    def test_partição_com_todas_unitarias_e_degenerada(self):
        self.assertEqual(classificar_particao({"a": 0, "b": 1, "c": 2}), [MOTIVO_TODAS_UNITARIAS])

    def test_partição_avaliavel_nao_tem_motivo(self):
        self.assertEqual(classificar_particao({"a": 0, "b": 0, "c": 1}), [])

    def test_k_efetivo_menor_que_2_entra_na_classificacao(self):
        self.assertIn(MOTIVO_K_EFETIVO, classificar_particao({"a": 0, "b": 0, "c": 1}, k_efetivo=1))

    def test_degenerada_nao_produz_ari_nem_nmi_e_o_principal_fica_inconclusivo(self):
        grafo = construir_grafo_induzido(UNIVERSO, cliques(*DOIS_GRUPOS))
        resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
        textual = {i: 0 for i in resultado.particao}  # partição textual constante
        comparacao = comparar_particoes(textual, resultado.particao)
        self.assertEqual(comparacao.estado, COMPARACAO_INCONCLUSIVA)
        self.assertIsNone(comparacao.ari)
        self.assertIsNone(comparacao.nmi_aritmetico)


if __name__ == "__main__":
    unittest.main()
