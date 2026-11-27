"""Tarefa 3.4 (parte [S]): seleção de k por silhouette cosseno com matriz sintética pronta.

A matriz é um fixture (a vetorização 3.3 está pausada). Nenhum teste lê a base ou o retrato real.
"""

from __future__ import annotations

import ast
import inspect
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import sparse
from sklearn.exceptions import ConvergenceWarning

import src.normative_cluster.agrupamento as agrupamento
from src.normative_cluster.agrupamento import (
    ESTADO_INCONCLUSIVO,
    ESTADO_OK,
    amostra_fixa_de_indices,
    avaliar_viabilidade,
    selecionar_k,
)


def _blocos(n_por_grupo: int, grupos: int = 3, ruido: float = 0.02, semente: int = 0):
    """Grupos bem separados em direções ortogonais, com ruído determinístico. Cosseno separa os grupos."""
    rng = np.random.default_rng(semente)
    linhas = []
    for g in range(grupos):
        for _ in range(n_por_grupo):
            vetor = np.zeros(grupos)
            vetor[g] = 1.0
            linhas.append(vetor + ruido * rng.random(grupos))
    ids = [f"n{g}-{i:04d}" for g in range(grupos) for i in range(n_por_grupo)]
    return ids, sparse.csr_matrix(np.vstack(linhas))


