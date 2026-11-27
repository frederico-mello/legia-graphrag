"""Tarefa 2.4 (parte [S]): detectores (g) a (m) e casos fora do marco (regras.md, seção 5).

Os detectores contam e nunca resolvem nem criam aresta. Os oráculos literais são os da seção 5. Os testes de
integração com a tabela usam o mesmo texto da janela, para provar que a cardinalidade F7(A) e a recusa por forma
partida não se misturam: a contagem é por campo e a recusa é por janela.
"""

from __future__ import annotations

import unittest

from src.normative_cluster.detectores import (
    CONTADOR_DECRETO,
    CONTADOR_INSTRUCAO_NORMATIVA,
    CONTADOR_LEI_DOIS_SEPARADORES,
    CONTADOR_LEI_NUMERACAO,
    CONTADOR_PORTARIA,
    CONTADOR_RESOLUCAO,
    DETECTORES,
    mencoes_no_campo,
)
from src.normative_cluster.extrator import extrair
from src.normative_cluster.janelas import Campo
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.tabela import (
    MOTIVO_FORMA_PARTIDA,
    MOTIVO_REFERENCIA_NAO_RESOLVIDA,
    MOTIVO_SEM_REFERENCIA,
    avaliar_campo,
)

LEXICO = carregar_lexico()
INDICE = {("lei", "1", 2000): ("L1",), ("lei", "2", 2000): ("L2",), ("lei", "10261", 1968): ("L10261",)}


def contagem(texto):
    """Contagem por contador, como a auditoria reporta: uma ocorrência conta 1 no contador dela."""
    contagem_por_contador = {nome: 0 for nome, _ in DETECTORES}
    for mencao in mencoes_no_campo(texto):
        contagem_por_contador[mencao.contador] += 1
    return contagem_por_contador


def entradas_revoga(texto, n_id="N"):
    resultado = avaliar_campo(n_id, Campo("full_text", texto), INDICE, LEXICO)
    return [e for e in resultado.entradas if e.tipo == "REVOGA"]


class OraculosDosDetectoresTest(unittest.TestCase):
    """Cada oráculo literal da seção 5 conta exatamente 1 no contador declarado."""

    def test_resolucao_numerada_conta_no_contador_de_g(self):
        self.assertEqual(contagem("resolucao no 9/2024")[CONTADOR_RESOLUCAO], 1)

    def test_portaria_numerada_conta_no_contador_de_h(self):
        self.assertEqual(contagem("portaria no 50/2024")[CONTADOR_PORTARIA], 1)

    def test_decreto_numerado_com_milhar_conta_no_contador_de_i(self):
        self.assertEqual(contagem("decreto no 63.689/1990")[CONTADOR_DECRETO], 1)

    def test_lei_com_n_ponto_o_e_com_grau_conta_no_contador_de_j_e_k(self):
        for texto in ("lei n.o 10.261/1968", "lei n° 10.261/1968"):
            with self.subTest(texto=texto):
                self.assertEqual(contagem(texto)[CONTADOR_LEI_NUMERACAO], 1)

    def test_lei_com_dois_separadores_conta_no_contador_de_l(self):
        self.assertEqual(contagem("lei 1.234.567/2000")[CONTADOR_LEI_DOIS_SEPARADORES], 1)

    def test_instrucao_normativa_conta_no_contador_de_m(self):
        self.assertEqual(contagem("instrucao normativa 5/2010")[CONTADOR_INSTRUCAO_NORMATIVA], 1)

    def test_cada_oraculo_conta_so_no_proprio_contador(self):
        contadores = contagem("instrucao normativa 5/2010")
        self.assertEqual(sum(contadores.values()), 1)

    def test_contagem_e_por_ocorrencia_e_nao_por_norma_distinta(self):
        texto = "Revoga a Portaria nº 50/2024 e a Portaria nº 51/2024. Portaria nº 50/2024 de novo."
        self.assertEqual(contagem(texto)[CONTADOR_PORTARIA], 3)

    def test_mencao_guarda_forma_normalizada_e_posicao_no_campo_normalizado(self):
        mencoes = mencoes_no_campo("Revoga a Instrução\nNormativa 5/2010.")
        self.assertEqual([(m.contador, m.forma) for m in mencoes], [(CONTADOR_INSTRUCAO_NORMATIVA, "instrucao normativa 5/2010")])
        self.assertEqual(mencoes[0].chave_bruta(), (CONTADOR_INSTRUCAO_NORMATIVA, "instrucao normativa 5/2010"))


