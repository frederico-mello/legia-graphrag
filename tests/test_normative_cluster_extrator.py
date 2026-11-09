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


if __name__ == "__main__":
    unittest.main()