def _sem_avisos(funcao, *args, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        return funcao(*args, **kwargs)


class ViabilidadeTest(unittest.TestCase):
    def test_limiar_de_u_cmp_e_arestas_com_bordas_exatas(self):
        self.assertFalse(avaliar_viabilidade(29, 10).viavel)
        self.assertFalse(avaliar_viabilidade(30, 9).viavel)
        self.assertTrue(avaliar_viabilidade(30, 10).viavel)

    def test_motivos_nomeiam_cada_limiar_violado(self):
        ambos = avaliar_viabilidade(5, 2)
        self.assertEqual(len(ambos.motivos), 2)
        self.assertIn("|U_cmp| = 5", ambos.motivos[0])
        self.assertIn("arestas elegíveis", ambos.motivos[1])


class SelecaoDeKTest(unittest.TestCase):
    def test_grupos_bem_separados_escolhem_o_k_verdadeiro_com_candidatos_registrados(self):
        ids, matriz = _blocos(14)
        resultado = _sem_avisos(selecionar_k, ids, matriz, arestas_elegiveis=10)
        self.assertEqual(resultado.estado, ESTADO_OK)
        self.assertEqual(resultado.k_escolhido, 3)
        self.assertEqual([c["k_pedido"] for c in resultado.candidatos], list(range(2, 11)))
        self.assertTrue(all(c["silhouette"] is not None and c["falha"] is None for c in resultado.candidatos))
        self.assertEqual(sorted(resultado.rotulos_textuais), sorted(ids))
        self.assertEqual(len(set(resultado.rotulos_textuais.values())), 3)

    def test_abaixo_do_limiar_de_u_cmp_e_inconclusivo_e_nao_roda_kmeans(self):
        ids, matriz = _blocos(9)  # 27 nós
        with mock.patch.object(agrupamento, "KMeans") as kmeans:
            resultado = selecionar_k(ids, matriz, arestas_elegiveis=10)
        kmeans.assert_not_called()
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIsNone(resultado.k_escolhido)
        self.assertEqual(resultado.candidatos, ())
        self.assertIn("|U_cmp| = 27", resultado.motivo)

    def test_arestas_abaixo_do_limiar_com_u_cmp_suficiente_e_inconclusivo(self):
        ids, matriz = _blocos(14)  # 42 nós
        with mock.patch.object(agrupamento, "KMeans") as kmeans:
            resultado = selecionar_k(ids, matriz, arestas_elegiveis=9)
        kmeans.assert_not_called()
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIn("arestas elegíveis", resultado.motivo)

    def test_linhas_com_todos_os_vetores_iguais_registram_falha_por_candidato_e_bloqueiam_o_principal(self):
        ids = [f"n{i:03d}" for i in range(40)]
        matriz = sparse.csr_matrix(np.ones((40, 3)))
        resultado = _sem_avisos(selecionar_k, ids, matriz, arestas_elegiveis=10)
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIsNone(resultado.k_escolhido)
        self.assertEqual(resultado.rotulos_textuais, {})
        self.assertIn("nenhum candidato", resultado.motivo)
        for candidato in resultado.candidatos:
            self.assertEqual(candidato["k_efetivo"], 1)
            self.assertIsNone(candidato["silhouette"])
            self.assertIn("k efetivo menor que 2", candidato["falha"])

    def test_k_efetivo_menor_que_o_pedido_fica_registrado_e_o_candidato_vale_se_a_amostra_couber(self):
        ids = [f"n{i:03d}" for i in range(40)]
        vetores = [[1.0, 0.0]] * 20 + [[0.0, 1.0]] * 20
        resultado = _sem_avisos(selecionar_k, ids, sparse.csr_matrix(np.array(vetores)), arestas_elegiveis=10)
        por_k = {c["k_pedido"]: c for c in resultado.candidatos}
        self.assertEqual(por_k[2]["k_efetivo"], 2)
        self.assertEqual(por_k[3]["k_efetivo"], 2)  # KMeans devolve menos grupos que o pedido
        self.assertIsNotNone(por_k[3]["silhouette"])
        self.assertEqual(resultado.estado, ESTADO_OK)
        self.assertEqual(resultado.k_escolhido, 2)

    def test_empate_de_silhouette_escolhe_o_menor_k(self):
        ids, matriz = _blocos(14)
        with mock.patch.object(agrupamento, "silhouette_score", return_value=0.5):
            resultado = _sem_avisos(selecionar_k, ids, matriz, arestas_elegiveis=10)
        self.assertEqual(resultado.k_escolhido, 2)

    def test_maior_silhouette_valido_vence_mesmo_que_seja_o_maior_k(self):
        ids, matriz = _blocos(14)

        def silhouette_crescente(_X, rotulos, metric):
            self.assertEqual(metric, "cosine")
            return len(set(rotulos)) / 100.0

        with mock.patch.object(agrupamento, "silhouette_score", side_effect=silhouette_crescente):
            resultado = _sem_avisos(selecionar_k, ids, matriz, arestas_elegiveis=10)
        self.assertEqual(resultado.k_escolhido, 10)

    def test_resultado_nao_depende_da_ordem_de_entrada(self):
        ids, matriz = _blocos(14)
        indices = list(range(len(ids)))[::-1]
        ids_trocados = [ids[i] for i in indices]
        matriz_trocada = matriz[indices]
        primeiro = _sem_avisos(selecionar_k, ids, matriz, arestas_elegiveis=10)
        segundo = _sem_avisos(selecionar_k, ids_trocados, matriz_trocada, arestas_elegiveis=10)
        self.assertEqual(primeiro.k_escolhido, segundo.k_escolhido)
        self.assertEqual(primeiro.rotulos_textuais, segundo.rotulos_textuais)
        self.assertEqual(
            [c["silhouette"] for c in primeiro.candidatos],
            [c["silhouette"] for c in segundo.candidatos],
        )

    def test_candidatos_invalidos_de_entrada_sao_recusados_com_diagnostico(self):
        ids, matriz = _blocos(14)
        with self.assertRaisesRegex(ValueError, "duplicados"):
            selecionar_k(["x", "x"] + ids[2:], matriz, arestas_elegiveis=10)
        with self.assertRaisesRegex(ValueError, "linha"):
            selecionar_k(ids[:-1], matriz, arestas_elegiveis=10)
        with self.assertRaisesRegex(ValueError, "tarefa 3.3"):
            zerada = matriz.tolil()
            zerada[0, :] = 0
            selecionar_k(ids, zerada.tocsr(), arestas_elegiveis=10)

    def test_amostra_de_ate_2000_e_fixa_e_ordenada_e_populacao_menor_fica_inteira(self):
        self.assertEqual(amostra_fixa_de_indices(1500), list(range(1500)))
        primeira = amostra_fixa_de_indices(2100)
        self.assertEqual(len(primeira), 2000)
        self.assertEqual(primeira, sorted(primeira))
        self.assertEqual(len(set(primeira)), 2000)
        self.assertTrue(all(0 <= i < 2100 for i in primeira))
        self.assertEqual(primeira, amostra_fixa_de_indices(2100))

    def test_silhouette_recebe_a_amostra_fixa_e_nao_a_populacao_inteira(self):
        ids, matriz = _blocos(700)  # 2.100 nós: acima do máximo de 2.000
        tamanhos = []

        def capturar(X, rotulos, metric):
            tamanhos.append(X.shape[0])
            return 0.1 * len(set(rotulos))

        with mock.patch.object(agrupamento, "silhouette_score", side_effect=capturar):
            resultado = _sem_avisos(selecionar_k, ids, matriz, arestas_elegiveis=10)
        self.assertEqual(set(tamanhos), {2000})
        self.assertEqual(resultado.amostra["tamanho"], 2000)

    def test_modulo_nao_depende_de_ari_nem_nmi_nem_de_comunidades(self):
        arquivo = Path(inspect.getfile(agrupamento))
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        importados = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.ImportFrom):
                importados.update(f"{no.module}.{a.name}" for a in no.names)
            elif isinstance(no, ast.Import):
                importados.update(a.name for a in no.names)
        proibidos = {"sklearn.metrics.adjusted_rand_score", "sklearn.metrics.normalized_mutual_info_score", "networkx"}
        self.assertFalse(
            any(imp == p or imp.startswith(p + ".") for imp in importados for p in proibidos), sorted(importados)
        )
        self.assertEqual(list(inspect.signature(selecionar_k).parameters), ["ids", "matriz", "arestas_elegiveis"])


if __name__ == "__main__":
    unittest.main()
