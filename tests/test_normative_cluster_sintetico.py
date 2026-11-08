"""Tarefa 0.4: gerador do retrato sintético (determinístico, passa em todas as verificações)."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.retrato_sintetico import SEMENTE_PADRAO, gerar_grafo_sintetico
from tests.normative_cluster_fakes import FakeDriver

AGORA = datetime(2026, 11, 8, 12, 0, 0, tzinfo=timezone.utc)
VERSOES_FIXAS = {"dependencias": [], "ausentes": []}
ARQUIVOS = ("normas.jsonl", "relacoes_normativas.jsonl", "relacoes_tema.jsonl", "manifest.json")


def _exportar(raiz: Path, exec_id: str, semente: int = SEMENTE_PADRAO) -> Path:
    acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico(semente)), "estudo_sintetico", host="sintetico.invalid:7687", ambiente="sintetico")
    return exportar_retrato(acesso, raiz, exec_id, agora=AGORA, versoes=VERSOES_FIXAS)


class GeradorSinteticoTest(unittest.TestCase):
    def test_mesma_semente_produz_grafo_identico(self):
        self.assertEqual(gerar_grafo_sintetico(42), gerar_grafo_sintetico(42))

    def test_semente_diferente_altera_o_conteudo(self):
        self.assertNotEqual(gerar_grafo_sintetico(42).normas, gerar_grafo_sintetico(7).normas)

    def test_tem_duas_normas_e_uma_relacao_normativa(self):
        grafo = gerar_grafo_sintetico()
        self.assertEqual([n["id_norma"] for n in grafo.normas], ["9001", "9002"])
        self.assertEqual(len(grafo.relacoes_normativas), 1)
        relacao = grafo.relacoes_normativas[0]
        self.assertEqual((relacao["id_origem"], relacao["id_destino"], relacao["tipo"]), ("9002", "9001", "REVOGA"))
        self.assertEqual(len(grafo.chunks), 4)

    def test_textos_sao_marcados_como_sinteticos(self):
        for norma in gerar_grafo_sintetico().normas:
            self.assertIn("sintetic", norma["full_text"].lower())


class RetratoSinteticoTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name) / "estudos"

    def tearDown(self):
        self._tmp.cleanup()

    def test_retrato_sintetico_passa_em_todas_as_verificacoes(self):
        destino = _exportar(self.raiz, "sintetico-a")
        manifesto = json.loads((destino / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifesto["estado"], "concluido")
        self.assertEqual(manifesto["ambiente"], "sintetico")
        falhas = [v for v in manifesto["verificacoes"] if v["resultado"] != "ok"]
        self.assertEqual(falhas, [])

    def test_exportacao_repetida_produz_bytes_identicos(self):
        primeira = _exportar(self.raiz, "sintetico-a")
        segunda = _exportar(self.raiz, "sintetico-b")
        self.assertNotEqual(primeira, segunda)
        for nome in ARQUIVOS:
            self.assertEqual((primeira / nome).read_bytes(), (segunda / nome).read_bytes(), nome)


if __name__ == "__main__":
    unittest.main()
