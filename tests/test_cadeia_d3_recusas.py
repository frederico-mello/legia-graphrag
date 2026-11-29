"""Cadeia D3, tarefa 2.8: tabela de recusas da decisão 7, nas linhas que não dependem de servidor.

Cada teste confere: nenhum pacote aceito, nenhuma assinatura, e diagnóstico só com códigos
(elo/critério), sem valores da entrada nem caminhos. As linhas "Assinatura" e "Autoverificação"
estão em `test_cadeia_d3_assinatura.py`; envelope e `c2.id` também em `test_cadeia_d3_emissor.py`
e `test_cadeia_d3_recibos.py`.

Fora daqui, porque exigem contêiner ou servidor (grupo 3): conteúdo de L0 além do banco `neo4j`,
espaço para a cópia de trabalho, digest da imagem contra o fixado, interfaces de rede, montagem
somente leitura, licença, `database check`, e a autorização das escritas de manutenção (P7), que
é conferida por quem abre a cópia de trabalho. As linhas Store e Servidor aparecem aqui só como
recusa de **observações reportadas**; produzi-las de verdade é do grupo 3.

Essas linhas estão em `test_cadeia_d3_conteiner.py` (runtime simulado, roda em `tests.yml`) e em
`test_cadeia_d3_conteiner_docker.py` (servidor fictício real, só onde há Docker e as imagens).
"""

from dataclasses import replace
from pathlib import Path

import pytest

from src.normative_cluster import exportacao
from src.normative_cluster.acesso import AcessoLeitura, ConsultaNaoPermitida
from src.normative_cluster.cadeia_d3 import emissor
from tests.cadeia_d3_fixtures import (
    AUTORIZACAO, BYTES_L0, OBSERVACOES, DriverInstancia, empacotar_fixture, escrever_l0, grafo_d3, recusa,
)

SEGREDO = "abcd1234segredo"


def _sem_saida(pasta: Path, info) -> None:
    """Falha fechada: sem pacote, sem assinatura, sem temporário, sem valor de entrada no diagnóstico."""
    assert not (pasta / "pacote").exists()
    sobras = [p.name for p in pasta.rglob("*") if p.name in ("l1.json", "l1.json.sig", "manifest.json")
              or p.name.startswith(".d3-")]
    assert sobras == []
    mensagem = str(info.value)
    assert str(pasta) not in mensagem and SEGREDO not in mensagem and "/" not in mensagem.split(": ", 1)[1].replace(
        f"{info.value.elo}/", "", 1)
    erro = info.value  # nenhuma exceção de origem (com mensagem livre) fica encadeada
    assert erro.__cause__ is None and (erro.__context__ is None or erro.__suppress_context__)


# --- Autorização ----------------------------------------------------------------------------


@pytest.mark.parametrize("autorizacao", [None, {}, {"referencia": "sem data"},
                                         {"referencia": "data invalida", "data": "29/11/2026"},
                                         {"referencia": "", "data": "2026-11-29"}])
def test_sem_autorizacao_datada_a_emissao_nao_comeca(tmp_path, autorizacao):
    driver = DriverInstancia()
    with recusa("autorizacao", "emissao_sem_autorizacao_datada") as info:
        empacotar_fixture(tmp_path, autorizacao_emissao=autorizacao, driver=driver)
    _sem_saida(tmp_path, info)
    assert driver.sessoes == []


def test_recibo_l0_sem_autorizacao_datada_da_captura(tmp_path):
    entrada = escrever_l0(tmp_path / "e", autorizacao={"referencia": "captura sem data"})
    with recusa("l0", "recibo_campo_invalido.autorizacao") as info:
        empacotar_fixture(tmp_path, entrada=entrada)
    _sem_saida(tmp_path, info)


# --- L0 -------------------------------------------------------------------------------------


def test_l0_link_simbolico(tmp_path):
    l0, recibo = escrever_l0(tmp_path / "e")
    link = tmp_path / "e" / "link.dump"
    link.symlink_to(l0)
    with recusa("l0", "link_simbolico") as info:
        empacotar_fixture(tmp_path, entrada=(link, recibo))
    _sem_saida(tmp_path, info)


def test_l0_nao_regular(tmp_path):
    _, recibo = escrever_l0(tmp_path / "e")
    with recusa("l0", "arquivo_nao_regular") as info:
        empacotar_fixture(tmp_path, entrada=(tmp_path / "e", recibo))
    _sem_saida(tmp_path, info)


