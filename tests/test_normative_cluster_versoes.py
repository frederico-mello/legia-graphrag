"""Tarefa 0.3: versões efetivas do ambiente (regras.md D8) e comando `versoes`. Sem servidor."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import unittest
from importlib import metadata
from pathlib import Path
from unittest import mock

from src.normative_cluster import versoes
from src.normative_cluster.__main__ import main as cli_main

REPO = Path(__file__).resolve().parents[1]
REGRAS = REPO / "openspec" / "changes" / "study-normative-text-communities" / "regras.md"


def _metadata_medida(nome: str) -> str:
    return versoes.VERSOES_MEDIDAS[nome]


class VersoesMedidasTest(unittest.TestCase):
    def test_versoes_registradas_batem_com_a_decisao_d8_do_regras(self):
        texto = REGRAS.read_text(encoding="utf-8")
        for nome, versao in versoes.VERSOES_MEDIDAS.items():
            self.assertIn(f"{nome} {versao}", texto.replace("driver neo4j", "neo4j"), f"{nome} {versao} fora de regras.md")
        self.assertIn("Python 3.12.3", texto)
        self.assertIn("2026.04.0 enterprise", texto)

    def test_coleta_com_versoes_iguais_marca_status_igual(self):
        resultado = versoes.coletar_versoes(consulta=_metadata_medida)
        self.assertEqual(resultado["ausentes"], [])
        self.assertTrue(all(d["status"] == "igual" for d in resultado["dependencias"]))

    def test_divergencia_e_registrada_sem_falhar(self):
        def consulta(nome: str) -> str:
            return "9.9.9" if nome == "numpy" else _metadata_medida(nome)

        resultado = versoes.coletar_versoes(consulta=consulta)
        numpy = next(d for d in resultado["dependencias"] if d["nome"] == "numpy")
        self.assertEqual(numpy["status"], "divergente")
        self.assertEqual(numpy["instalada"], "9.9.9")
        self.assertEqual(resultado["ausentes"], [])

    def test_dependencia_ausente_gera_erro_legivel_e_codigo_2(self):
        original = metadata.version

        def faltando_neo4j(nome: str) -> str:
            if nome == "neo4j":
                raise metadata.PackageNotFoundError(nome)
            return _metadata_medida(nome)

        saida, erro = io.StringIO(), io.StringIO()
        with mock.patch("importlib.metadata.version", side_effect=faltando_neo4j):
            with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
                codigo = cli_main(["versoes"])
        self.assertEqual(codigo, versoes.CODIGO_DEPENDENCIA_AUSENTE)
        self.assertIn("dependência ausente: neo4j", erro.getvalue())
        self.assertIn("requirements.txt", erro.getvalue())
        self.assertNotIn("Traceback", erro.getvalue())
        self.assertIs(metadata.version, original)

    def test_cli_com_versoes_completas_imprime_json_e_codigo_0(self):
        saida = io.StringIO()
        with mock.patch("importlib.metadata.version", side_effect=_metadata_medida):
            with contextlib.redirect_stdout(saida):
                codigo = versoes.main(["--json"])
        self.assertEqual(codigo, versoes.CODIGO_OK)
        dados = json.loads(saida.getvalue())
        self.assertEqual({d["nome"] for d in dados["dependencias"]}, set(versoes.VERSOES_MEDIDAS))
        self.assertFalse(dados["servidor_neo4j"]["verificado_por_este_comando"])

    def test_comando_nao_importa_src_enrich_nem_bibliotecas_de_base(self):
        codigo = (
            "import sys\n"
            "from src.normative_cluster.__main__ import main\n"
            "main(['versoes', '--json'])\n"
            "proibidos = sorted(m for m in sys.modules if m.startswith(("
            "'src.enrich', 'src.legia_graphrag', 'src.embedder', 'dotenv', 'neo4j')))\n"
            "print('PROIBIDOS=' + ','.join(proibidos))\n"
        )
        resultado = subprocess.run(
            [sys.executable, "-c", codigo], cwd=REPO, capture_output=True, text=True, timeout=120, check=False
        )
        linhas = [linha for linha in resultado.stdout.splitlines() if linha.startswith("PROIBIDOS=")]
        self.assertEqual(len(linhas), 1, resultado.stderr)
        self.assertEqual(linhas[0], "PROIBIDOS=", "o comando de versões carregou módulo proibido")

    def test_coleta_real_do_ambiente_devolve_estrutura_completa(self):
        resultado = versoes.coletar_versoes()
        self.assertEqual({d["nome"] for d in resultado["dependencias"]}, set(versoes.VERSOES_MEDIDAS))
        self.assertIn(resultado["python"]["status"], {"igual", "divergente"})

    def test_cli_incompleto_diagnostica_dependencia_e_mantem_ajuda_em_subprocesso(self):
        # Processo novo: nenhum import analitico pode ter sido aquecido pelo pytest.
        codigo = """
