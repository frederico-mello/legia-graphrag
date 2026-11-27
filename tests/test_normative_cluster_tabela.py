"""Tarefa 2.2: tabela de decisão, voz, cardinalidade, forma partida (B1), NV2, B2, C e K (regras.md, seção 3).

Cada linha da tabela de decisão tem seu oráculo literal aqui. `N` é a norma do texto e `C` a norma citada. O índice de
identidade usado nos oráculos tem as Leis 1/2000, 2/2000 e 3/2000, o Decreto 9/2001 e a Lei 10.261/1968. A Lei 2/1999 e a
Lei 1.234/1950 estão fora do corpus, e não resolvem. Os testes não fazem parte da execução empírica (nenhuma base).
"""

from __future__ import annotations

import unittest

from src.normative_cluster.janelas import Campo
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.tabela import (
    DESFECHO_ABSTENCAO,
    DESFECHO_PAR,
    DESFECHO_RECUSA,
    MOTIVO_AUTORRELACAO,
    MOTIVO_FORA_DA_TABELA,
    MOTIVO_FORMA_PARTIDA,
    MOTIVO_MULTIPLAS_REFERENCIAS,
    MOTIVO_REFERENCIA_NAO_RESOLVIDA,
    MOTIVO_SEM_REFERENCIA,
    MOTIVO_VOZ_AMBIGUA,
    MOTIVO_VOZ_NAO_COBERTA,
    RESOLUCAO_COLISAO,
    VOZ_AMBIGUA,
    VOZ_ATIVA,
    VOZ_NAO_COBERTA,
    VOZ_PASSIVA,
    avaliar_campo,
    decidir_tabela,
    perdida_por_delimitador,
)

LEXICO = carregar_lexico()
INDICE = {
    ("lei", "1", 2000): ("L1",),
    ("lei", "2", 2000): ("L2",),
    ("lei", "3", 2000): ("L3",),
    ("decreto", "9", 2001): ("D9",),
    ("lei", "10261", 1968): ("L10261",),
}
INDICE_COLISAO = {**INDICE, ("lei", "2", 2000): ("L2", "L2b")}


def entradas(texto, n_id, tipo="REVOGA", indice=INDICE):
    resultado = avaliar_campo(n_id, Campo("full_text", texto), indice, LEXICO)
    return [e for e in resultado.entradas if e.tipo == tipo]


def unica(texto, n_id, tipo="REVOGA", indice=INDICE):
    lista = entradas(texto, n_id, tipo, indice)
    assert len(lista) == 1, [(e.tipo, e.voz, e.motivo) for e in lista]
    return lista[0]