def test_l0_com_sha256_diferente_do_recibo(tmp_path):
    l0, recibo = escrever_l0(tmp_path / "e")
    l0.write_bytes(BYTES_L0[:-1] + b"X")
    driver = DriverInstancia()
    with recusa("l0", "sha256_divergente") as info:
        empacotar_fixture(tmp_path, entrada=(l0, recibo), driver=driver)
    _sem_saida(tmp_path, info)
    assert driver.sessoes == []  # recusado antes de qualquer leitura do grafo


def test_recibo_l0_ausente(tmp_path):
    l0, _ = escrever_l0(tmp_path / "e")
    with recusa("l0", "recibo_ausente") as info:
        empacotar_fixture(tmp_path, entrada=(l0, tmp_path / "e" / "nao-existe.json"))
    _sem_saida(tmp_path, info)


def test_recibo_l0_incompleto(tmp_path):
    l0, recibo = escrever_l0(tmp_path / "e")
    recibo.write_bytes(recibo.read_bytes().replace(b'  "executor": "executor ficticio",\n', b""))
    with recusa("l0", "recibo_incompleto.executor") as info:
        empacotar_fixture(tmp_path, entrada=(l0, recibo))
    _sem_saida(tmp_path, info)


def test_recibo_l0_com_credencial(tmp_path):
    entrada = escrever_l0(tmp_path / "e", executor=f"senha={SEGREDO}")
    with recusa("l0", "recibo_com_credencial") as info:
        empacotar_fixture(tmp_path, entrada=entrada)
    _sem_saida(tmp_path, info)


# --- Contêiner (só o que não exige runtime) -------------------------------------------------


def test_diretorio_de_saida_ja_existente(tmp_path):
    (tmp_path / "pacote").mkdir()
    (tmp_path / "pacote" / "anterior.txt").write_text("tentativa anterior")
    driver = DriverInstancia()
    with recusa("conteiner", "diretorio_de_saida_existente"):
        empacotar_fixture(tmp_path, driver=driver)
    assert driver.sessoes == []
    assert [p.name for p in (tmp_path / "pacote").iterdir()] == ["anterior.txt"]  # nada foi sobrescrito
    with recusa("conteiner", "diretorio_de_saida_invalido"):
        empacotar_fixture(tmp_path, destino=Path("relativo/pacote"))


# --- Store e Servidor: observações reportadas -----------------------------------------------


@pytest.mark.parametrize("mudanca, elo, criterio", [
    ({"recovery_required": True}, "store", "recuperacao_necessaria"),
    ({"ultima_transacao_depois": 4243}, "store", "ultima_transacao_divergente"),
    ({"acesso_banco": "read-write"}, "servidor", "banco_nao_online_read_only"),
    ({"status_banco": "offline"}, "servidor", "banco_nao_online_read_only"),
    ({"privilegios_leitor": ("ACCESS", "MATCH", "SHOW CONSTRAINT", "WRITE")}, "servidor", "privilegios_do_leitor"),
    ({"privilegios_leitor": ("ACCESS", "MATCH")}, "servidor", "privilegios_do_leitor"),
    ({"sondagem_resultado": "aceita"}, "servidor", "sondagem_de_escrita_aceita"),
    ({"imagem_digest": "latest"}, "c2", "recibo_campo_invalido.imagem_digest"),
    ({"configuracao_sha256": ""}, "c2", "recibo_campo_invalido.configuracao_sha256"),
])
def test_observacao_reportada_que_reprova_interrompe_sem_coletar(tmp_path, mudanca, elo, criterio):
    driver = DriverInstancia()
    with recusa(elo, criterio) as info:
        empacotar_fixture(tmp_path, observacoes=replace(OBSERVACOES, **mudanca), driver=driver)
    _sem_saida(tmp_path, info)
    assert driver.sessoes == [] and driver.consultas == []


# --- Fachada --------------------------------------------------------------------------------


def test_consulta_fora_da_lista_fechada_nao_chega_ao_servidor():
    driver = DriverInstancia()
    acesso = AcessoLeitura(driver, "neo4j", host=emissor.HOST_LOGICO_D3, ambiente="sintetico",
                           consultas_deterministicas=True)
    with pytest.raises(ConsultaNaoPermitida):
        acesso.transacao_unica(lambda tx: tx.consultar("MATCH (n) DETACH DELETE n"))
    assert driver.consultas == []


