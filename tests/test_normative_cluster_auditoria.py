"""Tarefa 2.1 (parte [S]): auditoria de normas e gramática do cabeçalho com fixtures sintéticas.

Nenhum teste lê a base nem o retrato real. As contagens sobre a base dependem da credencial de
leitura [D6] e ficam pendentes na tarefa 2.1.
"""

from __future__ import annotations

import unittest
from datetime import datetime

from src.normative_cluster.auditoria import (
    CONDICAO_DATA_DIVERGE,
    CONDICAO_EMENTA_AUSENTE,
    CONDICAO_ID_CURTO_DATA_NULA,
    CONDICAO_ORGAO_TOKEN,
    CONDICAO_TEXTO_DUPLICADO,
    MOTIVO_ANO_AUSENTE,
    MOTIVO_IDENTIDADE_AUSENTE,
    MOTIVO_IDENTIDADE_DUPLICADA,
    MOTIVO_ID_NAO_CANONICO,
    MOTIVO_PREFIXO,
    MOTIVO_TEXTO_IGUAL_EMENTA,
    MOTIVO_TEXTO_VAZIO,
    ano_da_data,
    auditar_normas,
    verificar_fechamento,
)
from src.normative_cluster.identidade import (
    STATUS_ANO_AUSENTE,
    STATUS_COMPLETO,
    STATUS_NAO_RECONHECIVEL,
    chave_canonica,
    classificar_id,
    janela_do_cabecalho,
    ler_cabecalho,
)

CORPO = "texto sintetico do corpo da norma com termos de ensino e pesquisa"


def norma(id_norma, cabecalho="LEI Nº 1, DE 1990", *, corpo=CORPO, ementa="ementa sintetica", data="1990-05-01",
          full_text="usar_cabecalho", split0="0"):
    """Norma no formato do retrato: chunk 0 com o cabeçalho e chunk 1 com o corpo (fixtures sintéticas)."""
    chunk0 = cabecalho if cabecalho is not None else "sem cabecalho reconhecível"
    texto_completo = f"{chunk0}\n{corpo}" if full_text == "usar_cabecalho" else full_text
    return {
        "id_norma": id_norma,
        "data": data,
        "ementa": ementa,
        "full_text": texto_completo,
        "chunks": [
            {"chunk_id": f"{id_norma}-chunk-0001", "split": 1, "texto": corpo},
            {"chunk_id": f"{id_norma}-chunk-0000", "split": split0, "texto": chunk0},
        ],
    }


def norma_vazia(id_norma):
    """Norma sem nenhum texto: full_text vazio e todos os chunks vazios."""
    return {"id_norma": id_norma, "data": None, "ementa": "e", "full_text": "  ",
            "chunks": [{"chunk_id": f"{id_norma}-chunk-0000", "split": 0, "texto": ""}]}


MOTIVO_PREFIXO_PAG = MOTIVO_PREFIXO.format("pag-")


def auditar_uma(**campos):
    """Audita uma única norma sintética, fixada no id `9001`, e devolve o registro dela."""
    resultado = auditar_normas([norma("9001", **campos)])
    return resultado.registros[0], resultado


