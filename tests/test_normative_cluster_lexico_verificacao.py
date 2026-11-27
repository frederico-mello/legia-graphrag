"""Tarefa 2.5, etapa (ii) da cadeia de congelamento (regras.md §1 e §9): verificação do léxico.

O arquivo `lexico_busca.json` atual deve passar contra a seção 9 da v1 congelada. Os controles negativos
exigidos pela tarefa (lema faltando, lema extra, forma fora de ordem e tipo trocado) devem ser recusados,
junto com os casos de borda do critério (nulo como texto, subdivisão por voz, versao e data).
"""

from __future__ import annotations

import hashlib
import json
import unittest

from src.normative_cluster import congelamento as cg
from src.normative_cluster.lexico import ARQUIVO_LEXICO, LEXICO_SHA256
from src.normative_cluster.lexico_verificacao import (
    LexicoDivergente,
    TabelaSecao9Invalida,
    bloco_lexico,
    tabela_secao9,
    verificar_lexico,
)

REGRAS_MD = cg.ler_regras_v1().decode("utf-8")
BYTES_ATUAIS = ARQUIVO_LEXICO.read_bytes()


def _mutado(alteracao) -> bytes:
    """Carrega o arquivo atual, aplica a alteração (função sobre o dicionário) e serializa de novo."""
    dados = json.loads(BYTES_ATUAIS.decode("utf-8"))
    alteracao(dados)
    return json.dumps(dados, ensure_ascii=False, indent=2).encode("utf-8")


def _verbo(dados: dict, lema: str) -> dict:
    return next(v for v in dados["verbos"] if v["lema"] == lema)


class ArquivoAtualTest(unittest.TestCase):
    def test_arquivo_atual_passa_contra_a_secao_9_da_v1(self):
        relatorio = verificar_lexico(BYTES_ATUAIS, REGRAS_MD)
        self.assertEqual(relatorio.lemas, 8)
        self.assertEqual(relatorio.versao, 1)
        self.assertEqual(relatorio.data, "2026-11-09")

    def test_hash_do_arquivo_verificado_e_o_congelado_54941f(self):
        relatorio = verificar_lexico(BYTES_ATUAIS, REGRAS_MD)
        self.assertEqual(relatorio.sha256, "54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7")
        self.assertEqual(relatorio.sha256, LEXICO_SHA256)

    def test_tabela_da_secao_9_tem_lemas_tipos_e_formas_declarados(self):
        tabela = {v.lema: v for v in tabela_secao9(REGRAS_MD)}
        self.assertEqual(list(tabela), ["revoga", "deroga", "altera", "modifica", "substitui", "regulamenta", "acresce", "extingue"])
        self.assertEqual(tabela["revoga"].tipo, "REVOGA")
        self.assertEqual(tabela["altera"].tipo, "ALTERA")
        self.assertIsNone(tabela["regulamenta"].tipo)
        self.assertEqual(len(tabela["acresce"].formas), 12)

    def test_subdivisao_de_revoga_vem_da_secao_9(self):
        revoga = {v.lema: v for v in tabela_secao9(REGRAS_MD)}["revoga"]
        self.assertEqual(revoga.ativas, ("revoga", "revogam", "revogou", "revogaram", "revogando"))
        self.assertEqual(revoga.participios, ("revogado", "revogada", "revogados", "revogadas"))
        self.assertEqual(revoga.reflexivas, ("revoga-se", "revogam-se"))

    def test_bloco_do_manifesto_registra_hash_e_etapa(self):
        bloco = bloco_lexico(BYTES_ATUAIS, REGRAS_MD)
        self.assertEqual(bloco["etapa"], "(ii)")
        self.assertEqual(bloco["sha256"], LEXICO_SHA256)
        self.assertTrue(bloco["validado"])

    def test_versao_e_data_nao_entram_na_comparacao_de_conteudo(self):
        dados = _mutado(lambda d: d.update({"data": "2030-01-01", "versao": 7}))
        relatorio = verificar_lexico(dados, REGRAS_MD)
        self.assertEqual((relatorio.versao, relatorio.data), (7, "2030-01-01"))

    def test_serializacao_diferente_com_o_mesmo_conteudo_passa(self):
        dados = json.dumps(json.loads(BYTES_ATUAIS.decode("utf-8")), separators=(",", ":")).encode("utf-8")
        self.assertNotEqual(dados, BYTES_ATUAIS)
        self.assertEqual(verificar_lexico(dados, REGRAS_MD).lemas, 8)


