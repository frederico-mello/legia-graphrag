"""Tarefa 3.2 (parte [S]): grafo induzido elegível sobre registros sintéticos.

Os registros são fixtures no formato de regras.md §10 (a auditoria 2.2 está pausada). Nada aqui
lê a base nem o retrato real.
"""

from __future__ import annotations

import copy
import unittest

from src.normative_cluster.grafo import (
    DECISAO_AUTORRELACAO,
    DECISAO_CONSOLIDADA,
    DECISAO_FORA_DO_UNIVERSO,
    DECISAO_INCLUIDA,
    DECISAO_NAO_ELEGIVEL,
    construir_grafo_induzido,
)


def rel(origem, destino, tipo="REVOGA", elegivel=True, motivo=None):
    return {"id_origem": origem, "id_destino": destino, "tipo": tipo, "elegivel": elegivel, "motivo": motivo}


class GrafoInduzidoTest(unittest.TestCase):
    def test_a_para_b_e_b_para_a_viram_uma_aresta_simples_e_a_segunda_fica_consolidada(self):
        grafo = construir_grafo_induzido(["A", "B"], [rel("A", "B"), rel("B", "A", tipo="ALTERA")])
        self.assertEqual(grafo.arestas, (("A", "B"),))
        self.assertEqual([r["decisao"] for r in grafo.registros], [DECISAO_INCLUIDA, DECISAO_CONSOLIDADA])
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
        self.assertEqual(grafo.registros[0]["aresta"], ["A", "B"])

    def test_autorrelacao_e_excluida_mesmo_marcada_como_elegivel_e_e_contada(self):
        grafo = construir_grafo_induzido(["A", "B"], [rel("A", "A"), rel("A", "B")])
        self.assertEqual(grafo.arestas, (("A", "B"),))
        self.assertEqual(grafo.registros[0]["decisao"], DECISAO_AUTORRELACAO)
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
        self.assertEqual(grafo.registros[0]["decisao"], DECISAO_FORA_DO_UNIVERSO)
        self.assertIn("Z", grafo.registros[0]["motivo_grafo"])
        self.assertEqual(grafo.contagens["arestas_simples"], 0)
        self.assertEqual(grafo.contagens["extremo_fora_de_u_corpus"], 1)

    def test_relacao_nao_elegivel_fica_fora_com_motivo_e_sem_motivo_e_recusada(self):
        grafo = construir_grafo_induzido(["A", "B"], [rel("A", "B", elegivel=False, motivo="tipo fora do marco")])
        self.assertEqual(grafo.arestas, ())
        self.assertEqual(grafo.registros[0]["decisao"], DECISAO_NAO_ELEGIVEL)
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
            rel("A", "A"),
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

    def test_elegivel_que_nao_e_booleano_e_recusado(self):
        with self.assertRaises(ValueError):
            construir_grafo_induzido(["A", "B"], [dict(rel("A", "B"), elegivel="sim")])


if __name__ == "__main__":
    unittest.main()