class GramaticaDoCabecalhoTest(unittest.TestCase):
    def test_exemplos_declarados_resolvem_para_tipo_numero_e_ano(self):
        casos = [
            ("LEI Nº 10.261, DE 1968", "lei", "10261", 1968),
            ("DECRETO Nº 63.689, DE 1990", "decreto", "63689", 1990),
            ("INSTRUÇÃO NORMATIVA Nº 5/2010", "instrucao_normativa", "5", 2010),
            ("RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982", "resolucao", "9", 1982),
            ("Lei Complementar nº 123, de 2023", "lei_complementar", "123", 2023),
        ]
        for texto, tipo, numero, ano in casos:
            with self.subTest(texto=texto):
                cab = ler_cabecalho(texto)
                self.assertEqual((cab.status, cab.tipo, cab.numero, cab.ano), (STATUS_COMPLETO, tipo, numero, ano))

    def test_orgao_unesp_e_registrado_e_fica_fora_da_chave(self):
        com_orgao = ler_cabecalho("RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982")
        sem_orgao = ler_cabecalho("RESOLUÇÃO Nº 9, DE 1982")
        self.assertEqual(com_orgao.orgao_token, "unesp")
        self.assertIsNone(sem_orgao.orgao_token)
        self.assertEqual(chave_canonica(com_orgao.tipo, com_orgao.numero, com_orgao.ano),
                         chave_canonica(sem_orgao.tipo, sem_orgao.numero, sem_orgao.ano))

    def test_lei_sem_ano_e_identidade_incompleta_e_o_campo_data_nao_completa(self):
        cab = ler_cabecalho("LEI Nº 10.261")
        self.assertEqual((cab.status, cab.tipo, cab.numero, cab.ano), (STATUS_ANO_AUSENTE, "lei", "10261", None))
        self.assertIsNone(chave_canonica(cab.tipo, cab.numero, cab.ano))
        registro, _ = auditar_uma(cabecalho="LEI Nº 10.261", data="1968-01-01")
        self.assertIsNone(registro["ano"])
        self.assertIn(MOTIVO_ANO_AUSENTE, registro["motivos_exclusao"])

    def test_ano_ausente_nunca_vira_2000(self):
        cab = ler_cabecalho("DECRETO Nº 63.689")
        self.assertIsNone(cab.ano)
        self.assertIsNone(chave_canonica("decreto", "63689", cab.ano))

    def test_lei_isolada_e_artigo_nao_sao_cabecalhos_reconheciveis(self):
        for texto in ("LEI", "Artigo 5º", "", None):
            with self.subTest(texto=texto):
                self.assertEqual(ler_cabecalho(texto).status, STATUS_NAO_RECONHECIVEL)

    def test_numero_com_e_sem_separador_de_milhar_produz_o_mesmo_numero(self):
        self.assertEqual(ler_cabecalho("LEI Nº 10.261, DE 1968").numero, ler_cabecalho("LEI Nº 10261, DE 1968").numero)
        self.assertEqual(ler_cabecalho("LEI Nº 10.261, DE 1968").numero, "10261")

    def test_zeros_a_esquerda_nao_significativos_saem_da_chave(self):
        self.assertEqual(ler_cabecalho("RESOLUÇÃO Nº 09, DE 1982").numero, "9")

    def test_ano_de_barra_tem_precedencia_sobre_qualquer_outro_ano(self):
        cab = ler_cabecalho("INSTRUÇÃO NORMATIVA Nº 5/2010, DE 1999")
        self.assertEqual((cab.numero, cab.ano), ("5", 2010))

    def test_tres_primeiras_linhas_nao_vazias_sao_a_janela(self):
        dentro = "\n\nSumário\nLEI Nº 4, DE 1990"  # terceira linha não vazia
        fora = "Sumário\nApresentação\nNota\nLEI Nº 4, DE 1990"  # quarta linha não vazia
        self.assertEqual(ler_cabecalho(dentro).status, STATUS_COMPLETO)
        self.assertEqual(ler_cabecalho(fora).status, STATUS_NAO_RECONHECIVEL)

    def test_quinhentos_caracteres_limitam_a_janela_em_linha_longa(self):
        self.assertEqual(ler_cabecalho("LEI Nº 4, DE 1990 " + "x" * 600).status, STATUS_COMPLETO)
        self.assertEqual(ler_cabecalho("x" * 600 + " LEI Nº 4, DE 1990").status, STATUS_NAO_RECONHECIVEL)

    def test_graus_e_ordinal_sao_aceitos_como_marcador_de_numero(self):
        self.assertEqual(ler_cabecalho("LEI N° 10261 DE 1968").numero, "10261")
        self.assertEqual(ler_cabecalho("LEI N.º 7, DE 1990").numero, "7")


    def test_citacao_no_meio_da_linha_nao_vira_identidade(self):
        # B2 (defeito b, regras.md §4): a forma vale só no início da linha, nunca dentro de uma citação.
        for texto in ("Regulamenta a Lei nº 8.666, de 1993", "Artigo 5º da Lei 10.261, de 1968"):
            with self.subTest(texto=texto):
                cab = ler_cabecalho(texto)
                self.assertEqual((cab.status, cab.tipo, cab.numero, cab.ano), (STATUS_NAO_RECONHECIVEL, None, None, None))

    def test_citacao_numa_linha_posterior_nao_vira_identidade_da_norma_citante(self):
        cab = ler_cabecalho("Portaria UNESP-5, de 2 de maio de 1990\nDispõe sobre o art. 3 da Lei nº 8.666, de 1993")
        self.assertEqual(cab.status, STATUS_NAO_RECONHECIVEL)
        self.assertIsNone(cab.tipo)
        self.assertIsNone(cab.numero)

    def test_cabecalho_na_linha_seguinte_a_um_preambulo_e_reconhecido(self):
        cab = ler_cabecalho("Considerando a Lei nº 10.261, de 1968, resolve:\nRESOLUÇÃO Nº 9, DE 1982")
        self.assertEqual((cab.status, cab.tipo, cab.numero, cab.ano), (STATUS_COMPLETO, "resolucao", "9", 1982))

    def test_token_universidade_estadual_paulista_e_registrado_e_fica_fora_da_chave(self):
        por_extenso = ler_cabecalho("RESOLUÇÃO UNIVERSIDADE ESTADUAL PAULISTA Nº 9, DE 1982")
        self.assertEqual(por_extenso.orgao_token, "universidade estadual paulista")
        self.assertEqual(chave_canonica(por_extenso.tipo, por_extenso.numero, por_extenso.ano), ("resolucao", "9", 1982))

    def test_janela_nunca_passa_de_quinhentos_caracteres(self):
        # N8: linhas vazias não podem empurrar o cabeçalho para além do limite de caracteres.
        self.assertEqual(ler_cabecalho("\n" * 600 + "LEI Nº 4, DE 1990").status, STATUS_NAO_RECONHECIVEL)
        self.assertEqual(ler_cabecalho("\n" * 100 + "LEI Nº 4, DE 1990").status, STATUS_COMPLETO)
        self.assertLessEqual(len(janela_do_cabecalho("\n" * 600 + "LEI Nº 4, DE 1990")), 500)