class LinhasDaTabelaTest(unittest.TestCase):
    """Uma asserção por linha da tabela de regras.md, seção 3, com o oráculo literal do texto."""

    # ---- voz ativa, origem O ----
    def test_ativa_sem_referencia(self):
        e = unica("Revoga o anexo desta Lei.", "L1")
        self.assertEqual((e.voz, e.desfecho, e.motivo, e.par), (VOZ_ATIVA, DESFECHO_ABSTENCAO, MOTIVO_SEM_REFERENCIA, None))

    def test_ativa_uma_resolvida_igual_a_norma_do_texto_e_autorrelacao(self):
        e = unica("Revoga a Lei 1/2000.", "L1")
        self.assertEqual((e.desfecho, e.motivo, e.par), (DESFECHO_ABSTENCAO, MOTIVO_AUTORRELACAO, None))

    def test_ativa_uma_resolvida_distinta_produz_par_N_C(self):
        e = unica("Revoga a Lei 2/2000.", "L1")
        self.assertEqual((e.voz, e.desfecho, e.motivo, e.par), (VOZ_ATIVA, DESFECHO_PAR, None, ("L1", "L2")))

    def test_ativa_uma_nao_resolvida_fora_do_corpus(self):
        e = unica("Revoga a Lei 2/1999.", "L1")
        self.assertEqual((e.desfecho, e.motivo, e.par), (DESFECHO_ABSTENCAO, MOTIVO_REFERENCIA_NAO_RESOLVIDA, None))

    def test_ativa_duas_ou_mais_distintas(self):
        for texto in ("Revoga a Lei 1/2000 e a Lei 2/2000.", "Revoga a Lei nº 1.234/1950 e altera a Lei nº 10.261/1968"):
            with self.subTest(texto=texto):
                e = unica(texto, "L3")
                self.assertEqual((e.desfecho, e.motivo), (DESFECHO_ABSTENCAO, MOTIVO_MULTIPLAS_REFERENCIAS))

    # ---- voz passiva, destino D ----
    def test_passiva_sem_referencia(self):
        e = unica("Fica revogada por determinação superior.", "L1")
        self.assertEqual((e.voz, e.desfecho, e.motivo), (VOZ_PASSIVA, DESFECHO_ABSTENCAO, MOTIVO_SEM_REFERENCIA))

    def test_passiva_uma_resolvida_igual_a_norma_do_texto_e_autorrelacao(self):
        e = unica("Fica revogada pela Lei 1/2000.", "L1")
        self.assertEqual((e.desfecho, e.motivo), (DESFECHO_ABSTENCAO, MOTIVO_AUTORRELACAO))

    def test_passiva_uma_resolvida_distinta_produz_par_C_N(self):
        e = unica("Fica revogada pela Lei 2/2000.", "L1")
        self.assertEqual((e.voz, e.desfecho, e.par), (VOZ_PASSIVA, DESFECHO_PAR, ("L2", "L1")))

    def test_passiva_uma_nao_resolvida(self):
        e = unica("Fica revogada pela Lei 2/1999.", "L1")
        self.assertEqual((e.desfecho, e.motivo), (DESFECHO_ABSTENCAO, MOTIVO_REFERENCIA_NAO_RESOLVIDA))

    def test_passiva_duas_ou_mais_distintas(self):
        e = unica("Fica revogada pela Lei 1/2000 e pela Lei 2/2000.", "L3")
        self.assertEqual((e.desfecho, e.motivo), (DESFECHO_ABSTENCAO, MOTIVO_MULTIPLAS_REFERENCIAS))

    # ---- voz ambígua ----
    def test_ambigua_sem_referencia(self):
        e = unica("Revoga o anexo, revogado pela norma competente.", "L1")
        self.assertEqual((e.voz, e.motivo), (VOZ_AMBIGUA, MOTIVO_VOZ_AMBIGUA))

    def test_ambigua_uma_resolvida_igual_a_norma_do_texto(self):
        e = unica("Revoga a Lei 1/2000, revogada pela Lei 1/2000.", "L1")
        self.assertEqual((e.voz, e.desfecho, e.motivo), (VOZ_AMBIGUA, DESFECHO_ABSTENCAO, MOTIVO_VOZ_AMBIGUA))

    def test_ambigua_uma_resolvida_distinta(self):
        e = unica("Revoga a Lei 2/2000, revogada pela Lei 2/2000.", "L1")
        self.assertEqual(e.motivo, MOTIVO_VOZ_AMBIGUA)

    def test_ambigua_uma_nao_resolvida(self):
        e = unica("Revoga a Lei 2/1999, revogada pela Lei 2/1999.", "L1")
        self.assertEqual(e.motivo, MOTIVO_VOZ_AMBIGUA)

    def test_ambigua_duas_ou_mais_distintas(self):
        e = unica("Revoga a Lei 2/2000, revogada pela Lei 3/2000.", "L1")
        self.assertEqual(e.motivo, MOTIVO_VOZ_AMBIGUA)

    # ---- voz não coberta ----
    def test_nao_coberta_sem_referencia_por_particípio_sem_por(self):
        e = unica("Revogado o art. 5 desta Lei.", "L1")
        self.assertEqual((e.voz, e.desfecho, e.motivo), (VOZ_NAO_COBERTA, DESFECHO_ABSTENCAO, MOTIVO_VOZ_NAO_COBERTA))

    def test_nao_coberta_reflexiva_uma_resolvida_igual(self):
        e = unica("Revoga-se a Lei 1/2000.", "L1")
        self.assertEqual((e.voz, e.motivo), (VOZ_NAO_COBERTA, MOTIVO_VOZ_NAO_COBERTA))

    def test_nao_coberta_reflexiva_uma_resolvida_distinta(self):
        e = unica("Revoga-se a Lei 2/2000.", "L1")
        self.assertEqual((e.voz, e.motivo), (VOZ_NAO_COBERTA, MOTIVO_VOZ_NAO_COBERTA))

    def test_nao_coberta_reflexiva_uma_nao_resolvida(self):
        e = unica("Revoga-se a Lei 2/1999.", "L1")
        self.assertEqual(e.motivo, MOTIVO_VOZ_NAO_COBERTA)

    def test_nao_coberta_reflexiva_duas_ou_mais(self):
        e = unica("Revoga-se a Lei 1/2000 e a Lei 2/2000.", "L3")
        self.assertEqual(e.motivo, MOTIVO_VOZ_NAO_COBERTA)

    # ---- linha padrão ----
    def test_linha_padrao_cobre_combinacao_nao_listada(self):
        self.assertEqual(decidir_tabela("", (), "L1"), (DESFECHO_ABSTENCAO, MOTIVO_FORA_DA_TABELA, None))
        self.assertEqual(decidir_tabela("outra", (), "L1"), (DESFECHO_ABSTENCAO, MOTIVO_FORA_DA_TABELA, None))


