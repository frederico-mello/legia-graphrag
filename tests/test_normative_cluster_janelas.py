"""Tarefa 2.2 (NV1 e B1) e montagem dos campos da tarefa 2.5 (regras.md, seções 3, 6 e 9).

Segmentação sobre o campo **original**, antes da normalização. Os índices são do original: `campo[inicio:fim]` reproduz
a janela, inclusive com acentos e espaços repetidos (N11). A recusa por forma partida (B1) marca duas janelas
adjacentes; a recusa em si é testada na tabela (test_normative_cluster_tabela.py).
"""

from __future__ import annotations

import unittest

from src.normative_cluster.janelas import (
    Campo,
    campos_da_norma,
    janelas_do_campo,
    texto_com_delimitadores_trocados,
)


def textos(campo_texto):
    return [j.texto for j in janelas_do_campo(Campo("full_text", campo_texto))]


class SegmentacaoNV1Test(unittest.TestCase):
    def test_oraculo_com_crlf_produz_duas_sentencas_e_nao_corta_o_numero(self):
        campo = Campo("full_text", "Revoga a Lei 10.261/1968.\r\nAltera a Lei 74/2000;")
        janelas = janelas_do_campo(campo)
        self.assertEqual([j.texto for j in janelas], ["Revoga a Lei 10.261/1968.\r\n", "Altera a Lei 74/2000;"])
        self.assertTrue(janelas[0].texto.endswith(".\r\n"))

    def test_quebra_simples_separa_forma_e_referencia_em_duas_janelas(self):
        self.assertEqual(textos("Revoga\nLei 10.261/1968"), ["Revoga\n", "Lei 10.261/1968"])

    def test_pontos_entre_digitos_nao_cortam_milhar_nem_numero_com_barra(self):
        self.assertEqual(textos("Revoga a Lei 1.234.567/2000 e a Lei 10.261/1968"), ["Revoga a Lei 1.234.567/2000 e a Lei 10.261/1968"])

    def test_ponto_final_e_delimitador(self):
        self.assertEqual(textos("Revoga a Lei 1/2000. Altera a Lei 2/2000."), ["Revoga a Lei 1/2000.", " Altera a Lei 2/2000."])

    def test_cada_delimitador_corta(self):
        for separador in ("!", "?", ";", "\n", "\r"):
            with self.subTest(separador=repr(separador)):
                self.assertEqual(len(textos(f"Revoga a Lei 1/2000{separador}Altera a Lei 2/2000")), 2)

    def test_sequencia_contigua_de_delimitadores_e_um_unico_limite_e_a_janela_inclui_todos(self):
        janelas = janelas_do_campo(Campo("full_text", "Revoga a Lei 1/2000!?;\r\nAltera a Lei 2/2000"))
        self.assertEqual(janelas[0].texto, "Revoga a Lei 1/2000!?;\r\n")
        self.assertEqual(len(janelas), 2)

    def test_campo_sem_delimitador_e_a_janela_inteira(self):
        self.assertEqual(textos("Revoga a Lei 2/2000 sem ponto final"), ["Revoga a Lei 2/2000 sem ponto final"])

    def test_indices_sao_do_campo_original_com_acentos_e_espacos_repetidos(self):
        campo = Campo("full_text", "Revogação  de  ação;  Revoga   a Lei   2/2000.")
        for janela in janelas_do_campo(campo):
            with self.subTest(janela=janela.texto):
                self.assertEqual(campo.texto[janela.inicio:janela.fim], janela.texto)
        self.assertEqual(janelas_do_campo(campo)[1].texto, "  Revoga   a Lei   2/2000.")

    def test_limite_da_direita_entra_na_janela_e_o_da_esquerda_nao(self):
        janelas = janelas_do_campo(Campo("full_text", "A;B"))
        self.assertEqual([j.texto for j in janelas], ["A;", "B"])

    def test_janela_vazia_nao_e_produzida(self):
        self.assertEqual(textos(";"), [";"])
        self.assertEqual(len(janelas_do_campo(Campo("full_text", "Revoga a Lei 2/2000;"))), 1)

    def test_ponto_com_digito_nao_ascii_dos_dois_lados_e_delimitador(self):
        """M5 (review do lote 5): só dígitos ASCII impedem o corte (regras.md, seção 3). Os árabe-índicos U+0661 e U+0662
        têm isdigit() verdadeiro, mas não são dígitos ASCII; o ponto entre eles, ou entre ASCII e não ASCII, corta."""
        casos = (
            ("Revoga a Lei \u0661.\u0662" + "34/2000.", ["Revoga a Lei \u0661.", "\u066234/2000."]),
            ("Revoga a Lei 1.\u0662" + "34/2000.", ["Revoga a Lei 1.", "\u066234/2000."]),
        )
        for texto, esperado in casos:
            with self.subTest(texto=texto):
                self.assertEqual(textos(texto), esperado)

    def test_an_ponto_e_delimitador_geral_mas_nao_e_corte_de_forma_partida(self):
        janelas = janelas_do_campo(Campo("full_text", "Revoga a Lei an. 10.261/1968"))
        self.assertEqual([j.texto for j in janelas], ["Revoga a Lei an.", " 10.261/1968"])
        self.assertFalse(any(j.forma_partida for j in janelas))

    def test_distribuicao_da_janela_inclui_os_indices_do_original(self):
        campo = Campo("full_text", "Altera a Lei 2/2000\r\nRevoga a Lei 1/2000.")
        fim_da_primeira = len("Altera a Lei 2/2000\r\n")
        self.assertEqual(
            [(j.inicio, j.fim) for j in janelas_do_campo(campo)],
            [(0, fim_da_primeira), (fim_da_primeira, len(campo.texto))],
        )