import importlib.abc
from importlib import metadata
import runpy
import sys

class BloquearAnalise(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'sklearn', 'numpy', 'scipy', 'networkx', 'pandas'}:
            raise ModuleNotFoundError('import analitico bloqueado: ' + fullname, name=fullname)

sys.meta_path.insert(0, BloquearAnalise())
original = metadata.version
def versao(nome):
    if nome == 'scikit-learn':
        raise metadata.PackageNotFoundError(nome)
    return original(nome)
metadata.version = versao
sys.argv = ['src.normative_cluster', *sys.argv[1:]]
runpy.run_module('src.normative_cluster', run_name='__main__')
"""
        comandos = [
            (["versoes", "--json"], 2),
            (["--help"], 0),
            (["versoes", "--help"], 0),
            (["preparar-relacoes", "--help"], 0),
            (["avaliar-viabilidade", "--help"], 0),
            (["preparar-vetores", "--help"], 0),
            (["comparar-agrupamentos", "--help"], 0),
        ]
        for argumentos, esperado in comandos:
            with self.subTest(argumentos=argumentos):
                resultado = subprocess.run(
                    [sys.executable, "-c", codigo, *argumentos],
                    cwd=REPO, capture_output=True, text=True, timeout=30, check=False,
                )
                self.assertEqual(resultado.returncode, esperado, resultado.stderr)
                self.assertNotIn("Traceback", resultado.stderr)
                self.assertNotIn("import analitico bloqueado", resultado.stderr)
                if esperado == 2:
                    self.assertIn("dependência ausente: scikit-learn", resultado.stderr)
                    self.assertIn("requirements.txt", resultado.stderr)
                else:
                    self.assertTrue(resultado.stdout)


class ParametrosDoRegrasTest(unittest.TestCase):
    """Os parâmetros fixados em código conferem com o texto de regras.md (§6 e §7)."""

    def test_parametros_conferem_com_regras(self):
        from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO as P

        texto = REGRAS.read_text(encoding="utf-8")
        self.assertEqual(P["vetorizacao"]["token_pattern"], r"(?u)\b\w{2,}\b")
        self.assertIn(r"token_pattern = (?u)\b\w{2,}\b", texto)
        self.assertEqual(P["vetorizacao"]["ngram_range"], [1, 2])
        self.assertIn("**N-gramas**: `(1, 2)`", texto)
        self.assertEqual((P["vetorizacao"]["min_df"], P["vetorizacao"]["max_df"]), (1, 1.0))
        self.assertIn("min_df=1", texto)
        self.assertEqual(P["agrupamento"]["kmeans_random_state"], 42)
        self.assertEqual(P["agrupamento"]["kmeans_n_init"], 10)
        self.assertIn("KMeans(random_state=42, n_init=10)", texto)
        self.assertEqual(P["agrupamento"]["silhouette_amostra_max"], 2000)
        self.assertEqual(P["agrupamento"]["amostra_rng_seed"], 42)
        self.assertIn("default_rng(42)", texto)
        self.assertEqual(P["grafo"]["louvain_resolution"], 1.0)
        self.assertEqual(P["grafo"]["louvain_seed"], 42)
        self.assertIsNone(P["grafo"]["weight"])
        self.assertIn("weight=None", texto)
        self.assertEqual((P["viabilidade"]["min_u_cmp"], P["viabilidade"]["min_arestas_elegiveis"]), (30, 10))
        self.assertEqual(P["elegibilidade"]["tipos_elegiveis"], ["ALTERA", "REVOGA"])


if __name__ == "__main__":
    unittest.main()