class ListaFechadaTest(unittest.TestCase):
    def test_lista_de_detectores_tem_os_contadores_de_g_a_m_e_p_nessa_ordem(self):
        # (p) foi acrescentado pela correção (o) (regras.md, seção 5): a lista fechada passa a ter sete contadores.
        self.assertEqual([nome for nome, _ in DETECTORES], [
            "mencao_resolucao_numerada", "mencao_portaria_numerada", "mencao_decreto_numerada",
            "mencao_lei_numeracao_nao_suportada", "mencao_lei_dois_separadores", "mencao_instrucao_normativa",
            "mencao_por_curto_ambiguo",
        ])

    def test_resolucao_unesp_com_orgao_interposto_nao_casa_com_g(self):
        self.assertEqual(contagem("resolucao unesp no 9/2024")[CONTADOR_RESOLUCAO], 0)
        self.assertEqual(mencoes_no_campo("Resolução UNESP nº 9/2024"), ())

    def test_plural_as_leis_nao_e_reconhecido_pelo_extrator_nem_pelos_detectores(self):
        texto = "Revoga as Leis 3/2000."
        self.assertEqual(extrair(texto).referencias, ())
        self.assertEqual(mencoes_no_campo(texto), ())

    def test_lei_com_n_ponto_seguido_de_espaco_nao_conta_em_j(self):
        for texto in ("lei n. 10.261/1968", "lei no 10.261/1968"):
            with self.subTest(texto=texto):
                self.assertEqual(contagem(texto)[CONTADOR_LEI_NUMERACAO], 0)


