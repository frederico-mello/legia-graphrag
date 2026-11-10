"""Tarefa 1.5: parâmetros sem segredos e prova de que o fluxo não envia textos a terceiros.

A prova tem três partes: (a) a execução completa roda com rede bloqueada; (b) o pacote não
importa bibliotecas de rede ou de terceiros nem lê `.env`; (c) saídas e manifesto não têm
credencial nem URI com senha. Usa retrato sintético e driver falso.
"""

from __future__ import annotations

import ast
import json
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from src.normative_cluster.acesso import AcessoLeitura, configuracao_a_partir_do_ambiente
from src.normative_cluster.diretorio import raiz_configurada
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from src.normative_cluster.segredos import padroes_encontrados
from tests.normative_cluster_fakes import FakeDriver, ambiente_leitura_de_teste

PACOTE = Path(__file__).resolve().parents[1] / "src" / "normative_cluster"
AGORA = datetime(2026, 11, 8, 12, 0, 0, tzinfo=timezone.utc)
SENHA_DE_TESTE = ambiente_leitura_de_teste()["NEO4J_LEITURA_PASSWORD"]
# Módulos proibidos por nome completo. `urllib.parse` é permitido: é só parse de texto.
MODULOS_PROIBIDOS = (
    "urllib.request", "urllib.error", "http.client", "http.server", "socket", "socketserver",
    "ssl", "ftplib", "smtplib", "telnetlib", "xmlrpc", "requests", "httpx", "aiohttp",
    "openai", "anthropic", "litellm", "sentence_transformers", "transformers", "torch",
    "langchain", "langchain_core", "langchain_openai", "langchain_community",
)


def _modulos_importados(caminho: Path) -> set[str]:
    """Nomes completos (com pacote) de todos os imports absolutos do arquivo."""
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    nomes: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            nomes.update(a.name for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module and no.level == 0:
            nomes.add(no.module)
    return nomes


def _proibido(nome: str) -> bool:
    return any(nome == m or nome.startswith(m + ".") for m in MODULOS_PROIBIDOS)


def _literais_de_codigo(caminho: Path) -> list[str]:
    """Strings de código (fora de docstrings), para não confundir menções em texto com leitura."""
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    docstrings = set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and no.body:
            primeiro = no.body[0]
            if isinstance(primeiro, ast.Expr) and isinstance(primeiro.value, ast.Constant):
                docstrings.add(id(primeiro.value))
    return [
        no.value
        for no in ast.walk(arvore)
        if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) not in docstrings
    ]


