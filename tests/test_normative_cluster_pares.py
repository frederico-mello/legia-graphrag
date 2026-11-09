"""Tarefa 2.5: captura de pares por (janela, tipo), consolidação por par não ordenado, tipo_multiplo, quadros e
deduplicação (regras.md, seção 9), com os itens H, I e J da tarefa e a limitação do plural declarada em teste.

Pares são produzidos pela tabela de decisão (tabela.py) sobre normas sintéticas. A busca não usa arestas conhecidas,
e a classificação em capturados ou não capturados é feita depois, contra as arestas elegíveis.
"""

from __future__ import annotations

import unittest

from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.pares import classificar_quadros, consolidar_pares, entradas_da_busca

LEXICO = carregar_lexico()


def norma(i, cabecalho, corpo, ementa="ementa distinta"):
    return {"id_norma": i, "data": "2000-01-01", "ementa": ementa, "full_text": corpo,
            "chunks": [{"chunk_id": f"{i}-chunk-0000", "split": 0, "texto": cabecalho}]}


def busca(normas, ids=None):
    aud = auditar_normas(normas)
    ids = ids if ids is not None else [str(n["id_norma"]) for n in normas]
    registros = entradas_da_busca(normas, ids, aud.indice, LEXICO)
    return aud, registros, consolidar_pares(registros)


def pares_consolidados(linhas):
    return [(tuple(linha["par"]), linha["tipos"], linha["tipo_multiplo"]) for linha in linhas]


CORPUS = [
    norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000."),
    norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000. Texto sem operação."),
    norma("3", "LEI Nº 3/2000", "LEI Nº 3/2000. Texto sem operação."),
]