def test_sessao_fora_do_modo_de_leitura_ou_mais_de_uma_transacao(tmp_path, monkeypatch):
    class DuasTransacoes(AcessoLeitura):
        def transacao_unica(self, funcao):
            super().transacao_unica(lambda tx: tx.consultar("usuario_corrente"))
            return super().transacao_unica(funcao)

    monkeypatch.setattr(emissor, "AcessoLeitura", DuasTransacoes)
    with recusa("fachada", "coleta_fora_de_transacao_de_leitura_unica") as info:
        empacotar_fixture(tmp_path)
    _sem_saida(tmp_path, info)

    class ModoErrado(AcessoLeitura):
        def transacao_unica(self, funcao):
            resultado = super().transacao_unica(funcao)
            self.modos_de_sessao[:] = ["WRITE"]
            return resultado

    monkeypatch.setattr(emissor, "AcessoLeitura", ModoErrado)
    with recusa("fachada") as info:
        empacotar_fixture(tmp_path)
    _sem_saida(tmp_path, info)


def test_qualquer_verificacao_c1_c12_que_falha(tmp_path):
    with recusa("fachada", "verificacao_c1_c12") as info:
        empacotar_fixture(tmp_path, driver=DriverInstancia(prefixo_extra=1))
    _sem_saida(tmp_path, info)


def test_credencial_encontrada_na_varredura_das_saidas(tmp_path):
    grafo = grafo_d3()
    relacao = {**grafo.relacoes_normativas[0], "propriedades": {"nota": f"password={SEGREDO}"}}
    with recusa("fachada", "credencial_nas_saidas") as info:
        empacotar_fixture(tmp_path, driver=DriverInstancia(replace(grafo, relacoes_normativas=(relacao,))))
    _sem_saida(tmp_path, info)


def test_falha_do_servidor_durante_a_coleta_nao_deixa_saida(tmp_path, monkeypatch):
    class ServiceUnavailable(Exception):
        pass

    for falha in (ServiceUnavailable(f"bolt://neo4j:{SEGREDO}@origem"), RuntimeError(f"valor {SEGREDO} em {tmp_path}")):
        with recusa("fachada", "erro_de_acesso") as info:
            empacotar_fixture(tmp_path, driver=DriverInstancia(falha_consulta={"extrair_normas": falha}))
        _sem_saida(tmp_path, info)

    def quebrar():
        raise RuntimeError(f"valor {SEGREDO} em {tmp_path}")

    monkeypatch.setattr(emissor, "hash_fontes", quebrar)
    with recusa("emissor", "falha_interna.RuntimeError") as info:  # erro inesperado: a mensagem original não vaza
        empacotar_fixture(tmp_path)
    _sem_saida(tmp_path, info)


# --- L1 -------------------------------------------------------------------------------------


def test_bloco_de_congelamento_diferente_das_copias_locais(tmp_path, monkeypatch):
    original = exportacao.bloco_congelamento

    def adulterado(*args, **kwargs):
        bloco = original(*args, **kwargs)
        return {**bloco, "lexico": {**bloco["lexico"], "sha256": "0" * 64}}

    monkeypatch.setattr(exportacao, "bloco_congelamento", adulterado)
    with recusa("l1", "congelamento_divergente_das_copias_locais") as info:
        empacotar_fixture(tmp_path)
    _sem_saida(tmp_path, info)


def test_base_d11_e_perfil_incompativel(tmp_path):
    with recusa("l1", "base_d11_divergente_da_esperada") as info:
        empacotar_fixture(tmp_path, base_sha256_esperada="f" * 64)
    _sem_saida(tmp_path, info)
    with recusa("l1", "perfil_incompativel_com_a_classe_do_dado") as info:
        empacotar_fixture(tmp_path, perfil="d3")
    _sem_saida(tmp_path, info)


def test_commit_do_emissor_invalido_nao_gera_recibo_c2(tmp_path):
    with recusa("c2", "recibo_campo_invalido.emissor") as info:
        empacotar_fixture(tmp_path, commit_emissor="HEAD")
    _sem_saida(tmp_path, info)


# --- Pós-coleta -----------------------------------------------------------------------------


def test_l0_diferente_depois_da_coleta(tmp_path):
    l0, recibo = escrever_l0(tmp_path / "e")

    def escrever_no_l0(consulta):
        if consulta == "extrair_normas":
            l0.write_bytes(BYTES_L0[:-1] + b"X")  # algo escreveu em L0 durante o ciclo

    with recusa("pos_coleta", "l0_sha256_divergente") as info:
        empacotar_fixture(tmp_path, entrada=(l0, recibo), driver=DriverInstancia(ao_consultar=escrever_no_l0))
    _sem_saida(tmp_path, info)


def test_tentativa_recusada_nao_impede_uma_nova_no_mesmo_destino(tmp_path):
    with recusa("fachada"):
        empacotar_fixture(tmp_path, driver=DriverInstancia(prefixo_extra=1))
    assert empacotar_fixture(tmp_path).is_dir()
    assert AUTORIZACAO["data"] in (tmp_path / "pacote" / "recibo-operacional.json").read_text()