class CardinalidadeNaTabelaTest(unittest.TestCase):
    """O papel da norma do texto e o par saem da voz; a cardinalidade é a contagem de itens distintos."""

    def test_par_nao_depende_de_qual_norma_e_citada_na_ordem_do_texto(self):
        a = unica("Revoga a Lei 2/2000 e a Lei 2/2000.", "L1")
        self.assertEqual((a.desfecho, a.par), (DESFECHO_PAR, ("L1", "L2")), "repetição da mesma norma não duplica")

    def test_inverter_a_ordem_das_mencoes_nao_permite_escolher_uma(self):
        for texto in ("Revoga a Lei 1/2000 e a Lei 2/2000.", "Revoga a Lei 2/2000 e a Lei 1/2000."):
            with self.subTest(texto=texto):
                self.assertEqual(unica(texto, "L1").motivo, MOTIVO_MULTIPLAS_REFERENCIAS)

    def test_destino_conhecido_da_aresta_nao_desempata(self):
        self.assertEqual(unica("Revoga a Lei 2/2000 e a Lei 3/2000.", "L1").motivo, MOTIVO_MULTIPLAS_REFERENCIAS)

    def test_repeticao_da_mesma_norma_conta_uma_referencia(self):
        e = unica("Revoga a Lei 2/2000 e a Lei 2/2000.", "L1")
        self.assertEqual(len(e.itens), 1)
        self.assertEqual(e.desfecho, DESFECHO_PAR)

    def test_referencia_resolvida_e_nao_resolvida_nunca_sao_a_mesma(self):
        e = unica("Revoga a Lei 2 e a Lei 2/2000.", "L1")
        self.assertEqual(e.motivo, MOTIVO_MULTIPLAS_REFERENCIAS)
        self.assertEqual([i.resolucao for i in e.itens], ["sem_ano", "resolvida"])

    def test_multinorma_com_resolucao_numerada_recusa_revoga_e_altera(self):
        resultado = avaliar_campo("L1", Campo("full_text", "Revoga a Resolução nº 9/2024 e altera a Lei 2/2000."), INDICE, LEXICO)
        self.assertEqual(
            sorted((e.tipo, e.motivo) for e in resultado.entradas),
            [("ALTERA", MOTIVO_MULTIPLAS_REFERENCIAS), ("REVOGA", MOTIVO_MULTIPLAS_REFERENCIAS)],
        )

    def test_multinorma_de_lei_com_dois_tipos_de_verbo_recusa_cada_tipo(self):
        resultado = avaliar_campo("L1", Campo("full_text", "Revoga a Lei 2/2000 e altera a Lei 3/2000."), INDICE, LEXICO)
        self.assertEqual(
            sorted((e.tipo, e.motivo) for e in resultado.entradas),
            [("ALTERA", MOTIVO_MULTIPLAS_REFERENCIAS), ("REVOGA", MOTIVO_MULTIPLAS_REFERENCIAS)],
        )


