"""Tarefa 2.4 (F1), detector residual (n) de formas longas numeradas sem ano (regras.md, seção 5).

Cobre o detector residual (n) (`mencao_forma_longa_sem_ano`): o padrão e o filtro por ocorrência, a contagem por campo,
a cardinalidade F7(A) e K na janela, a limitação N1, o Oráculo de coordenadas B1 com a ligadura U+FB01, a captura de pares
e a fixture de reconhecimento sem ano. Os oráculos são os literais da seção 5 de `regras.md`; as fixtures são sintéticas
e o léxico é o congelado (sem regeneração). Não usa Neo4j, rede nem `.env`.
"""

from __future__ import annotations

import unittest

from dataclasses import replace

from src.normative_cluster.detectores import (
    CONTADOR_FORMA_LONGA_SEM_ANO,
    candidatos_forma_longa,
    remanescentes_forma_longa,
)
from src.normative_cluster.extrator import (
    Extracao,
    Referencia,
    extrair,
    formas_longas_sem_ano_da_janela,
    formas_longas_sem_ano_do_campo,
)
from src.normative_cluster.janelas import Campo
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.tabela import (
    DESFECHO_PAR,
    MOTIVO_MULTIPLAS_REFERENCIAS,
    MOTIVO_REFERENCIA_NAO_RESOLVIDA,
    avaliar_campo,
    decidir_tabela,
    itens_da_janela,
    VOZ_ATIVA,
)
from src.normative_cluster.pares import classificar_quadros, consolidar_pares, entradas_da_busca
from src.normative_cluster.texto import mapa_posicoes_nao_brancas, normalizar_texto

LEXICO = carregar_lexico()
# Índice de identidade sintético: as normas do corpus de teste e as referências completas que resolvem.
INDICE_F1 = {
    ("lei", "1", 2000): ("L1",),
    ("lei", "2", 2000): ("L2",),
    ("resolucao", "9", 2000): ("R9",),
    ("resolucao", "10", 2000): ("R10",),
    ("portaria", "1", 2000): ("P1",),
    ("portaria", "50", 2000): ("P50",),
    ("deliberacao", "12", 2000): ("D12",),
}


def entradas_da_janela(texto, n_id="L1", tipo=None):
    """Entradas da tabela de decisão do campo, por `(janela, tipo)`. `n_id` é a norma do texto (`N`)."""
    resultado = avaliar_campo(n_id, Campo("full_text", texto), INDICE_F1, LEXICO)
    return [e for e in resultado.entradas if tipo is None or e.tipo == tipo]


def residuais(texto):
    """Ocorrências residuais de (n) na contagem por campo: `(tipo, número, posição na cópia do campo)`."""
    return [(f.tipo, f.numero, f.posicao) for f in formas_longas_sem_ano_do_campo(texto)]


