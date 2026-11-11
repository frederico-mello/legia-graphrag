"""Tarefa 3.3 (parte [S]): vetorização TF-IDF com parâmetros de regras.md §6 e exclusão de vetor zero.

Fixtures sintéticas. O oráculo dos parâmetros é o texto de regras.md, seção 6. Os testes de k efetivo
e de isolamento usam os módulos já existentes (agrupamento 3.4 e grafo 3.2), sem alterá-los.
"""

from __future__ import annotations

import ast
import unittest
import warnings
from pathlib import Path

import numpy as np
from sklearn.exceptions import ConvergenceWarning

from src.normative_cluster.agrupamento import ESTADO_OK, selecionar_k
from src.normative_cluster.grafo import construir_grafo_induzido
from src.normative_cluster.stopwords import STOPWORDS_EFETIVAS, STOPWORDS_LEGADAS_TOTAL, conteudo_stopwords_efetivas
from src.normative_cluster.vetorizacao import (
    ESTADO_INCONCLUSIVO,
    MOTIVO_TEXTO_IGUAL_EMENTA,
    MOTIVO_TEXTO_VAZIO,
    MOTIVO_VETOR_ZERO,
    construir_vetorizador,
    vetorizar,
)

KEYWORDS = Path(__file__).resolve().parents[1] / "src" / "enrich" / "keywords.py"
TEXTOS_DISTINTOS = (
    "ensino pesquisa extensao campus regimento",
    "dotacao orcamento conselho portaria servico",
    "artigo sintetico regimento campus ensino",
)


def norma(id_norma, texto, ementa="ementa sintetica sem coincidencia"):
    return {"id_norma": id_norma, "full_text": texto, "ementa": ementa, "chunks": []}


class ParametrosDaVetorizacaoTest(unittest.TestCase):
    def test_parametros_do_vetorizador_seguem_regras_secao_6(self):
        params = construir_vetorizador().get_params()
        self.assertEqual(params["token_pattern"], r"(?u)\b\w{2,}\b")
        self.assertEqual(tuple(params["ngram_range"]), (1, 2))
        self.assertEqual(params["min_df"], 1)
        self.assertEqual(params["max_df"], 1.0)
        self.assertEqual(params["norm"], "l2")
        self.assertIs(params["sublinear_tf"], False)
        self.assertIs(params["use_idf"], True)

    def test_matriz_e_esparsa_e_cada_linha_tem_norma_um(self):
        resultado = vetorizar([norma(str(i), TEXTOS_DISTINTOS[i % 3]) for i in range(1, 7)])
        self.assertEqual(resultado.estado, ESTADO_OK)
        self.assertTrue(hasattr(resultado.matriz, "tocsr"))
        normas = np.sqrt(resultado.matriz.multiply(resultado.matriz).sum(axis=1).A1)
        np.testing.assert_allclose(normas, 1.0, rtol=1e-9)

    def test_normalizacao_do_texto_torna_maiusculas_e_acentos_equivalentes(self):
        com = vetorizar([norma("1", "Ensino Pesquisa"), norma("2", "dotacao orcamento")])
        sem = vetorizar([norma("1", "ENSINO   PESQUISA"), norma("2", "dotação orçamento")])
        self.assertEqual(com.vocabulario, sem.vocabulario)
        self.assertIn("dotacao", com.vocabulario)
        self.assertIn("ensino pesquisa", com.vocabulario)