class NV2EMultiplasReferenciasTest(unittest.TestCase):
    def test_designada_em_voz_ativa_e_passiva_produz_par_com_a_direcao_da_voz(self):
        self.assertEqual(unica("Revoga a Lei 2/2000.", "L1").par, ("L1", "L2"))
        self.assertEqual(unica("Fica revogada pela Lei 2/2000.", "L1").par, ("L2", "L1"))

    def test_mencao_coincidente_com_a_propria_norma_nao_escolhe_a_outra(self):
        self.assertEqual(unica("Revoga a Lei 1/2000 e a Lei 2/2000.", "L1").motivo, MOTIVO_MULTIPLAS_REFERENCIAS)


class FormaPartidaB1Test(unittest.TestCase):
    def test_oraculo_resolucao_com_n_ponto_recusa_e_conta_um_por_tipo(self):
        resultado = avaliar_campo("N", Campo("full_text", "Altera a Lei 2/2000 e revoga a Resolução n.º 9/2024."), INDICE, LEXICO)
        self.assertEqual(resultado.forma_partida, {"REVOGA": 1, "ALTERA": 1})
        self.assertTrue(all(e.desfecho == DESFECHO_RECUSA and e.par is None for e in resultado.entradas))
        self.assertTrue(all(e.motivo == MOTIVO_FORMA_PARTIDA for e in resultado.entradas))

    def test_oraculo_lei_com_n_ponto_recusa_e_k_do_revoga_e_um(self):
        campo = Campo("full_text", "Altera a Lei 2/2000 e revoga a Lei n. 10.261/1968.")
        resultado = avaliar_campo("N", campo, INDICE, LEXICO)
        self.assertEqual(resultado.forma_partida, {"REVOGA": 1, "ALTERA": 1})
        self.assertEqual(resultado.perdida_por_delimitador["REVOGA"], 1)

    def test_controle_com_no_e_recusado_pela_tabela_com_multiplas_e_forma_partida_zero(self):
        resultado = avaliar_campo("N", Campo("full_text", "Altera a Lei 2/2000 e revoga a Resolução nº 9/2024."), INDICE, LEXICO)
        self.assertEqual(resultado.forma_partida, {"REVOGA": 0, "ALTERA": 0})
        self.assertEqual({e.motivo for e in resultado.entradas}, {MOTIVO_MULTIPLAS_REFERENCIAS})

    def test_oraculo_do_primeiro_exemplo_k_do_revoga_e_zero(self):
        resultado = avaliar_campo("N", Campo("full_text", "Altera a Lei 2/2000 e revoga a Resolução n.º 9/2024."), INDICE, LEXICO)
        self.assertEqual(resultado.perdida_por_delimitador["REVOGA"], 0)

    def test_n_maiusculo_e_n_ponto_grau_recusam_do_mesmo_modo(self):
        for texto in ("Revoga a Lei N.º 1/2000.", "Revoga a Lei n.º 1/2000."):
            with self.subTest(texto=texto):
                self.assertEqual(unica(texto, "L3").motivo, MOTIVO_FORMA_PARTIDA)

    def test_janela_recusada_guarda_forma_partida_sem_par_mesmo_com_referencia_resolvida(self):
        e = unica("Revoga a Lei 2/2000 e a Lei n. 1/2000.", "L3")
        self.assertEqual((e.desfecho, e.motivo, e.par), (DESFECHO_RECUSA, MOTIVO_FORMA_PARTIDA, None))


class PassivaB2Test(unittest.TestCase):
    def test_passiva_declarada_com_fronteira_antes_do_participio(self):
        for texto in ("Revogado pela Lei 2/2000", "foi revogada pela Lei 2/2000"):
            with self.subTest(texto=texto):
                e = unica(texto, "L1")
                self.assertEqual((e.voz, e.par), (VOZ_PASSIVA, ("L2", "L1")))

    def test_revogado_por_decreto_produz_par_de_voz_passiva(self):
        e = unica("Revogado por Decreto 9/2001.", "L1")
        self.assertEqual((e.voz, e.par), (VOZ_PASSIVA, ("D9", "L1")))

    def test_irrevogada_pela_nao_casa_e_nao_cria_forma_candidata(self):
        self.assertEqual(entradas("irrevogada pela Lei 2/2000", "L1"), [])

    def test_revogada_pela_casa(self):
        self.assertEqual(unica("revogada pela Lei 2/2000", "L1").voz, VOZ_PASSIVA)

    def test_participio_com_prefixo_irrevogada_nao_casa_a_passiva_com_voz_ativa_presente(self):
        """M4 (review do lote 5): sem `\\b` antes do particípio, 'irrevogada pela' casaria 'revogada pela' e a janela
        viraria voz ambígua. Com `\\b`, a voz é ativa e o par é (L1, L2)."""
        e = unica("Revoga a Lei 2/2000, irrevogada pela mesma.", "L1")
        self.assertEqual((e.voz, e.desfecho, e.par), (VOZ_ATIVA, DESFECHO_PAR, ("L1", "L2")))