class ControlesNegativosTest(unittest.TestCase):
    def assertDiverge(self, dados: bytes, trecho: str) -> LexicoDivergente:
        with self.assertRaises(LexicoDivergente) as contexto:
            verificar_lexico(dados, REGRAS_MD)
        self.assertTrue(any(trecho in d for d in contexto.exception.divergencias),
                        f"{trecho!r} não aparece em {contexto.exception.divergencias}")
        return contexto.exception

    def test_lema_faltando_e_recusado(self):
        def remover(d):
            d["verbos"] = [v for v in d["verbos"] if v["lema"] != "deroga"]
        self.assertDiverge(_mutado(remover), "lema ausente no arquivo: deroga")

    def test_lema_extra_e_recusado(self):
        def acrescentar(d):
            d["verbos"].append({"lema": "anula", "formas": ["anula"], "tipo_sugerido": None})
        self.assertDiverge(_mutado(acrescentar), "lema extra no arquivo, fora da seção 9: anula")

    def test_forma_fora_de_ordem_e_recusada(self):
        def trocar(d):
            formas = _verbo(d, "revoga")["formas"]
            formas[0], formas[1] = formas[1], formas[0]
        self.assertDiverge(_mutado(trocar), "revoga: formas diferem da seção 9 (conteúdo ou ordem)")

    def test_tipo_trocado_e_recusado(self):
        def trocar(d):
            _verbo(d, "revoga")["tipo_sugerido"] = "ALTERA"
        self.assertDiverge(_mutado(trocar), "revoga: tipo_sugerido esperado REVOGA, encontrado 'ALTERA'")

    def test_nulo_escrito_como_texto_e_recusado(self):
        def trocar(d):
            _verbo(d, "regulamenta")["tipo_sugerido"] = "nulo"
        self.assertDiverge(_mutado(trocar), "regulamenta: tipo_sugerido esperado null")

    def test_forma_movida_entre_listas_de_voz_e_recusada(self):
        def mover(d):
            v = _verbo(d, "revoga")
            v["reflexivas"].append(v["participios"].pop())
        self.assertDiverge(_mutado(mover), "revoga: subdivisão")

    def test_voz_em_lema_de_tipo_nulo_e_recusada(self):
        def acrescentar(d):
            _verbo(d, "extingue")["ativas"] = ["extingue"]
        self.assertDiverge(_mutado(acrescentar), "extingue: lema de tipo nulo não pode trazer subdivisão por voz")

    def test_versao_invalida_e_recusada(self):
        for valor in (0, "1", True, None):
            with self.subTest(valor=valor):
                self.assertDiverge(_mutado(lambda d, v=valor: d.update({"versao": v})), "versao deve ser inteiro positivo")

    def test_todas_as_divergencias_sao_reportadas(self):
        def varias(d):
            _verbo(d, "revoga")["tipo_sugerido"] = "ALTERA"
            d["verbos"] = [v for v in d["verbos"] if v["lema"] != "acresce"]
        erro = self.assertDiverge(_mutado(varias), "lema ausente no arquivo: acresce")
        self.assertGreaterEqual(len(erro.divergencias), 2)

    def test_arquivo_que_nao_e_json_e_recusado(self):
        with self.assertRaises(LexicoDivergente):
            verificar_lexico(b"{nao e json", REGRAS_MD)

    def test_bloco_do_manifesto_recusa_lexico_divergente(self):
        dados = _mutado(lambda d: _verbo(d, "altera").update({"tipo_sugerido": "REVOGA"}))
        with self.assertRaises(LexicoDivergente):
            cg.bloco_congelamento(lexico_bytes=dados)


class TabelaSecao9FalhaFechadaTest(unittest.TestCase):
    def test_secao_9_ausente_falha_fechado(self):
        semsecao = REGRAS_MD.replace("## 9. ", "## 9x ")
        with self.assertRaises(TabelaSecao9Invalida):
            tabela_secao9(semsecao)

    def test_soma_das_vozes_diferente_das_formas_falha_fechado(self):
        """L8-N3: na seção 9, a soma das listas de voz tem de ser igual a `formas` (multiconjunto).

        Dois casos da linha `ativas` de `revoga`: uma forma omitida e uma forma repetida. Nenhum outro controle
        pega isso antes: as três listas existem, cada forma de voz pertence à tabela e o lema é o mesmo.
        """
        trecho = "`revogam`, `revogou`, `revogaram`, `revogando`; `deroga`"
        omitida = REGRAS_MD.replace(trecho, "`revogam`, `revogou`, `revogaram`; `deroga`", 1)
        repetida = REGRAS_MD.replace(trecho, "`revogam`, `revogou`, `revogaram`, `revogando`, `revogando`; `deroga`", 1)
        for nome, marcado in (("forma omitida", omitida), ("forma repetida", repetida)):
            with self.subTest(caso=nome):
                self.assertNotEqual(marcado, REGRAS_MD, "a alteração não foi aplicada à seção 9")
                with self.assertRaises(TabelaSecao9Invalida) as contexto:
                    tabela_secao9(marcado)
                self.assertIn("soma das listas de voz", str(contexto.exception))

    def test_tipo_desconhecido_na_tabela_falha_fechado(self):
        inicio = REGRAS_MD.index("## 9. ")
        marcado = REGRAS_MD[:inicio] + REGRAS_MD[inicio:].replace("| `REVOGA` |", "| `ESTENDE` |", 1)
        with self.assertRaises(TabelaSecao9Invalida):
            tabela_secao9(marcado)


