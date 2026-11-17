"""Tarefa 4.1 (parte [S]): CLI do fluxo normativo, com nomes, opções e códigos de saída documentados.

Provam: cada subcomando e código de saída; a exportação sintética executada duas vezes produz os mesmos arquivos;
execução repetida não sobrescreve; saída dentro do repositório é recusada; e cada exceção classificada mapeia
para o código documentado. Só driver falso e retrato sintético; sem rede, Neo4j ou `.env`.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.normative_cluster import __main__ as cli
from src.normative_cluster import congelamento as cg
from src.normative_cluster.acesso import ErroAcesso, FonteIndisponivel
from src.normative_cluster.contrato import RetratoInconsistente
from src.normative_cluster.diretorio import ExecucaoExistente, SaidaNaoIgnorada, SegredoNaSaida

RAIZ_REPO = Path(__file__).resolve().parents[1]
AGORA = "2026-11-10T12:00:00+00:00"
ARQUIVOS_COMPARADOS = ("normas.jsonl", "relacoes_normativas.jsonl", "relacoes_tema.jsonl")


def _rodar(argv):
    saida, erro = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
        codigo = cli.main(argv)
    return codigo, saida.getvalue(), erro.getvalue()


class SubcomandosTest(unittest.TestCase):
    def test_sem_argumentos_e_uso_invalido(self):
        self.assertEqual(_rodar([])[0], cli.CODIGO_USO)
        self.assertEqual(_rodar(["nao_existe"])[0], cli.CODIGO_USO)
        self.assertEqual(_rodar(["exportar"])[0], cli.CODIGO_USO)

    def test_ajuda_retorna_zero(self):
        self.assertEqual(_rodar(["--help"])[0], cli.CODIGO_OK)
        self.assertEqual(_rodar(["exportar", "--help"])[0], cli.CODIGO_OK)  # argparse sai com 0 no --help

    def test_congelamento_confere_e_retorna_zero_com_json(self):
        codigo, saida, _ = _rodar(["congelamento", "--json"])
        self.assertEqual(codigo, cli.CODIGO_OK)
        bloco = json.loads(saida)
        self.assertEqual(bloco["regras"]["sha256"], cg.REGRAS_V2_SHA256)
        self.assertEqual(bloco["lexico"]["sha256"], "54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7")

    def test_congelamento_divergente_retorna_tres_sem_saida_de_sucesso(self):
        with tempfile.TemporaryDirectory() as tmp:
            copia = Path(tmp) / "regras_v1.md"
            copia.write_bytes(cg.ler_regras_v1() + b"\n")
            with mock.patch.object(cg, "CAMINHO_REGRAS_V2", copia), mock.patch.object(cg, "_caminho_v2", return_value=copia):
                codigo, saida, erro = _rodar(["congelamento"])
        self.assertEqual(codigo, cli.CODIGO_CONGELAMENTO)
        self.assertEqual(saida, "")
        self.assertIn("congelamento não confere", erro)

    def test_fonte_real_nao_habilitada_retorna_nove_sem_criar_saida(self):
        with tempfile.TemporaryDirectory() as tmp:
            codigo, _, erro = _rodar(["exportar", "--fonte", "real", "--exec-id", "x", "--raiz", tmp])
            self.assertEqual(codigo, cli.CODIGO_FONTE_NAO_HABILITADA)
            self.assertIn("não habilitada", erro)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_agora_sem_fuso_e_recusado_com_uso(self):
        with tempfile.TemporaryDirectory() as tmp:
            codigo, _, _ = _rodar(["exportar", "--fonte", "sintetica", "--exec-id", "sem-fuso", "--raiz", tmp,
                                   "--agora", "2026-11-10T12:00:00"])
        self.assertEqual(codigo, cli.CODIGO_USO)


class ExportacaoSinteticaTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name) / "estudos"

    def tearDown(self):
        self._tmp.cleanup()

    def _exportar(self, exec_id):
        return _rodar(["exportar", "--fonte", "sintetica", "--exec-id", exec_id, "--raiz", str(self.raiz),
                       "--agora", AGORA])

    def test_exportacao_sintetica_retorna_zero_e_declara_resultado_sintetico(self):
        codigo, saida, _ = self._exportar("cli-a")
        self.assertEqual(codigo, cli.CODIGO_OK)
        self.assertIn("SINTÉTICO, não empírico", saida)
        destino = self.raiz / "normative-cluster-comparison" / "cli-a"
        manifesto = json.loads((destino / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifesto["estado"], "concluido")
        self.assertEqual(manifesto["ambiente"], "sintetico")

    def test_executar_duas_vezes_produz_arquivos_identicos(self):
        self.assertEqual(self._exportar("cli-b")[0], cli.CODIGO_OK)
        self.assertEqual(self._exportar("cli-c")[0], cli.CODIGO_OK)
        base = self.raiz / "normative-cluster-comparison"
        for nome in ARQUIVOS_COMPARADOS:
            with self.subTest(arquivo=nome):
                self.assertEqual((base / "cli-b" / nome).read_bytes(), (base / "cli-c" / nome).read_bytes())

    def test_execucao_com_mesmo_id_retorna_cinco_sem_sobrescrever(self):
        self.assertEqual(self._exportar("cli-d")[0], cli.CODIGO_OK)
        manifesto = self.raiz / "normative-cluster-comparison" / "cli-d" / "manifest.json"
        antes = manifesto.read_bytes()
        codigo, _, erro = self._exportar("cli-d")
        self.assertEqual(codigo, cli.CODIGO_EXECUCAO_EXISTENTE)
        self.assertIn("sem sobrescrita", erro)
        self.assertEqual(manifesto.read_bytes(), antes)

    def test_saida_dentro_do_repositorio_sem_ignore_e_recusada(self):
        destino_proibido = RAIZ_REPO / "estudo_cli_nao_ignorado"
        self.addCleanup(lambda: destino_proibido.exists() and _apagar(destino_proibido))
        codigo, _, erro = _rodar(["exportar", "--fonte", "sintetica", "--exec-id", "cli-e",
                                  "--raiz", str(destino_proibido), "--agora", AGORA])
        self.assertEqual(codigo, cli.CODIGO_SAIDA_RECUSADA)
        self.assertIn("saída recusada", erro)
        self.assertFalse(destino_proibido.exists())


def _apagar(caminho: Path) -> None:
    for item in sorted(caminho.rglob("*"), reverse=True):
        item.unlink() if item.is_file() or item.is_symlink() else item.rmdir()
    caminho.rmdir()


class LexicoAusenteTest(unittest.TestCase):
    """L8-N2: léxico ausente sai com 3 (congelamento divergente), sem caminho absoluto no diagnóstico e sem saída."""

    def test_congelamento_sem_lexico_retorna_tres_sem_caminho(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(cg, "ARQUIVO_LEXICO", Path(tmp) / "ausente.json"):
                codigo, saida, erro = _rodar(["congelamento"])
        self.assertEqual(codigo, cli.CODIGO_CONGELAMENTO)
        self.assertEqual(saida, "")
        self.assertIn("léxico de busca", erro)
        self.assertNotIn(tmp, erro)

    def test_exportar_sem_lexico_retorna_tres_e_nao_grava_nada(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp) / "estudos"
            with mock.patch.object(cg, "ARQUIVO_LEXICO", Path(tmp) / "ausente.json"):
                codigo, saida, erro = _rodar(["exportar", "--fonte", "sintetica", "--exec-id", "sem-lexico",
                                              "--raiz", str(raiz), "--agora", AGORA])
            self.assertEqual(codigo, cli.CODIGO_CONGELAMENTO)
            self.assertEqual(saida, "")
            self.assertIn("antes de reservar a saída", erro)
            self.assertNotIn(tmp, erro)
            self.assertFalse(raiz.exists())


class MapeamentoDeCodigosTest(unittest.TestCase):
    """Cada exceção classificada tem o código documentado, e falha não classificada não ecoa o conteúdo."""

    def _codigo_com(self, excecao):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(cli, "exportar_retrato", side_effect=excecao):
                return _rodar(["exportar", "--fonte", "sintetica", "--exec-id", "m", "--raiz", tmp, "--agora", AGORA])

    def test_excecoes_classificadas(self):
        casos = [
            (cg.CongelamentoDivergente("x"), cli.CODIGO_CONGELAMENTO),
            (RetratoInconsistente([]), cli.CODIGO_RETRATO),
            (ExecucaoExistente("x"), cli.CODIGO_EXECUCAO_EXISTENTE),
            (SaidaNaoIgnorada("x"), cli.CODIGO_SAIDA_RECUSADA),
            (SegredoNaSaida("x"), cli.CODIGO_SEGREDO),
            (FonteIndisponivel("x"), cli.CODIGO_FONTE),
            (ErroAcesso("x"), cli.CODIGO_FONTE),
        ]
        for excecao, esperado in casos:
            with self.subTest(excecao=type(excecao).__name__):
                codigo, _, _ = self._codigo_com(excecao)
                self.assertEqual(codigo, esperado)

    def test_falha_nao_classificada_retorna_um_sem_ecoar_a_mensagem(self):
        valor = "conteudo-sensivel-do-corpus-123"
        codigo, _, erro = self._codigo_com(RuntimeError(valor))
        self.assertEqual(codigo, cli.CODIGO_USO)
        self.assertIn("RuntimeError", erro)
        self.assertNotIn(valor, erro)


if __name__ == "__main__":
    unittest.main()