class EntradaETextoTest(unittest.TestCase):
    def test_entrada_reordenada_produz_a_mesma_matriz_na_mesma_ordem(self):
        normas = [norma(str(i), TEXTOS_DISTINTOS[i % 3]) for i in range(1, 7)]
        ida = vetorizar(normas)
        volta = vetorizar(list(reversed(normas)))
        self.assertEqual(ida.ids, volta.ids)
        self.assertEqual(ida.ids, tuple(sorted(ida.ids)))
        np.testing.assert_array_equal(ida.matriz.toarray(), volta.matriz.toarray())
        self.assertEqual(ida.vocabulario, volta.vocabulario)

    def test_vocabulario_vazio_e_inconclusivo_e_nao_tem_matriz(self):
        resultado = vetorizar([norma("1", "de a o as"), norma("2", "x y z")])
        self.assertEqual(resultado.estado, ESTADO_INCONCLUSIVO)
        self.assertIn("vocabulário vazio", resultado.motivo)
        self.assertIsNone(resultado.matriz)
        self.assertEqual(resultado.ids, ())

    def test_texto_igual_a_ementa_e_excluido_antes_do_vocabulario(self):
        resultado = vetorizar([
            norma("1", "termo exclusivo da ementa", ementa="termo exclusivo da ementa"),
            norma("2", TEXTOS_DISTINTOS[0]),
            norma("3", TEXTOS_DISTINTOS[1]),
        ])
        self.assertIn({"id_norma": "1", "motivo": MOTIVO_TEXTO_IGUAL_EMENTA}, resultado.excluidos)
        self.assertNotIn("1", resultado.ids)
        self.assertNotIn("exclusivo", resultado.vocabulario)

    def test_texto_vazio_e_excluido_com_motivo(self):
        vazia = {"id_norma": "1", "full_text": "  ", "ementa": "e", "chunks": []}
        resultado = vetorizar([vazia, norma("2", TEXTOS_DISTINTOS[0]), norma("3", TEXTOS_DISTINTOS[1])])
        self.assertIn({"id_norma": "1", "motivo": MOTIVO_TEXTO_VAZIO}, resultado.excluidos)
        self.assertEqual(resultado.ids, ("2", "3"))

    def test_vetor_zero_e_excluido_e_nenhuma_linha_zero_permanece(self):
        resultado = vetorizar([norma("1", "de a o as"), norma("2", TEXTOS_DISTINTOS[0]), norma("3", TEXTOS_DISTINTOS[1])])
        self.assertIn({"id_norma": "1", "motivo": MOTIVO_VETOR_ZERO}, resultado.excluidos)
        self.assertEqual(resultado.ids, ("2", "3"))
        self.assertEqual(resultado.matriz.shape[0], 2)
        self.assertTrue((resultado.matriz.multiply(resultado.matriz).sum(axis=1).A1 > 0).all())

    def test_stopword_acentuada_e_normalizada_antes_do_uso(self):
        # "não" e "já" não estão na lista sem acento. Só viram vetor zero se a lista passar pela mesma
        # normalização do texto, que já chega sem acento ("nao", "ja").
        resultado = vetorizar([norma("1", "não já"), norma("2", TEXTOS_DISTINTOS[0]), norma("3", TEXTOS_DISTINTOS[1])])
        self.assertIn({"id_norma": "1", "motivo": MOTIVO_VETOR_ZERO}, resultado.excluidos)

    def test_textos_duplicados_sao_mantidos_e_registrados(self):
        resultado = vetorizar([norma("1", TEXTOS_DISTINTOS[0]), norma("2", TEXTOS_DISTINTOS[0]), norma("3", TEXTOS_DISTINTOS[1])])
        self.assertEqual(resultado.ids, ("1", "2", "3"))
        self.assertEqual(resultado.duplicados, (("1", "2"),))

    def test_id_duplicado_na_entrada_e_recusado(self):
        with self.assertRaisesRegex(ValueError, "duplicado"):
            vetorizar([norma("1", TEXTOS_DISTINTOS[0]), norma("1", TEXTOS_DISTINTOS[1])])


class KEfetivoEIsolamentoTest(unittest.TestCase):
    def test_k_efetivo_menor_que_o_pedido_e_registrado_sem_erro(self):
        normas = [norma(f"{i:03d}", TEXTOS_DISTINTOS[i % 3]) for i in range(1, 37)]
        resultado = vetorizar(normas)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            selecao = selecionar_k(list(resultado.ids), resultado.matriz, arestas_elegiveis=33)
        candidatos_altos = [c for c in selecao.candidatos if c["k_pedido"] >= 4]
        self.assertTrue(candidatos_altos)
        for candidato in candidatos_altos:
            self.assertLess(candidato["k_efetivo"], candidato["k_pedido"])
            self.assertLessEqual(candidato["k_efetivo"], 3)

    def test_excluir_vetor_zero_cria_nova_situacao_de_isolamento_no_grafo(self):
        # C é a única ligação de A e B. Com C fora do universo, A e B ficam isolados.
        normas = [norma("A", TEXTOS_DISTINTOS[0]), norma("B", TEXTOS_DISTINTOS[1]), norma("C", "de a o as")]
        universo = ["A", "B", "C"]
        registros = [
            {"id_origem": "A", "id_destino": "C", "tipo": "REVOGA", "decisao_de_uso": "entra_no_grafo_induzido"},
            {"id_origem": "B", "id_destino": "C", "tipo": "ALTERA", "decisao_de_uso": "entra_no_grafo_induzido"},
        ]
        antes = construir_grafo_induzido(universo, registros)
        self.assertEqual(antes.isolados, ())
        resultado = vetorizar(normas)
        excluidos = {e["id_norma"] for e in resultado.excluidos}
        self.assertEqual(excluidos, {"C"})
        depois = construir_grafo_induzido([u for u in universo if u not in excluidos], registros)
        self.assertEqual(depois.isolados, ("A", "B"))
        self.assertEqual(depois.contagens["isolados_antes_da_exclusao"], 2)


class StopwordsEfetivasTest(unittest.TestCase):
    def _legado(self):
        arvore = ast.parse(KEYWORDS.read_text(encoding="utf-8"))
        for no in arvore.body:
            if isinstance(no, ast.Assign) and any(getattr(t, "id", None) == "PORTUGUESE_STOP_WORDS" for t in no.targets):
                return [e.value for e in no.value.elts]
        raise AssertionError("PORTUGUESE_STOP_WORDS não encontrada")

    def test_efetiva_e_o_legado_sem_a_duplicata_na_mesma_ordem(self):
        legado = self._legado()
        self.assertEqual(len(legado), STOPWORDS_LEGADAS_TOTAL)
        sem_duplicata = []
        for palavra in legado:
            if palavra not in sem_duplicata:
                sem_duplicata.append(palavra)
        self.assertEqual(list(STOPWORDS_EFETIVAS), sem_duplicata)
        self.assertEqual(len(set(STOPWORDS_EFETIVAS)), len(STOPWORDS_EFETIVAS))

    def test_arquivo_efetivo_tem_uma_palavra_por_linha_com_quebra_final(self):
        conteudo = conteudo_stopwords_efetivas().decode("utf-8")
        self.assertTrue(conteudo.endswith("\n"))
        self.assertEqual(conteudo.splitlines(), list(STOPWORDS_EFETIVAS))


if __name__ == "__main__":
    unittest.main()