class ColisaoDaReferenciaB2Test(unittest.TestCase):
    """B2 (review do lote 5): referência cuja chave tem mais de um nó não escolhe identidade (`resolver_referencia`,
    RESOLUCAO_COLISAO), nas duas vozes. Escolher a primeira identidade é o que regras.md, seção 4, veda."""

    def test_referencia_em_colisao_e_recusada_nas_duas_vozes_sem_par(self):
        for texto, voz in (("Revoga a Lei 2/2000.", VOZ_ATIVA), ("Fica revogada pela Lei 2/2000.", VOZ_PASSIVA)):
            with self.subTest(texto=texto):
                e = unica(texto, "L1", indice=INDICE_COLISAO)
                self.assertEqual((e.voz, e.desfecho, e.par), (voz, DESFECHO_ABSTENCAO, None))
                self.assertEqual(e.motivo, MOTIVO_REFERENCIA_NAO_RESOLVIDA)
                self.assertEqual([i.resolucao for i in e.itens], [RESOLUCAO_COLISAO])
                self.assertEqual([i.id_destino for i in e.itens], [None])


class ArmadilhasDaFormaTest(unittest.TestCase):
    def test_revogacao_nao_gera_forma_candidata(self):
        self.assertEqual(entradas("Revogação da Lei 2/2000 pela Lei 3/2000", "L1"), [])

    def test_janela_sem_forma_candidata_nao_e_avaliada_pela_tabela(self):
        self.assertEqual(entradas("Regulamenta a Lei 2/2000.", "L1"), [])

    def test_verbo_so_de_busca_nao_produz_entrada_com_tipo(self):
        self.assertEqual(entradas("Regulamenta a Lei 2/2000.", "L1", tipo="REVOGA"), [])


class ConferenciaDaArestaTest(unittest.TestCase):
    """A aresta (O, D) é sustentada só pelo par (O, D) produzido na voz certa (regras.md, seção 3)."""

    def test_par_invertido_nao_sustenta_a_aresta_de_voz_ativa(self):
        self.assertNotEqual(unica("Revoga a Lei 2/2000.", "L2").par, ("L1", "L2"))

    def test_par_com_outro_destino_nao_sustenta_a_aresta(self):
        self.assertEqual(unica("Revoga a Lei 3/2000.", "L1").par, ("L1", "L3"))


class PerdidaPorDelimitadorKTest(unittest.TestCase):
    """K por campo e por tipo, calculado antes da recusa e da tabela, sem ser critério de aceitação."""

    def k(self, texto, tipo="REVOGA"):
        campo = Campo("full_text", texto)
        from src.normative_cluster.janelas import janelas_do_campo

        return perdida_por_delimitador(campo, janelas_do_campo(campo), tipo, LEXICO)

    def test_oraculos_de_k_para_revoga(self):
        self.assertEqual(self.k("Revoga\nLei 10.261/1968"), 1)
        self.assertEqual(self.k("Revoga a Lei\n10.261/1968"), 1)
        self.assertEqual(self.k("Revoga a Lei 1/2000."), 0)

    def test_k_nao_recupera_evidencia_nem_produz_par_nas_janelas_originais(self):
        for texto in ("Revoga\nLei 10.261/1968", "Revoga a Lei\n10.261/1968"):
            with self.subTest(texto=texto):
                self.assertEqual([e for e in entradas(texto, "L1") if e.par], [])

    def test_k_zero_sem_forma_do_tipo_no_campo(self):
        self.assertEqual(self.k("Altera a Lei 10.261/1968\nLei 2/2000."), 0)