class CapturaPorJanelaETipoTest(unittest.TestCase):
    def test_entrada_e_avaliada_por_janela_e_tipo_sem_aresta_conhecida(self):
        _, registros, linhas = busca(CORPUS)
        self.assertEqual(pares_consolidados(linhas), [(("1", "2"), ["REVOGA"], False)])
        self.assertEqual(registros[0]["desfecho"], "par")

    def test_revoga_e_altera_no_mesmo_texto_geram_duas_entradas_ativas_e_uma_linha_tipo_multiplo(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga e altera a Lei 2/2000."), CORPUS[1]]
        _, registros, linhas = busca(corpus)
        self.assertEqual(sorted(r["tipo"] for r in registros), ["ALTERA", "REVOGA"])
        self.assertEqual(all(r["voz"] == "ativa" for r in registros), True)
        self.assertEqual(pares_consolidados(linhas), [(("1", "2"), ["ALTERA", "REVOGA"], True)])

    def test_janela_sem_forma_candidata_nao_e_avaliada_pela_tabela(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Regulamenta a Lei 2/2000.")]
        _, registros, linhas = busca(corpus)
        self.assertEqual((registros, linhas), ([], []))

    def test_verbo_so_de_busca_nao_produz_entrada_nem_par(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Acresce a Lei 2/2000 e extingue a Lei 3/2000.")]
        _, registros, linhas = busca(corpus)
        self.assertEqual((registros, linhas), ([], []))

    def test_ementa_nao_e_buscada_e_so_full_text_ou_chunks_sao_campos(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Texto sem operação.", ementa="Revoga a Lei 2/2000."), CORPUS[1]]
        _, registros, linhas = busca(corpus)
        self.assertEqual(linhas, [])

    def test_sem_full_text_a_busca_e_campo_a_campo_e_nao_concatena_chunks(self):
        corpus = [
            {"id_norma": "1", "data": None, "ementa": "e", "full_text": None, "chunks": [
                {"chunk_id": "1-chunk-0000", "split": 0, "texto": "LEI Nº 1/2000"},
                {"chunk_id": "1-chunk-0001", "split": 1, "texto": "Revoga a Lei"},
                {"chunk_id": "1-chunk-0002", "split": 2, "texto": "2/2000."}]},
            CORPUS[1],
        ]
        _, registros, linhas = busca(corpus)
        self.assertEqual(linhas, [])


class ConsolidacaoPorParTest(unittest.TestCase):
    def test_candidato_tem_proveniencia_fonte_metodo_regra_revisao_e_motivo(self):
        _, _, linhas = busca(CORPUS)
        linha = linhas[0]
        for chave in ("fonte", "metodo", "versao", "regra_resolucao", "revisao", "motivo"):
            self.assertIn(chave, linha)
        self.assertEqual(linha["janelas"][0]["campo"], "full_text")
        self.assertEqual(linha["janelas"][0]["trecho"], CORPUS[0]["full_text"][linha["janelas"][0]["inicio"]:linha["janelas"][0]["fim"]])

    def test_o_mesmo_par_em_duas_janelas_conta_uma_vez_e_as_janelas_viram_atributos(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000. Revoga a Lei 2/2000."), CORPUS[1]]
        _, registros, linhas = busca(corpus)
        self.assertEqual(len(linhas), 1)
        self.assertEqual(len(linhas[0]["janelas"]), 2)
        self.assertEqual(linhas[0]["direcoes"], ["1>2"])

    def test_par_nao_ordenado_com_direcoes_opostas_e_uma_linha(self):
        corpus = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000."),
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000. Revoga a Lei 1/2000."),
        ]
        _, _, linhas = busca(corpus)
        self.assertEqual(len(linhas), 1)
        self.assertEqual(sorted(linhas[0]["direcoes"]), ["1>2", "2>1"])

    def test_duas_janelas_com_tipos_diferentes_e_o_mesmo_par_geram_uma_linha_tipo_multiplo(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000. Altera a Lei 2/2000."), CORPUS[1]]
        _, _, linhas = busca(corpus)
        self.assertEqual(len(linhas), 1)
        self.assertTrue(linhas[0]["tipo_multiplo"])
        self.assertEqual(linhas[0]["tipos"], ["ALTERA", "REVOGA"])

    def test_multinorma_nao_entra_em_nenhum_quadro_e_fica_auditada_com_motivo(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 1/2000 e a Lei 2/2000."), CORPUS[1]]
        _, registros, linhas = busca(corpus)
        self.assertEqual(linhas, [])
        self.assertEqual({(r["tipo"], r["motivo"]) for r in registros}, {("REVOGA", "multiplas_referencias")})

    def test_recusa_por_forma_partida_nao_vira_par_nem_entrada_de_quadro(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Altera a Lei 2/2000 e revoga a Lei n. 10.261/1968."), CORPUS[1]]
        _, registros, linhas = busca(corpus)
        self.assertEqual(linhas, [])
        self.assertTrue(all(r["motivo"] == "forma_partida" for r in registros))


class QuadrosTest(unittest.TestCase):
    def test_par_presente_nas_arestas_e_capturado_e_ausente_vai_para_nao_capturados(self):
        _, _, linhas = busca(CORPUS)
        quadros = classificar_quadros(linhas, [("1", "2", "REVOGA")])
        self.assertEqual(len(quadros["capturados"]), 1)
        self.assertEqual(quadros["nao_capturados"], [])
        quadros = classificar_quadros(linhas, [("3", "2", "REVOGA")])
        self.assertEqual(len(quadros["capturados"]), 0)
        self.assertEqual([linha["par"] for linha in quadros["nao_capturados"]], [["1", "2"]])

    def test_par_com_tipo_divergente_conta_como_capturado_com_divergencia(self):
        _, _, linhas = busca(CORPUS)
        quadros = classificar_quadros(linhas, [("1", "2", "ALTERA")])
        self.assertEqual(len(quadros["capturados"]), 1)
        self.assertEqual(quadros["capturados"][0]["divergencia"], {"tipo_da_aresta_difere": ["ALTERA"], "tipo_da_entrada": ["REVOGA"]})

    def test_tipo_multiplo_corresponde_a_qualquer_tipo_e_registra_conflito_sem_contagem_dupla(self):
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000. Altera a Lei 2/2000."), CORPUS[1]]
        _, _, linhas = busca(corpus)
        quadros = classificar_quadros(linhas, [("1", "2", "ALTERA")])
        self.assertEqual(quadros["denominador_capturados"], 1)
        capturado = quadros["capturados"][0]
        self.assertEqual(capturado["divergencia"], {"tipos_em_conflito": ["ALTERA", "REVOGA"]})
        self.assertEqual(capturado["arestas_sustentadas"], ["ALTERA"])

    def test_aresta_de_tipo_fora_dos_tipos_do_par_nao_e_sustentada_por_ele(self):
        _, _, linhas = busca(CORPUS)
        quadros = classificar_quadros(linhas, [("1", "2", "ALTERA")])
        capturado = quadros["capturados"][0]
        self.assertEqual(capturado["arestas_sustentadas"], [])
        self.assertEqual(capturado["arestas_nao_sustentadas"], ["ALTERA"])

    def test_denominador_de_cada_quadro_e_o_numero_de_pares_do_proprio_quadro(self):
        corpus = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000. Revoga a Lei 3/2000."),
            CORPUS[1],
            CORPUS[2],
        ]
        _, _, linhas = busca(corpus)
        quadros = classificar_quadros(linhas, [("1", "2", "REVOGA")])
        self.assertEqual(quadros["denominador_capturados"], 1)
        self.assertEqual(quadros["denominador_nao_capturados"], 1)
        self.assertEqual(len(quadros["capturados"]) + len(quadros["nao_capturados"]), len(linhas))

    def test_autorrelacao_nas_arestas_e_recusada(self):
        _, _, linhas = busca(CORPUS)
        with self.assertRaises(ValueError):
            classificar_quadros(linhas, [("1", "1", "REVOGA")])


class LimitacaoDeBordaTest(unittest.TestCase):
    def test_plural_leis_fica_fora_da_lista_fechada_e_o_par_do_singular_e_produzido(self):
        """Limitação declarada (regras.md, seção 5): `as Leis 3/2000` não é reconhecido e não produz par."""
        corpus = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000 e as Leis 3/2000."), CORPUS[1], CORPUS[2]]
        _, _, linhas = busca(corpus)
        self.assertEqual(pares_consolidados(linhas), [(("1", "2"), ["REVOGA"], False)])

    def test_busca_fica_restrita_aos_ids_pedidos(self):
        _, registros, _ = busca(CORPUS, ids=["2"])
        self.assertEqual(registros, [])


class ColisaoNaCapturaB2Test(unittest.TestCase):
    """B2 (review do lote 5): na captura, referência em colisão de chave não produz par, nas duas vozes. A guarda de
    tabela.py (RESOLUCAO_COLISAO) é a única que impede escolher uma das identidades quando não há aresta conhecida."""

    def test_referencia_em_colisao_nao_vira_par_na_voz_ativa_nem_na_passiva(self):
        corpus = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000."),
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000 texto."),
            norma("22", "LEI Nº 2/2000", "LEI Nº 2/2000 outro texto."),
            norma("3", "LEI Nº 3/2000", "LEI Nº 3/2000. Fica revogada pela Lei 2/2000."),
        ]
        _, registros, linhas = busca(corpus, ids=["1", "3"])
        self.assertEqual(linhas, [])
        self.assertEqual(
            sorted((r["norma"], r["voz"], r["motivo"]) for r in registros),
            [("1", "ativa", "referencia_nao_resolvida"), ("3", "passiva", "referencia_nao_resolvida")],
        )


if __name__ == "__main__":
    unittest.main()
