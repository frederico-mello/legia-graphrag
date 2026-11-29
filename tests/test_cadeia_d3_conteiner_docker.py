"""Cadeia D3, grupo 3, tarefas `[R]`: contêiner efêmero e fachada C2 contra um servidor **fictício** real.

Estes testes **não rodam em `tests.yml`**: precisam de Docker, das imagens oficiais
`neo4j` 2026.04.0 e 2026.10.1 Enterprise já presentes no host (a cadeia nunca faz `pull`) e de
`os.unshare`. Sem isso, o módulo inteiro é pulado com o motivo explícito.

O banco é fictício, criado aqui na versão da origem (2026.04.0) em contêiner novo e sem rede, e
restaurado em contêiner 2026.10.1 também sem rede. Nenhum teste se conecta a servidor do host:
não há endereço padrão, e a única conversa Bolt acontece pela ponte da fachada, em namespace
próprio só com `lo`. Tudo o que é criado no runtime leva `legia.d3.fixture=1` e é removido; cada
teste confere que não sobrou nada com esse rótulo.
"""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from src.normative_cluster.cadeia_d3 import assinatura, comparador, conteiner, pacote, recibos, verificador
from src.normative_cluster.cadeia_d3.ciclo import executar_ciclo
from src.normative_cluster.entrada_l1 import ler_l1
from tests import cadeia_d3_conteiner_fixtures as fx
from tests.cadeia_d3_fixtures import chaveiro, fontes_do_fingerprint, recusa

_MOTIVO = fx.motivo_sem_runtime()
pytestmark = pytest.mark.skipif(_MOTIVO is not None, reason=f"[R] runtime local indisponível: {_MOTIVO}")


@pytest.fixture(autouse=True)
def _sem_sobras():
    """Antes e depois de cada teste não existe contêiner, volume nem rede com o rótulo de fixture."""
    assert fx.remanescentes_de_fixture() == []
    yield
    assert fx.remanescentes_de_fixture() == []


@pytest.fixture(scope="module")
def origem(tmp_path_factory):
    """Banco fictício nativo, criado uma vez na versão da origem (2026.04.0), e seu recibo L0 de fixture."""
    pasta = tmp_path_factory.mktemp("d3-origem")
    dump = fx.criar_dump_nativo(pasta)
    assert (pasta / "formato.txt").read_text() == fx.FORMATO_BLOCK
    return dump, fx.recibo_do_dump(dump)


def _ciclo(pasta: Path, entrada, nome="pacote", **mudancas) -> Path:
    # `versoes=None`: o bloco de versões é o do ambiente Python real, como na emissão de verdade.
    return executar_ciclo(**fx.argumentos_do_ciclo(pasta, entrada, nome, rotulos=(fx.ROTULO_FIXTURE,),
                                                   versoes=None, **mudancas))


@pytest.fixture(scope="module")
def primeiro(origem, tmp_path_factory):
    pasta = tmp_path_factory.mktemp("d3-primeiro")
    antes = hashlib.sha256(origem[0].read_bytes()).hexdigest()
    emitido = _ciclo(pasta, origem)
    return emitido, antes


@pytest.fixture(scope="module")
def segundo(origem, primeiro, tmp_path_factory):
    """Segundo empacotamento do mesmo artefato, em outro contêiner, outro volume e outro diretório."""
    return _ciclo(tmp_path_factory.mktemp("d3-segundo"), origem, "segundo", operacional={})