class CandidatosDoPadraoNTest(unittest.TestCase):
    """O padrão só casa tipo por extenso, com marcador opcional, sem órgão, sem qualificativo e sem barra."""

    def test_tipos_por_extenso_com_e_sem_marcador_contam_uma_vez_cada(self):
        for texto in (
            "Revoga a Resolução 9.",
            "Revoga a Resolução nº 9.",
            "Revoga a Resolução n.º 9.",
            "Revoga a Resolução n° 9.",
            "Revoga a Portaria no 50.",
            "Revoga a Deliberação nº 12.",
            "Revoga o Decreto 9.",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(len(residuais(texto)), 1)

    def test_numero_com_milhar_e_sem_prefixo_consumido(self):
        candidatos = candidatos_forma_longa(normalizar_texto("Revoga o Decreto nº 63.689, de 1990 e o Decreto 1.234.567."))
        self.assertEqual([c.numero for c in candidatos], ["63689", "1234567"])

    def test_numero_seguido_de_barra_nao_conta(self):
        for texto in (
            "Resolução nº 9/2024", "Portaria nº 50/2024", "Decreto nº 63.689/1990",
            "Res 9/2024", "Portaria 50/2024", "Decreto 9/2001",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(residuais(texto), [])

    def test_orgao_ou_qualificativo_interposto_nao_casa(self):
        for texto in ("Resolução UNESP nº 9.", "Resolução Conjunta nº 9.", "Resoluções nº 9."):
            with self.subTest(texto=texto):
                self.assertEqual(residuais(texto), [])

    def test_abreviatura_sem_tipo_por_extenso_nao_casa(self):
        self.assertEqual(residuais("Revoga a Res. 9."), [])
        self.assertEqual(residuais("Revoga a Port. 50."), [])

    def test_falsos_positivos_professores_e_por_n_nao_contam(self):
        for texto in (
            "Lei 2/2000, aplicada aos professores no 5º semestre",
            "Lei 2/2000 por n 3 votos",
            "professores no 5º semestre",
            "por n 3 votos",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(residuais(texto), [])

    def test_contador_do_detector_n_tem_o_nome_declarado(self):
        self.assertEqual(CONTADOR_FORMA_LONGA_SEM_ANO, "mencao_forma_longa_sem_ano")
        self.assertEqual(formas_longas_sem_ano_do_campo("Revoga a Resolução nº 9.")[0].contador, CONTADOR_FORMA_LONGA_SEM_ANO)


class ContagemPorCampoTest(unittest.TestCase):
    """Oráculos da seção 5: frequência residual após o filtro por ocorrência, no campo."""

    def test_controles_completos_de_resolucao_portaria_e_deliberacao_tem_frequencia_zero(self):
        for texto in (
            "Revoga a Resolução nº 9, de 2000.",
            "Revoga a Portaria nº 50, de 2000.",
            "Revoga a Deliberação nº 12, de 2000.",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(residuais(texto), [])

    def test_forma_longa_completa_repetida_mantem_frequencia_zero(self):
        self.assertEqual(residuais("Revoga a Resolução nº 9, de 2000 e a Resolução nº 9, de 2000."), [])

    def test_duas_mencoes_sem_ano_de_09_e_9_contam_frequencia_dois(self):
        residuos = residuais("Revoga a Resolução nº 09 e a Resolução 9.")
        self.assertEqual([(t, n) for t, n, _ in residuos], [("resolucao", "9"), ("resolucao", "9")])

    def test_mencao_isolada_sem_ano_conta_frequencia_um(self):
        self.assertEqual(residuais("Revoga a Resolução nº 9."), [("resolucao", "9", 9)])

    def test_ocorrencia_sem_ano_depois_de_completa_do_mesmo_numero_nao_e_descartada(self):
        # A completa é reconhecida pelo extrator e sai; a sem ano é outra ocorrência e permanece.
        self.assertEqual(residuais("Revoga a Resolução nº 9, de 2000 e a Resolução nº 9."), [("resolucao", "9", 37)])

    def test_ocorrencia_sem_ano_reconhecida_antes_da_completa_sai_pelo_filtro(self):
        # O extrator reconhece as duas (a primeira sem ano, por B5); nenhuma sobra para (n).
        self.assertEqual(residuais("Revoga a Resolução nº 9 e a Resolução nº 9, de 2000."), [])

    def test_controles_com_lf_e_crlf_seguem_o_mesmo_desfecho(self):
        for quebra in ("\n", "\r\n"):
            with self.subTest(quebra=quebra):
                texto = f"Observação.{quebra}{quebra}  Resolução nº 9, de 2000.{quebra}Resolução nº 9, de 2000."
                self.assertEqual(residuais(texto), [])

    def test_resolucao_sem_ano_depois_de_quebra_conta_no_campo_e_nao_tem_referencia(self):
        for quebra in ("\n", "\r\n"):
            with self.subTest(quebra=quebra):
                self.assertEqual(len(residuais(f"Resolução nº 9{quebra}de 2000.")), 1)

    def test_posicao_do_remanescente_e_a_da_copia_do_campo_e_nao_a_da_copia_por_linha(self):
        texto = "Observação.\r\n\r\n  Resolução nº 9, de 2000.\r\nResolução nº 9."
        # Cópia do campo: "observacao. resolucao no 9, de 2000. resolucao no 9." (a segunda começa em 37).
        self.assertEqual(residuais(texto), [("resolucao", "9", 37)])

    def test_frequencia_residual_zero_nas_formas_com_barra_no_campo(self):
        for texto in ("Resolução nº 9/2024", "Portaria nº 50/2024", "Decreto nº 63.689/1990", "Res 9/2024"):
            with self.subTest(texto=texto):
                self.assertEqual(residuais(texto), [])


class MapaDePosicoesTest(unittest.TestCase):
    """Mapa entre a cópia normalizada por linha e a do campo, por caracteres não brancos."""

    def test_mapa_traduz_o_inicio_da_segunda_ocorrencia_entre_linhas(self):
        from src.normative_cluster.extrator import _normalizar_por_linha

        texto = "Observação.\r\n\r\n  Resolução nº 9, de 2000.\r\nResolução nº 9."
        por_linha = _normalizar_por_linha(texto)
        do_campo = normalizar_texto(texto)
        mapa = mapa_posicoes_nao_brancas(por_linha, do_campo)
        self.assertEqual(por_linha.index("resolucao", 13), 13)
        self.assertEqual(por_linha.index("resolucao", 14), 38)
        self.assertEqual(mapa[38], 37)
        self.assertEqual(mapa[13], 12)

    def test_cadeias_com_quantidades_diferentes_nao_mapeiam(self):
        with self.assertRaises(ValueError):
            mapa_posicoes_nao_brancas("ab cd", "abc")


class FiltroPorOcorrenciaTest(unittest.TestCase):
    """O filtro descarta só a mesma ocorrência: tipo, número normalizado e início iguais."""

    def test_reconhecimento_com_ou_sem_ano_descarta_so_o_mesmo_inicio(self):
        candidatos = candidatos_forma_longa("resolucao no 9 e resolucao no 9")
        restantes = remanescentes_forma_longa(candidatos, [("resolucao", "9", 0)])
        self.assertEqual([c.posicao for c in restantes], [17])

    def test_reconhecimento_de_outro_tipo_ou_numero_nao_descarta(self):
        candidatos = candidatos_forma_longa("resolucao no 9")
        self.assertEqual(len(remanescentes_forma_longa(candidatos, [("portaria", "9", 0)])), 1)
        self.assertEqual(len(remanescentes_forma_longa(candidatos, [("resolucao", "10", 0)])), 1)


if __name__ == "__main__":
    unittest.main()


class CardinalidadeComFormaLongaSemAnoTest(unittest.TestCase):
    """F7(A) com o detector (n) na cardinalidade, sem alterar a tabela (regras.md, seção 3 e seção 5, F1)."""

    def test_forma_longa_sem_ano_com_lei_bloqueia_o_par_para_os_dois_tipos(self):
        texto = "Revoga a Resolução nº 9 e altera a Lei 2/2000."
        self.assertEqual(len(residuais(texto)), 1)  # frequência residual 1 em (n), declarada na seção 5
        for tipo in ("REVOGA", "ALTERA"):
            with self.subTest(tipo=tipo):
                (entrada,) = entradas_da_janela(texto, tipo=tipo)
                self.assertEqual((entrada.desfecho, entrada.motivo, entrada.par), ("abstencao", MOTIVO_MULTIPLAS_REFERENCIAS, None))
                self.assertEqual(len(entrada.itens), 2)

    def test_variantes_de_tipo_sem_ano_tem_frequencia_um_e_cardinalidade_dois(self):
        for texto in (
            "Revoga a Resolução 9 e altera a Lei 2/2000.",
            "Revoga a Portaria no 50 e altera a Lei 2/2000.",
            "Revoga a Deliberação nº 12 e altera a Lei 2/2000.",
            "Revoga o Decreto 9 e altera a Lei 2/2000.",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(len(residuais(texto)), 1)
                for entrada in entradas_da_janela(texto):
                    self.assertEqual((entrada.motivo, len(entrada.itens)), (MOTIVO_MULTIPLAS_REFERENCIAS, 2))

    def test_controle_sem_a_mencao_produz_linha_agregada_do_par_valido(self):
        entradas = entradas_da_janela("Revoga e altera a Lei 2/2000.")
        self.assertEqual({e.tipo for e in entradas}, {"REVOGA", "ALTERA"})
        for entrada in entradas:
            with self.subTest(tipo=entrada.tipo):
                self.assertEqual((entrada.desfecho, entrada.par, len(entrada.itens)), (DESFECHO_PAR, ("L1", "L2"), 1))
        self.assertEqual(residuais("Revoga e altera a Lei 2/2000."), [])

    def test_controles_completos_de_resolucao_portaria_e_deliberacao_produzem_par_unico(self):
        for texto, par in (
            ("Revoga a Resolução nº 9, de 2000.", ("L1", "R9")),
            ("Revoga a Portaria nº 50, de 2000.", ("L1", "P50")),
            ("Revoga a Deliberação nº 12, de 2000.", ("L1", "D12")),
        ):
            with self.subTest(texto=texto):
                (entrada,) = entradas_da_janela(texto, tipo="REVOGA")
                self.assertEqual((entrada.desfecho, entrada.par, len(entrada.itens)), (DESFECHO_PAR, par, 1))
                self.assertEqual(residuais(texto), [])

    def test_forma_longa_completa_repetida_nao_perde_o_par_por_dupla_contagem(self):
        texto = "Revoga a Resolução nº 9, de 2000 e a Resolução nº 9, de 2000."
        (entrada,) = entradas_da_janela(texto, tipo="REVOGA")
        self.assertEqual((entrada.desfecho, entrada.par, len(entrada.itens)), (DESFECHO_PAR, ("L1", "R9"), 1))
        self.assertEqual(residuais(texto), [])

    def test_duas_mencoes_sem_ano_de_09_e_9_contam_frequencia_dois_e_cardinalidade_um(self):
        texto = "Revoga a Resolução nº 09 e a Resolução 9."
        self.assertEqual(len(residuais(texto)), 2)
        (entrada,) = entradas_da_janela(texto, tipo="REVOGA")
        self.assertEqual((entrada.motivo, len(entrada.itens)), (MOTIVO_REFERENCIA_NAO_RESOLVIDA, 1))

    def test_mencao_isolada_sem_ano_permanece_nao_resolvida(self):
        (entrada,) = entradas_da_janela("Revoga a Resolução nº 9.", tipo="REVOGA")
        self.assertEqual((entrada.motivo, len(entrada.itens), entrada.itens[0].resolvida), (MOTIVO_REFERENCIA_NAO_RESOLVIDA, 1, False))

    def test_ocorrencia_sem_ano_seguida_de_completa_do_mesmo_numero_mantem_cardinalidade_dois(self):
        (entrada,) = entradas_da_janela("Revoga a Resolução nº 9, de 2000 e a Resolução nº 9.", tipo="REVOGA")
        self.assertEqual((entrada.motivo, len(entrada.itens)), (MOTIVO_MULTIPLAS_REFERENCIAS, 2))
        (entrada,) = entradas_da_janela("Revoga a Resolução nº 9 e a Resolução nº 9, de 2000.", tipo="REVOGA")
        self.assertEqual((entrada.motivo, len(entrada.itens)), (MOTIVO_MULTIPLAS_REFERENCIAS, 2))
        self.assertEqual(residuais("Revoga a Resolução nº 9 e a Resolução nº 9, de 2000."), [])

    def test_n1_enumeracao_produz_so_o_par_da_portaria_reconhecida(self):
        texto = "Revoga a Portaria nº 1, 2 e 3, de 2000."
        self.assertEqual([(r.tipo, r.numero, r.ano) for r in extrair(texto).referencias], [("portaria", "1", 2000)])
        self.assertEqual(residuais(texto), [])
        (entrada,) = entradas_da_janela(texto, tipo="REVOGA")
        self.assertEqual((entrada.desfecho, entrada.par, len(entrada.itens)), (DESFECHO_PAR, ("L1", "P1"), 1))

    def test_falsos_positivos_nao_alteram_o_par_da_lei(self):
        for texto in (
            "Revoga a Lei 2/2000, aplicada aos professores no 5º semestre.",
            "Revoga a Lei 2/2000 por n 3 votos.",
        ):
            with self.subTest(texto=texto):
                (entrada,) = entradas_da_janela(texto, tipo="REVOGA")
                self.assertEqual((entrada.par, len(entrada.itens)), (("L1", "L2"), 1))

    def test_quebra_de_linha_entre_numero_e_de_nao_produz_par(self):
        for quebra in ("\n", "\r\n"):
            with self.subTest(quebra=repr(quebra)):
                texto = f"Revoga a Resolução nº 9{quebra}de 2000."
                self.assertEqual(len(residuais(texto)), 1)
                for entrada in entradas_da_janela(texto, tipo="REVOGA"):
                    self.assertIsNone(entrada.par)

    def test_forma_com_barra_nao_entra_pelo_detector_n(self):
        texto = "Revoga a Resolução nº 9/2024 e altera a Lei 2/2000."
        self.assertEqual(residuais(texto), [])
        (entrada,) = entradas_da_janela(texto, tipo="REVOGA")
        self.assertEqual([i.origem for i in entrada.itens], ["referencia", "mencao"])


class ReconhecimentoSemAnoInjetadoTest(unittest.TestCase):
    """Fixture sintética de reconhecimento sem ano (regras.md, seção 5): o detector não conta a mesma ocorrência."""

    def setUp(self):
        self.texto = "Revoga a Resolução nº 9 e a Resolução nº 10, de 2000."
        copia = normalizar_texto(self.texto)
        self.posicao_9 = copia.find("resolucao no 9")
        self.posicao_10 = copia.find("resolucao no 10")
        # Reconhecimento injetado: a primeira ocorrência sem ano, e a segunda completa, ambas como o extrator as devolveria.
        ref_9 = Referencia("resolucao", "9", None, "resolucao no 9", self.posicao_9)
        ref_10 = Referencia("resolucao", "10", 2000, "resolucao no 10, de 2000", self.posicao_10)
        self.extracao = Extracao((ref_9, ref_10), (), (ref_9, ref_10))

    def test_filtro_descarta_as_duas_ocorrencias_reconhecidas(self):
        self.assertEqual(formas_longas_sem_ano_da_janela(self.texto, self.extracao), ())

    def test_filtro_nao_apaga_a_referencia_sem_ano_da_cardinalidade(self):
        itens = itens_da_janela(self.texto, INDICE_F1, self.extracao)
        self.assertEqual(sorted((i.origem, i.chave) for i in itens), [
            ("referencia", ("referencia", "resolucao", "10", 2000)),
            ("referencia", ("referencia", "resolucao", "9", None)),
        ])
        self.assertEqual(decidir_tabela(VOZ_ATIVA, itens, "L1")[1], MOTIVO_MULTIPLAS_REFERENCIAS)

    def test_sem_a_injecao_a_mesma_ocorrencia_seria_contada_de_novo(self):
        sem_injecao = replace(self.extracao, reconhecidas=(self.extracao.reconhecidas[1],))
        restantes = formas_longas_sem_ano_da_janela(self.texto, sem_injecao)
        self.assertEqual([(f.tipo, f.numero) for f in restantes], [("resolucao", "9")])


class LimitacoesDeclaradasDeNTest(unittest.TestCase):
    """Limitações da seção 5 (N1 e lacunas): documentadas por teste, sem expansão nem recusa nova."""

    def test_n1_enumeracao_nao_expande_2_e_3_nem_cria_recusa(self):
        texto = "Revoga a Portaria nº 1, 2 e 3, de 2000."
        refs = extrair(texto).referencias
        self.assertEqual([(r.tipo, r.numero, r.ano) for r in refs], [("portaria", "1", 2000)])
        self.assertEqual(residuais(texto), [])

    def test_deliberacao_com_barra_fica_fora_do_extrator_e_de_n(self):
        texto = "Revoga a Deliberação nº 12/2023."
        self.assertEqual(extrair(texto).referencias, ())
        self.assertEqual(residuais(texto), [])

    def test_abreviaturas_sem_ano_qualificativos_orgao_e_plural_ficam_fora_de_n(self):
        for texto in (
            "Revoga a Res. 9.",
            "Revoga a Port. 50.",
            "Revoga a Resolução Conjunta nº 9.",
            "Revoga a Resolução UNESP nº 9.",
            "Revoga as Resoluções nº 9 e 10.",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(residuais(texto), [])


class OraculoDeCoordenadasB1Test(unittest.TestCase):
    """Oráculo de coordenadas (B1, regras.md, seção 5), com a ligadura `ﬁ` (U+FB01) literal, não `fi` ASCII.

    A extração e a comparação de ocorrência usam a cópia normalizada por linha, em que `ﬁ` vira `fi` e o início do token
    de tipo passa de 20 (original) para 21. Um controle que misturasse os dois inícios produziria uma menção residual
    indevida; ele é exercitado aqui por reconhecimento injetado com início 20, sem depender de uma forma real.
    """

    LITERAL = "Revoga as ﬁchas e a Resolução nº 9, de 2000."
    ORIGEM_INICIO = 20
    NORMALIZADO_INICIO = 21

    def test_literal_tem_a_ligadura_e_os_comprimentos_declarados(self):
        self.assertIn("ﬁchas", self.LITERAL)
        self.assertEqual(len(self.LITERAL), 44)
        self.assertEqual(len(normalizar_texto(self.LITERAL)), 45)

    def test_inicio_do_token_de_tipo_e_20_no_original_e_21_na_copia_normalizada(self):
        self.assertEqual(self.LITERAL.index("Resolução"), self.ORIGEM_INICIO)
        self.assertEqual(normalizar_texto(self.LITERAL).index("resolucao"), self.NORMALIZADO_INICIO)

    def test_par_valido_com_frequencia_zero_cardinalidade_um_e_sem_motivo(self):
        self.assertEqual(residuais(self.LITERAL), [])
        (entrada,) = entradas_da_janela(self.LITERAL, tipo="REVOGA")
        self.assertEqual((entrada.desfecho, entrada.motivo, entrada.par), (DESFECHO_PAR, None, ("L1", "R9")))
        self.assertEqual(len(entrada.itens), 1)

    def test_controle_de_regressao_detecta_a_mistura_de_inicios(self):
        extracao = extrair(self.LITERAL)
        (ref,) = extracao.reconhecidas
        self.assertEqual(ref.posicao, self.NORMALIZADO_INICIO)
        misturado = replace(extracao, reconhecidas=(replace(ref, posicao=self.ORIGEM_INICIO),))
        restantes = formas_longas_sem_ano_da_janela(self.LITERAL, misturado)
        self.assertEqual([(f.tipo, f.numero, f.posicao) for f in restantes], [("resolucao", "9", self.NORMALIZADO_INICIO)])
        itens = itens_da_janela(self.LITERAL, INDICE_F1, misturado)
        self.assertEqual(len(itens), 2)
        self.assertEqual(decidir_tabela(VOZ_ATIVA, itens, "L1")[1], MOTIVO_MULTIPLAS_REFERENCIAS)

    def test_variante_ascii_elimina_o_deslocamento_e_por_isso_nao_testa_o_defeito(self):
        # Com `fi` ASCII, o original já tem 45 caracteres e início 21, iguais à cópia normalizada: não há mistura.
        ascii_ = self.LITERAL.replace("\ufb01", "fi")
        self.assertEqual((len(ascii_), ascii_.index("Resolução")), (45, self.NORMALIZADO_INICIO))
        self.assertEqual(normalizar_texto(ascii_).index("resolucao"), ascii_.index("Resolução"))


def capturas(texto_lei_1, extra=None):
    """Linhas consolidadas de pares para a norma 'L1' com o texto dada, no índice sintético de F1."""
    normas = [{"id_norma": "L1", "full_text": texto_lei_1, "chunks": []}]
    if extra:
        normas.extend(extra)
    registros = entradas_da_busca(normas, ["L1"] + [n["id_norma"] for n in (extra or [])], INDICE_F1, LEXICO)
    return registros, consolidar_pares(registros)


class CapturaComCardinalidadeResidualTest(unittest.TestCase):
    """Captura de pares (2.5, F1): a cardinalidade residual de (n) entra na tabela e nos quadros, sem alterá-la."""

    def test_forma_longa_sem_ano_com_lei_nao_entra_em_quadro_para_nenhum_tipo(self):
        registros, linhas = capturas("Revoga a Resolução nº 9 e altera a Lei 2/2000.")
        self.assertEqual(linhas, [])
        self.assertEqual({(r["tipo"], r["motivo"], r["cardinalidade"]) for r in registros},
                         {("REVOGA", "multiplas_referencias", 2), ("ALTERA", "multiplas_referencias", 2)})
        self.assertEqual(classificar_quadros(linhas, [("L1", "R9", "REVOGA")])["denominador_capturados"], 0)

    def test_controle_sem_a_mencao_produz_uma_linha_agregada_tipo_multiplo(self):
        _, linhas = capturas("Revoga e altera a Lei 2/2000.")
        self.assertEqual(len(linhas), 1)
        self.assertEqual((linhas[0]["par"], linhas[0]["tipos"], linhas[0]["tipo_multiplo"]),
                         (["L1", "L2"], ["ALTERA", "REVOGA"], True))
        quadros = classificar_quadros(linhas, [("L1", "L2", "REVOGA")])
        self.assertEqual(quadros["capturados"][0]["divergencia"], {"tipos_em_conflito": ["ALTERA", "REVOGA"]})

    def test_forma_longa_completa_repetida_em_outra_janela_conta_o_par_uma_vez(self):
        _, linhas = capturas("Revoga a Resolução nº 9, de 2000. Revoga a Resolução nº 9, de 2000.")
        self.assertEqual(len(linhas), 1)
        self.assertEqual((linhas[0]["par"], linhas[0]["tipos"], len(linhas[0]["janelas"])), (["L1", "R9"], ["REVOGA"], 2))

    def test_ocorrencia_sem_ano_distinta_nao_e_descartada_por_completa_do_mesmo_numero(self):
        registros, linhas = capturas("Revoga a Resolução nº 9, de 2000 e a Resolução nº 9.")
        self.assertEqual(linhas, [])
        (registro,) = [r for r in registros if r["tipo"] == "REVOGA"]
        self.assertEqual((registro["motivo"], registro["cardinalidade"]), ("multiplas_referencias", 2))

    def test_n1_captura_so_o_par_da_portaria_reconhecida(self):
        _, linhas = capturas("Revoga a Portaria nº 1, 2 e 3, de 2000.")
        self.assertEqual([(l["par"], l["tipos"]) for l in linhas], [(["L1", "P1"], ["REVOGA"])])

    def test_b1_captura_o_par_valido_com_a_ligadura(self):
        _, linhas = capturas("Revoga as \ufb01chas e a Resolução nº 9, de 2000.")
        self.assertEqual([(l["par"], l["tipos"]) for l in linhas], [(["L1", "R9"], ["REVOGA"])])

    def test_quadros_separam_capturado_e_nao_capturado_sem_contagem_dupla(self):
        _, linhas = capturas("Revoga a Resolução nº 9, de 2000. Revoga a Resolução nº 9, de 2000.")
        quadros = classificar_quadros(linhas, [("L1", "R9", "REVOGA")])
        self.assertEqual((quadros["denominador_capturados"], quadros["denominador_nao_capturados"]), (1, 0))
        self.assertEqual(quadros["capturados"][0]["arestas_sustentadas"], ["REVOGA"])


class FormaPartidaPreservadaComFormaLongaTest(unittest.TestCase):
    """A recusa prévia `forma_partida` (B1) e a segmentação continuam como estavam com (n) presente (2.2, F1)."""

    def test_recusa_forma_partida_permanece_com_mencao_de_forma_longa_no_campo(self):
        texto = "Altera a Lei 2/2000 e revoga a Resolução n.º 9."
        resultado = avaliar_campo("L1", Campo("full_text", texto), INDICE_F1, LEXICO)
        self.assertEqual(resultado.forma_partida, {"REVOGA": 1, "ALTERA": 1})
        for entrada in (e for e in resultado.entradas if e.tipo == "REVOGA"):
            self.assertEqual((entrada.motivo, entrada.par), ("forma_partida", None))
        # A contagem por campo independe da recusa por janela: `Resolução n.º 9` é candidata de (n) no campo inteiro.
        self.assertEqual(len(residuais(texto)), 1)


class FixtureDeReconhecimentoNaCapturaTest(unittest.TestCase):
    """A fixture sem ano da seção 5 na captura de pares (2.5): a ocorrência reconhecida não gera nova linha."""

    def test_resolucao_sem_ano_seguida_de_completa_nao_forma_par_nem_linha(self):
        normas = [{"id_norma": "L1", "full_text": "Revoga a Resolução nº 9 e a Resolução nº 10, de 2000.", "chunks": []}]
        registros = entradas_da_busca(normas, ["L1"], INDICE_F1, LEXICO)
        (registro,) = [r for r in registros if r["tipo"] == "REVOGA"]
        self.assertEqual((registro["motivo"], registro["cardinalidade"]), ("multiplas_referencias", 2))
        self.assertEqual(consolidar_pares(registros), [])