class AlcanceDaJanelaTest(unittest.TestCase):
    """Alcance (regras.md, seção 5), decisão do coordenador no lote 5: `dispositivo_especifico` só por termo de
    dispositivo da lista fechada que precede a referência única; `parcial` e `integral` nunca são atribuídos."""

    def entrada_com_par(self, texto, n_id="L1"):
        entradas_par = [e for e in entradas(texto, n_id) if e.par is not None]
        self.assertEqual(len(entradas_par), 1, texto)
        return entradas_par[0]

    def alcance(self, texto, n_id="L1"):
        return self.entrada_com_par(texto, n_id).alcance

    def test_autorreferencia_na_voz_passiva_conta_como_dispositivo_da_norma_alvo(self):
        """M1 (review do lote 5, decisão do coordenador): em voz passiva a norma do texto é a alvo, então 'desta Lei'
        nomeia dispositivo dela e o alcance é dispositivo_especifico."""
        e = self.entrada_com_par("O artigo 5 desta Lei fica revogado pela Lei 2/2000.")
        self.assertEqual((e.voz, e.par, e.alcance), (VOZ_PASSIVA, ("L2", "L1"), "dispositivo_especifico"))

    def test_autorreferencia_na_voz_ativa_nao_conta_como_dispositivo_da_norma_alvo(self):
        """M1: na voz ativa a norma do texto é a origem; 'desta Lei' nomeia dispositivo dela, não da alvo."""
        e = self.entrada_com_par("O artigo 5 desta Lei revoga a Lei 2/2000.")
        self.assertEqual((e.voz, e.par, e.alcance), (VOZ_ATIVA, ("L1", "L2"), "nao_determinado"))

    def test_cada_termo_da_lista_fechada_gera_dispositivo_especifico(self):
        from src.normative_cluster.tabela import TERMOS_DISPOSITIVO

        for termo in TERMOS_DISPOSITIVO + ("§",):
            with self.subTest(termo=termo):
                self.assertEqual(self.alcance(f"Revoga o {termo} 5 da Lei 2/2000."), "dispositivo_especifico")

    def test_lista_de_termos_e_a_declarada_na_premissa(self):
        from src.normative_cluster.tabela import TERMOS_DISPOSITIVO

        self.assertEqual(
            TERMOS_DISPOSITIVO,
            ("artigo", "artigos", "art", "paragrafo", "paragrafos", "inciso", "incisos",
             "alinea", "alineas", "item", "itens", "dispositivo", "dispositivos"),
        )

    def test_paragrafo_com_acento_e_normalizado_para_o_termo(self):
        self.assertEqual(self.alcance("Revoga o parágrafo 1 da Lei 2/2000."), "dispositivo_especifico")

    def test_sem_termo_de_dispositivo_o_alcance_e_nao_determinado(self):
        self.assertEqual(self.alcance("Revoga a Lei 2/2000."), "nao_determinado")

    def test_termo_depois_da_referencia_nao_e_dispositivo_da_norma_alvo(self):
        self.assertEqual(self.alcance("Revoga a Lei 2/2000, artigo 3."), "nao_determinado")

    def test_autorreferencia_entre_o_termo_e_a_referencia_nao_da_alcance(self):
        self.assertEqual(self.alcance("Revoga o artigo 3 desta Lei e a Lei 2/2000."), "nao_determinado")

    def test_plural_de_dispositivo_gera_dispositivo_especifico(self):
        self.assertEqual(self.alcance("Revoga os artigos 5 e 6 da Lei 2/2000."), "dispositivo_especifico")

    def test_art_com_ponto_corta_a_janela_e_nao_ganha_par_nem_alcance(self):
        """Pedido do coordenador (lote 5): `art.` é ponto de abreviatura e corta a janela; sem exceção nova."""
        texto = "Revoga o art. 5º da Lei 2/2000."
        self.assertEqual([e for e in entradas(texto, "L1") if e.par is not None], [])
        janelas_revoga = [e for e in entradas(texto, "L1") if e.motivo == "sem_referencia"]
        self.assertEqual(len(janelas_revoga), 1)
        self.assertEqual(janelas_revoga[0].trecho, "Revoga o art.")

    def test_integral_e_parcial_nunca_sao_atribuidos_automaticamente(self):
        textos = (
            "Revoga a Lei 2/2000.", "Revoga o artigo 5 da Lei 2/2000.", "Revoga o inciso II da Lei 2/2000.",
            "Revoga o artigo 3 desta Lei e a Lei 2/2000.", "Fica revogada pela Lei 2/2000.",
        )
        for texto in textos:
            with self.subTest(texto=texto):
                for e in entradas(texto, "L1"):
                    self.assertNotIn(e.alcance, ("integral", "parcial"))


