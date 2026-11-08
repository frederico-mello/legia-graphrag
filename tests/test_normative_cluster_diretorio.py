"""Tarefa 1.4: diretório de execução seguro. Permissões, criação exclusiva, confinamento,
cobertura por git check-ignore, varredura de credenciais e escape de CSV. Sem servidor."""

from __future__ import annotations

import csv
import os
import stat
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src.normative_cluster.diretorio import (
    CaminhoNaoConfinado,
    DiretorioExecucao,
    ExecucaoExistente,
    SaidaNaoIgnorada,
    SegredoNaSaida,
    escapar_celula,
    escrever_csv_bytes,
    raiz_configurada,
)
from src.normative_cluster.segredos import padroes_encontrados, redigir

AGORA = datetime(2026, 11, 8, 12, 0, 0, tzinfo=timezone.utc)
REPO = Path(__file__).resolve().parents[1]
SUBDIR = "normative-cluster-comparison"


def _modo(caminho: Path) -> int:
    return stat.S_IMODE(os.stat(caminho).st_mode)


class DiretorioBaseTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.raiz = self.base / "estudos"

    def tearDown(self):
        self._tmp.cleanup()


class CriacaoExclusivaTest(DiretorioBaseTest):
    def test_diretorio_existente_e_recusado_sem_tocar_nele(self):
        pasta = self.raiz / SUBDIR / "exec-1"
        pasta.mkdir(parents=True)
        (pasta / "nota.txt").write_text("preservado", encoding="utf-8")
        with self.assertRaises(ExecucaoExistente):
            with DiretorioExecucao(self.raiz, "exec-1", agora=AGORA):
                pass
        self.assertEqual((pasta / "nota.txt").read_text(encoding="utf-8"), "preservado")

    def test_execucao_interrompida_grava_manifesto_falhou_e_propaga_o_erro(self):
        with self.assertRaises(RuntimeError):
            with DiretorioExecucao(self.raiz, "exec-2", agora=AGORA) as dirx:
                dirx.escrever("parcial.txt", b"x")
                raise RuntimeError("interrompido no meio da escrita")
        pasta = self.raiz / SUBDIR / "exec-2"
        import json

        manifesto = json.loads((pasta / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifesto["estado"], "falhou")
        self.assertEqual(manifesto["motivo"], "RuntimeError")
        self.assertIn("parcial.txt", manifesto["arquivos_parciais"])
        self.assertEqual(sorted(p.name for p in (self.raiz / SUBDIR).iterdir()), ["exec-2"])

    def test_bloco_que_sai_sem_concluir_grava_falhou(self):
        with DiretorioExecucao(self.raiz, "exec-3", agora=AGORA) as dirx:
            dirx.escrever("a.txt", b"a")
        import json

        manifesto = json.loads((self.raiz / SUBDIR / "exec-3" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifesto["estado"], "falhou")
        self.assertEqual(manifesto["motivo"], "saida_nao_concluida")

    def test_publicacao_por_renomeacao_atomica_sem_temporario_restante(self):
        with DiretorioExecucao(self.raiz, "exec-4", agora=AGORA) as dirx:
            dirx.escrever("a.txt", b"conteudo")
            dirx.concluir({"estado": "concluido"})
        pasta = self.raiz / SUBDIR / "exec-4"
        self.assertEqual(sorted(p.name for p in pasta.iterdir()), ["a.txt", "manifest.json"])
        self.assertEqual((pasta / "a.txt").read_bytes(), b"conteudo")
        self.assertEqual([p.name for p in (self.raiz / SUBDIR).iterdir()], ["exec-4"])


class PermissoesTest(DiretorioBaseTest):
    def test_diretorios_0700_e_arquivos_0600_conferidos_por_modo(self):
        with DiretorioExecucao(self.raiz, "exec-perm", agora=AGORA) as dirx:
            dirx.escrever("dados.jsonl", b"{}\n")
            dirx.concluir({"estado": "concluido"})
        pasta = self.raiz / SUBDIR / "exec-perm"
        self.assertEqual(_modo(self.raiz), 0o700)
        self.assertEqual(_modo(self.raiz / SUBDIR), 0o700)
        self.assertEqual(_modo(pasta), 0o700)
        self.assertEqual(_modo(pasta / "dados.jsonl"), 0o600)
        self.assertEqual(_modo(pasta / "manifest.json"), 0o600)

    def test_arquivo_gravado_com_umask_permissiva_ainda_sai_0600(self):
        antiga = os.umask(0o000)
        try:
            with DiretorioExecucao(self.raiz, "exec-umask", agora=AGORA) as dirx:
                dirx.escrever("x.txt", b"x")
                dirx.concluir({"estado": "concluido"})
        finally:
            os.umask(antiga)
        self.assertEqual(_modo(self.raiz / SUBDIR / "exec-umask" / "x.txt"), 0o600)


class ConfinamentoTest(DiretorioBaseTest):
    def test_symlink_do_subdiretorio_apontando_para_fora_da_raiz_e_recusado(self):
        externo = self.base / "fora"
        externo.mkdir()
        self.raiz.mkdir(parents=True)
        os.symlink(externo, self.raiz / SUBDIR)
        with self.assertRaises(CaminhoNaoConfinado):
            DiretorioExecucao(self.raiz, "exec-x", agora=AGORA)
        self.assertEqual(list(externo.iterdir()), [])

    def test_symlink_no_proprio_diretorio_da_execucao_e_recusado(self):
        externo = self.base / "fora-exec"
        externo.mkdir()
        (self.raiz / SUBDIR).mkdir(parents=True)
        os.symlink(externo, self.raiz / SUBDIR / "exec-y")
        with self.assertRaises(CaminhoNaoConfinado):
            DiretorioExecucao(self.raiz, "exec-y", agora=AGORA)

    def test_exec_id_com_quebra_de_linha_e_recusado(self):
        """L2: `$` aceita quebra final com match; a validação usa fullmatch."""
        for exec_id in ("abc\n", "exec-1\n", "ok\nx"):
            with self.subTest(exec_id=repr(exec_id)), self.assertRaises(CaminhoNaoConfinado):
                DiretorioExecucao(self.raiz, exec_id, agora=AGORA)

    def test_nome_de_arquivo_com_quebra_de_linha_e_recusado(self):
        with DiretorioExecucao(self.raiz, "exec-nome", agora=AGORA) as dirx:
            with self.assertRaises(CaminhoNaoConfinado):
                dirx.escrever("ok.txt\n", b"x")
            dirx.concluir({"estado": "concluido"})

    def test_symlink_criado_entre_init_e_enter_e_recusado(self):
        """M7: o destino é revalidado em __enter__, e nada é criado fora da raiz."""
        externo = self.base / "fora-m7"
        externo.mkdir()
        self.raiz.mkdir(parents=True)
        dirx = DiretorioExecucao(self.raiz, "exec-m7", agora=AGORA)
        os.symlink(externo, self.raiz / SUBDIR)
        with self.assertRaises(CaminhoNaoConfinado):
            dirx.__enter__()
        self.assertEqual(list(externo.iterdir()), [])

    def test_caminho_fora_da_raiz_e_exec_id_invalido_sao_recusados(self):
        for exec_id in ("../fora", "a/b", "..", ".oculto", "", "x" * 80, "com espaco"):
            with self.subTest(exec_id=exec_id), self.assertRaises(CaminhoNaoConfinado):
                DiretorioExecucao(self.raiz, exec_id, agora=AGORA)

    def test_raiz_relativa_e_recusada(self):
        with self.assertRaises(CaminhoNaoConfinado):
            DiretorioExecucao(Path("relativa/estudos"), "exec-z", agora=AGORA)

    def test_raiz_padrao_fica_fora_do_repositorio(self):
        raiz = raiz_configurada({})
        self.assertEqual(raiz.name, "legia-graphrag-estudos")
        self.assertFalse(str(raiz.resolve()).startswith(str(REPO)))
        self.assertEqual(raiz_configurada({"LEGIAG_ESTUDO_HOME": "/x/y"}), Path("/x/y"))


class CoberturaGitTest(DiretorioBaseTest):
    def _repo(self, gitignore: str | None) -> Path:
        repo = self.base / "repositorio"
        repo.mkdir()
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        if gitignore is not None:
            (repo / ".gitignore").write_text(gitignore, encoding="utf-8")
        return repo

    def test_saida_dentro_do_repositorio_sem_cobertura_de_ignore_e_recusada(self):
        repo = self._repo(gitignore=None)
        with self.assertRaises(SaidaNaoIgnorada):
            with DiretorioExecucao(repo / "estudos", "exec-git", agora=AGORA):
                pass
        self.assertFalse((repo / "estudos").exists())

    def test_saida_dentro_do_repositorio_com_cobertura_de_ignore_e_aceita(self):
        repo = self._repo(gitignore="estudos/\n")
        with DiretorioExecucao(repo / "estudos", "exec-git-ok", agora=AGORA) as dirx:
            dirx.escrever("x.txt", b"x")
            dirx.concluir({"estado": "concluido"})
        self.assertTrue((repo / "estudos" / SUBDIR / "exec-git-ok" / "x.txt").exists())


class CsvTest(DiretorioBaseTest):
    def test_celula_iniciada_por_caractere_de_formula_recebe_escape(self):
        self.assertEqual(escapar_celula("=HYPERLINK(\"http://x\")"), "'=HYPERLINK(\"http://x\")")
        self.assertEqual(escapar_celula("+1"), "'+1")
        self.assertEqual(escapar_celula("-2"), "'-2")
        self.assertEqual(escapar_celula("@SUM(1)"), "'@SUM(1)")
        self.assertEqual(escapar_celula("texto normal"), "texto normal")
        self.assertEqual(escapar_celula(None), "")

    def test_csv_gravado_e_lido_de_volta_com_escape_conferido(self):
        conteudo = escrever_csv_bytes(
            ["id", "trecho", "valor"],
            [["9001", "=cmd|' /C calc'!A0", 3], ["9002", "texto comum", -0.5], ["9003", "@evil", None], ["9004", "+soma", "x"]],
        )
        with DiretorioExecucao(self.raiz, "exec-csv", agora=AGORA) as dirx:
            dirx.escrever("relatorio.csv", conteudo)
            dirx.concluir({"estado": "concluido"})
        with open(self.raiz / SUBDIR / "exec-csv" / "relatorio.csv", encoding="utf-8", newline="") as arquivo:
            linhas = list(csv.reader(arquivo))
        self.assertEqual(linhas[0], ["id", "trecho", "valor"])
        self.assertEqual(linhas[1], ["9001", "'=cmd|' /C calc'!A0", "3"])
        self.assertEqual(linhas[2], ["9002", "texto comum", "'-0.5"])
        self.assertEqual(linhas[3], ["9003", "'@evil", ""])
        self.assertEqual(linhas[4], ["9004", "'+soma", "x"])


class VarreduraDeCredenciaisTest(DiretorioBaseTest):
    def test_padrao_de_senha_e_uri_com_credencial_sao_detectados(self):
        self.assertIn("uri_com_credencial", padroes_encontrados("conexao neo4j://legia_leitura:abc123@host:7687"))
        self.assertIn("atribuicao_de_senha_ou_segredo", padroes_encontrados('{"senha": "abc123xyz"}'))
        self.assertIn("atribuicao_de_senha_ou_segredo", padroes_encontrados("LEGIAG_LEITURA_SENHA=abc123xyz"))
        self.assertIn("senha_literal_em_cypher", padroes_encontrados("CREATE USER x SET PLAINTEXT PASSWORD 'abc123xyz'"))

    def test_padrao_de_atribuicao_pega_variavel_de_ambiente_e_nao_palavra_que_so_contem_a_chave(self):
        """Positivos: nome de variável com prefixo `_`. Negativos: a palavra-chave dentro de outra palavra."""
        positivos = [
            "LEGIAG_LEITURA_SENHA=abc123xyz",
            "NEO4J_PASSWORD: s3cr3tvalue",
            '{"senha": "abc123xyz"}',
            "senha=abc123xyz",
        ]
        for texto in positivos:
            with self.subTest(texto=texto):
                self.assertIn("atribuicao_de_senha_ou_segredo", padroes_encontrados(texto))
        negativos = [
            "contrassenha: 998877",
            "Os tokenizadores geram tokens: vários",
            "a senhas: nenhuma",
        ]
        for texto in negativos:
            with self.subTest(texto=texto):
                self.assertNotIn("atribuicao_de_senha_ou_segredo", padroes_encontrados(texto))

    def test_texto_limpo_passa_sem_achado(self):
        limpo = (
            '{"sha256": "3f2a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c3d2e1f0a",'
            ' "uri": "neo4j://sintetico.invalid:7687", "host": "sintetico.invalid:7687"}'
        )
        self.assertEqual(padroes_encontrados(limpo), [])

    def test_segredo_em_arquivo_impede_a_publicacao(self):
        with self.assertRaises(SegredoNaSaida):
            with DiretorioExecucao(self.raiz, "exec-seg", agora=AGORA) as dirx:
                dirx.escrever("vazado.txt", b"conexao: neo4j://u:senha-real@h:7687")
                dirx.concluir({"estado": "concluido"})
        pasta = self.raiz / SUBDIR / "exec-seg"
        # nada foi publicado: a reserva continua vazia e o arquivo com segredo fica no temporário
        self.assertEqual(list(pasta.iterdir()), [])
        temporarios = [p for p in (self.raiz / SUBDIR).iterdir() if p.name.startswith(".tmp-exec-seg-")]
        self.assertEqual(len(temporarios), 1)
        self.assertTrue((temporarios[0] / "vazado.txt").exists())

    def test_varredura_de_arquivo_encontra_segredo_e_passa_limpa_sem_segredo(self):
        with DiretorioExecucao(self.raiz, "exec-varre-suja", agora=AGORA) as suja:
            suja.escrever("suspeito.txt", b"URI: neo4j://legia_leitura:abc123xyz@host:7687\n")
            achados = suja.varrer_credenciais()
        self.assertEqual(list(achados), ["suspeito.txt"])
        self.assertIn("uri_com_credencial", achados["suspeito.txt"])

        with DiretorioExecucao(self.raiz, "exec-varre-limpa", agora=AGORA) as limpa:
            limpa.escrever("limpo.txt", b'{"uri": "neo4j://sintetico.invalid:7687"}\n')
            self.assertEqual(limpa.varrer_credenciais(), {})

    def test_relatorio_de_varredura_registra_arquivo_e_padrao_sem_conteudo(self):
        """B1 em nível de arquivo: o relatório lista arquivo e padrão, nunca o trecho casado."""
        with DiretorioExecucao(self.raiz, "exec-rel", agora=AGORA) as dirx:
            dirx.escrever("suspeito.txt", b"URI: neo4j://legia_leitura:abc123xyz@host:7687\n")
            dirx.escrever("limpo.txt", b"texto sem credencial\n")
            relatorio = dirx.relatorio_varredura(["limpo.txt", "suspeito.txt"])
        self.assertTrue(relatorio["executada"])
        self.assertEqual(relatorio["arquivos_varridos"], ["limpo.txt", "suspeito.txt"])
        self.assertEqual(list(relatorio["achados"]), ["suspeito.txt"])
        self.assertIn("uri_com_credencial", relatorio["achados"]["suspeito.txt"])
        self.assertNotIn("abc123xyz", repr(relatorio))

    def test_redacao_nao_deixa_passar_senha(self):
        texto = redigir("falhou em neo4j://usuario:senha-muito-secreta@host:7687 e token: abc1234567")
        self.assertNotIn("senha-muito-secreta", texto)
        self.assertNotIn("abc1234567", texto)
        self.assertIn("[REDIGIDO]", texto)


if __name__ == "__main__":
    unittest.main()