class ClassificacaoDeIdTest(unittest.TestCase):
    def test_classes_de_identificador(self):
        self.assertEqual(classificar_id("5"), "numerico")
        self.assertEqual(classificar_id("not-1"), "not-")
        self.assertEqual(classificar_id("pag-2"), "pag-")
        self.assertEqual(classificar_id("grad-3"), "grad-")
        self.assertEqual(classificar_id("5/2010"), "nao_canonico")

    def test_data_so_fornece_ano_de_corroboracao(self):
        self.assertEqual(ano_da_data("1968-03-01"), 1968)
        self.assertEqual(ano_da_data(datetime(1990, 1, 2)), 1990)
        self.assertIsNone(ano_da_data(None))


class AuditoriaDeNormasTest(unittest.TestCase):
    def test_norma_com_identidade_e_texto_validos_entra_no_u_corpus(self):
        registro, resultado = auditar_uma()
        self.assertTrue(registro["no_u_corpus"])
        self.assertEqual(resultado.u_corpus, ("9001",))
        self.assertEqual((registro["tipo"], registro["numero"], registro["ano"]), ("lei", "1", 1990))

    def test_texto_vazio_e_excluido_com_motivo(self):
        # Sem texto em nenhum campo: o chunk 0 também fica vazio, então a identidade também está ausente.
        registro = auditar_normas([norma_vazia("9001")]).registros[0]
        self.assertIn(MOTIVO_TEXTO_VAZIO, registro["motivos_exclusao"])
        self.assertIn(MOTIVO_IDENTIDADE_AUSENTE, registro["motivos_exclusao"])
        self.assertFalse(registro["no_u_corpus"])

    def test_texto_igual_a_ementa_e_excluido_apos_remover_espacos_das_extremidades(self):
        registro, _ = auditar_uma(full_text="  ementa sintetica  ", ementa="ementa sintetica", corpo="")
        self.assertIn(MOTIVO_TEXTO_IGUAL_EMENTA, registro["motivos_exclusao"])

    def test_texto_duplicado_e_mantido_e_registrado(self):
        resultado = auditar_normas([
            norma("9001", "LEI Nº 1, DE 1990", full_text="texto repetido integral"),
            norma("9002", "LEI Nº 2, DE 1990", full_text="texto repetido integral"),
        ])
        self.assertEqual(set(resultado.u_corpus), {"9001", "9002"})
        for registro in resultado.registros:
            self.assertIn(CONDICAO_TEXTO_DUPLICADO, registro["condicoes"])

    def test_identidade_ausente_quando_cabecalho_nao_e_reconhecivel(self):
        registro, _ = auditar_uma(cabecalho="Artigo 5º dispõe sobre o regimento")
        self.assertIn(MOTIVO_IDENTIDADE_AUSENTE, registro["motivos_exclusao"])
        self.assertEqual(registro["status_cabecalho"], STATUS_NAO_RECONHECIVEL)

    def test_identidade_ausente_quando_nao_ha_chunk_zero(self):
        norma_sem_chunk0 = {"id_norma": "9001", "data": None, "ementa": "e", "full_text": "corpo", "chunks": []}
        resultado = auditar_normas([norma_sem_chunk0])
        self.assertIn(MOTIVO_IDENTIDADE_AUSENTE, resultado.registros[0]["motivos_exclusao"])
        self.assertEqual(resultado.registros[0]["status_cabecalho"], "chunk0_ausente")

    def test_ano_ausente_e_excluido_com_motivo_proprio(self):
        registro, _ = auditar_uma(cabecalho="LEI Nº 10.261")
        self.assertIn(MOTIVO_ANO_AUSENTE, registro["motivos_exclusao"])
        self.assertNotIn(MOTIVO_IDENTIDADE_AUSENTE, registro["motivos_exclusao"])

    def test_identidade_duplicada_exclui_os_envolvidos_e_registra_a_colisao(self):
        resultado = auditar_normas([
            norma("9001", "LEI Nº 1, DE 1990", corpo="primeiro texto"),
            norma("9002", "LEI Nº 1, DE 1990", corpo="segundo texto"),
            norma("9003", "LEI Nº 2, DE 1990", corpo="terceiro texto"),
        ])
        self.assertEqual(resultado.colisoes, ({"chave": ["lei", "1", 1990], "ids": ["9001", "9002"]},))
        self.assertEqual(resultado.u_corpus, ("9003",))
        for registro in resultado.registros[:2]:
            self.assertIn(MOTIVO_IDENTIDADE_DUPLICADA, registro["motivos_exclusao"])

    def test_identificador_nao_canonico_e_excluido(self):
        resultado = auditar_normas([norma("5/2010", "LEI Nº 5, DE 2010")])
        self.assertIn(MOTIVO_ID_NAO_CANONICO, resultado.registros[0]["motivos_exclusao"])

    def test_noticia_e_pagina_sao_excluidas_e_nao_entram_no_indice(self):
        resultado = auditar_normas([
            norma("9001", "LEI Nº 1, DE 1990"),
            norma("not-1", "LEI Nº 2, DE 1990"),
            norma("pag-2", "LEI Nº 3, DE 1990"),
            norma("grad-3", "LEI Nº 4, DE 1990"),
        ])
        self.assertEqual(resultado.u_corpus, ("9001",))
        self.assertEqual(resultado.composicao_prefixo, {"numerico": 1, "not-": 1, "pag-": 1, "grad-": 1, "nao_canonico": 0})
        indexados = {i for ids in resultado.indice.values() for i in ids}
        self.assertEqual(indexados, {"9001"})
        self.assertEqual(resultado.populacao_indice, 1)

    def test_id_numerico_curto_com_data_nula_so_tem_chave_pelo_cabecalho(self):
        resultado = auditar_normas([norma("5", "LEI Nº 5, DE 1990", data=None)])
        registro = resultado.registros[0]
        self.assertIn(CONDICAO_ID_CURTO_DATA_NULA, registro["condicoes"])
        self.assertEqual(resultado.indice, {("lei", "5", 1990): ("5",)})
        self.assertIsNone(chave_canonica("lei", "5", None))  # "Lei 5" sem ano não resolve para o id 5
        self.assertTrue(registro["no_u_corpus"])

    def test_divergencia_entre_data_e_cabecalho_e_registrada_sem_alterar_a_identidade(self):
        registro, _ = auditar_uma(cabecalho="LEI Nº 1, DE 1990", data="1991-02-03")
        self.assertIn(CONDICAO_DATA_DIVERGE, registro["condicoes"])
        self.assertEqual(registro["ano"], 1990)

    def test_orgao_token_e_contado_como_condicao(self):
        registro, _ = auditar_uma(cabecalho="RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982", data=None)
        self.assertIn(CONDICAO_ORGAO_TOKEN, registro["condicoes"])
        self.assertEqual(registro["orgao_token"], "unesp")

    def test_split_texto_e_convertido_e_o_chunk_zero_e_reconhecido(self):
        registro, _ = auditar_uma(split0="0")
        self.assertEqual(registro["status_cabecalho"], STATUS_COMPLETO)

    def test_motivos_acumulados_sao_contados_por_motivo(self):
        resultado = auditar_normas([
            norma("9001", "LEI Nº 10.261"),                       # ano ausente
            norma("9002", "Artigo 5º"),                           # identidade ausente
            norma_vazia("pag-9"),  # prefixo + texto vazio
        ])
        self.assertEqual(resultado.exclusoes_por_motivo[MOTIVO_ANO_AUSENTE], 1)
        # identidade ausente: 9002 (cabeçalho não reconhecível) e pag-9 (chunk 0 vazio)
        self.assertEqual(resultado.exclusoes_por_motivo[MOTIVO_IDENTIDADE_AUSENTE], 2)
        self.assertEqual(resultado.exclusoes_por_motivo[MOTIVO_TEXTO_VAZIO], 1)
        self.assertEqual(resultado.exclusoes_por_motivo[MOTIVO_PREFIXO_PAG], 1)
        self.assertEqual(resultado.u_corpus, ())

    def test_contagens_fecham_com_o_total_e_a_verificacao_e_registrada(self):
        resultado = auditar_normas([
            norma("9001", "LEI Nº 1, DE 1990"),
            norma("9002", "LEI Nº 10.261"),
            norma("not-7", "LEI Nº 7, DE 1990"),
            norma("5/2010", "INSTRUÇÃO NORMATIVA Nº 5/2010"),
        ])
        self.assertEqual(sum(resultado.composicao_prefixo.values()), len(resultado.registros))
        self.assertEqual(resultado.verificacoes, {
            "prefixos_fecham_com_total": True,
            "u_corpus_mais_excluidos_fecha_com_total": True,
        })

    def test_id_duplicado_viola_a_unicidade_do_contrato(self):
        with self.assertRaisesRegex(ValueError, "id_norma duplicado"):
            auditar_normas([norma("9001"), norma("9001", corpo="outro")])

    def test_ementa_ausente_e_registrada_como_condicao(self):
        registro, _ = auditar_uma(ementa=None)
        self.assertIn(CONDICAO_EMENTA_AUSENTE, registro["condicoes"])



