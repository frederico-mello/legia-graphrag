"""Tarefa 2.3 (parte [S]): extrator derivado, cópia isolada de `parse_citations` com as correções de regras.md §5.

Equivalência e divergência são comparadas com o legado por conjunto de chaves, e não pela ordem do parser
(regras.md §4, NV3). Nos controles, o legado é só oráculo de leitura: o pacote não o importa, e
`test_normative_cluster_seguranca` verifica isso por AST. Testes que dependem de janela, cardinalidade ou par
pertencem à tarefa 2.2 e não estão aqui. Os detectores de (g) a (k) pertencem à tarefa 2.4.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

from src.evaluation.metrics import parse_citations as parse_citations_legado
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.extrator import extrair
from src.normative_cluster.identidade import STATUS_COMPLETO, ler_cabecalho
from src.normative_cluster.texto import normalizar_texto

REPO = Path(__file__).resolve().parents[1]


def chaves_legado(texto):
    return {c.key() for c in parse_citations_legado(texto)}


def chaves_derivadas(texto):
    """Chaves das referências extraídas. Uma referência sem ano aparece como None e quebra a igualdade."""
    return {r.chave() for r in extrair(texto).referencias}


def norma(id_norma, cabecalho, *, data="1990-05-01"):
    """Norma sintética no formato do retrato: chunk 0 com o cabeçalho e chunk 1 com o corpo."""
    corpo = "texto sintetico do corpo da norma com termos de ensino e pesquisa"
    return {
        "id_norma": id_norma,
        "data": data,
        "ementa": "ementa sintetica",
        "full_text": f"{cabecalho}\n{corpo}",
        "chunks": [
            {"chunk_id": f"{id_norma}-chunk-0001", "split": 1, "texto": corpo},
            {"chunk_id": f"{id_norma}-chunk-0000", "split": 0, "texto": cabecalho},
        ],
    }


class EquivalenciaComLegadoTest(unittest.TestCase):
    CONTROLES = (
        "Res 9/2024",
        "Res 09/2024",
        "Portaria 50/2024",
        "Lei 10261/1968",
        "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982",
    )

    def test_controles_que_o_legado_resolve_dao_as_mesmas_chaves(self):
        for texto in self.CONTROLES:
            with self.subTest(texto=texto):
                self.assertEqual(chaves_derivadas(texto), chaves_legado(texto))

    def test_res_com_e_sem_zero_a_esquerda_convergem_na_mesma_chave(self):
        for texto in ("Res 9/2024", "Res 09/2024"):
            with self.subTest(texto=texto):
                self.assertEqual(chaves_derivadas(texto), {("resolucao", "9", 2024)})
                self.assertEqual(chaves_legado(texto), {("resolucao", "9", 2024)})

    def test_formas_sem_resolucao_no_legado_tambem_nao_resolvem_no_derivado(self):
        for texto in ("Instrução Normativa 5/2010", "Lei 1.234.567/2000"):
            with self.subTest(texto=texto):
                self.assertEqual(chaves_derivadas(texto), set())
                self.assertEqual(chaves_legado(texto), set())


class NumeroComESemSeparadorTest(unittest.TestCase):
    def test_com_e_sem_separador_de_milhar_casam_na_mesma_chave(self):
        for texto in ("Lei 10261/1968", "Lei 10.261/1968", "LEI Nº 10.261, DE 1968"):
            with self.subTest(texto=texto):
                self.assertEqual(chaves_derivadas(texto), {("lei", "10261", 1968)})

    def test_divergencia_esperada_no_legado_que_preserva_o_ponto(self):
        # Defeito (a) de regras.md §5: o legado mantém o ponto na chave, e o derivado não.
        self.assertEqual(chaves_legado("Lei 10.261/1968"), {("lei", "10.261", 1968)})
        self.assertEqual(chaves_legado("LEI Nº 10.261, DE 1968"), {("lei", "10.261", 1968)})

    def test_numero_com_dois_separadores_nao_chega_a_chave(self):
        self.assertEqual(extrair("Lei 1.234.567/2000").referencias, ())

    def test_lei_n_sem_simbolo_extrai_o_mesmo_numero_que_o_legado(self):
        # L5 (revisão do lote 4): `Lei n 10.261/1968`, sem º, o ou ponto. O legado mantém o ponto (defeito (a)).
        texto = "Lei n 10.261/1968"
        self.assertEqual(chaves_derivadas(texto), {("lei", "10261", 1968)})
        self.assertEqual(
            {(tipo, numero.replace(".", ""), ano) for tipo, numero, ano in chaves_legado(texto)},
            chaves_derivadas(texto),
        )


class AnoAusenteTest(unittest.TestCase):
    def test_lei_complementar_sem_ano_nao_vira_2000(self):
        # Defeito (c): o legado devolve (lei_complementar, 123, 2000); o derivado deixa a referência sem ano.
        self.assertEqual(chaves_legado("Lei Complementar 123"), {("lei_complementar", "123", 2000)})
        referencias = extrair("Lei Complementar 123").referencias
        self.assertEqual([(r.tipo, r.numero, r.ano, r.chave()) for r in referencias], [("lei_complementar", "123", None, None)])

    def test_numero_cru_sem_ano_nao_resolve_nem_casa_com_no_de_mesmo_id(self):
        # Defeito (e): "Lei 74" não liga a um nó de id "74". A referência fica sem chave, e a norma "74" sem
        # cabeçalho completo nunca entra no índice de identidade.
        self.assertIsNone(extrair("Lei 74").referencias[0].chave())
        resultado = auditar_normas([norma("74", "LEI 74", data=None)])
        self.assertNotIn("74", resultado.u_corpus)
        self.assertFalse(any(chave[1] == "74" for chave in resultado.indice))


class PadraoUnicoPorOcorrenciaTest(unittest.TestCase):
    def test_lei_complementar_com_ano_gera_uma_referencia_e_nao_duas(self):
        # O legado devolve (123, 2023) e (123, 2000) para o mesmo texto; o derivado gera uma só.
        self.assertEqual(
            chaves_legado("Lei Complementar nº 123/2023"),
            {("lei_complementar", "123", 2000), ("lei_complementar", "123", 2023)},
        )
        referencias = extrair("Lei Complementar nº 123/2023").referencias
        self.assertEqual([(r.tipo, r.numero, r.ano) for r in referencias], [("lei_complementar", "123", 2023)])

    def test_lei_complementar_com_de_ano_usa_o_ano_do_texto(self):
        referencias = extrair("Lei Complementar nº 123, de 2023").referencias
        self.assertEqual([r.chave() for r in referencias], [("lei_complementar", "123", 2023)])

    def test_mencoes_distintas_nao_se_fundem(self):
        # Uma referência sem ano e outra com ano são duas ocorrências distintas. A recusa por cardinalidade é da 2.2.
        referencias = extrair("Revoga a Lei 2 e a Lei 2/2000.").referencias
        self.assertEqual([(r.numero, r.ano) for r in referencias], [("2", None), ("2", 2000)])

    def test_ano_de_uma_ocorrencia_nao_e_atribuido_a_outra(self):
        # O `de AAAA` procurado depois de `Lei 2` não pode atravessar a próxima ocorrência de Lei.
        referencias = extrair("Revoga a Lei 2 e altera a Lei 3 de 2000.").referencias
        self.assertEqual([(r.numero, r.ano) for r in referencias], [("2", None), ("3", 2000)])

    def test_repeticao_da_mesma_norma_nao_duplica_a_referencia(self):
        referencias = extrair("Revoga a Lei 2/2000 e a Lei 2/2000").referencias
        self.assertEqual([r.chave() for r in referencias], [("lei", "2", 2000)])


class CabecalhoEIdentidadeTest(unittest.TestCase):
    def test_identidade_vem_do_cabecalho_e_nao_da_primeira_citacao(self):
        # Defeito (b): a primeira citação do chunk 0 (Lei 5/1999) não é a identidade da norma.
        chunk0 = "Altera a Lei 5/1999.\nRESOLUÇÃO UNESP Nº 9, DE 30 DE ABRIL DE 1982\nTexto sintético."
        cabecalho = ler_cabecalho(chunk0)
        self.assertEqual(cabecalho.status, STATUS_COMPLETO)
        self.assertEqual((cabecalho.tipo, cabecalho.numero, cabecalho.ano), ("resolucao", "9", 1982))
        self.assertEqual(extrair(chunk0).referencias[0].chave(), ("lei", "5", 1999))

    def test_cabecalho_nao_e_identidade_quando_a_forma_esta_no_meio_da_linha(self):
        cabecalho = ler_cabecalho("Regulamenta a Lei nº 8.666, de 1993.")
        self.assertNotEqual(cabecalho.status, STATUS_COMPLETO)


class ColisaoTest(unittest.TestCase):
    def test_identidade_duplicada_vira_candidata_ambigua_e_nao_escolhe_uma(self):
        # Defeito (d): a colisão não mantém a primeira identidade. As duas candidatas ficam no índice, sem escolha.
        resultado = auditar_normas([
            norma("9001", "LEI Nº 1, DE 1990"),
            norma("9002", "LEI Nº 1, DE 1990"),
            norma("9003", "LEI Nº 2, DE 1990"),
        ])
        chave = extrair("Revoga a Lei 1/1990.").referencias[0].chave()
        self.assertEqual(chave, ("lei", "1", 1990))
        self.assertEqual(resultado.indice[chave], ("9001", "9002"))
        self.assertEqual(resultado.colisoes, ({"chave": ["lei", "1", 1990], "ids": ["9001", "9002"]},))
        self.assertEqual(resultado.u_corpus, ("9003",))


class FormasNaoSuportadasTest(unittest.TestCase):
    def test_instrucao_normativa_fica_nao_resolvida_e_contada(self):
        texto = "Revoga a Instrução Normativa 5/2010."
        extracao = extrair(texto)
        self.assertEqual(extracao.referencias, ())
        self.assertEqual(
            [(m.contador, m.forma) for m in extracao.mencoes_nao_suportadas],
            [("mencao_instrucao_normativa", "instrucao normativa 5/2010")],
        )
        self.assertEqual(parse_citations_legado(texto), [])

    def test_instrucao_normativa_conta_ocorrencias_sem_criar_referencia(self):
        extracao = extrair("Instrução Normativa 5/2010 e Instrução Normativa 5/2010")
        self.assertEqual(extracao.referencias, ())
        self.assertEqual(len(extracao.mencoes_nao_suportadas), 2)

    def test_lei_com_dois_separadores_fica_fora_e_e_contada(self):
        extracao = extrair("Lei 1.234.567/2000")
        self.assertEqual(extracao.referencias, ())
        self.assertEqual(
            [(m.contador, m.forma) for m in extracao.mencoes_nao_suportadas],
            [("mencao_lei_dois_separadores", "lei 1.234.567/2000")],
        )
        self.assertEqual(parse_citations_legado("Lei 1.234.567/2000"), [])

    def test_lei_com_no_e_com_ponto_continuam_suportadas(self):
        for texto in ("Lei nº 10.261/1968", "Lei n. 10.261/1968"):
            with self.subTest(texto=texto):
                extracao = extrair(texto)
                self.assertEqual([r.chave() for r in extracao.referencias], [("lei", "10261", 1968)])
                self.assertEqual(extracao.mencoes_nao_suportadas, ())

    def test_lei_com_n_ordinal_e_grau_continuam_sem_resolucao(self):
        # Guarda: a Lei nova não pode resolver estas formas, que são da contagem de 2.4.
        for texto in ("Lei n.º 10.261/1968", "Lei n° 10.261/1968"):
            with self.subTest(texto=texto):
                self.assertEqual(extrair(texto).referencias, ())
                self.assertEqual(parse_citations_legado(texto), [])


class AnoNaoCruzaQuebraDeLinhaTest(unittest.TestCase):
    # O `.` do legado não atravessa quebra de linha, e a cópia não a colapsa em espaço.
    # Ano ausente continua ausente: o ano de outra linha não completa a referência.

    def test_ano_de_outra_linha_nao_completa_lei(self):
        for texto in (
            "Lei 2\nPublicada em 5 de março de 2000",
            "Lei 2\r\nPublicada em 5 de março de 2000",
            "Lei 2\rPublicada em 5 de março de 2000",
        ):
            with self.subTest(texto=texto):
                referencias = extrair(texto).referencias
                self.assertEqual([(r.tipo, r.numero, r.ano) for r in referencias], [("lei", "2", None)])
                self.assertEqual([r.chave() for r in referencias], [None])

    def test_legado_nao_resolve_lei_com_quebra_antes_do_ano(self):
        self.assertEqual(chaves_legado("Lei 2\nPublicada em 5 de março de 2000"), set())

    def test_legado_cruza_retorno_de_carro_isolado_e_derivado_nao(self):
        # Divergência declarada: `\r` isolado é quebra (regras.md §3). O legado o atravessa e dá 2000.
        self.assertEqual(chaves_legado("Lei 2\rPublicada em 5 de março de 2000"), {("lei", "2", 2000)})
        self.assertEqual([r.chave() for r in extrair("Lei 2\rPublicada em 5 de março de 2000").referencias], [None])

    def test_resolucao_com_quebra_antes_do_de_nao_recebe_ano(self):
        self.assertEqual(chaves_legado("Resolução nº 9\nde 2000"), set())
        self.assertEqual(extrair("Resolução nº 9\nde 2000").referencias, ())

    def test_lei_complementar_sem_ano_nao_recebe_ano_de_outra_linha(self):
        # Legado: (lei_complementar, 123, 2000) por ano ausente (defeito (c)). Derivado: sem ano, nunca 2023.
        self.assertEqual(chaves_legado("Lei Complementar 123\ntexto de 2023"), {("lei_complementar", "123", 2000)})
        referencias = extrair("Lei Complementar 123\ntexto de 2023").referencias
        self.assertEqual([(r.tipo, r.numero, r.ano) for r in referencias], [("lei_complementar", "123", None)])

    def test_quebra_entre_de_e_o_ano_segue_o_legado(self):
        # Premissa: quebra dentro de `de AAAA` (texto corrido partido) segue o legado; a quebra antes do `de` não.
        self.assertEqual(chaves_legado("Lei 2 de\n2000"), {("lei", "2", 2000)})
        self.assertEqual(chaves_derivadas("Lei 2 de\n2000"), {("lei", "2", 2000)})

    def test_mesma_linha_continua_resolvendo_o_ano(self):
        self.assertEqual(chaves_derivadas("Lei 2 publicada em 5 de março de 2000"), {("lei", "2", 2000)})


class AnoDeOutraNormaTest(unittest.TestCase):
    # Na Lei, na Lei Complementar e nas formas longas, o `de AAAA` procurado depois do número não é atribuído quando
    # outra norma está no intervalo: a referência sai sem ano (regras.md §3 e §4). Ver B3, B5 e B6.

    def test_ano_de_decreto_nao_completa_lei(self):
        referencias = extrair("Revoga a Lei 2 e altera o Decreto 9 de 2000.").referencias
        self.assertEqual([(r.tipo, r.numero, r.ano) for r in referencias], [("lei", "2", None)])

    def test_ano_de_outra_norma_nao_completa_lei_complementar(self):
        referencias = extrair("Lei Complementar 123 e Portaria 7 de 2023").referencias
        self.assertEqual([(r.tipo, r.numero, r.ano) for r in referencias], [("lei_complementar", "123", None)])

    def test_ano_de_outra_norma_nao_completa_resolucao_portaria_nem_deliberacao(self):
        # B3 (revisão do lote 4): a menção não some quando outra norma está no intervalo, e os três casos dão duas
        # referências, como o legado. Divergência de ano (ciclo 3, B5): nos três, o legado dá à primeira menção o
        # `de 2000` de outra norma. O derivado a deixa sem ano, porque a abstenção é o desfecho de regras.md §3 e §4.
        # Por isso estes são os únicos subtestes de igualdade ao legado ajustados nesta correção.
        casos = (
            (
                "Revoga a Deliberação nº 3 e a Resolução nº 9, de 2000.",
                {("deliberacao", "3", None), ("resolucao", "9", 2000)},
                {("deliberacao", "3", 2000), ("resolucao", "9", 2000)},
            ),
            (
                "Revoga a Resolução nº 9 e a Portaria nº 7 de 2000.",
                {("resolucao", "9", None), ("portaria", "7", 2000)},
                {("resolucao", "9", 2000), ("portaria", "7", 2000)},
            ),
            (
                "Revoga a Resolução nº 9, da Lei 3, de 2000",
                {("resolucao", "9", None), ("lei", "3", 2000)},
                {("resolucao", "9", 2000), ("lei", "3", 2000)},
            ),
        )
        for texto, esperado, legado in casos:
            with self.subTest(texto=texto):
                referencias = extrair(texto).referencias
                self.assertEqual(len(referencias), 2)
                self.assertEqual({(r.tipo, r.numero, r.ano) for r in referencias}, esperado)
                self.assertEqual(chaves_legado(texto), legado)

    def test_cada_marcador_de_outra_norma_impede_o_ano_da_lei(self):
        # L4 (revisão do lote 4): cada marcador de _OUTRA_NORMA precisa parar o `de AAAA` que a Lei procura.
        for mencao in ("Resolução nº 9", "Res 9", "Deliberação nº 9", "Delib 9", "Instrução Normativa 9"):
            with self.subTest(mencao=mencao):
                referencias = extrair(f"Revoga a Lei 2 e a {mencao}, de 2000.").referencias
                self.assertEqual(
                    [(r.tipo, r.numero, r.ano) for r in referencias if r.tipo == "lei"], [("lei", "2", None)]
                )

    def test_ano_de_decreto_nao_completa_resolucao(self):
        # B5 (revisão do lote 4, ciclo 2): o `de 2000` é do Decreto 9. A Resolução nº 9 não tem ano nesta frase.
        for texto in (
            "Revoga a Resolução nº 9 e altera o Decreto 9 de 2000.",
            "Revoga a Resolução nº 9 e altera o Decreto 9 de 1999.",
        ):
            with self.subTest(texto=texto):
                referencias = extrair(texto).referencias
                self.assertEqual([(r.tipo, r.numero, r.ano) for r in referencias], [("resolucao", "9", None)])
                self.assertEqual([r.chave() for r in referencias], [None])

    def test_repeticao_do_mesmo_tipo_nao_consome_a_mencao_seguinte(self):
        # B6 (revisão do lote 4, ciclo 2): as duas Resoluções contam. A primeira não herda o ano da segunda.
        referencias = extrair("Revoga a Resolução nº 9 e a Resolução nº 10, de 2000.").referencias
        self.assertEqual([(r.numero, r.ano) for r in referencias], [("9", None), ("10", 2000)])

    def test_enumeracao_do_mesmo_tipo_conta_cada_numero(self):
        # B6: cada Portaria da enumeração é uma menção. Só a última recebe o `de 2000`.
        referencias = extrair("Revoga a Portaria nº 1, a Portaria nº 2 e a Portaria nº 3, de 2000.").referencias
        self.assertEqual([(r.numero, r.ano) for r in referencias], [("1", None), ("2", None), ("3", 2000)])

    def test_cada_marcador_de_outra_norma_impede_o_ano_da_resolucao(self):
        # Mesmo critério do teste de L4 para a Lei, agora na forma longa de Resolução.
        mencoes = ("Lei 3", "Decreto 9", "Res 9", "Portaria 7", "Deliberação nº 9", "Delib 9", "Instrução Normativa 9")
        for mencao in mencoes:
            with self.subTest(mencao=mencao):
                referencias = extrair(f"Revoga a Resolução nº 9 e a {mencao}, de 2000.").referencias
                self.assertEqual([(r.numero, r.ano) for r in referencias if r.tipo == "resolucao"], [("9", None)])

    def test_ano_proprio_da_resolucao_continua_resolvido(self):
        # Controle: sem outra norma no intervalo, o `de AAAA` é o da Resolução, como no legado.
        textos = ("Revoga a Resolução nº 9, de 2000.", "Revoga a Resolução nº 9, que dispõe sobre X, de 2000.")
        for texto in textos:
            with self.subTest(texto=texto):
                self.assertEqual([(r.numero, r.ano) for r in extrair(texto).referencias], [("9", 2000)])
                self.assertEqual(chaves_legado(texto), {("resolucao", "9", 2000)})


class NumeroComPontoTest(unittest.TestCase):
    # Divergências declaradas do número com ponto (formas curtas e pontos que não são milhar).

    def test_dois_separadores_em_forma_longa_nao_viram_chave(self):
        # Oráculo (l) de regras.md §5: o número aceita um separador de milhar. Em forma longa, `1.234.567` não vira
        # chave; o legado devolve `(resolucao, 1, 2000)`, que é o defeito que esta regra evita.
        self.assertEqual(extrair("Resolução nº 1.234.567, de 2000").referencias, ())
        self.assertEqual(chaves_legado("Resolução nº 1.234.567, de 2000"), {("resolucao", "1", 2000)})

    def test_milhar_nas_formas_curtas_converge_com_a_chave_canonica(self):
        # Legado: [] (não casa o ponto). Derivado: a regra de milhar de (a), como nas formas longas.
        for texto, tipo in (
            ("Res 1.234/2024", "resolucao"),
            ("Portaria 1.234/2024", "portaria"),
            ("Deliberação 1.234/2024", "deliberacao"),
        ):
            with self.subTest(texto=texto):
                self.assertEqual(chaves_legado(texto), set())
                self.assertEqual(chaves_derivadas(texto), {(tipo, "1234", 2024)})

    def test_ponto_que_nao_e_milhar_nao_vira_chave(self):
        # Legado: chave com ponto (`63.68`, `12.34`), o defeito (a). Derivado: não extrai e não cria chave.
        self.assertEqual(chaves_legado("Decreto 63.68/1990"), {("decreto", "63.68", 1990)})
        self.assertEqual(extrair("Decreto 63.68/1990").referencias, ())
        self.assertEqual(chaves_legado("Lei 12.34/2000"), {("lei", "12.34", 2000)})
        self.assertEqual(extrair("Lei 12.34/2000").referencias, ())


class OrdemEAnoDeDoisDigitosTest(unittest.TestCase):
    # Ordem do texto entre tipos diferentes e ano de dois dígitos (janela do legado).

    def test_referencias_saem_na_ordem_do_texto_entre_tipos_diferentes(self):
        # Sem a ordenação por posição, a Lei (avaliada antes) sairia primeiro.
        referencias = extrair("Portaria 50/2024 e Lei 2/2000").referencias
        self.assertEqual([r.tipo for r in referencias], ["portaria", "lei"])

    def test_ano_de_dois_digitos_usa_a_janela_do_legado(self):
        for texto, chave in (
            ("Res 9/24", ("resolucao", "9", 2024)),
            ("Lei 5/99", ("lei", "5", 1999)),
            ("Lei 1/90", ("lei", "1", 1990)),
        ):
            with self.subTest(texto=texto):
                self.assertEqual(chaves_derivadas(texto), {chave})
                self.assertEqual(chaves_legado(texto), {chave})


class DetectoresNoTextoNormalizadoDoCampoTest(unittest.TestCase):
    # B4 (revisão do lote 4): os detectores rodam sobre normalizar_texto do campo (regras.md §5), e não linha a linha.
    # Uma quebra entre as palavras da forma não pode tirar a menção da contagem.

    def test_instrucao_normativa_partida_por_quebra_de_linha_e_contada(self):
        for texto in (
            "Revoga a Instrução\nNormativa 5/2010.",
            "Revoga a Instrução\r\nNormativa 5/2010.",
            "Revoga a Instrução Normativa\n5/2010.",
        ):
            with self.subTest(texto=texto):
                mencoes = extrair(texto).mencoes_nao_suportadas
                self.assertEqual(
                    [(m.contador, m.forma) for m in mencoes],
                    [("mencao_instrucao_normativa", "instrucao normativa 5/2010")],
                )

    def test_posicao_da_mencao_indexa_o_texto_normalizado_do_campo(self):
        texto = "Revoga a Instrução\nNormativa 5/2010."
        mencao = extrair(texto).mencoes_nao_suportadas[0]
        self.assertEqual(normalizar_texto(texto)[mencao.posicao : mencao.posicao + len(mencao.forma)], mencao.forma)

    def test_lei_com_dois_separadores_partida_por_quebra_continua_contada(self):
        mencoes = extrair("Revoga a Lei\n1.234.567/2000.").mencoes_nao_suportadas
        self.assertEqual(
            [(m.contador, m.forma) for m in mencoes], [("mencao_lei_dois_separadores", "lei 1.234.567/2000")]
        )


class IsolamentoDaCopiaTest(unittest.TestCase):
    def test_importar_o_extrator_nao_carrega_modulo_fora_da_biblioteca_padrao(self):
        codigo = (
            "import sys\n"
            "antes = set(sys.modules)\n"
            "import src.normative_cluster.extrator\n"
            "novos = set(sys.modules) - antes\n"
            "externos = sorted(m for m in novos if m.split('.')[0] not in sys.stdlib_module_names"
            " and m != 'src' and not m.startswith('src.normative_cluster'))\n"
            "print('EXTERNOS=' + ','.join(externos))\n"
        )
        resultado = subprocess.run(
            [sys.executable, "-c", codigo], cwd=REPO, capture_output=True, text=True, timeout=120, check=False
        )
        linhas = [linha for linha in resultado.stdout.splitlines() if linha.startswith("EXTERNOS=")]
        self.assertEqual(len(linhas), 1, resultado.stderr)
        self.assertEqual(linhas[0], "EXTERNOS=", "importar o extrator carregou módulo fora da biblioteca padrão")


class FronteiraDePalavraEFormaCurtaPorTest(unittest.TestCase):
    """Correção (o), regras.md §5: fronteira à esquerda em todos os padrões de tipo, e Portaria só por extenso."""

    def test_tipo_dentro_de_palavra_nao_e_referencia(self):
        for texto in ("importaria 50/2024", "endres 9/2024", "predelib 12/2023", "subdecreto 9/2001"):
            with self.subTest(texto=texto):
                self.assertEqual(extrair(texto).referencias, ())

    def test_forma_curta_por_nao_e_referencia_de_portaria(self):
        for texto in ("Revoga o ato, por 10/12 meses.", "Por 50/24", "Por. 50/24", "Por UNESP 50/24", "Por nº 50, de 2024"):
            with self.subTest(texto=texto):
                self.assertEqual(extrair(texto).referencias, ())

    def test_portaria_por_extenso_continua_resolvendo(self):
        self.assertEqual([r.chave() for r in extrair("Revoga a Portaria 50/2024.").referencias], [("portaria", "50", 2024)])
        self.assertEqual([r.chave() for r in extrair("Portaria nº 50, de 2024").referencias], [("portaria", "50", 2024)])


if __name__ == "__main__":
    unittest.main()
