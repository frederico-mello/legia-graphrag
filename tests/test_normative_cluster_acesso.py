"""Tarefas 0.5 (parte [S]) e 1.2 (parte [S]): acesso somente leitura, sem servidor.

Os testes com o pacote `neo4j` real só verificam construção de objetos e validação de
configuração; nenhum abre conexão. A rejeição de escrita contra o servidor é [DI] e não está aqui.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import re
import unittest
from pathlib import Path
from unittest import mock

from src.normative_cluster import acesso
from src.normative_cluster.acesso import (
    CONSULTAS,
    MODO_LEITURA,
    AcessoLeitura,
    ConfiguracaoLeituraInvalida,
    ConsultaNaoPermitida,
    CredencialLeituraAusente,
    ErroDeLeitura,
    FonteIndisponivel,
    PermissaoNegadaNaLeitura,
    PrivilegioInsuficiente,
    TransacaoUnicaInviavel,
    configuracao_a_partir_do_ambiente,
    verificar_perfil,
)
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from tests.normative_cluster_fakes import (
    FakeDriver,
    ServiceUnavailable,
    TransactionError,
    ambiente_leitura_de_teste,
)

NEO4J_DISPONIVEL = importlib.util.find_spec("neo4j") is not None

PACOTE = Path(__file__).resolve().parents[1] / "src" / "normative_cluster"
MOTIVO_SEM_NEO4J = "pacote neo4j não instalado neste ambiente (requirements.txt)"


def _acesso(driver: FakeDriver) -> AcessoLeitura:
    return AcessoLeitura(driver, "estudo_sintetico", host="sintetico.invalid:7687", ambiente="sintetico")


class DriverRealSemServidorTest(unittest.TestCase):
    """Tarefa 0.5 (parte [S]): premissas do driver 6.1.0 verificadas sem conectar a nenhuma base."""

    @unittest.skipUnless(NEO4J_DISPONIVEL, MOTIVO_SEM_NEO4J)
    def test_modo_leitura_do_pacote_igual_a_constante_do_modulo(self):
        import neo4j

        self.assertEqual(neo4j.READ_ACCESS, MODO_LEITURA)

    @unittest.skipUnless(NEO4J_DISPONIVEL, MOTIVO_SEM_NEO4J)
    def test_execute_read_existe_no_pacote(self):
        import neo4j

        self.assertTrue(callable(getattr(neo4j.Session, "execute_read", None)))

    @unittest.skipUnless(NEO4J_DISPONIVEL, MOTIVO_SEM_NEO4J)
    def test_modo_de_acesso_no_nivel_do_driver_falha_com_configuration_error(self):
        from neo4j import GraphDatabase
        from neo4j.exceptions import ConfigurationError

        with self.assertRaises(ConfigurationError) as contexto:
            GraphDatabase.driver("neo4j://127.0.0.1:1", auth=("u", "p"), default_access_mode=MODO_LEITURA)
        self.assertIn("default_access_mode", str(contexto.exception))

    @unittest.skipUnless(NEO4J_DISPONIVEL, MOTIVO_SEM_NEO4J)
    def test_modo_de_acesso_na_sessao_abre_sem_conectar(self):
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver("neo4j://127.0.0.1:1", auth=("u", "p"))
        try:
            sessao = driver.session(database="neo4j", default_access_mode=MODO_LEITURA)
            sessao.close()
        finally:
            driver.close()

    @unittest.skipUnless(NEO4J_DISPONIVEL, MOTIVO_SEM_NEO4J)
    def test_criar_driver_nunca_passa_modo_de_acesso_no_nivel_do_driver(self):
        configuracao = configuracao_a_partir_do_ambiente(ambiente_leitura_de_teste())
        with mock.patch("neo4j.GraphDatabase.driver") as fabrica:
            acesso.criar_driver_leitura(configuracao)
        fabrica.assert_called_once()
        self.assertNotIn("default_access_mode", fabrica.call_args.kwargs)
        self.assertEqual(fabrica.call_args.kwargs["auth"], (configuracao.usuario, configuracao.senha))


class DriverFalsoTest(unittest.TestCase):
    """O próprio driver falso precisa recusar o que o teste afirma que ele recusa."""

    def test_sessao_fora_do_modo_de_leitura_e_recusada(self):
        driver = FakeDriver(gerar_grafo_sintetico())
        with self.assertRaises(AssertionError):
            driver.session(database="estudo_sintetico", default_access_mode="WRITE")

    def test_cypher_fora_da_lista_e_recusado_pelo_driver_falso(self):
        driver = FakeDriver(gerar_grafo_sintetico())
        sessao = driver.session(database="estudo_sintetico", default_access_mode=MODO_LEITURA)
        with self.assertRaises(AssertionError):
            sessao.execute_read(lambda tx: tx.run("MATCH (n) DELETE n", {}))

    def test_execute_write_e_recusado_pelo_driver_falso(self):
        driver = FakeDriver(gerar_grafo_sintetico())
        sessao = driver.session(database="estudo_sintetico", default_access_mode=MODO_LEITURA)
        with self.assertRaises(AssertionError):
            sessao.execute_write(lambda tx: None)


class AcessoLeituraTest(unittest.TestCase):
    """Tarefa 1.2 (parte [S]): modo de leitura, transação única e lista fechada."""

    def test_sessao_e_aberta_em_modo_de_leitura_e_transacao_e_unica(self):
        driver = FakeDriver(gerar_grafo_sintetico())
        acessado = _acesso(driver)
        resultado = acessado.transacao_unica(
            lambda tx: (tx.consultar("contar_nos_por_rotulo"), tx.consultar("extrair_normas"))
        )
        self.assertEqual(len(resultado[1]), 2)
        self.assertEqual(driver.sessoes, [{"database": "estudo_sintetico", "default_access_mode": MODO_LEITURA}])
        self.assertEqual(driver.transacoes, 1)
        self.assertEqual(acessado.transacoes_de_leitura, 1)
        self.assertEqual(driver.consultas, ["contar_nos_por_rotulo", "extrair_normas"])

    def test_consulta_fora_da_lista_e_recusada_antes_de_chegar_ao_driver(self):
        driver = FakeDriver(gerar_grafo_sintetico())
        with self.assertRaises(ConsultaNaoPermitida):
            _acesso(driver).transacao_unica(lambda tx: tx.consultar("apagar_tudo"))
        self.assertEqual(driver.consultas, [])

    def test_consultas_da_lista_nao_tem_palavra_de_escrita_nem_procedimento_de_escrita(self):
        proibidas = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD|FOREACH)\b")
        for nome, texto in CONSULTAS.items():
            self.assertIsNone(proibidas.search(texto), f"{nome} contém verbo de escrita")

    def test_lista_fechada_contem_as_consultas_de_design_e_as_declaradas(self):
        enumeradas_em_design_s1 = {
            "usuario_corrente", "bancos", "privilegios_papel_leitor", "contar_nos_por_rotulo",
            "contar_normas_por_prefixo", "extrair_normas", "extrair_chunks", "extrair_next_chunk",
            "extrair_relacoes_normativas", "inventario_relacoes",
        }
        declaradas_em_acesso = {"constraints", "versao_servidor", "extrair_relacoes_tema"}  # ver comentário em acesso.py
        self.assertEqual(set(CONSULTAS), enumeradas_em_design_s1 | declaradas_em_acesso)
        self.assertFalse(enumeradas_em_design_s1 & declaradas_em_acesso)

    def test_textos_das_consultas_estao_fixados_por_sha256(self):
        """Qualquer alteração de texto de consulta aparece aqui. Atualize o hash somente após revisão."""
        fixados = {
            "bancos": "83d907857a8f8eb4cc99d4d3a827154e631e0d7b4467bf1b0ea496458ca56d71",
            "constraints": "091f38b113f0ee36742d6cfefad085918e4f9dfcd4edfd21b593b8aaee77ebdc",
            "contar_normas_por_prefixo": "3ebd6c4d8f66ed2f90b4c8f527402398dab1ea44ed49587d2729d0f38427c7af",
            "contar_nos_por_rotulo": "78aa1081c0ab2110eaa7adb070da9b1dcdd34cfb600913c8de752abdecb7ccaf",
            "extrair_chunks": "e5a341dc7422d983e41bcb450e3553a947e7dc47734f77f98a25a50cda12a594",
            "extrair_next_chunk": "9977f258f690b86ed51d9ec2f1220cd87c1ca259486d7734b82dfcd20d197828",
            "extrair_normas": "56295c342a93d8e93b11acec704872c926f5e80af25a8547232e1d3a6f221f70",
            "extrair_relacoes_normativas": "34ccbf690061c04e44bebbf0fb80d4f9fc91374eb65da97461e83849e851004d",
            "extrair_relacoes_tema": "1f89f598b321ba8cb767dfaaba97c5b3708237251ecf63bba8d31b1681fb028d",
            "inventario_relacoes": "6c6a962f05947d533784cacd1a06d33826202c5f3cc754016b4e313bb3369449",
            "privilegios_papel_leitor": "c9e5d672abadf03277398eeace488601f29be6d4e38d4146fe4c4c54a9fc8888",
            "usuario_corrente": "d102ff7a51ad9482a7442cc5e317790c9a14999ebd522e925fa19249c02e23ca",
            "versao_servidor": "68cab5379e41ba7e0ff6cd321140ee3b8e6859ddb341473049cd78da6127cad8",
        }
        atuais = {nome: hashlib.sha256(texto.encode("utf-8")).hexdigest() for nome, texto in CONSULTAS.items()}
        self.assertEqual(atuais, fixados)

    def test_lista_fechada_e_imutavel(self):
        with self.assertRaises(TypeError):
            CONSULTAS["apagar_tudo"] = "MATCH (n) DELETE n"  # type: ignore[index]

    def test_sessao_crua_e_run_direto_so_existem_no_modulo_de_acesso(self):
        for arquivo in PACOTE.glob("*.py"):
            texto = arquivo.read_text(encoding="utf-8")
            if arquivo.name == "acesso.py":
                chamadas = re.findall(r"\.session\(([^)]*)\)", texto)
                self.assertTrue(chamadas, "acesso.py deveria abrir a sessão de leitura")
                for argumentos in chamadas:
                    self.assertIn("default_access_mode=MODO_LEITURA", argumentos, "session() sem modo de leitura")
                continue
            self.assertNotRegex(texto, r"\.session\(", f"{arquivo.name} abre sessão fora do módulo de acesso")
            self.assertNotRegex(texto, r"\b(tx|_tx|sessao|session)\.run\(", f"{arquivo.name} executa Cypher fora do módulo de acesso")
        # `execute_write` só existe no driver sintético, e só para recusar escrita (raise). Nenhum outro módulo o usa.
        for arquivo in PACOTE.glob("*.py"):
            if arquivo.name == "driver_sintetico.py":
                continue
            self.assertNotIn("execute_write", arquivo.read_text(encoding="utf-8"), arquivo.name)
        recusa = (PACOTE / "driver_sintetico.py").read_text(encoding="utf-8")
        self.assertIn('raise AssertionError("escrita proibida', recusa)

    def test_ambiente_invalido_e_recusado(self):
        with self.assertRaises(ValueError):
            AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "x", host="h", ambiente="producao")


class CredencialDeLeituraTest(unittest.TestCase):
    """Tarefa 1.2 (parte [S]) e 1.1: credencial separada, sem .env, sem credencial da aplicação."""

    def test_nomes_das_variaveis_sao_os_do_plano(self):
        self.assertEqual(
            set(acesso.VARIAVEIS_LEITURA.values()),
            {"NEO4J_LEITURA_URI", "NEO4J_LEITURA_USER", "NEO4J_LEITURA_PASSWORD", "NEO4J_LEITURA_DATABASE"},
        )

    def test_sem_credencial_configurada_recusa_com_diagnostico_sem_valores(self):
        with self.assertRaises(CredencialLeituraAusente) as contexto:
            configuracao_a_partir_do_ambiente({})
        mensagem = str(contexto.exception)
        for nome in acesso.VARIAVEIS_LEITURA.values():
            self.assertIn(nome, mensagem)
        self.assertNotIn("senha-sintetica", mensagem)

    def test_usuario_que_nao_e_o_perfil_de_leitura_e_recusado(self):
        ambiente = ambiente_leitura_de_teste()
        ambiente["NEO4J_LEITURA_USER"] = "neo4j"
        with self.assertRaises(ConfiguracaoLeituraInvalida):
            configuracao_a_partir_do_ambiente(ambiente)

    def test_uri_com_credencial_e_recusada(self):
        ambiente = ambiente_leitura_de_teste()
        ambiente["NEO4J_LEITURA_URI"] = "neo4j://legia_leitura:outra-senha@sintetico.invalid:7687"
        with self.assertRaises(ConfiguracaoLeituraInvalida) as contexto:
            configuracao_a_partir_do_ambiente(ambiente)
        self.assertNotIn("outra-senha", str(contexto.exception))

    def test_configuracao_valida_expoe_so_host_e_esconde_senha(self):
        configuracao = configuracao_a_partir_do_ambiente(ambiente_leitura_de_teste())
        self.assertEqual(configuracao.host, "sintetico.invalid:7687")
        self.assertNotIn("senha-sintetica", repr(configuracao))
        self.assertNotIn("neo4j://", configuracao.host)

    def test_verificar_perfil_aceita_somente_reader_e_public(self):
        self.assertEqual(
            verificar_perfil([{"user": "legia_leitura", "roles": ["reader", "PUBLIC"]}]),
            {"usuario": "legia_leitura", "papeis": ["PUBLIC", "reader"]},
        )

    def test_verificar_perfil_recusa_admin_papel_extra_ausencia_de_reader_e_usuario_errado(self):
        casos = [
            [{"user": "legia_leitura", "roles": ["admin", "reader", "PUBLIC"]}],
            [{"user": "legia_leitura", "roles": ["reader", "architect", "PUBLIC"]}],
            [{"user": "legia_leitura", "roles": ["PUBLIC"]}],
            [{"user": "neo4j", "roles": ["reader", "PUBLIC"]}],
            [{"user": "legia_leitura", "roles": ["reader"]}, {"user": "x", "roles": []}],
        ]
        for linhas in casos:
            with self.subTest(linhas=linhas), self.assertRaises(PrivilegioInsuficiente):
                verificar_perfil(linhas)


class MapeamentoDeErroTest(unittest.TestCase):
    def test_servidor_indisponivel_vira_fonte_indisponivel(self):
        driver = FakeDriver(gerar_grafo_sintetico(), falha_sessao=ServiceUnavailable("sem rota"))
        with self.assertRaises(FonteIndisponivel):
            _acesso(driver).transacao_unica(lambda tx: tx.consultar("contar_nos_por_rotulo"))

    def test_erro_de_conexao_do_sistema_vira_fonte_indisponivel(self):
        driver = FakeDriver(gerar_grafo_sintetico(), falha_execute_read=ConnectionError("recusada"))
        with self.assertRaises(FonteIndisponivel):
            _acesso(driver).transacao_unica(lambda tx: tx.consultar("contar_nos_por_rotulo"))

    def test_falha_de_transacao_vira_transacao_unica_inviavel(self):
        driver = FakeDriver(gerar_grafo_sintetico(), falha_execute_read=TransactionError("sem snapshot"))
        with self.assertRaises(TransacaoUnicaInviavel):
            _acesso(driver).transacao_unica(lambda tx: tx.consultar("contar_nos_por_rotulo"))

    def test_negacao_do_servidor_vira_permissao_negada(self):
        class AuthError(Exception):
            pass

        driver = FakeDriver(gerar_grafo_sintetico(), falha_consulta={"contar_nos_por_rotulo": AuthError("negado")})
        with self.assertRaises(PermissaoNegadaNaLeitura):
            _acesso(driver).transacao_unica(lambda tx: tx.consultar("contar_nos_por_rotulo"))

    def test_erro_desconhecido_e_redigido_e_nao_vaza_uri(self):
        class Estranho(Exception):
            pass

        driver = FakeDriver(
            gerar_grafo_sintetico(),
            falha_consulta={"contar_nos_por_rotulo": Estranho("falhou em neo4j://u:senha-vazada@host:7687")},
        )
        with self.assertRaises(ErroDeLeitura) as contexto:
            _acesso(driver).transacao_unica(lambda tx: tx.consultar("contar_nos_por_rotulo"))
        self.assertNotIn("senha-vazada", str(contexto.exception))


class ModuloDeAcessoEstaticoTest(unittest.TestCase):
    def test_modulo_de_acesso_nao_importa_legado_nem_rede(self):
        arvore = ast.parse((PACOTE / "acesso.py").read_text(encoding="utf-8"))
        importados = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                importados.update(a.name.split(".")[0] for a in no.names)
            elif isinstance(no, ast.ImportFrom) and no.module:
                importados.add(no.module)
        self.assertFalse(any(m.startswith("src.enrich") or m == "dotenv" for m in importados), importados)


class EscopoDoRetratoTest(unittest.TestCase):
    """Tarefa 1.3 (parte [S]), escopo de nós e relações (regras.md, seção 10). Verificação do texto das consultas
    da lista fechada: a execução real contra a base depende da credencial de leitura (D6) e de instância descartável (DI)."""

    def test_normas_excluem_chunk(self):
        self.assertIn("MATCH (n:Norma) WHERE NOT n:Chunk", acesso.CONSULTAS["extrair_normas"])
        self.assertIn("MATCH (n:Norma) WHERE NOT n:Chunk", acesso.CONSULTAS["contar_normas_por_prefixo"])

    def test_relacoes_normativas_exigem_norma_nas_duas_pontas_e_excluem_chunk(self):
        consulta = acesso.CONSULTAS["extrair_relacoes_normativas"]
        self.assertIn("MATCH (a:Norma)-[r]->(b:Norma)", consulta)
        self.assertIn("NOT a:Chunk AND NOT b:Chunk", consulta)

    def test_belongs_to_so_aparece_na_consulta_de_chunks(self):
        com_belongs = {nome for nome, texto in acesso.CONSULTAS.items() if "BELONGS_TO" in texto}
        self.assertEqual(com_belongs, {"extrair_chunks"})

    def test_relacoes_de_tema_nao_trazem_belongs_to_nem_chunk(self):
        consulta = acesso.CONSULTAS["extrair_relacoes_tema"]
        self.assertNotIn("BELONGS_TO", consulta)
        self.assertIn("NOT a:Chunk", consulta)


if __name__ == "__main__":
    unittest.main()