class ChunkZeroEFechamentoTest(unittest.TestCase):
    def test_dois_chunks_com_split_zero_nao_dependem_da_ordem_de_entrada(self):
        # N7: o chunk 0 é escolhido por chave_ordem_chunk (índice do id), e não pela ordem da lista.
        chunk_0 = {"chunk_id": "9001-chunk-0000", "split": 0, "texto": "LEI Nº 1, DE 1990"}
        chunk_1 = {"chunk_id": "9001-chunk-0001", "split": 0, "texto": "LEI Nº 2, DE 1991"}
        for chunks in ([chunk_1, chunk_0], [chunk_0, chunk_1]):
            with self.subTest(ordem=[c["chunk_id"] for c in chunks]):
                norma_dupla = {"id_norma": "9001", "data": "1990-05-01", "ementa": "e",
                               "full_text": "texto da norma 9001", "chunks": chunks}
                registro = auditar_normas([norma_dupla]).registros[0]
                self.assertEqual((registro["numero"], registro["ano"]), ("1", 1990))

    def test_indice_e_montado_antes_do_filtro_de_texto(self):
        # N6 (regras.md §4, :105): texto igual à ementa tira a norma do U_corpus, mas ela continua no índice,
        # e por isso a colisão de identidade continua sendo detectada.
        resultado = auditar_normas([
            norma("9001", "LEI Nº 1, DE 1990", full_text="ementa sintetica", ementa="ementa sintetica", corpo=""),
            norma("9002", "LEI Nº 1, DE 1990", corpo="texto utilizavel"),
        ])
        por_id = {r["id_norma"]: r for r in resultado.registros}
        self.assertIn(MOTIVO_TEXTO_IGUAL_EMENTA, por_id["9001"]["motivos_exclusao"])
        self.assertEqual(resultado.indice[("lei", "1", 1990)], ("9001", "9002"))
        self.assertIn(MOTIVO_IDENTIDADE_DUPLICADA, por_id["9002"]["motivos_exclusao"])
        self.assertEqual(resultado.u_corpus, ())


