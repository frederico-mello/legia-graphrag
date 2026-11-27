"""Tarefa 0.2, etapa (i) da cadeia de congelamento (regras.md §1): cópia congelada da v1 e stopwords efetivas.

A guarda valida a cópia versionada `src/normative_cluster/congelado/regras_v1.md`, nunca o documento vivo. Os testes
provam que a cópia preserva byte a byte a v1 (sha256 e id de blob Git calculado em Python, sem Git em execução),
que divergência da cópia ou das stopwords recusa a execução antes de reservar o diretório, e que editar ou
arquivar (Archive) o documento vivo não afeta a guarda, em processo isolado sobre uma cópia do pacote.
Usa driver falso e retrato sintético; não usa rede, Neo4j nem `.env`.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import pytest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from src.normative_cluster import congelamento as cg
from src.normative_cluster import stopwords
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.lexico import LEXICO_SHA256
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from tests.normative_cluster_fakes import FakeDriver

@pytest.fixture(autouse=True)
def referencia_v1_historica(monkeypatch):
    """Este arquivo prova etapa (i) historica, sem modificar referencias no disco."""
    for nome in cg.CAMPOS_ATIVACAO_V2:
        monkeypatch.delattr(cg, nome, raising=False)


AGORA = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
VERSOES_FIXAS = {"dependencias": [], "ausentes": []}
RAIZ = Path(__file__).resolve().parents[1]
# id do blob Git de `regras.md` em 93dded6 (`git rev-parse 93dded6:openspec/changes/study-normative-text-communities/regras.md`)
BLOB_GIT_REGRAS_V1 = "f405f6b65886eb56d6a379591eabb19193474470"


def _id_blob_git(dados: bytes) -> str:
    """Id de blob Git, calculado sem Git: sha1 de `blob <tamanho>\\0` seguido do conteúdo."""
    return hashlib.sha1(b"blob %d\x00" % len(dados) + dados).hexdigest()


class ValoresCongeladosTest(unittest.TestCase):
    def test_copia_congelada_bate_com_o_sha256_congelado(self):
        dados = cg.ler_regras_v1()
        self.assertEqual(cg.validar_regras_v1(dados), cg.REGRAS_V1_SHA256)

    def test_copia_preserva_byte_a_byte_a_v1_de_93dded6(self):
        dados = cg.ler_regras_v1()
        self.assertEqual(_id_blob_git(dados), BLOB_GIT_REGRAS_V1)
        self.assertEqual(len(dados), 114472)

    def test_copia_esta_no_caminho_relativo_ao_modulo(self):
        self.assertEqual(cg.CAMINHO_REGRAS_V1, RAIZ / "src" / "normative_cluster" / "congelado" / "regras_v1.md")
        self.assertTrue(cg.CAMINHO_REGRAS_V1.is_file())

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
        self.assertEqual(bloco["regras"]["copia"], "src/normative_cluster/congelado/regras_v1.md")
        self.assertEqual(bloco["stopwords_efetivas"]["sha256"], cg.STOPWORDS_EFETIVAS_SHA256)
        self.assertEqual(bloco["stopwords_efetivas"]["quantidade"], 189)
        self.assertTrue(bloco["regras"]["validada"] and bloco["stopwords_efetivas"]["validada"])


class DivergenciaFalhaTest(unittest.TestCase):
    def test_copia_com_um_bit_alterado_falha(self):
        dados = bytearray(cg.ler_regras_v1())
        dados[len(dados) // 2] ^= 0x01
        with self.assertRaises(cg.CongelamentoDivergente) as contexto:
            cg.validar_regras_v1(bytes(dados))
        self.assertIn("cópia congelada da v1", str(contexto.exception))

    def test_copia_acrescida_de_uma_linha_falha(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.validar_regras_v1(cg.ler_regras_v1() + b"\n")

    def test_copia_vazia_falha(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.validar_regras_v1(b"")

    def test_copia_ausente_falha_com_mensagem_sem_caminho_completo(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "nao_existe.md"
            with self.assertRaises(cg.CongelamentoDivergente) as contexto:
                cg.ler_regras_v1(caminho)
        self.assertIn("ausente ou ilegível", str(contexto.exception))
        self.assertNotIn(tmp, str(contexto.exception))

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

    def test_bloco_recusa_quando_copia_diverge(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.bloco_congelamento(regras_bytes=cg.ler_regras_v1() + b" ")

    def test_bloco_recusa_quando_stopwords_divergem(self):
        with self.assertRaises(cg.CongelamentoDivergente):
            cg.bloco_congelamento(stopwords_bytes=b"a\n")

    def test_bloco_recusa_copia_alterada_no_disco(self):
        with tempfile.TemporaryDirectory() as tmp:
            copia = Path(tmp) / "regras_v1.md"
            copia.write_bytes(cg.ler_regras_v1() + b"\n")
            with mock.patch.object(cg, "CAMINHO_REGRAS_V1", copia):
                with self.assertRaises(cg.CongelamentoDivergente):
                    cg.bloco_congelamento()

    def test_bloco_recusa_copia_ausente_no_disco(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(cg, "CAMINHO_REGRAS_V1", Path(tmp) / "ausente.md"):
                with self.assertRaises(cg.CongelamentoDivergente):
                    cg.bloco_congelamento()

    def test_lexico_ausente_falha_sem_caminho_completo(self):
        """L8-N2: o léxico é lido como a cópia da v1; ausência vira CongelamentoDivergente, sem caminho absoluto."""
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(cg.CongelamentoDivergente) as contexto:
                cg.ler_lexico(Path(tmp) / "ausente.json")
        self.assertIn("ausente ou ilegível", str(contexto.exception))
        self.assertNotIn(tmp, str(contexto.exception))

    def test_bloco_recusa_lexico_ausente_no_disco(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(cg, "ARQUIVO_LEXICO", Path(tmp) / "ausente.json"):
                with self.assertRaises(cg.CongelamentoDivergente):
                    cg.bloco_congelamento()


_CODIGO_GUARDA_ISOLADA = (
    "import sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from src.normative_cluster import congelamento as cg\n"
    "for nome in cg.CAMPOS_ATIVACAO_V2: cg.__dict__.pop(nome, None)\n"
    "b = cg.bloco_congelamento()\n"
    "print(b['regras']['sha256'], b['lexico']['sha256'])\n"
)

# Exportação preparatória sintética em processo isolado: driver e retrato vêm de src, sem tests/ e sem rede.
_CODIGO_EXPORTACAO_ISOLADA = (
    "import json, sys\n"
    "from datetime import datetime, timezone\n"
    "from pathlib import Path\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from src.normative_cluster import congelamento as cg\n"
    "for nome in cg.CAMPOS_ATIVACAO_V2: cg.__dict__.pop(nome, None)\n"
    "from src.normative_cluster.acesso import AcessoLeitura\n"
    "from src.normative_cluster.driver_sintetico import FakeDriver\n"
    "from src.normative_cluster.exportacao import exportar_retrato\n"
    "from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico\n"
    "acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico(42)), 'estudo_sintetico',\n"
    "                       host='sintetico.invalid:7687', ambiente='sintetico')\n"
    "destino = exportar_retrato(acesso, Path(sys.argv[2]), 'exec-isolada',\n"
    "                          agora=datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc),\n"
    "                          versoes={'dependencias': [], 'ausentes': []})\n"
    "manifesto = json.loads((destino / 'manifest.json').read_text(encoding='utf-8'))\n"
    "c = manifesto['congelamento']\n"
    "print(c['regras']['sha256'], c['stopwords_efetivas']['sha256'], c['lexico']['sha256'], manifesto['estado'])\n"
)


class IndependenciaDoDocumentoVivoTest(unittest.TestCase):
    """Simula o Archive: a guarda roda em processo isolado sobre uma cópia do pacote, sem o documento vivo."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.copia = Path(self._tmp.name) / "repo"
        self.copia.mkdir()
        shutil.copytree(RAIZ / "src", self.copia / "src", ignore=shutil.ignore_patterns("__pycache__"))
        self.vivo = self.copia / "openspec" / "changes" / "study-normative-text-communities" / "regras.md"

    def tearDown(self):
        self._tmp.cleanup()

    def _rodar_guarda(self):
        return subprocess.run(
            [sys.executable, "-I", "-c", _CODIGO_GUARDA_ISOLADA, str(self.copia)],
            cwd=self._tmp.name, capture_output=True, text=True, timeout=120,
        )

    def test_guarda_passa_sem_documento_vivo_arquivado(self):
        self.assertFalse(self.vivo.exists())
        resultado = self._rodar_guarda()
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(resultado.stdout.split(), [cg.REGRAS_V1_SHA256, LEXICO_SHA256])

    def test_guarda_e_lexico_passam_com_documento_vivo_com_secao_9_alterada(self):
        """A tabela do léxico vem da cópia congelada: uma seção 9 editada no documento vivo não muda o resultado."""
        self.vivo.parent.mkdir(parents=True)
        vivo = cg.ler_regras_v1().replace(b"`revogou`", b"`revogouX`", 1)
        self.assertNotEqual(vivo, cg.ler_regras_v1())
        self.vivo.write_bytes(vivo)
        resultado = self._rodar_guarda()
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        regras_sha, lexico_sha = resultado.stdout.split()
        self.assertEqual(regras_sha, cg.REGRAS_V1_SHA256)
        self.assertEqual(lexico_sha, LEXICO_SHA256)

    def _rodar_exportacao(self):
        return subprocess.run(
            [sys.executable, "-I", "-c", _CODIGO_EXPORTACAO_ISOLADA, str(self.copia), str(Path(self._tmp.name) / "estudos")],
            cwd=self._tmp.name, capture_output=True, text=True, timeout=120,
        )

    def test_exportacao_preparatoria_passa_com_documento_vivo_movido_para_o_archive(self):
        """Archive simulado pelo movimento: o vivo, já editado, vai para `openspec/changes/archive/<data>-...`.

        A exportação preparatória, com a cópia íntegra, conclui e grava os três hashes congelados, sem alteração.
        """
        self.vivo.parent.mkdir(parents=True)
        self.vivo.write_bytes(cg.ler_regras_v1().replace(b"`revogou`", b"`revogouX`", 1))
        arquivado = self.copia / "openspec" / "changes" / "archive" / "2026-11-10-study-normative-text-communities" / "regras.md"
        arquivado.parent.mkdir(parents=True)
        self.vivo.rename(arquivado)
        self.assertFalse(self.vivo.exists())
        self.assertNotEqual(arquivado.read_bytes(), cg.ler_regras_v1())
        resultado = self._rodar_exportacao()
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(
            resultado.stdout.split(),
            [cg.REGRAS_V1_SHA256, cg.STOPWORDS_EFETIVAS_SHA256, LEXICO_SHA256, "concluido"],
        )

    def test_controle_copia_alterada_na_cópia_isolada_recusa(self):
        """Controle: o teste de independência só vale se a cópia realmente for lida pela guarda."""
        copia_isolada = self.copia / "src" / "normative_cluster" / "congelado" / "regras_v1.md"
        copia_isolada.write_bytes(copia_isolada.read_bytes() + b"\n")
        resultado = self._rodar_guarda()
        self.assertNotEqual(resultado.returncode, 0)
        self.assertIn("CongelamentoDivergente", resultado.stderr)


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

    def test_copia_alterada_no_disco_recusa_antes_da_reserva(self):
        with tempfile.TemporaryDirectory() as tmp:
            copia = Path(tmp) / "regras_v1.md"
            copia.write_bytes(cg.ler_regras_v1() + b"\n")
            with mock.patch.object(cg, "CAMINHO_REGRAS_V1", copia):
                with self.assertRaises(cg.CongelamentoDivergente):
                    exportar_retrato(self._acesso(), self.raiz, "exec-copia-alterada", agora=AGORA, versoes=VERSOES_FIXAS)
        self.assertFalse((self.raiz / "normative-cluster-comparison" / "exec-copia-alterada").exists())

    def test_copia_ausente_recusa_antes_da_reserva(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(cg, "CAMINHO_REGRAS_V1", Path(tmp) / "ausente.md"):
                with self.assertRaises(cg.CongelamentoDivergente):
                    exportar_retrato(self._acesso(), self.raiz, "exec-copia-ausente", agora=AGORA, versoes=VERSOES_FIXAS)
        self.assertFalse((self.raiz / "normative-cluster-comparison" / "exec-copia-ausente").exists())

    def test_lexico_ausente_recusa_antes_da_reserva(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(cg, "ARQUIVO_LEXICO", Path(tmp) / "ausente.json"):
                with self.assertRaises(cg.CongelamentoDivergente):
                    exportar_retrato(self._acesso(), self.raiz, "exec-lexico-ausente", agora=AGORA, versoes=VERSOES_FIXAS)
        self.assertFalse(self.raiz.exists())

    def test_stopwords_trocadas_recusam_antes_da_reserva(self):
        lista = list(stopwords.STOPWORDS_EFETIVAS)
        lista[10] = "outra"
        with mock.patch.object(stopwords, "STOPWORDS_EFETIVAS", tuple(lista)):
            with self.assertRaises(cg.CongelamentoDivergente):
                exportar_retrato(self._acesso(), self.raiz, "exec-stop-trocada", agora=AGORA, versoes=VERSOES_FIXAS)
        self.assertFalse(self.raiz.exists())

    def test_stopwords_reordenadas_recusam_antes_da_reserva(self):
        with mock.patch.object(stopwords, "STOPWORDS_EFETIVAS", tuple(reversed(stopwords.STOPWORDS_EFETIVAS))):
            with self.assertRaises(cg.CongelamentoDivergente):
                exportar_retrato(self._acesso(), self.raiz, "exec-stop-ordem", agora=AGORA, versoes=VERSOES_FIXAS)
        self.assertFalse(self.raiz.exists())

    def test_stopwords_divergentes_recusam_a_execucao_sem_reservar_diretorio(self):
        lista = stopwords.STOPWORDS_EFETIVAS[:-1]
        with mock.patch.object(stopwords, "STOPWORDS_EFETIVAS", lista):
            with self.assertRaises(cg.CongelamentoDivergente):
                exportar_retrato(self._acesso(), self.raiz, "exec-stop", agora=AGORA, versoes=VERSOES_FIXAS)
        self.assertFalse((self.raiz / "normative-cluster-comparison" / "exec-stop").exists())


if __name__ == "__main__":
    unittest.main()
