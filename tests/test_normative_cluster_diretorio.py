"""Tarefa 1.4: diretório de execução seguro. Permissões, criação exclusiva, confinamento,
cobertura por git check-ignore, varredura de credenciais e escape de CSV. Sem servidor."""

from __future__ import annotations

import csv
import json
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
from src.normative_cluster.segredos import NOME_VALOR_EXATO, achados_saida_sistema, padroes_encontrados, redigir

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
        pasta.mkdir(parents=True, mode=0o700)
        self.raiz.chmod(0o700)
        (self.raiz / SUBDIR).chmod(0o700)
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
        self.raiz.mkdir(parents=True, mode=0o700)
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
        self.assertIn("atribuicao_de_credencial", padroes_encontrados('{"senha": "abc123xyz"}'))
        self.assertIn("atribuicao_de_credencial", padroes_encontrados("NEO4J_LEITURA_PASSWORD=abc123xyz"))
        self.assertIn("senha_literal_em_cypher", padroes_encontrados("CREATE USER x SET PLAINTEXT PASSWORD 'abc123xyz'"))

    def test_padrao_de_atribuicao_pega_variavel_de_ambiente_e_nao_palavra_que_so_contem_a_chave(self):
        """Positivos: nome de variável com prefixo `_`. Negativos: a palavra-chave dentro de outra palavra."""
        positivos = [
            "NEO4J_LEITURA_PASSWORD=abc123xyz",
            "NEO4J_PASSWORD: s3cr3tvalue",
            '{"senha": "abc123xyz"}',
            "senha=abc123xyz",
        ]
        for texto in positivos:
            with self.subTest(texto=texto):
                self.assertIn("atribuicao_de_credencial", padroes_encontrados(texto))
        negativos = [
            "contrassenha: 998877",
            "Os tokenizadores geram tokens: vários",
            "a senhas: nenhuma",
        ]
        for texto in negativos:
            with self.subTest(texto=texto):
                self.assertNotIn("atribuicao_de_credencial", padroes_encontrados(texto))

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
        """O relatório lista escopo e padrão por arquivo, e nunca o trecho casado nem o valor."""
        with DiretorioExecucao(self.raiz, "exec-rel", agora=AGORA) as dirx:
            dirx.escrever("suspeito.txt", b"URI: neo4j://legia_leitura:abc123xyz@host:7687\n")
            dirx.escrever("limpo.txt", b"texto sem credencial\n")
            relatorio = dirx.relatorio_varredura()
        self.assertTrue(relatorio["executada"])
        self.assertEqual(relatorio["verificacao_exata"], "nao_executada, valor de NEO4J_LEITURA_PASSWORD nao informado")
        self.assertEqual(relatorio["arquivos"]["limpo.txt"], {"escopo": "sistema", "achados": []})
        self.assertIn("uri_com_credencial", relatorio["arquivos"]["suspeito.txt"]["achados"])
        self.assertNotIn("abc123xyz", repr(relatorio))

    def test_arquivo_de_corpus_com_senha_dois_pontos_nao_aborta_e_e_contado_por_campo(self):
        """Decisão A: texto legítimo do corpus não aborta; o padrão genérico é contado no campo."""
        registro = {"id_norma": "9001", "full_text": "O candidato recebera a senha: ABC12345 no balcao.",
                    "chunks": [{"texto": "token: 12345 em outro trecho"}]}
        with DiretorioExecucao(self.raiz, "exec-corpus-ok", agora=AGORA, arquivos_corpus=["normas.jsonl"]) as dirx:
            dirx.escrever("normas.jsonl", (json.dumps(registro, ensure_ascii=False) + "\n").encode("utf-8"))
            relatorio = dirx.relatorio_varredura()
            self.assertEqual(dirx.varrer_credenciais(), {})
            dirx.concluir({"estado": "concluido"})
        entrada = relatorio["arquivos"]["normas.jsonl"]
        self.assertEqual(entrada["escopo"], "corpus")
        self.assertEqual(entrada["abortos"], {})
        self.assertEqual(entrada["contagens_por_campo"]["full_text"], {"atribuicao_de_credencial": 1})
        self.assertEqual(entrada["contagens_por_campo"]["chunks[].texto"], {"atribuicao_de_credencial": 1})
        self.assertNotIn("ABC12345", repr(relatorio))

    def test_arquivo_de_corpus_com_uri_com_credencial_aborta_sem_ecoar_o_valor(self):
        registro = {"id_norma": "9001", "full_text": "conexao neo4j://legia_leitura:abc123xyz@host:7687 citada"}
        with DiretorioExecucao(self.raiz, "exec-corpus-uri", agora=AGORA, arquivos_corpus=["normas.jsonl"]) as dirx:
            dirx.escrever("normas.jsonl", (json.dumps(registro, ensure_ascii=False) + "\n").encode("utf-8"))
            reprovados = dirx.varrer_credenciais()
        self.assertEqual(reprovados, {"normas.jsonl": ["full_text:uri_com_credencial"]})

    def test_arquivo_de_corpus_com_valor_exato_do_segredo_aborta_sem_ecoar_o_valor(self):
        segredo = "senha-sintetica-de-teste-123"
        registro = {"id_norma": "9001", "ementa": f"texto vazou {segredo} aqui"}
        with DiretorioExecucao(self.raiz, "exec-corpus-exato", agora=AGORA, arquivos_corpus=["normas.jsonl"],
                               segredos_exatos=[segredo]) as dirx:
            dirx.escrever("normas.jsonl", (json.dumps(registro, ensure_ascii=False) + "\n").encode("utf-8"))
            reprovados = dirx.varrer_credenciais()
            relatorio = dirx.relatorio_varredura()
        self.assertEqual(reprovados, {"normas.jsonl": ["ementa:valor_exato_do_segredo_configurado"]})
        self.assertEqual(relatorio["verificacao_exata"], "executada")
        self.assertNotIn(segredo, repr(relatorio))

    def test_valor_exato_e_casado_tambem_na_forma_escapada_em_json(self):
        segredo = 'pa"ss\\word-1234'
        registro = {"id_norma": "9001", "ementa": "x " + segredo + " y"}
        with DiretorioExecucao(self.raiz, "exec-escapado", agora=AGORA, arquivos_corpus=["normas.jsonl"],
                               segredos_exatos=[segredo]) as dirx:
            dirx.escrever("normas.jsonl", (json.dumps(registro, ensure_ascii=False) + "\n").encode("utf-8"))
            self.assertEqual(list(dirx.varrer_credenciais()), ["normas.jsonl"])

    def test_padrao_generico_em_saida_do_sistema_aborta(self):
        with DiretorioExecucao(self.raiz, "exec-sistema", agora=AGORA, arquivos_corpus=["normas.jsonl"]) as dirx:
            dirx.escrever("relacoes_normativas.jsonl", b'{"nota": "senha: ABC12345"}\n')
            reprovados = dirx.varrer_credenciais()
        self.assertEqual(reprovados, {"relacoes_normativas.jsonl": ["atribuicao_de_credencial"]})

    def test_linha_de_corpus_que_nao_e_json_e_varrida_como_saida_do_sistema(self):
        with DiretorioExecucao(self.raiz, "exec-nao-json", agora=AGORA, arquivos_corpus=["normas.jsonl"]) as dirx:
            dirx.escrever("normas.jsonl", b"nao e json senha: ABC12345\n")
            reprovados = dirx.varrer_credenciais()
        self.assertEqual(list(reprovados), ["normas.jsonl"])
        self.assertIn("linha 1", reprovados["normas.jsonl"][0])

    def test_falha_com_valor_sensivel_na_mensagem_grava_manifesto_redigido(self):
        segredo = "senha-sintetica-de-teste-123"
        with self.assertRaises(RuntimeError):
            with DiretorioExecucao(self.raiz, "exec-falha-redigida", agora=AGORA, segredos_exatos=[segredo]):
                raise RuntimeError(f"falhou ao usar {segredo}")
        manifesto = (self.raiz / SUBDIR / "exec-falha-redigida" / "manifest.json").read_text(encoding="utf-8")
        self.assertNotIn(segredo, manifesto)
        self.assertIn("[REDIGIDO]", manifesto)

    def test_valor_exato_sem_forma_de_padrao_e_achado_do_sistema(self):
        """F2: sem forma de padrão genérico, o valor exato ainda é achado. Mutar o append quebra este teste."""
        valor = "zq7-ALFA-9931"
        self.assertEqual(padroes_encontrados(f"x {valor} y"), [])
        self.assertEqual(achados_saida_sistema(f"x {valor} y", [valor]), [NOME_VALOR_EXATO])
        self.assertEqual(achados_saida_sistema("texto sem o valor", [valor]), [])

    def test_valor_exato_sem_padrao_aborta_em_arquivo_de_sistema_sem_ecoar(self):
        valor = "zq7-ALFA-9931"
        with self.assertRaises(SegredoNaSaida) as contexto:
            with DiretorioExecucao(self.raiz, "exec-f2-sist", agora=AGORA, segredos_exatos=[valor]) as dirx:
                dirx.escrever("relacoes_normativas.jsonl", f'{{"nota": "{valor}"}}\n'.encode("utf-8"))
                dirx.concluir({"estado": "concluido"})
        mensagem = str(contexto.exception)
        self.assertIn(f"relacoes_normativas.jsonl: {NOME_VALOR_EXATO}", mensagem)
        self.assertIn("nada foi publicado", mensagem)
        self.assertNotIn(valor, mensagem)
        self.assertEqual(list((self.raiz / SUBDIR / "exec-f2-sist").iterdir()), [])

    def test_valor_exato_so_no_manifesto_via_concluir_aborta_e_nao_publica(self):
        valor = "zq7-ALFA-9931"
        with self.assertRaises(SegredoNaSaida) as contexto:
            with DiretorioExecucao(self.raiz, "exec-f2-man", agora=AGORA, segredos_exatos=[valor]) as dirx:
                dirx.escrever("dados.jsonl", b'{"ok": 1}\n')
                dirx.concluir({"estado": "concluido", "nota": f"valor {valor}"})
        mensagem = str(contexto.exception)
        self.assertIn(f"manifest.json: {NOME_VALOR_EXATO}", mensagem)
        self.assertIn("nada foi publicado", mensagem)
        self.assertNotIn(valor, mensagem)
        pasta = self.raiz / SUBDIR / "exec-f2-man"
        self.assertEqual(list(pasta.iterdir()), [])  # reserva vazia: nada publicado
        temporario = next(p for p in (self.raiz / SUBDIR).iterdir() if p.name.startswith(".tmp-exec-f2-man-"))
        self.assertNotIn(valor, (temporario / "manifest.json").read_text(encoding="utf-8"))

    def test_redacao_nao_deixa_passar_senha(self):
        texto = redigir("falhou em neo4j://usuario:senha-muito-secreta@host:7687 e token: abc1234567")
        self.assertNotIn("senha-muito-secreta", texto)
        self.assertNotIn("abc1234567", texto)
        self.assertIn("[REDIGIDO]", texto)


if __name__ == "__main__":
    unittest.main()