class TotalDeEntradaDaAuditoriaTest(unittest.TestCase):
    """R3 do lote 3: o total de entrada (`len(normas)`, auditoria.py:220) é o número de normas recebidas, e não o de registros.

    O teste anterior comparava a soma por prefixo com `len(resultado.registros)`, que é a própria contagem. Aqui o
    total vem da entrada, e a composição, a verificação e o U_corpus mais os excluídos precisam fechar com ele.
    """

    def test_composicao_e_verificacoes_fecham_com_o_total_recebido_na_entrada(self):
        normas = [
            norma("9001", "LEI Nº 1, DE 1990"),
            norma("9002", "LEI Nº 10.261"),
            norma("not-7", "LEI Nº 7, DE 1990"),
            norma("5/2010", "INSTRUÇÃO NORMATIVA Nº 5/2010"),
            norma("pag-3", "LEI Nº 3, DE 1990"),
        ]
        total_entrada = len(normas)
        resultado = auditar_normas(normas)
        self.assertEqual(sum(resultado.composicao_prefixo.values()), total_entrada)
        self.assertEqual(len(resultado.registros), total_entrada)
        excluidos = sum(1 for registro in resultado.registros if registro["motivos_exclusao"])
        self.assertEqual(len(resultado.u_corpus) + excluidos, total_entrada)
        self.assertEqual(resultado.verificacoes, {
            "prefixos_fecham_com_total": True,
            "u_corpus_mais_excluidos_fecha_com_total": True,
        })

    def test_fechamento_falha_quando_o_total_de_entrada_nao_bate_com_a_composicao(self):
        resultado = auditar_normas([norma("9001", "LEI Nº 1, DE 1990"), norma("9002", "LEI Nº 2, DE 1990")])
        self.assertFalse(verificar_fechamento(3, resultado.composicao_prefixo, len(resultado.u_corpus), 0)["prefixos_fecham_com_total"])


class VerificacaoDeFechamentoTest(unittest.TestCase):
    """N5 (regras.md §15, :141): a soma precisa fechar com o total da entrada, não com a própria contagem."""

    def test_fecha_quando_as_contagens_batem_com_a_entrada(self):
        self.assertEqual(verificar_fechamento(3, {"numerico": 2, "not-": 1}, 2, 1), {
            "prefixos_fecham_com_total": True, "u_corpus_mais_excluidos_fecha_com_total": True})

    def test_nao_fecha_quando_a_composicao_perde_uma_norma(self):
        resultado = verificar_fechamento(3, {"numerico": 2}, 2, 1)
        self.assertFalse(resultado["prefixos_fecham_com_total"])
        self.assertTrue(resultado["u_corpus_mais_excluidos_fecha_com_total"])

    def test_nao_fecha_quando_u_corpus_mais_excluidos_nao_bate_com_a_entrada(self):
        resultado = verificar_fechamento(3, {"numerico": 3}, 2, 0)
        self.assertTrue(resultado["prefixos_fecham_com_total"])
        self.assertFalse(resultado["u_corpus_mais_excluidos_fecha_com_total"])

if __name__ == "__main__":
    unittest.main()
