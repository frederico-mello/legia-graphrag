"""Tarefa 0.2, etapa (i) da cadeia de congelamento (regras.md §1): v1 de regras.md e stopwords efetivas.

Os testes conferem os valores congelados contra o arquivo e a lista reais, provam que a validação falha
quando `regras.md` ou as stopwords divergem, e provam que a exportação grava o bloco no manifesto e
recusa a execução antes de reservar o diretório. Usa driver falso e retrato sintético.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from src.normative_cluster import congelamento as cg
from src.normative_cluster import stopwords
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from tests.normative_cluster_fakes import FakeDriver

AGORA = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
VERSOES_FIXAS = {"dependencias": [], "ausentes": []}


class ValoresCongeladosTest(unittest.TestCase):
    def test_regras_v1_do_repositorio_bate_com_o_congelado(self):
        dados = cg.ler_regras_v1()
        self.assertEqual(cg.validar_regras_v1(dados), cg.REGRAS_V1_SHA256)

    def test_stopwords_efetivas_batem_com_o_congelado(self):
        conteudo = stopwords.conteudo_stopwords_efetivas()
        self.assertEqual(cg.validar_stopwords_efetivas(conteudo), cg.STOPWORDS_EFETIVAS_SHA256)

    def test_quantidade_efetiva_e_189_e_sem_duplicatas(self):
        self.assertEqual(len(stopwords.STOPWORDS_EFETIVAS), cg.STOPWORDS_EFETIVAS_QUANTIDADE)
        self.assertEqual(len(set(stopwords.STOPWORDS_EFETIVAS)), cg.STOPWORDS_EFETIVAS_QUANTIDADE)

    def test_bloco_congelamento_registra_os_dois_hashes(self):
        bloco = cg.bloco_congelamento()
        self.assertEqual(bloco["regras"]["sha256"], cg.REGRAS_V1_SHA256)
        self.assertEqual(bloco["regras"]["versao"], "v1")
        self.assertEqual(bloco["regras"]["congelada_em_commit"], cg.COMMIT_CONGELAMENTO_REGRAS)
        self.assertEqual(bloco["stopwords_efetivas"]["sha256"], cg.STOPWORDS_EFETIVAS_SHA256)
        self.assertEqual(bloco["stopwords_efetivas"]["quantidade"], 189)
        self.assertTrue(bloco["regras"]["validada"] and bloco["stopwords_efetivas"]["validada"])


class DivergenciaFalhaTest(unittest.TestCase):
    def test_regras_com_um_caractere_alterado_falha(self):
        dados = bytearray(cg.ler_regras_v1())
        dados[len(dados) // 2] ^= 0x01
        with self.assertRaises(cg.CongelamentoDivergente) as contexto:
            cg.validar_regras_v1(bytes(dados))
        self.assertIn("regras.md diverge da v1 congelada", str(contexto.exception))

    def test_regras_acrescida_de_uma_linha_falha(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.validar_regras_v1(cg.ler_regras_v1() + b"\n")

    def test_regras_vazia_falha(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.validar_regras_v1(b"")

    def test_regras_ausente_falha_com_mensagem_sem_caminho_completo(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "nao_existe.md"
            with self.assertRaises(cg.CongelamentoDivergente) as contexto:
                cg.ler_regras_v1(caminho)
        self.assertIn("não encontrado", str(contexto.exception))

    def test_stopword_trocada_falha(self):
        lista = list(stopwords.STOPWORDS_EFETIVAS)
        lista[10] = "outra"
        conteudo = "".join(f"{p}\n" for p in lista).encode("utf-8")
        with self.assertRaises(cg.CongelamentoDivergente) as contexto:
            cg.validar_stopwords_efetivas(conteudo)
        self.assertIn("stopwords", str(contexto.exception))

    def test_stopword_removida_falha(self):
        lista = list(stopwords.STOPWORDS_EFETIVAS)[:-1]
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.validar_stopwords_efetivas("".join(f"{p}\n" for p in lista).encode("utf-8"))

    def test_stopwords_em_outra_ordem_falham(self):
        lista = list(reversed(stopwords.STOPWORDS_EFETIVAS))
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.validar_stopwords_efetivas("".join(f"{p}\n" for p in lista).encode("utf-8"))

    def test_bloco_recusa_quando_regras_divergem(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.bloco_congelamento(regras_bytes=cg.ler_regras_v1() + b" ")

    def test_bloco_recusa_quando_stopwords_divergem(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.bloco_congelamento(stopwords_bytes=b"a\n")


class ExportacaoAplicaCongelamentoTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name) / "estudos"
        self.grafo = gerar_grafo_sintetico(42)

    def tearDown(self):
        self._tmp.cleanup()

    def _acesso(self) -> AcessoLeitura:
        return AcessoLeitura(FakeDriver(self.grafo), "estudo_sintetico", host="sintetico.invalid:7687", ambiente="sintetico")

    def test_manifesto_registra_o_congelamento_da_execucao(self):
        destino = exportar_retrato(self._acesso(), self.raiz, "exec-ok", agora=AGORA, versoes=VERSOES_FIXAS)
        manifesto = json.loads((destino / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifesto["congelamento"]["regras"]["sha256"], cg.REGRAS_V1_SHA256)
        self.assertEqual(manifesto["congelamento"]["stopwords_efetivas"]["sha256"], cg.STOPWORDS_EFETIVAS_SHA256)

    def test_regras_divergentes_recusam_a_execucao_sem_reservar_diretorio(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            exportar_retrato(
                self._acesso(), self.raiz, "exec-regras", agora=AGORA, versoes=VERSOES_FIXAS,
                regras_bytes=cg.ler_regras_v1() + b"\n",
            )
        self.assertFalse((self.raiz / "normative-cluster-comparison" / "exec-regras").exists())

    def test_stopwords_divergentes_recusam_a_execucao_sem_reservar_diretorio(self):
        lista = stopwords.STOPWORDS_EFETIVAS[:-1]
        with mock.patch.object(stopwords, "STOPWORDS_EFETIVAS", lista):
            with self.assertRaises(cg.CongelamentoDivergente):
                exportar_retrato(self._acesso(), self.raiz, "exec-stop", agora=AGORA, versoes=VERSOES_FIXAS)
        self.assertFalse((self.raiz / "normative-cluster-comparison" / "exec-stop").exists())


if __name__ == "__main__":
    unittest.main()