def _sha(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def _sem_pacote(pasta: Path) -> None:
    assert not (pasta / "pacote").exists() and not list(pasta.glob(".d3-*"))
    assert not list(pasta.rglob("l1.json")) and not list(pasta.rglob("*.sig"))


# --- 3.2 ciclo completo ----------------------------------------------------------------------


def test_ciclo_completo_preserva_l0_e_nao_deixa_instancia_nem_volume(origem, primeiro):
    emitido, antes = primeiro
    assert _sha(origem[0]) == antes  # SHA-256 do artefato fictício igual antes e depois
    assert fx.remanescentes_de_fixture() == []  # nenhuma instância ou volume remanescente
    elos = pacote.conferir_elos(emitido)
    c2 = elos.recibo_c2
    assert c2["l0"]["sha256"] == antes
    assert c2["ultima_transacao"]["antes"] == c2["ultima_transacao"]["depois"] > 0  # última transação igual
    assert c2["servidor"]["formato_store"] == fx.FORMATO_BLOCK and c2["recovery_required"] is False
    assert c2["imagem_digest"] == conteiner.DIGEST_FIXADO
    assert set(c2["verificacoes"].values()) == {"ok"} and len(c2["verificacoes"]) == 12  # C1–C12
    manifesto = elos.manifesto
    assert manifesto["ambiente"] == "sintetico" and manifesto["contagens"]["nos_norma"] == 2
    assert manifesto["origem"]["host"] == "fachada-c2.loopback.invalid"
    assert manifesto["origem"]["bancos_existentes"] == ["neo4j", "system"]  # `system` é o da instância descartável


def test_pacote_do_ciclo_e_assinado_fora_do_conteiner_e_aceito_pelo_consumidor(origem, primeiro, segundo, tmp_path):
    """Da restauração ao aceite: a assinatura é passo posterior, com chave efêmera de fixture."""
    import shutil

    from src.normative_cluster.cadeia_d3 import emissor

    emitido = tmp_path / "pacote"
    shutil.copytree(primeiro[0], emitido)
    publica = tmp_path / "emissor.asc"
    d11 = emissor.base_d11_derivada((emitido / "normas.jsonl").read_bytes())[1]
    with chaveiro(publica, subchave=True) as (casa, fingerprint):
        fontes = fontes_do_fingerprint(tmp_path / "fontes", fingerprint)
        # A assinatura exige o reempacotamento em outro contêiner, sem divergência, e a autoverificação.
        assinatura.assinar(emitido, reempacotamento=segundo, gnupg_home=casa, chave_local=fingerprint,
                           chave_publica=publica, fontes_fingerprint=fontes, base_sha256=d11,
                           confirmar=lambda atestado: True)
        relatorio = verificador.verificar_cadeia(emitido, chave_publica=publica, fontes_fingerprint=fontes,
                                                 l0=origem[0])
        entrada = ler_l1(emitido, chave_publica=publica, fingerprint=fingerprint, base_sha256=d11, perfil="fixture")
    assert relatorio["bytes_de_l0_conferidos"] is True and relatorio["perfil"] == "fixture"
    assert entrada is not None and (emitido / "l1.json.sig").stat().st_size > 0


# --- 3.3 leitor de menor privilégio e sondagem de escrita ------------------------------------


def test_leitor_tem_exatamente_tres_privilegios_e_a_escrita_e_recusada(primeiro):
    c2 = recibos.validar_recibo_c2((primeiro[0] / pacote.RECIBO_C2).read_bytes())
    assert c2["privilegios_leitor"] == ["ACCESS", "MATCH", "SHOW CONSTRAINT"]  # efetivos, reportados pelo servidor
    assert c2["sondagem_escrita"] == {"instrucao": "sondagem_escrita_inocua", "resultado": "recusada"}
    assert c2["estado_acesso"] == {"status": "online", "acesso": "read-only"}
    # O leitor não executa as consultas administrativas: elas vêm do administrador da instância descartável.
    assert not {"bancos", "privilegios_papel_leitor", "versao_servidor"} & set(c2["consultas_executadas"])
    manifesto = json.loads((primeiro[0] / "manifest.json").read_bytes())
    assert manifesto["origem"]["papeis"] == ["PUBLIC", "reader"]
    assert manifesto["acesso"]["privilegios_do_papel_reader"] == sorted([
        "GRANT ACCESS ON DATABASE `neo4j` TO `reader`",
        "GRANT MATCH {*} ON GRAPH `neo4j` NODE * TO `reader`",
        "GRANT MATCH {*} ON GRAPH `neo4j` RELATIONSHIP * TO `reader`",
        "GRANT SHOW CONSTRAINT ON DATABASE `neo4j` TO `reader`",
    ])
    assert manifesto["acesso"]["sessoes"] == 2 and manifesto["acesso"]["transacoes_de_leitura"] == 2


def test_nenhuma_senha_da_instancia_efemera_chega_ao_pacote(primeiro):
    for arquivo in primeiro[0].iterdir():
        texto = arquivo.read_text()
        assert "password" not in texto.lower() or arquivo.name == "manifest.json"
    operacional = json.loads((primeiro[0] / pacote.RECIBO_OPERACIONAL).read_bytes())
    assert operacional["autorizacao_manutencao"] == fx.AUTORIZACAO_MANUTENCAO


# --- 3.4 isolamento de rede ------------------------------------------------------------------


def test_dentro_do_ambiente_da_instancia_so_existe_lo(origem, tmp_path):
    visto = {}

    def olhar(docker, nome):
        visto["interfaces"] = docker(["exec", nome, "bash", "-c", "ls -1 /sys/class/net"]).texto.split()
        visto["rotas"] = docker(["exec", nome, "bash", "-c", "cat /proc/net/route | tail -n +2"]).texto.strip()
        inspecao = docker(["inspect", "--format", "{{json .NetworkSettings.Ports}}|{{.HostConfig.NetworkMode}}", nome])
        visto["portas"], _, visto["rede"] = inspecao.texto.strip().partition("|")
        visto["escrita_em_l0"] = docker(["exec", nome, "bash", "-c", "echo x >> /l0/l0.dump"]).codigo

    _ciclo(tmp_path, origem, apos_restauracao=olhar)
    assert visto["interfaces"] == ["lo"] and visto["rotas"] == ""  # só loopback, nenhuma rota
    assert visto["portas"] == "{}" and visto["rede"] == "none"  # nenhuma porta publicada
    assert visto["escrita_em_l0"] != 0  # L0 montado somente leitura


def test_tentativa_com_interface_extra_e_recusada(tmp_path):
    """Contêiner de teste em rede interna própria (sem saída): a conferência do ambiente recusa."""
    sufixo = os.urandom(6).hex()
    rede, nome = f"d3fx-rede-{sufixo}", f"d3-efemero-fx{sufixo}"  # nome no padrão da cadeia, rótulo de fixture
    l0 = tmp_path / "l0.dump"
    l0.write_bytes(b"artefato ficticio\n")
    docker = conteiner.Docker()
    try:
        assert fx._docker("network", "create", "--internal", "--label", fx.ROTULO_FIXTURE, rede).returncode == 0
        criado = fx._docker(
            "run", "--detach", "--pull", "never", "--network", rede, "--name", nome, "--label", fx.ROTULO_FIXTURE,
            "--user", "7474:7474", "--read-only", "--cap-drop", "ALL", "--tmpfs", "/logs", "--tmpfs", "/data",
            "--mount", f"type=bind,source={l0},target=/l0/l0.dump,readonly", "--entrypoint", "/usr/bin/tini",
            f"neo4j@{conteiner.DIGEST_FIXADO}", "--", "sleep", "infinity")
        assert criado.returncode == 0, criado.stderr[-300:]
        imagem_id = fx._docker("image", "inspect", "--format", "{{.Id}}",
                               f"neo4j@{conteiner.DIGEST_FIXADO}").stdout.decode().strip()
        dentro = fx._docker("exec", nome, "bash", "-c", "ls -1 /sys/class/net").stdout.split()
        assert b"lo" in dentro and len(dentro) > 1  # a interface extra existe de fato
        with recusa("conteiner", "interface_de_rede_alem_de_loopback"):
            conteiner.conferir_ambiente(docker, nome, imagem_id=imagem_id, l0=l0)
    finally:
        fx._docker("rm", "--force", "--volumes", nome)
        fx._docker("network", "rm", rede)
    # E a definição nunca chega a criar um contêiner assim: é recusada estaticamente, sem executar.
    with recusa("conteiner", "rede_alem_de_loopback"):
        docker(["run", "--pull", "never", "--network", rede, "--name", nome,
                "--label", f"{conteiner.ROTULO}={nome.removeprefix('d3-efemero-')}", f"neo4j@{conteiner.DIGEST_FIXADO}"])


def test_fachada_recusa_rodar_fora_de_namespace_so_com_loopback():
    """No namespace do host há outras interfaces: a conferência da fachada recusa antes de abrir a ponte."""
    import socket

    from src.normative_cluster.cadeia_d3 import fachada

    if [nome for _, nome in socket.if_nameindex()] == ["lo"]:
        pytest.skip("o próprio processo de teste já está em namespace só com lo")
    with recusa("fachada", "interface_de_rede_alem_de_loopback"):
        fachada.conferir_so_loopback()
    with recusa("fachada", "interface_de_rede_alem_de_loopback"):
        fachada.abrir_e_coletar(nome="d3-efemero-0123456789abcdef", perfil="fixture", recibo={},
                                raiz_coleta=Path("/nao/usado"), versoes={}, docker=conteiner.Docker())


# --- 3.5 portões de store com fixtures nativas adulteradas -----------------------------------


def test_copia_de_trabalho_que_exige_recuperacao_interrompe_sem_pacote(origem, tmp_path):
    """Adulteração nativa: sem o checkpoint, o próprio Neo4j declara `recoveryRequired`."""
    visto = {}

    def adulterar(docker, nome):
        assert docker(["exec", nome, "bash", "-c", "rm -f /data/transactions/neo4j/checkpoint.*"]).codigo == 0
        visto["estado"] = conteiner.observar_store(docker, nome)

    with recusa("store") as info:
        _ciclo(tmp_path, origem, apos_restauracao=adulterar)
    assert visto["estado"].recuperacao_necessaria is True
    assert info.value.criterio in ("recuperacao_necessaria", "database_check_falhou")
    _sem_pacote(tmp_path)


def test_recuperacao_necessaria_e_recusada_pelo_portao_do_store(origem, tmp_path):
    """O mesmo estado adulterado, direto no portão: é `recoveryRequired` que recusa, não só o `check`."""
    visto = {}

    def adulterar(docker, nome):
        docker(["exec", nome, "bash", "-c", "rm -f /data/transactions/neo4j/checkpoint.*"])
        with recusa("store", "recuperacao_necessaria"):
            conteiner.portao_antes(conteiner.observar_store(docker, nome), fx.FORMATO_BLOCK)
        visto["portao"] = True

    with recusa("store"):
        _ciclo(tmp_path, origem, apos_restauracao=adulterar)
    assert visto == {"portao": True}
    _sem_pacote(tmp_path)


def test_store_em_formato_diferente_do_declarado_interrompe_sem_pacote(tmp_path):
    """Fixture nativa em outro formato de store, apresentada com recibo que declara `block`."""
    dump = fx.criar_dump_nativo(tmp_path / "origem-aligned", formato="aligned")
    formato = (dump.parent / "formato.txt").read_text()
    assert formato != fx.FORMATO_BLOCK
    with recusa("store", "formato_diferente_do_declarado_no_recibo_l0"):
        _ciclo(tmp_path, (dump, fx.recibo_do_dump(dump, formato=fx.FORMATO_BLOCK)))
    _sem_pacote(tmp_path)


def test_artefato_que_nao_e_dump_do_banco_e_recusado_como_l0(tmp_path):
    falso = tmp_path / "origem" / "l0.dump"
    falso.parent.mkdir()
    falso.write_bytes(b"isto nao e um dump do neo4j\n" * 100)
    with recusa("l0", "artefato_nao_e_dump_do_banco_neo4j"):
        _ciclo(tmp_path, (falso, fx.recibo_do_dump(falso)))
    _sem_pacote(tmp_path)


# --- 3.6 dois empacotamentos em contêineres distintos ----------------------------------------


def test_dois_empacotamentos_do_mesmo_artefato_tem_hashes_identicos(primeiro, segundo):
    iguais = comparador.comparar_empacotamentos(primeiro[0], segundo)  # exato, sem tolerância
    assert set(iguais) == {"l1.json", "manifest.json", "normas.jsonl", "relacoes_normativas.jsonl",
                           "relacoes_tema.jsonl", "recibo-c2.json"}
    a = json.loads((primeiro[0] / pacote.RECIBO_OPERACIONAL).read_bytes())
    b = json.loads((segundo / pacote.RECIBO_OPERACIONAL).read_bytes())
    assert a["identificadores"] != b["identificadores"] and a["caminhos"]["pacote"] != b["caminhos"]["pacote"]
    assert b["identificadores"]["conteiner"].startswith("d3-efemero-")  # contêineres distintos, fora da comparação


# --- 3.8 compatibilidade de versão: origem 2026.04.0, runtime 2026.10.1 ----------------------


def test_banco_criado_na_versao_da_origem_abre_no_runtime_escolhido_sem_migracao(origem, tmp_path):
    visto = {}

    def antes(docker, nome):
        visto["antes"] = conteiner.observar_store(docker, nome)

    emitido = _ciclo(tmp_path, origem, apos_restauracao=antes)
    c2 = recibos.validar_recibo_c2((emitido / pacote.RECIBO_C2).read_bytes())
    l0 = recibos.validar_recibo_l0((emitido / pacote.RECIBO_L0).read_bytes())
    assert l0["origem"]["versao_servidor"] == fx.VERSAO_ORIGEM == "2026.04.0"  # criado na versão da origem
    assert c2["servidor"]["versoes"] == ["2026.10.1"] and c2["servidor"]["edicao"] == "enterprise"
    # O ciclo só chega aqui se o log do banco `neo4j` não falar de migração nem de recuperação
    # (`conteiner.conferir_log_do_banco`) e se formato e última transação forem iguais antes e depois.
    assert c2["servidor"]["formato_store"] == l0["origem"]["formato_store"] == visto["antes"].formato
    assert c2["ultima_transacao"] == {"antes": visto["antes"].ultima_transacao,
                                      "depois": visto["antes"].ultima_transacao}


def test_log_do_banco_ficticio_nao_registra_migracao(origem, tmp_path):
    """Lê o log do banco fictício depois do fechamento, antes da destruição, por um runtime que o intercepta."""
    real = conteiner.Docker()
    linhas = {}

    def runtime(argumentos, **opcoes):
        feito = real(argumentos, **opcoes)
        if argumentos[0] == "exec" and argumentos[-1] == conteiner._SH_LOG:
            nome = argumentos[1]
            bruto = real(["exec", nome, "bash", "-c",
                          "grep -oE '\\[neo4j/[0-9a-f]+\\] [^\"]*' /data/logs/debug.log | cut -c1-160"]).texto
            linhas["neo4j"] = bruto.splitlines()
            linhas["contagens"] = feito.texto.split()
        return feito

    _ciclo(tmp_path, origem, docker=runtime)
    assert linhas["contagens"][1] == "0" and int(linhas["contagens"][0]) >= 1
    texto = "\n".join(linhas["neo4j"]).lower()
    assert "started" in texto and "kernelversion" in texto
    assert not any(palavra in texto for palavra in ("migrat", "upgrad", "recover"))