class AusenciaDeSuporteTest(unittest.TestCase):
    """Extrator derivado devolve lista vazia para as formas não suportadas, e nenhuma delas resolve."""

    def test_extrator_devolve_lista_vazia_para_as_formas_nao_suportadas(self):
        for texto in (
            "Resolução nº 9/2024", "Portaria nº 50/2024", "Decreto nº 63.689/1990",
            "Lei n.º 10.261/1968", "Lei n° 10.261/1968", "Lei 1.234.567/2000",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(extrair(texto).referencias, ())

    def test_lei_suportada_quando_lida_inteira_nao_e_contada_por_j(self):
        for texto in ("Lei nº 10.261/1968", "Lei n. 10.261/1968"):
            with self.subTest(texto=texto):
                self.assertEqual([r.chave() for r in extrair(texto).referencias], [("lei", "10261", 1968)])
                self.assertEqual(contagem(texto)[CONTADOR_LEI_NUMERACAO], 0)

    def test_instrucao_normativa_permanece_nao_resolvida_e_contada(self):
        self.assertEqual(extrair("Instrução Normativa 5/2010").referencias, ())
        self.assertEqual(contagem("Instrução Normativa 5/2010")[CONTADOR_INSTRUCAO_NORMATIVA], 1)

    def test_resolucao_com_n_grau_continua_contada_mesmo_com_janelas_recusadas_por_b1(self):
        texto = "Altera a Lei 2/2000 e revoga a Resolução n.º 9/2024."
        self.assertEqual(contagem(texto)[CONTADOR_RESOLUCAO], 1)
        entradas = avaliar_campo("N", Campo("full_text", texto), INDICE, LEXICO).entradas
        self.assertTrue(all(e.motivo == MOTIVO_FORMA_PARTIDA for e in entradas))
        self.assertEqual([r.chave() for r in extrair(texto).referencias], [("lei", "2", 2000)])

    def test_mencao_de_instrucao_normativa_nao_resolve_e_nao_cria_aresta(self):
        entradas = entradas_revoga("Revoga a Instrução Normativa 5/2010.")
        self.assertEqual([(e.desfecho, e.motivo) for e in entradas], [("abstencao", MOTIVO_REFERENCIA_NAO_RESOLVIDA)])
        self.assertIsNone(entradas[0].par)


class IntegracaoComCardinalidadeTest(unittest.TestCase):
    """F7(A): menções de detector entram na cardinalidade como não resolvidas, sem criar aresta."""

    def test_resolucao_numerada_com_lei_e_duas_referencias_bloqueia_o_par(self):
        entradas = entradas_revoga("Revoga a Resolução nº 9/2024 e altera a Lei 2/2000.")
        self.assertEqual(
            [(e.desfecho, e.motivo) for e in entradas],
            [("abstencao", "multiplas_referencias")],
        )

    def test_mencao_repetida_deduplica_pela_chave_bruta(self):
        entradas = entradas_revoga("Revoga a Instrução Normativa 5/2010 e a Instrução Normativa 5/2010.")
        self.assertEqual(entradas[0].motivo, MOTIVO_REFERENCIA_NAO_RESOLVIDA)
        self.assertEqual(len(entradas[0].itens), 1)

    def test_mencao_de_resolucao_unesp_nao_entra_na_cardinalidade(self):
        entradas = entradas_revoga("Revoga a Resolução UNESP nº 9/2024.")
        self.assertEqual(entradas[0].motivo, MOTIVO_SEM_REFERENCIA)
        self.assertEqual(entradas[0].itens, ())


class PorCurtoAmbiguoTest(unittest.TestCase):
    """Detector (p), regras.md §5: `por` seguido de número e barra. Conta, não resolve e entra na cardinalidade."""

    CONTADOR = "mencao_por_curto_ambiguo"

    def test_oraculos_de_p_contam_uma_ocorrencia(self):
        for texto in ("Por 50/24", "Revoga o ato, por 10/12 meses."):
            with self.subTest(texto=texto):
                self.assertEqual(contagem(texto)[self.CONTADOR], 1)

    def test_p_nao_resolve_e_nao_cria_referencia(self):
        for texto in ("Por 50/24", "Revoga o ato, por 10/12 meses."):
            with self.subTest(texto=texto):
                self.assertEqual(extrair(texto).referencias, ())

    def test_p_entra_na_cardinalidade_como_nao_resolvido_sem_par(self):
        entradas = entradas_revoga("Revoga o ato, por 10/12 meses.")
        self.assertEqual(
            [(e.desfecho, e.motivo, e.par) for e in entradas],
            [("abstencao", MOTIVO_REFERENCIA_NAO_RESOLVIDA, None)],
        )
        # A unidade da cardinalidade é a menção de (p), e não uma referência extraída.
        self.assertEqual([i.origem for i in entradas[0].itens], ["mencao"])

    def test_portaria_por_extenso_nao_conta_em_p(self):
        self.assertEqual(contagem("Revoga a Portaria 50/2024.")[self.CONTADOR], 0)

    def test_tipo_dentro_de_palavra_nao_conta_em_p(self):
        for texto in ("importaria 50/2024", "endres 9/2024", "predelib 12/2023"):
            with self.subTest(texto=texto):
                self.assertEqual(sum(contagem(texto).values()), 0)

    def test_lacunas_declaradas_de_p_nao_sao_contadas(self):
        # PR24-B1: Por. 50/24, Por UNESP 50/24 e Por nº 50, de 2024 não casam com (p); cobertura pendente no plano.
        for texto in ("Por. 50/24", "Por UNESP 50/24", "Por nº 50, de 2024"):
            with self.subTest(texto=texto):
                self.assertEqual(contagem(texto)[self.CONTADOR], 0)


if __name__ == "__main__":
    unittest.main()