class SemRedeTest(unittest.TestCase):
    """L6: com FakeDriver não há socket real a bloquear; esta prova cobre o código próprio do fluxo.
    A conversa com o Neo4j real acontece apenas na extração [D6], que não roda aqui."""

    def test_execucao_completa_conclui_com_rede_bloqueada(self):
        def bloqueado(*_a, **_k):
            raise AssertionError("chamada de rede durante o fluxo normativo")

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(socket, "socket", side_effect=bloqueado), \
                mock.patch.object(socket, "create_connection", side_effect=bloqueado), \
                mock.patch.object(socket, "getaddrinfo", side_effect=bloqueado):
            acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "estudo_sintetico", host="sintetico.invalid:7687", ambiente="sintetico")
            destino = exportar_retrato(acesso, Path(tmp) / "estudos", "sem-rede", agora=AGORA, versoes={"dependencias": [], "ausentes": []})
            manifesto = json.loads((destino / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifesto["estado"], "concluido")


class PacoteSemDependenciaDeRedeTest(unittest.TestCase):
    def test_nenhum_modulo_do_pacote_importa_rede_ou_terceiros_de_texto(self):
        for arquivo in PACOTE.glob("*.py"):
            proibidos = sorted(n for n in _modulos_importados(arquivo) if _proibido(n))
            self.assertEqual(proibidos, [], f"{arquivo.name} importa {proibidos}")

    def test_imports_de_src_e_relativos_nao_escapam_da_checagem(self):
        """L4: `from src import enrich`, imports relativos e strings 'src.*' em código também são verificados."""
        for arquivo in PACOTE.glob("*.py"):
            arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
            for no in ast.walk(arvore):
                if isinstance(no, ast.ImportFrom):
                    self.assertEqual(no.level, 0, f"{arquivo.name}: import relativo não é usado no pacote")
                    if no.module == "src":
                        for a in no.names:
                            self.assertEqual(a.name, "normative_cluster", f"{arquivo.name}: from src import {a.name}")
                    elif no.module and no.module.startswith("src.") and not no.module.startswith("src.normative_cluster"):
                        self.fail(f"{arquivo.name} importa {no.module}")
                elif isinstance(no, ast.Import):
                    for a in no.names:
                        if a.name.startswith("src.") and not a.name.startswith("src.normative_cluster"):
                            self.fail(f"{arquivo.name} importa {a.name}")
            for literal in _literais_de_codigo(arquivo):
                if literal.startswith("src.") or literal == "src":
                    self.assertTrue(literal.startswith("src.normative_cluster"), f"{arquivo.name}: literal {literal!r}")

    def test_pacote_nao_importa_legado_nem_dotenv(self):
        for arquivo in PACOTE.glob("*.py"):
            importados = _modulos_importados(arquivo)
            self.assertFalse(any(n == "dotenv" or n.startswith("dotenv.") for n in importados), arquivo.name)
            for alvo in importados:
                if alvo.startswith("src."):
                    self.assertTrue(alvo.startswith("src.normative_cluster"), f"{arquivo.name} importa {alvo}")

    def test_pacote_nao_referencia_arquivo_env_em_codigo(self):
        for arquivo in PACOTE.glob("*.py"):
            for literal in _literais_de_codigo(arquivo):
                self.assertFalse(literal == ".env" or literal.endswith("/.env"), f"{arquivo.name}: {literal!r}")

    def test_neo4j_so_e_importado_de_forma_tardia_no_modulo_de_acesso(self):
        for arquivo in PACOTE.glob("*.py"):
            arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
            for no in arvore.body:  # nível de módulo
                if isinstance(no, (ast.Import, ast.ImportFrom)):
                    nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module or ""]
                    self.assertFalse(any(n.split(".")[0] == "neo4j" for n in nomes), f"{arquivo.name} importa neo4j no topo")


class SaidasSemSegredoTest(unittest.TestCase):
    def test_saidas_e_manifesto_nao_contem_senha_nem_uri_com_credencial(self):
        with tempfile.TemporaryDirectory() as tmp:
            configuracao = configuracao_a_partir_do_ambiente(ambiente_leitura_de_teste())
            acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), configuracao.banco, host=configuracao.host, ambiente="sintetico")
            destino = exportar_retrato(acesso, Path(tmp) / "estudos", "sem-segredo", agora=AGORA, versoes={"dependencias": [], "ausentes": []})
            for arquivo in destino.iterdir():
                texto = arquivo.read_text(encoding="utf-8")
                self.assertNotIn(SENHA_DE_TESTE, texto, arquivo.name)
                self.assertNotIn("neo4j://", texto, arquivo.name)
                self.assertEqual(padroes_encontrados(texto), [], arquivo.name)
            manifesto = json.loads((destino / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifesto["origem"]["host"], "sintetico.invalid:7687")
            self.assertEqual(manifesto["origem"]["usuario_leitura"], "legia_leitura")

    def test_manifesto_registra_dependencias_e_parametros_efetivos(self):
        from src.normative_cluster.versoes import coletar_versoes

        with tempfile.TemporaryDirectory() as tmp:
            acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "estudo_sintetico", host="h:1", ambiente="sintetico")
            destino = exportar_retrato(acesso, Path(tmp) / "estudos", "params", agora=AGORA, versoes=coletar_versoes(consulta=lambda n: "0"))
            manifesto = json.loads((destino / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual({d["nome"] for d in manifesto["versoes"]["dependencias"]}, {"neo4j", "scikit-learn", "networkx", "scipy", "pandas", "numpy", "python-dotenv"})
        self.assertEqual(manifesto["parametros"]["grafo"]["louvain_seed"], 42)
        self.assertEqual(manifesto["parametros"]["agrupamento"]["silhouette_amostra_max"], 2000)

    def test_raiz_padrao_e_legia_graphrag_estudos_no_home(self):
        """L5: o padrão é fixado e a variável LEGIAG_ESTUDO_HOME o substitui."""
        import os

        self.assertEqual(raiz_configurada({}), Path(os.path.expanduser("~/legia-graphrag-estudos")))
        self.assertEqual(raiz_configurada({"LEGIAG_ESTUDO_HOME": "/dados/estudos"}), Path("/dados/estudos"))


if __name__ == "__main__":
    unittest.main()