def par_unico(texto, n_id="L1"):
    """A única entrada com par da janela, para os oráculos de alcance das limitações."""
    entradas_par = [e for e in entradas(texto, n_id) if e.par is not None]
    assert len(entradas_par) == 1, texto
    return entradas_par[0]


class LimitacoesDeclaradasTest(unittest.TestCase):
    """Limitações registradas no review do lote 5 (sem heurística nova). Os testes fixam o comportamento atual, para
    que uma mudança futura seja deliberada, e nenhuma saída delas afirma revogação integral."""

    def test_M2_termo_de_dispositivo_de_outra_norma_no_texto_ainda_da_dispositivo_especifico(self):
        """M2: 'artigo 5 da Constituição' antes de 'revoga a Lei 2/2000' dá dispositivo_especifico, embora o artigo não
        seja da norma alvo. A regra só vê o termo que precede a referência; não há heurística de outra norma aqui."""
        e = par_unico("Com base no artigo 5 da Constituição, revoga a Lei 2/2000.")
        self.assertEqual((e.voz, e.par, e.alcance), (VOZ_ATIVA, ("L1", "L2"), "dispositivo_especifico"))

    def test_M3_forma_longa_com_ano_e_detector_contam_duas_referencias_e_recusa_conservadora(self):
        """M3: `Resolução nº 9/2024, de 30 de abril de 2024` tem a forma longa do extrator e a menção do detector (g)
        na mesma ocorrência. A cardinalidade conta as duas, e a tabela recusa com multiplas_referencias, perdendo um par
        possível. É recusa conservadora conhecida; a regra não muda."""
        e = unica("Revoga a Resolução nº 9/2024, de 30 de abril de 2024.", "L1")
        self.assertEqual((e.desfecho, e.motivo, e.par), (DESFECHO_ABSTENCAO, MOTIVO_MULTIPLAS_REFERENCIAS, None))
        self.assertEqual(sorted(i.origem for i in e.itens), ["mencao", "referencia"])


class ParFalsoDaFormaCurtaPorTest(unittest.TestCase):
    """Correção (o) e detector (p), regras.md §5: `por 10/12` não é Portaria 10/2012.

    Antes da correção, a forma curta `por` extraía `(portaria, "10", 2012)`, e com a Portaria 10/2012 no índice o texto
    formava um par falso. Depois da correção, a menção vira `mencao_por_curto_ambiguo`, não resolvida, e não há par.
    """

    INDICE_COM_PORTARIA = {**INDICE, ("portaria", "10", 2012): ("P10",)}

    def test_por_10_12_com_portaria_10_2012_no_indice_nao_forma_par(self):
        e = unica("Revoga o ato, por 10/12 meses.", "L1", indice=self.INDICE_COM_PORTARIA)
        self.assertEqual((e.desfecho, e.motivo, e.par), (DESFECHO_ABSTENCAO, MOTIVO_REFERENCIA_NAO_RESOLVIDA, None))
        self.assertEqual([i.origem for i in e.itens], ["mencao"])

    def test_por_10_12_sem_portaria_no_indice_tambem_nao_forma_par(self):
        e = unica("Revoga o ato, por 10/12 meses.", "L1")
        self.assertEqual((e.desfecho, e.motivo, e.par), (DESFECHO_ABSTENCAO, MOTIVO_REFERENCIA_NAO_RESOLVIDA, None))

    def test_portaria_por_extenso_com_o_mesmo_indice_continua_formando_par(self):
        e = unica("Revoga a Portaria 10/2012.", "L1", indice=self.INDICE_COM_PORTARIA)
        self.assertEqual((e.desfecho, e.par), (DESFECHO_PAR, ("L1", "P10")))


if __name__ == "__main__":
    unittest.main()