class EstruturaDoArquivoTest(unittest.TestCase):
    """Controles negativos da estrutura do arquivo (N3): cada checagem de `lexico_verificacao` precisa ser pega por teste."""

    def assertDiverge(self, dados: bytes, trecho: str) -> None:
        with self.assertRaises(LexicoDivergente) as contexto:
            verificar_lexico(dados, REGRAS_MD)
        self.assertTrue(any(trecho in d for d in contexto.exception.divergencias),
                        f"{trecho!r} não aparece em {contexto.exception.divergencias}")

    def test_topo_que_nao_e_objeto_com_as_tres_chaves_e_recusado(self):
        for bruto in (b"[]", b"5", b'"texto"', b"null", b'["versao", "data", "verbos"]'):
            with self.subTest(bruto=bruto):
                self.assertDiverge(bruto, "o arquivo deve ter exatamente as chaves versao, data e verbos")

    def test_chave_faltando_ou_extra_no_topo_e_recusada(self):
        def sem_data(d):
            del d["data"]
        def com_extra(d):
            d["extra"] = 1
        self.assertDiverge(_mutado(sem_data), "o arquivo deve ter exatamente as chaves versao, data e verbos")
        self.assertDiverge(_mutado(com_extra), "o arquivo deve ter exatamente as chaves versao, data e verbos")

    def test_verbos_que_nao_e_lista_e_recusado(self):
        self.assertDiverge(_mutado(lambda d: d.update({"verbos": "revoga"})), "verbos deve ser uma lista")

    def test_item_sem_lema_textual_e_recusado(self):
        def sem_lema(d):
            d["verbos"][0] = {"formas": ["x"], "tipo_sugerido": None}
        self.assertDiverge(_mutado(sem_lema), "verbo sem lema textual")

    def test_lema_repetido_e_recusado(self):
        def repetir(d):
            d["verbos"].append(dict(_verbo(d, "revoga")))
        self.assertDiverge(_mutado(repetir), "lema repetido no arquivo: revoga")

    def test_campo_extra_em_lema_de_tipo_nao_nulo_e_recusado(self):
        def extra(d):
            _verbo(d, "revoga")["extra"] = 1
        self.assertDiverge(_mutado(extra), "revoga: campos fora do esperado para o tipo: extra")

    def test_data_nao_textual_e_recusada(self):
        self.assertDiverge(_mutado(lambda d: d.update({"data": 20261109})), "data deve ser texto")


class HashDoArquivoNoBlocoTest(unittest.TestCase):
    """N2: conteúdo que confere com a seção 9, mas com sha256 diferente de LEXICO_SHA256, não entra no manifesto."""

    def test_conteudo_certo_com_hash_diferente_e_recusado_no_bloco(self):
        dados = json.dumps(json.loads(BYTES_ATUAIS.decode("utf-8")), separators=(",", ":")).encode("utf-8")
        self.assertNotEqual(hashlib.sha256(dados).hexdigest(), LEXICO_SHA256)
        self.assertEqual(verificar_lexico(dados, REGRAS_MD).lemas, 8)
        with self.assertRaises(LexicoDivergente) as contexto:
            bloco_lexico(dados, REGRAS_MD)
        self.assertIn("difere do léxico congelado", str(contexto.exception))
        self.assertIn(LEXICO_SHA256, str(contexto.exception))

    def test_bloco_do_congelamento_recusa_hash_diferente(self):
        dados = json.dumps(json.loads(BYTES_ATUAIS.decode("utf-8")), indent=4).encode("utf-8")
        with self.assertRaises(LexicoDivergente):
            cg.bloco_congelamento(lexico_bytes=dados)


if __name__ == "__main__":
    unittest.main()
