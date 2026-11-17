"""Tarefa 1.3 (parte [S]): exportação do retrato com driver falso, contrato e verificações.

Usa retrato sintético e driver falso. A extração real depende da credencial de leitura [D6].
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path

from src.normative_cluster.acesso import (
    AcessoLeitura,
    FonteIndisponivel,
    PrivilegioInsuficiente,
    TransacaoUnicaInviavel,
)
from src.normative_cluster.contrato import (
    RetratoInconsistente,
    montar_registros,
    verificar_arquivos_gravados,
    verificar_registros,
)
from src.normative_cluster import congelamento as cg
from src.normative_cluster.diretorio import ExecucaoExistente, SegredoNaSaida
from src.normative_cluster.lexico import LEXICO_SHA256
from src.normative_cluster.exportacao import _coletar, exportar_retrato
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from tests.normative_cluster_fakes import (
    FakeDriver,
    ServiceUnavailable,
    TransactionError,
    grafo_com,
)

AGORA = datetime(2026, 11, 8, 12, 0, 0, tzinfo=timezone.utc)
VERSOES_FIXAS = {"dependencias": [{"nome": "numpy", "medida": "2.4.4", "instalada": "2.4.4", "status": "igual"}], "ausentes": []}


def _acesso(driver: FakeDriver) -> AcessoLeitura:
    return AcessoLeitura(driver, "estudo_sintetico", host="sintetico.invalid:7687", ambiente="sintetico")


def _manifesto(pasta: Path) -> dict:
    return json.loads((pasta / "manifest.json").read_text(encoding="utf-8"))


def _linhas(pasta: Path, nome: str) -> list[dict]:
    return [json.loads(linha) for linha in (pasta / nome).read_text(encoding="utf-8").splitlines() if linha]


def _ids_falhas(erro: RetratoInconsistente) -> set[str]:
    return {v.id for v in erro.falhas}


class ExportacaoBaseTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name) / "estudos"
        self.grafo = gerar_grafo_sintetico(42)

    def tearDown(self):
        self._tmp.cleanup()

    def exportar(self, driver: FakeDriver, exec_id: str = "exec-1") -> Path:
        return exportar_retrato(_acesso(driver), self.raiz, exec_id, agora=AGORA, versoes=VERSOES_FIXAS)

    def pasta_exec(self, exec_id: str = "exec-1") -> Path:
        return self.raiz / "normative-cluster-comparison" / exec_id


class ExportacaoSucessoTest(ExportacaoBaseTest):
    def test_sucesso_publica_retrato_concluido_com_verificacoes_ok(self):
        destino = self.exportar(FakeDriver(self.grafo))
        self.assertEqual(destino, self.pasta_exec())
        manifesto = _manifesto(destino)
        self.assertEqual(manifesto["estado"], "concluido")
        self.assertEqual(manifesto["ambiente"], "sintetico")
        self.assertEqual(manifesto["origem"]["host"], "sintetico.invalid:7687")
        self.assertNotIn("neo4j://", json.dumps(manifesto))
        ids = [v["id"] for v in manifesto["verificacoes"]]
        self.assertEqual(sorted(ids), sorted(["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10", "C11", "C12"]))
        self.assertTrue(all(v["resultado"] == "ok" for v in manifesto["verificacoes"]))

    def test_contagens_e_arquivos_batem_com_o_grafo(self):
        destino = self.exportar(FakeDriver(self.grafo))
        normas = _linhas(destino, "normas.jsonl")
        self.assertEqual([n["id_norma"] for n in normas], ["9001", "9002"])
        self.assertEqual(len(_linhas(destino, "relacoes_normativas.jsonl")), 1)
        self.assertEqual(_linhas(destino, "relacoes_tema.jsonl"), [])
        manifesto = _manifesto(destino)
        self.assertEqual(manifesto["contagens"]["nos_norma"], 2)
        self.assertEqual(manifesto["contagens"]["chunks_vinculados"], 4)
        self.assertEqual(manifesto["contagens"]["relacoes_normativas_por_tipo"], {"REVOGA": 1})
        for nome, esperado in manifesto["arquivos"].items():
            dados = (destino / nome).read_bytes()
            self.assertEqual(hashlib.sha256(dados).hexdigest(), esperado["sha256"])

    def test_numero_e_ano_ficam_pendentes_e_nunca_vem_do_campo_data(self):
        destino = self.exportar(FakeDriver(self.grafo))
        for norma in _linhas(destino, "normas.jsonl"):
            self.assertIsNone(norma["numero"])
            self.assertIsNone(norma["ano"])
            self.assertEqual(norma["origem"]["ano"], "pendente:auditoria_2.1")
            self.assertTrue(norma["data"].startswith("2000-"), norma["data"])
        self.assertEqual(_manifesto(destino)["campos_pendentes"]["normas"], ["numero", "ano"])

    def test_limitacoes_declaradas_no_manifesto(self):
        destino = self.exportar(FakeDriver(self.grafo))
        limitacoes = " ".join(_manifesto(destino)["limitacoes"])
        self.assertIn("[DI]", limitacoes)
        self.assertIn("hipótese", limitacoes)

    def test_transacao_unica_e_consultas_da_lista_fechada(self):
        driver = FakeDriver(self.grafo)
        self.exportar(driver)
        self.assertEqual(driver.transacoes, 1)
        self.assertEqual(len(driver.sessoes), 1)
        self.assertTrue(all(s["default_access_mode"] == "READ" for s in driver.sessoes))
        from src.normative_cluster.acesso import CONSULTAS

        self.assertTrue(set(driver.consultas) <= set(CONSULTAS))

    def test_versao_do_servidor_vem_da_consulta(self):
        destino = self.exportar(FakeDriver(self.grafo))
        servidor = _manifesto(destino)["origem"]["versao_servidor"]
        self.assertEqual(servidor["versoes"], ["0.0.0-sintetico"])
        self.assertTrue(servidor["verificada_por_consulta"])


class ExportacaoFalhasTest(ExportacaoBaseTest):
    def _falhou(self, exec_id: str = "exec-1") -> dict:
        manifesto = _manifesto(self.pasta_exec(exec_id))
        self.assertEqual(manifesto["estado"], "falhou")
        return manifesto

    def test_fonte_indisponivel_grava_falhou_e_nao_publica_dados(self):
        driver = FakeDriver(self.grafo, falha_sessao=ServiceUnavailable("sem rota"))
        with self.assertRaises(FonteIndisponivel):
            self.exportar(driver)
        manifesto = self._falhou()
        self.assertEqual(manifesto["motivo"], "FonteIndisponivel")
        self.assertFalse((self.pasta_exec() / "normas.jsonl").exists())

    def test_manifesto_de_falha_carrega_os_hashes_do_congelamento(self):
        """L8-N1: falha depois da reserva grava no manifesto `falhou` o mesmo bloco de congelamento da execução concluída."""
        driver = FakeDriver(self.grafo, falha_sessao=ServiceUnavailable("sem rota"))
        with self.assertRaises(FonteIndisponivel):
            self.exportar(driver)
        manifesto = self._falhou()
        self.assertTrue({"schema_version", "estado", "data_utc", "motivo", "mensagem", "detalhes", "arquivos_parciais"} <= set(manifesto))
        congelamento = manifesto["detalhes"]["congelamento"]
        self.assertEqual(congelamento["regras"]["sha256"], cg.REGRAS_V2_SHA256)
        self.assertEqual(congelamento["stopwords_efetivas"]["sha256"], cg.STOPWORDS_EFETIVAS_SHA256)
        self.assertEqual(congelamento["lexico"]["sha256"], LEXICO_SHA256)
        self.exportar(FakeDriver(self.grafo), "exec-2")
        self.assertEqual(congelamento, _manifesto(self.pasta_exec("exec-2"))["congelamento"])

    def test_transacao_unica_inviavel_para_e_registra_limitacao(self):
        driver = FakeDriver(self.grafo, falha_execute_read=TransactionError("sem snapshot"))
        with self.assertRaises(TransacaoUnicaInviavel):
            self.exportar(driver)
        self.assertEqual(self._falhou()["motivo"], "TransacaoUnicaInviavel")

    def test_snapshot_inconsistente_recusa_e_nomeia_c8(self):
        driver = FakeDriver(self.grafo, prefixo_extra=1)
        with self.assertRaises(RetratoInconsistente) as contexto:
            self.exportar(driver)
        self.assertIn("C8", _ids_falhas(contexto.exception))
        manifesto = self._falhou()
        falhas = [v for v in manifesto["detalhes"]["verificacoes"] if v["resultado"] == "falhou"]
        self.assertIn("C8", {v["id"] for v in falhas})
        self.assertFalse((self.pasta_exec() / "normas.jsonl").exists())

    def test_relacao_com_alvo_fora_do_retrato_recusa_e_nomeia_c4(self):
        driver = FakeDriver(self.grafo, omitir_normas=("9001",))
        with self.assertRaises(RetratoInconsistente) as contexto:
            self.exportar(driver)
        self.assertIn("C4", _ids_falhas(contexto.exception))
        self.assertEqual(self._falhou()["motivo"], "RetratoInconsistente")

    def test_privilegio_acima_de_leitura_aborta_antes_de_ler_dados(self):
        driver = FakeDriver(self.grafo, usuario_linhas=[{"user": "legia_leitura", "roles": ["admin", "reader", "PUBLIC"]}])
        with self.assertRaises(PrivilegioInsuficiente):
            self.exportar(driver)
        self.assertEqual(driver.consultas, ["usuario_corrente"])
        self.assertEqual(self._falhou()["motivo"], "PrivilegioInsuficiente")

    def test_diretorio_existente_nao_e_sobrescrito_nem_consulta_a_origem(self):
        pasta = self.pasta_exec()
        pasta.mkdir(parents=True)
        self.raiz.chmod(0o700)
        pasta.parent.chmod(0o700)
        sentinela = pasta / "sentinela.txt"
        sentinela.write_text("nao apagar", encoding="utf-8")
        driver = FakeDriver(self.grafo)
        with self.assertRaises(ExecucaoExistente):
            self.exportar(driver)
        self.assertEqual(sentinela.read_text(encoding="utf-8"), "nao apagar")
        self.assertEqual(sorted(p.name for p in pasta.iterdir()), ["sentinela.txt"])
        self.assertEqual(driver.sessoes, [])

    def test_contagem_do_inventario_divergente_recusa_e_nomeia_c2(self):
        driver = FakeDriver(self.grafo, inventario_extra={("REVOGA", "Norma", "Norma"): 1})
        with self.assertRaises(RetratoInconsistente) as contexto:
            self.exportar(driver)
        self.assertIn("C2", _ids_falhas(contexto.exception))


class OrdemDosChunksTest(ExportacaoBaseTest):
    def test_ordem_por_split_inteiro_com_desempate_pelo_indice_do_id_e_divergencia_sem_reordenar(self):
        chunks = (
            {"chunk_id": "9001-chunk-0001", "id_norma": "9001", "split": 0, "texto": "a"},
            {"chunk_id": "9001-chunk-0000", "id_norma": "9001", "split": "0", "texto": "b"},
            {"chunk_id": "9001-chunk-0002", "id_norma": "9001", "split": 1, "texto": "c"},
        ) + tuple(c for c in self.grafo.chunks if c["id_norma"] == "9002")
        next_chunk = (("9001-chunk-0001", "9001-chunk-0002"), ("9001-chunk-0002", "9001-chunk-0000"), ("9002-chunk-0000", "9002-chunk-0001"))
        driver = FakeDriver(grafo_com(self.grafo, chunks=chunks, next_chunk=next_chunk))
        destino = self.exportar(driver)

        norma_9001 = next(n for n in _linhas(destino, "normas.jsonl") if n["id_norma"] == "9001")
        ordem = [c["chunk_id"] for c in norma_9001["chunks"]]
        self.assertEqual(ordem, ["9001-chunk-0000", "9001-chunk-0001", "9001-chunk-0002"])
        self.assertEqual(norma_9001["chunks"][0]["split_bruto"], "0")
        self.assertEqual(norma_9001["chunks"][0]["tipo_split_bruto"], "str")
        self.assertEqual(norma_9001["chunks"][0]["split"], 0)

        divergencias = _manifesto(destino)["ordem_chunks"]["divergencias_next_chunk"]
        motivos = {d["motivo"] for d in divergencias if d.get("norma") == "9001"}
        self.assertIn("ausente em NEXT_CHUNK", motivos)
        self.assertIn("NEXT_CHUNK fora da ordem declarada", motivos)

    def test_split_nao_convertivel_recusa_e_nomeia_c9(self):
        chunks = ({"chunk_id": "9001-chunk-0000", "id_norma": "9001", "split": "x", "texto": "a"},) + tuple(
            c for c in self.grafo.chunks if c["id_norma"] == "9002"
        )
        with self.assertRaises(RetratoInconsistente) as contexto:
            self.exportar(FakeDriver(grafo_com(self.grafo, chunks=chunks)))
        self.assertIn("C9", _ids_falhas(contexto.exception))


class VerificacoesUnitariasTest(unittest.TestCase):
    """Cada verificação falha quando o registro está errado, sem precisar de disco."""

    def setUp(self):
        from src.normative_cluster.acesso import AcessoLeitura as _A

        self.grafo = gerar_grafo_sintetico(42)
        acessado = _A(FakeDriver(self.grafo), "estudo_sintetico", host="h", ambiente="sintetico")
        self.bruto = acessado.transacao_unica(_coletar)
        self.registros = montar_registros(self.bruto)
        self.usuario = self.bruto.usuario
        self.modos = ["READ"]
        self.consultas = ["usuario_corrente"]

    def _verificar(self, registros=None, **kw):
        base = {"usuario": self.usuario, "modos_de_sessao": self.modos, "consultas_executadas": self.consultas, "modo_leitura": "READ"}
        base.update(kw)
        return {v.id: v for v in verificar_registros(registros or self.registros, **base)}

    def test_base_valida_passa_todas(self):
        self.assertTrue(all(v.ok for v in self._verificar().values()))

    def test_identificador_duplicado_falha_c1(self):
        import dataclasses

        norma = dict(self.registros.normas[0])
        registros = dataclasses.replace(self.registros, normas=[norma, dict(norma)] + self.registros.normas[1:])
        self.assertFalse(self._verificar(registros)["C1"].ok)

    def test_constraint_ausente_falha_c1(self):
        import dataclasses

        registros = dataclasses.replace(self.registros, constraints=[])
        self.assertFalse(self._verificar(registros)["C1"].ok)

    def test_relacao_normativa_com_alvo_de_outro_rotulo_falha_c5(self):
        import dataclasses

        rel = dict(self.registros.relacoes_normativas[0], rotulos_destino=["Tema"])
        registros = dataclasses.replace(self.registros, relacoes_normativas=[rel])
        self.assertFalse(self._verificar(registros)["C5"].ok)

    def test_relacao_tematica_com_destino_norma_falha_c5(self):
        import dataclasses

        rel = {"id_origem": "9002", "tipo": "MENTIONS", "id_destino_no": "x", "rotulos_origem": ["Norma"], "rotulos_destino": ["Norma"], "propriedades": {}, "fonte": "grafo_existente"}
        registros = dataclasses.replace(self.registros, relacoes_tema=[rel])
        self.assertFalse(self._verificar(registros)["C5"].ok)

    def test_escrita_ou_consulta_fora_da_lista_falha_c7(self):
        self.assertFalse(self._verificar(modos_de_sessao=["WRITE"])["C7"].ok)
        self.assertFalse(self._verificar(consultas_executadas=["apagar_tudo"])["C7"].ok)
        self.assertFalse(self._verificar(modos_de_sessao=[])["C7"].ok)

    def test_perfil_com_admin_falha_c10(self):
        self.assertFalse(self._verificar(usuario=[{"user": "legia_leitura", "roles": ["admin", "reader"]}])["C10"].ok)

    def test_hash_e_contagem_conferidas_depois_de_gravar(self):
        conteudo = b'{"a":1}\n'
        arquivos = {"normas.jsonl": {"sha256": hashlib.sha256(conteudo).hexdigest(), "bytes": len(conteudo), "registros": 1}}
        self.assertTrue(verificar_arquivos_gravados({"normas.jsonl": conteudo}, arquivos)[0].ok)
        self.assertFalse(verificar_arquivos_gravados({"normas.jsonl": conteudo + b"x"}, arquivos)[0].ok)
        self.assertFalse(verificar_arquivos_gravados({"normas.jsonl": b'{"a":1}\n{"b":2}\n'}, arquivos)[0].ok)
        self.assertFalse(verificar_arquivos_gravados({}, arquivos)[0].ok)



class RegistroDaVarreduraETiposTest(ExportacaoBaseTest):
    """Correções da revisão: B1 (varredura no manifesto), M2 (modo solicitado), M1 (C11), M4 (C12), M6."""

    def test_manifesto_registra_a_varredura_executada_com_arquivos_e_padroes(self):
        destino = self.exportar(FakeDriver(self.grafo))
        varredura = _manifesto(destino)["varredura_credenciais"]
        self.assertTrue(varredura["executada"])
        self.assertEqual(sorted(varredura["arquivos"]), ["normas.jsonl", "relacoes_normativas.jsonl", "relacoes_tema.jsonl"])
        self.assertEqual(varredura["arquivos"]["normas.jsonl"]["escopo"], "corpus")
        self.assertEqual(varredura["arquivos"]["relacoes_normativas.jsonl"]["escopo"], "sistema")
        self.assertIn("atribuicao_de_credencial", varredura["padroes_verificados"])
        self.assertIn("uri_com_credencial", varredura["padroes_verificados"])
        self.assertEqual(varredura["verificacao_exata"], "nao_executada, valor de NEO4J_LEITURA_PASSWORD nao informado")
        self.assertIn("manifesto", varredura["escopo_final"])

    def test_texto_legitimo_com_senha_dois_pontos_publica_e_fica_contado_no_manifesto(self):
        norma = dict(self.grafo.normas[0], full_text="O candidato recebera a senha: ABC12345 no balcao.")
        destino = self.exportar(FakeDriver(grafo_com(self.grafo, normas=(norma,) + self.grafo.normas[1:])))
        manifesto = _manifesto(destino)
        self.assertEqual(manifesto["estado"], "concluido")
        entrada = manifesto["varredura_credenciais"]["arquivos"]["normas.jsonl"]
        self.assertEqual(entrada["abortos"], {})
        self.assertEqual(entrada["contagens_por_campo"]["full_text"], {"atribuicao_de_credencial": 1})

    def test_valor_exato_da_senha_no_corpus_aborta_e_nao_e_gravado(self):
        from tests.normative_cluster_fakes import ambiente_leitura_de_teste

        segredo = ambiente_leitura_de_teste()["NEO4J_LEITURA_PASSWORD"]
        norma = dict(self.grafo.normas[0], ementa=f"ementa com {segredo}")
        with self.assertRaises(SegredoNaSaida) as contexto:
            exportar_retrato(
                _acesso(FakeDriver(grafo_com(self.grafo, normas=(norma,) + self.grafo.normas[1:]))),
                self.raiz, "vazou", agora=AGORA, versoes=VERSOES_FIXAS, segredos_exatos=(segredo,),
            )
        self.assertNotIn(segredo, str(contexto.exception))
        self.assertIn("ementa:valor_exato_do_segredo_configurado", str(contexto.exception))
        self.assertFalse((self.pasta_exec("vazou") / "normas.jsonl").exists())
        for arquivo in self.pasta_exec("vazou").iterdir():
            self.assertNotIn(segredo, arquivo.read_text(encoding="utf-8"), arquivo.name)

    def test_uri_com_credencial_no_corpus_aborta(self):
        norma = dict(self.grafo.normas[0], full_text="ver neo4j://legia_leitura:abc123xyz@host:7687")
        with self.assertRaises(SegredoNaSaida) as contexto:
            self.exportar(FakeDriver(grafo_com(self.grafo, normas=(norma,) + self.grafo.normas[1:])), "uri")
        self.assertIn("full_text:uri_com_credencial", str(contexto.exception))
        self.assertNotIn("abc123xyz", str(contexto.exception))

    def test_padrao_generico_em_saida_do_sistema_aborta_na_exportacao(self):
        relacao = dict(self.grafo.relacoes_normativas[0], propriedades={"weight": 1.0, "nota": "senha: ABC12345"})
        with self.assertRaises(SegredoNaSaida) as contexto:
            self.exportar(FakeDriver(grafo_com(self.grafo, relacoes_normativas=(relacao,))), "sistema")
        self.assertIn("relacoes_normativas.jsonl: atribuicao_de_credencial", str(contexto.exception))

    def test_valor_exato_informado_fica_registrado_como_executado_sem_ecoar_o_valor(self):
        from tests.normative_cluster_fakes import ambiente_leitura_de_teste

        segredo = ambiente_leitura_de_teste()["NEO4J_LEITURA_PASSWORD"]
        destino = exportar_retrato(_acesso(FakeDriver(self.grafo)), self.raiz, "com-segredo", agora=AGORA,
                                   versoes=VERSOES_FIXAS, segredos_exatos=(segredo,))
        varredura = _manifesto(destino)["varredura_credenciais"]
        self.assertEqual(varredura["verificacao_exata"], "executada")
        for arquivo in destino.iterdir():
            self.assertNotIn(segredo, arquivo.read_text(encoding="utf-8"), arquivo.name)

    def test_nulos_sao_contados_no_manifesto_para_ratificacao_sem_falhar_a_exportacao(self):
        """M4: nulo não é julgado pela verificação de tipo; é contado para o planejador decidir (M4 e M5)."""
        norma = dict(self.grafo.normas[0], full_text=None)
        destino = self.exportar(FakeDriver(grafo_com(self.grafo, normas=(norma,) + self.grafo.normas[1:])))
        manifesto = _manifesto(destino)
        self.assertEqual(manifesto["estado"], "concluido")
        self.assertEqual(manifesto["contagens"]["nulos_por_campo"]["full_text"], 1)
        self.assertEqual(manifesto["contagens"]["nulos_por_campo"]["numero"], 2)

    def test_tipo_nulo_publica_e_e_contado_sem_abortar_a_extracao(self):
        """F1: nulo em tipo é aceito e contado, como ementa nula (ratificação pendente do planejador)."""
        norma = dict(self.grafo.normas[0], tipo=None)
        destino = self.exportar(FakeDriver(grafo_com(self.grafo, normas=(norma,) + self.grafo.normas[1:])), "f1")
        manifesto = _manifesto(destino)
        self.assertEqual(manifesto["estado"], "concluido")
        self.assertEqual(manifesto["contagens"]["nulos_por_campo"]["tipo"], 1)
        self.assertIsNone(_linhas(destino, "normas.jsonl")[0]["tipo"])

    def test_valor_exato_sem_forma_de_padrao_em_relacao_aborta_a_exportacao_sem_ecoar(self):
        """F2 no nível da exportação: o valor exato aborta mesmo sem forma de padrão genérico."""
        valor = "zq7-ALFA-9931"
        relacao = dict(self.grafo.relacoes_normativas[0], propriedades={"weight": 1.0, "nota": valor})
        with self.assertRaises(SegredoNaSaida) as contexto:
            exportar_retrato(
                _acesso(FakeDriver(grafo_com(self.grafo, relacoes_normativas=(relacao,)))),
                self.raiz, "f2-exp", agora=AGORA, versoes=VERSOES_FIXAS, segredos_exatos=(valor,),
            )
        mensagem = str(contexto.exception)
        self.assertIn("relacoes_normativas.jsonl: valor_exato_do_segredo_configurado", mensagem)
        self.assertNotIn(valor, mensagem)
        self.assertEqual(list(self.pasta_exec("f2-exp").iterdir()), [])

    def test_falha_depois_da_varredura_publica_manifesto_de_falha_com_o_relatorio(self):
        """F4: a varredura registrada antes de concluir não se perde no manifesto de falha publicado."""
        with mock.patch("src.normative_cluster.exportacao._montar_manifesto", side_effect=RuntimeError("falha simulada")):
            with self.assertRaises(RuntimeError):
                self.exportar(FakeDriver(self.grafo), "f4-publicado")
        manifesto = _manifesto(self.pasta_exec("f4-publicado"))
        self.assertEqual(manifesto["estado"], "falhou")
        self.assertEqual(manifesto["motivo"], "RuntimeError")
        detalhes = manifesto["detalhes"]
        self.assertTrue(detalhes["varredura_credenciais"]["executada"])
        self.assertIn("normas.jsonl", detalhes["varredura_credenciais"]["arquivos"])
        self.assertIn("verificacoes", detalhes)

    def test_aborto_por_segredo_depois_da_varredura_mantem_relatorio_no_temporario(self):
        """F4 e F5: no aborto por segredo nada é publicado; o temporário guarda o manifesto de falha e o relatório."""
        from tests.normative_cluster_fakes import ambiente_leitura_de_teste

        segredo = ambiente_leitura_de_teste()["NEO4J_LEITURA_PASSWORD"]
        norma = dict(self.grafo.normas[0], ementa=f"ementa com {segredo}")
        with self.assertRaises(SegredoNaSaida):
            exportar_retrato(
                _acesso(FakeDriver(grafo_com(self.grafo, normas=(norma,) + self.grafo.normas[1:]))),
                self.raiz, "f4-temp", agora=AGORA, versoes=VERSOES_FIXAS, segredos_exatos=(segredo,),
            )
        temporarios = [p for p in (self.raiz / "normative-cluster-comparison").iterdir() if p.name.startswith(".tmp-f4-temp-")]
        self.assertEqual(len(temporarios), 1)
        manifesto_texto = (temporarios[0] / "manifest.json").read_text(encoding="utf-8")
        manifesto = json.loads(manifesto_texto)
        self.assertEqual(manifesto["estado"], "falhou")
        abortos = manifesto["detalhes"]["varredura_credenciais"]["arquivos"]["normas.jsonl"]["abortos"]
        self.assertEqual(abortos, {"ementa": ["valor_exato_do_segredo_configurado"]})
        self.assertNotIn(segredo, manifesto_texto)
        self.assertEqual(list(self.pasta_exec("f4-temp").iterdir()), [])

    def test_manifesto_declara_modo_solicitado_e_nao_confirmado_pelo_servidor(self):
        acesso = _manifesto(self.exportar(FakeDriver(self.grafo)))["acesso"]
        self.assertEqual(acesso["modo_solicitado_ao_driver"], "READ")
        self.assertFalse(acesso["confirmado_pelo_servidor"])
        self.assertNotIn("modo_sessao", acesso)

    def test_manifesto_tem_contagem_de_relacoes_tema_por_rotulo_de_destino(self):
        contagens = _manifesto(self.exportar(FakeDriver(self.grafo)))["contagens"]
        self.assertEqual(contagens["relacoes_tema_por_rotulo_destino"], {})

    def test_c11_falha_quando_a_contagem_independente_nao_bate(self):
        import dataclasses

        from src.normative_cluster.contrato import montar_registros as _m
        from src.normative_cluster.acesso import AcessoLeitura as _A

        acessado = _A(FakeDriver(self.grafo), "estudo_sintetico", host="h", ambiente="sintetico")
        registros = _m(acessado.transacao_unica(_coletar))
        registros_errados = dataclasses.replace(registros, rotulos={"Norma": 3, "Chunk": 4})
        verif = {v.id: v for v in verificar_registros(
            registros_errados, usuario=[{"user": "legia_leitura", "roles": ["reader", "PUBLIC"]}],
            modos_de_sessao=["READ"], consultas_executadas=["usuario_corrente"], modo_leitura="READ")}
        self.assertFalse(verif["C11"].ok)
        self.assertIn("contagem independente", verif["C11"].detalhe)

    def test_c11_falha_com_extremo_de_relacao_fora_do_conjunto_de_normas(self):
        import dataclasses

        from src.normative_cluster.contrato import montar_registros as _m
        from src.normative_cluster.acesso import AcessoLeitura as _A

        acessado = _A(FakeDriver(self.grafo), "estudo_sintetico", host="h", ambiente="sintetico")
        registros = _m(acessado.transacao_unica(_coletar))
        rel = dict(registros.relacoes_normativas[0], id_destino="9999")
        verif = {v.id: v for v in verificar_registros(
            dataclasses.replace(registros, relacoes_normativas=[rel]), usuario=[{"user": "legia_leitura", "roles": ["reader", "PUBLIC"]}],
            modos_de_sessao=["READ"], consultas_executadas=["usuario_corrente"], modo_leitura="READ")}
        self.assertFalse(verif["C11"].ok)
        self.assertIn("fora do conjunto", verif["C11"].detalhe)

    def test_c12_nomeia_tipo_errado_em_campo_de_norma(self):
        import dataclasses

        from src.normative_cluster.contrato import montar_registros as _m
        from src.normative_cluster.acesso import AcessoLeitura as _A

        acessado = _A(FakeDriver(self.grafo), "estudo_sintetico", host="h", ambiente="sintetico")
        registros = _m(acessado.transacao_unica(_coletar))
        norma_errada = dict(registros.normas[0], ementa=12345)
        verif = {v.id: v for v in verificar_registros(
            dataclasses.replace(registros, normas=[norma_errada] + registros.normas[1:]),
            usuario=[{"user": "legia_leitura", "roles": ["reader", "PUBLIC"]}],
            modos_de_sessao=["READ"], consultas_executadas=["usuario_corrente"], modo_leitura="READ")}
        self.assertFalse(verif["C12"].ok)
        self.assertIn("ementa", verif["C12"].detalhe)

    def test_c12_aceita_tipo_nulo_e_reprova_tipo_presente_de_tipo_errado(self):
        import dataclasses

        from src.normative_cluster.contrato import montar_registros as _m
        from src.normative_cluster.acesso import AcessoLeitura as _A

        acessado = _A(FakeDriver(self.grafo), "estudo_sintetico", host="h", ambiente="sintetico")
        registros = _m(acessado.transacao_unica(_coletar))

        def c12(norma):
            verif = {v.id: v for v in verificar_registros(
                dataclasses.replace(registros, normas=[norma] + registros.normas[1:]),
                usuario=[{"user": "legia_leitura", "roles": ["reader", "PUBLIC"]}],
                modos_de_sessao=["READ"], consultas_executadas=["usuario_corrente"], modo_leitura="READ")}
            return verif["C12"]

        self.assertTrue(c12(dict(registros.normas[0], tipo=None)).ok)
        reprovado = c12(dict(registros.normas[0], tipo=5))
        self.assertFalse(reprovado.ok)
        self.assertIn("tipo", reprovado.detalhe)

    def test_c12_aceita_nulos_que_o_contrato_permite(self):
        import dataclasses

        from src.normative_cluster.contrato import montar_registros as _m
        from src.normative_cluster.acesso import AcessoLeitura as _A

        acessado = _A(FakeDriver(self.grafo), "estudo_sintetico", host="h", ambiente="sintetico")
        registros = _m(acessado.transacao_unica(_coletar))
        norma = dict(registros.normas[0], full_text=None, ementa=None, orgao=None, numero=None, ano=None)
        verif = {v.id: v for v in verificar_registros(
            dataclasses.replace(registros, normas=[norma] + registros.normas[1:]),
            usuario=[{"user": "legia_leitura", "roles": ["reader", "PUBLIC"]}],
            modos_de_sessao=["READ"], consultas_executadas=["usuario_corrente"], modo_leitura="READ")}
        self.assertTrue(verif["C12"].ok, verif["C12"].detalhe)


class IsolamentoNoSubgrafoTest(unittest.TestCase):
    """regras.md §15: as três parcelas fecham no total de normas, medidas nas duas direções."""

    def test_parcelas_com_relacao_autorrelacao_e_sem_relacao(self):
        from src.normative_cluster.contrato import isolamento_no_subgrafo_normativo as iso

        relacoes = [
            {"id_origem": "9002", "id_destino": "9001"},
            {"id_origem": "9003", "id_destino": "9003"},
        ]
        resultado = iso(["9001", "9002", "9003", "9004"], relacoes)
        self.assertEqual(resultado["com_relacao_nao_autorrelativa"], 2)
        self.assertEqual(resultado["apenas_autorrelacao"], 1)
        self.assertEqual(resultado["sem_relacao_normativa"], 1)
        self.assertEqual(resultado["total"], 4)
        self.assertEqual(
            resultado["com_relacao_nao_autorrelativa"] + resultado["apenas_autorrelacao"] + resultado["sem_relacao_normativa"],
            resultado["total"],
        )

    def test_autorrelacao_junto_de_relacao_real_nao_vira_parcela_propria(self):
        from src.normative_cluster.contrato import isolamento_no_subgrafo_normativo as iso

        relacoes = [{"id_origem": "9001", "id_destino": "9002"}, {"id_origem": "9001", "id_destino": "9001"}]
        resultado = iso(["9001", "9002"], relacoes)
        self.assertEqual((resultado["com_relacao_nao_autorrelativa"], resultado["apenas_autorrelacao"]), (2, 0))

    def test_retrato_com_norma_isolada_passa_c11_e_registra_parcelas(self):
        grafo = grafo_com(
            self.grafo_base(),
            normas=self.grafo_base().normas + ({"id_norma": "9003", "tipo": "Norma", "data": None, "orgao": None, "ementa": "e", "full_text": "t"},),
        )
        from src.normative_cluster.acesso import AcessoLeitura as _A

        acessado = _A(FakeDriver(grafo), "estudo_sintetico", host="h", ambiente="sintetico")
        registros = montar_registros(acessado.transacao_unica(_coletar))
        verif = {v.id: v for v in verificar_registros(registros, usuario=[{"user": "legia_leitura", "roles": ["reader", "PUBLIC"]}], modos_de_sessao=["READ"], consultas_executadas=["usuario_corrente"], modo_leitura="READ")}
        self.assertTrue(verif["C11"].ok)
        self.assertEqual(registros.normas[-1]["id_norma"], "9003")

    def grafo_base(self):
        return gerar_grafo_sintetico(42)



class IdentificadorNuloTest(ExportacaoBaseTest):
    """Correção N1 da revisão do lote 1: identificador nulo é recusado com C12, nunca vira 'None' publicado."""

    def _bruto(self, grafo):
        return AcessoLeitura(FakeDriver(grafo), "estudo_sintetico", host="h", ambiente="sintetico").transacao_unica(_coletar)

    def test_montar_recusa_id_norma_nulo_com_c12_e_nao_produz_registros(self):
        norma = dict(self.grafo.normas[0], id_norma=None)
        with self.assertRaises(RetratoInconsistente) as contexto:
            montar_registros(self._bruto(grafo_com(self.grafo, normas=(norma,) + self.grafo.normas[1:])))
        self.assertEqual(_ids_falhas(contexto.exception), {"C12"})
        self.assertIn("normas[0].id_norma", str(contexto.exception))

    def test_chunk_com_id_norma_nulo_e_nomeado_como_c12_e_nao_como_orfao_c4(self):
        chunk_nulo = {"chunk_id": "9001-chunk-0009", "id_norma": None, "split": 9, "texto": "x"}
        with self.assertRaises(RetratoInconsistente) as contexto:
            montar_registros(self._bruto(grafo_com(self.grafo, chunks=(chunk_nulo,) + self.grafo.chunks)))
        self.assertEqual(_ids_falhas(contexto.exception), {"C12"})
        self.assertIn("chunks[0].id_norma", str(contexto.exception))

    def test_relacao_com_campo_de_identidade_ou_tipo_nulo_e_recusada_em_c12(self):
        relacao_base = self.grafo.relacoes_normativas[0]
        for campo in ("id_origem", "id_destino", "tipo"):
            with self.subTest(campo=campo):
                relacao = dict(relacao_base, **{campo: None})
                # o bruto é alterado só nesta relação: o driver falso não ordena inventário com tipo nulo
                bruto = dataclasses.replace(self._bruto(self.grafo), relacoes_normativas=[relacao])
                with self.assertRaises(RetratoInconsistente) as contexto:
                    montar_registros(bruto)
                self.assertEqual(_ids_falhas(contexto.exception), {"C12"})
                self.assertIn(f"relacoes_normativas[0].{campo}", str(contexto.exception))

    def test_nulo_em_next_chunk_e_em_relacao_tematica_e_recusado_sem_gerar_none(self):
        with self.assertRaises(RetratoInconsistente) as contexto:
            montar_registros(self._bruto(grafo_com(self.grafo, next_chunk=((None, "9001-chunk-0001"),))))
        self.assertEqual(_ids_falhas(contexto.exception), {"C12"})
        tema = {"id_origem": "9001", "tipo": "REGULAMENTA", "id_destino_no": None, "rotulos_destino": ["Tema"], "propriedades": {}}
        with self.assertRaises(RetratoInconsistente) as contexto:
            montar_registros(self._bruto(grafo_com(self.grafo, relacoes_tema=(tema,))))
        self.assertIn("relacoes_tema[0].id_destino_no", str(contexto.exception))

    def test_exportacao_com_id_nulo_nao_publica_retrato_e_grava_falhou(self):
        norma = dict(self.grafo.normas[0], id_norma=None)
        exec_id = "n1-norma-nula"
        with self.assertRaises(RetratoInconsistente) as contexto:
            self.exportar(FakeDriver(grafo_com(self.grafo, normas=(norma,) + self.grafo.normas[1:])), exec_id)
        self.assertEqual(_ids_falhas(contexto.exception), {"C12"})
        manifesto = _manifesto(self.pasta_exec(exec_id))
        self.assertEqual(manifesto["estado"], "falhou")
        self.assertEqual(manifesto["motivo"], "RetratoInconsistente")
        self.assertFalse((self.pasta_exec(exec_id) / "normas.jsonl").exists())
        self.assertFalse((self.pasta_exec(exec_id) / "relacoes_normativas.jsonl").exists())

    def test_ids_validos_continuam_convertidos_para_texto_como_antes(self):
        """Regressão: a guarda não muda identificadores presentes, que seguem como texto no retrato."""
        registros = montar_registros(self._bruto(self.grafo))
        self.assertEqual([n["id_norma"] for n in registros.normas], ["9001", "9002"])
        self.assertEqual(registros.relacoes_normativas[0]["id_origem"], "9002")


if __name__ == "__main__":
    unittest.main()