class RecusaPorFormaPartidaB1Test(unittest.TestCase):
    def test_n_ponto_seguido_de_numero_marca_duas_janelas_adjacentes(self):
        campo = Campo("full_text", "Altera a Lei 2/2000 e revoga a Resolução n.º 9/2024.")
        janelas = janelas_do_campo(campo)
        self.assertEqual([j.texto for j in janelas], ["Altera a Lei 2/2000 e revoga a Resolução n.", "º 9/2024."])
        self.assertEqual([j.forma_partida for j in janelas], [True, True])
        self.assertEqual(janelas[0].cortes, (campo.texto.index("n.") + 1,))

    def test_oraculo_de_lei_com_n_ponto_marca_as_duas_janelas(self):
        janelas = janelas_do_campo(Campo("full_text", "Altera a Lei 2/2000 e revoga a Lei n. 10.261/1968."))
        self.assertEqual([j.texto for j in janelas], ["Altera a Lei 2/2000 e revoga a Lei n.", " 10.261/1968."])
        self.assertTrue(all(j.forma_partida for j in janelas))

    def test_n_maiusculo_tambem_marca_e_o_controle_com_no_nao_marca(self):
        self.assertTrue(all(j.forma_partida for j in janelas_do_campo(Campo("full_text", "Revoga a Lei N. 1/2000."))))
        controle = janelas_do_campo(Campo("full_text", "Altera a Lei 2/2000 e revoga a Resolução nº 9/2024."))
        self.assertEqual(len(controle), 1)
        self.assertFalse(controle[0].forma_partida)

    def test_janela_sem_forma_candidata_tambem_e_marcada_e_guarda_os_indices(self):
        campo = Campo("full_text", "Revoga a Lei n.º 1/2000.")
        janelas = janelas_do_campo(campo)
        self.assertTrue(janelas[1].forma_partida)
        self.assertEqual(campo.texto[janelas[1].inicio:janelas[1].fim], janelas[1].texto)

    def test_token_an_nao_casa_e_pontos_internos_nao_cortam(self):
        self.assertFalse(any(j.forma_partida for j in janelas_do_campo(Campo("full_text", "Revoga an. 10.261/1968"))))


class CamposDaNormaTest(unittest.TestCase):
    def test_full_text_preenchido_e_o_unico_campo(self):
        norma = {"id_norma": "1", "full_text": "Revoga a Lei 2/2000.", "ementa": "e", "chunks": [
            {"chunk_id": "1-chunk-0000", "split": 0, "texto": "cabeçalho"}]}
        campos = campos_da_norma(norma)
        self.assertEqual([(c.nome, c.texto) for c in campos], [("full_text", "Revoga a Lei 2/2000.")])

    def test_sem_full_text_cada_chunk_e_um_campo_na_ordem_declarada(self):
        norma = {"id_norma": "7", "full_text": "  ", "ementa": "ementa", "chunks": [
            {"chunk_id": "7-chunk-0002", "split": 0, "texto": "terceiro"},
            {"chunk_id": "7-chunk-0001", "split": 0, "texto": "segundo"},
            {"chunk_id": "7-chunk-0000", "split": 0, "texto": "primeiro"}]}
        self.assertEqual([c.texto for c in campos_da_norma(norma)], ["primeiro", "segundo", "terceiro"])
        self.assertEqual(campos_da_norma(norma)[0].nome, "chunk:7-chunk-0000")

    def test_ementa_nunca_vira_campo_de_busca(self):
        norma = {"id_norma": "9", "full_text": None, "ementa": "Revoga a Lei 2/2000", "chunks": []}
        self.assertEqual(campos_da_norma(norma), ())

    def test_chunks_vazios_nao_viram_campo(self):
        norma = {"id_norma": "9", "full_text": "", "ementa": "e", "chunks": [
            {"chunk_id": "9-chunk-0000", "split": 0, "texto": "   "},
            {"chunk_id": "9-chunk-0001", "split": 1, "texto": "Revoga a Lei 2/2000."}]}
        self.assertEqual([c.texto for c in campos_da_norma(norma)], ["Revoga a Lei 2/2000."])

    def test_chunks_nao_se_concatenam_para_formar_a_referencia(self):
        norma = {"id_norma": "9", "full_text": None, "ementa": "e", "chunks": [
            {"chunk_id": "9-chunk-0000", "split": 0, "texto": "Revoga a Lei"},
            {"chunk_id": "9-chunk-0001", "split": 1, "texto": "2/2000."}]}
        self.assertEqual(len(campos_da_norma(norma)), 2)


class TrocaDeDelimitadoresK(unittest.TestCase):
    def test_troca_so_os_delimitadores_e_preserva_pontos_entre_digitos(self):
        self.assertEqual(texto_com_delimitadores_trocados("Revoga\nLei 10.261/1968."), "Revoga Lei 10.261/1968 ")


if __name__ == "__main__":
    unittest.main()
