"""Cadeia D3, grupo 3, parte que roda em `tests.yml`: definição do contêiner e ordem e recusas do ciclo.

O runtime é **simulado** (`RuntimeSimulado`) e a fachada usa o driver sintético. Estes testes provam
a definição estática (3.1) e que cada critério de recusa das linhas L0, Contêiner, Store e Servidor
da decisão 7 interrompe a tentativa sem pacote e destrói a instância. Eles **não** provam o
comportamento do Neo4j nem do runtime: isso é de `test_cadeia_d3_conteiner_docker.py`, marcado
`[R]`, que só roda onde há Docker e as imagens já estão presentes.
"""

from pathlib import Path

import pytest

from src.normative_cluster.cadeia_d3 import ciclo, conteiner, emissor, fachada, pacote, recibos
from src.normative_cluster.cadeia_d3.recusa import RecusaD3, RecusaLimpezaD3
from tests.cadeia_d3_conteiner_fixtures import (
    ABERTURA, AUTORIZACAO_MANUTENCAO, FORMATO_BLOCK, IMAGEM_ID, RuntimeSimulado, ciclo_simulado, fachada_simulada,
    falhou, info_store, respondeu,
)
from tests.cadeia_d3_fixtures import BYTES_L0, escrever_l0, recusa

DIGEST = conteiner.DIGEST_FIXADO


def _entrada(pasta: Path, **mudancas):
    origem = {"instancia": "instancia-ficticia", "banco": "neo4j", "versao_servidor": "0.0.0-ficticia",
              "edicao": "ficticia", "formato_store": FORMATO_BLOCK}
    return escrever_l0(pasta / "entrada", **{"origem": origem, **mudancas})


def _definicao(pasta: Path) -> conteiner.Definicao:
    return conteiner.Definicao(imagem_digest=DIGEST, l0=pasta / "l0.dump", tentativa="0123456789abcdef")


# --- 3.1 definição do contêiner, teste estático ----------------------------------------------


def test_definicao_cumpre_a_decisao_2(tmp_path):
    comando = _definicao(tmp_path).criar_conteiner()
    conteiner.validar_comando(comando)
    opcoes = comando[: comando.index(f"neo4j@{DIGEST}")]
    assert f"neo4j@{DIGEST}" in comando and "latest" not in " ".join(comando)  # imagem por digest
    assert opcoes[opcoes.index("--pull") + 1] == "never"  # nenhum pull na execução
    assert opcoes[opcoes.index("--network") + 1] == "none"  # só loopback
    assert not {"-p", "--publish", "-P", "--publish-all", "--expose"} & set(opcoes)  # nenhuma porta
    montagens = [opcoes[i + 1] for i, o in enumerate(opcoes) if o == "--mount"]
    assert f"type=bind,source={tmp_path / 'l0.dump'},target=/l0/l0.dump,readonly" in montagens  # L0 ro
    assert "type=volume,source=d3-trabalho-0123456789abcdef,target=/data" in montagens  # volume efêmero próprio
    assert "--read-only" in opcoes and opcoes[opcoes.index("--cap-drop") + 1] == "ALL"
    assert "NEO4J_ACCEPT_LICENSE_AGREEMENT=eval" in opcoes  # P6: evaluation, nunca commercial
    assert "NEO4J_ACCEPT_LICENSE_AGREEMENT=yes" not in opcoes
    assert not any(o.startswith("NEO4J_AUTH") or "PASSWORD" in o.upper() for o in opcoes)  # sem segredo


def test_configuracao_declara_somente_leitura_loopback_e_servicos_desligados():
    linhas = set(conteiner.CONFIGURACAO)
    assert {"server.databases.read_only=neo4j", "server.default_listen_address=127.0.0.1",
            "server.bolt.listen_address=127.0.0.1:7687", "server.http.enabled=false", "server.https.enabled=false",
            "server.backup.enabled=false", "server.metrics.enabled=false", "dbms.security.auth_enabled=true",
            "dbms.security.allow_csv_import_from_file_urls=false"} <= linhas
    assert not any("0.0.0.0" in linha or "password" in linha.lower() for linha in linhas)
    assert conteiner.configuracao_bytes().decode().splitlines() == list(conteiner.CONFIGURACAO)


@pytest.mark.parametrize("comando", [
    ["pull", f"neo4j@{DIGEST}"], ["image", "pull", f"neo4j@{DIGEST}"], ["push", "x"], ["login"],
    ["network", "create", "x"], ["network", "connect", "x", "y"], ["system", "prune"], ["volume", "prune"],
    ["build", "."], ["cp", "a", "b"], ["start", "jarvis-neo4j-1"], ["stop", "jarvis-neo4j-1"], [],
])
def test_subcomando_fora_da_lista_fechada_nao_e_executado(comando, tmp_path):
    with recusa("conteiner"):
        conteiner.validar_comando(comando)
    marca = tmp_path / "executou"
    falso = tmp_path / "runtime-falso"
    falso.write_text(f"#!/bin/sh\ntouch {marca}\n")
    falso.chmod(0o755)
    with recusa("conteiner"):
        conteiner.Docker(str(falso))(comando)
    assert not marca.exists()  # recusado antes de qualquer processo


@pytest.mark.parametrize("comando", [
    ["exec", "jarvis-neo4j-1", "bash", "-c", "true"], ["exec", "--interactive", "outro", "bash"],
    ["rm", "--force", "--volumes", "jarvis-neo4j-1"], ["rm", "--force", "d3-trabalho-0123456789abcdef"],
    ["inspect", "--format", "{{.Id}}", "jarvis-neo4j-1"], ["volume", "rm", "--force", "jarvis_neo4j_data"],
    ["volume", "rm", "--force", "d3-efemero-0123456789abcdef"], ["volume", "create", "qualquer"],
    ["ps", "--all", "--quiet"], ["ps", "--all", "--filter", "label=outro=1"], ["volume", "ls", "--quiet"],
    ["image", "inspect", "neo4j:latest"], ["image", "inspect", "outra@sha256:" + "00" * 32],
])
def test_comando_sobre_recurso_de_terceiros_e_recusado_estaticamente(comando):
    """A cadeia só age sobre o que tem o nome ou o rótulo dela; contêiner ou volume alheio é inalcançável."""
    with recusa("conteiner", "alvo_fora_da_cadeia"):
        conteiner.validar_comando(comando)


def test_nome_de_conteiner_fora_do_padrao_da_cadeia_nao_e_criado(tmp_path):
    comando = _definicao(tmp_path).criar_conteiner()
    with recusa("conteiner", "alvo_fora_da_cadeia"):
        conteiner.validar_comando(_trocar(comando, "d3-efemero-0123456789abcdef", ["jarvis-neo4j-1"]))


def _trocar(comando, de, para):
    indice = comando.index(de)
    return comando[:indice] + list(para) + comando[indice + 1:]


@pytest.mark.parametrize("mudar, criterio", [
    (lambda c: _trocar(c, "never", ["always"]), "pull_nao_desligado"),
    (lambda c: _trocar(c, "never", ["missing"]), "pull_nao_desligado"),
    (lambda c: [a for a in c if a not in ("--pull", "never")], "pull_nao_desligado"),
    (lambda c: _trocar(c, "none", ["bridge"]), "rede_alem_de_loopback"),
    (lambda c: _trocar(c, "none", ["host"]), "rede_alem_de_loopback"),
    (lambda c: [a for a in c if a not in ("--network", "none")], "rede_alem_de_loopback"),
    (lambda c: _trocar(c, "--detach", ["--detach", "--network", "bridge"]), "rede_alem_de_loopback"),
    (lambda c: _trocar(c, "--detach", ["--detach", "--publish", "7687:7687"]), "opcao_proibida"),
    (lambda c: _trocar(c, "--detach", ["--detach", "-p", "7687:7687"]), "opcao_proibida"),
    (lambda c: _trocar(c, "--detach", ["--detach", "-p7687:7687"]), "opcao_proibida"),
    (lambda c: _trocar(c, "--detach", ["--detach", "--publish=127.0.0.1:7687:7687"]), "opcao_proibida"),
    (lambda c: _trocar(c, "--detach", ["--detach", "-P"]), "opcao_proibida"),
    (lambda c: _trocar(c, "--detach", ["--detach", "--net=host"]), "opcao_proibida"),
    (lambda c: _trocar(c, "--detach", ["--detach", "--privileged"]), "opcao_proibida"),
    (lambda c: _trocar(c, "--detach", ["--detach", "--volume", "/x:/y"]), "opcao_proibida"),
    (lambda c: _trocar(c, f"neo4j@{DIGEST}", ["neo4j:2026.10.1-enterprise"]), "imagem_sem_digest"),
    (lambda c: _trocar(c, f"neo4j@{DIGEST}", ["neo4j:latest"]), "imagem_sem_digest"),
    (lambda c: [a.replace(",readonly", "") for a in c], "l0_nao_montado_somente_leitura"),
    (lambda c: _trocar(c, "NEO4J_ACCEPT_LICENSE_AGREEMENT=eval", ["NEO4J_ACCEPT_LICENSE_AGREEMENT=yes"]),
     "licenca_nao_aceita"),
    (lambda c: [a for a in c if a != "--read-only"], "endurecimento_ausente"),
])
def test_definicao_adulterada_e_recusada_estaticamente(tmp_path, mudar, criterio):
    with recusa("conteiner", criterio):
        conteiner.validar_comando(mudar(_definicao(tmp_path).criar_conteiner()))


@pytest.mark.parametrize("argumentos", [
    dict(imagem_digest="neo4j:latest"), dict(imagem_digest="sha256:abc"), dict(tentativa="A B"),
    dict(l0=Path("relativo/l0.dump")), dict(l0=Path("/tmp/a,b/l0.dump")), dict(rotulos=("sem igual",)),
])
def test_definicao_com_campo_invalido(tmp_path, argumentos):
    base = dict(imagem_digest=DIGEST, l0=tmp_path / "l0.dump", tentativa="0123456789abcdef")
    with recusa("conteiner"):
        conteiner.Definicao(**{**base, **argumentos})


def test_fachada_nao_tem_endereco_padrao_nem_le_variaveis_do_ambiente(monkeypatch):
    """Nenhum caminho do grupo 3 aponta para um servidor do host: o endereço nasce da ponte."""
    for modulo in (ciclo, conteiner, fachada):
        fonte = Path(modulo.__file__).read_text()
        assert "localhost" not in fonte and "os.environ.get(\"NEO4J" not in fonte and "getenv" not in fonte
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    monkeypatch.setenv("NEO4J_PASSWORD", "nao-deve-chegar-a-fachada")
    ambiente = ciclo._ambiente_da_fachada()
    assert not any(nome.startswith("NEO4J") for nome in ambiente)


# --- ciclo íntegro com runtime simulado ------------------------------------------------------


def test_ciclo_integro_segue_a_ordem_e_destroi_a_instancia(tmp_path):
    entrada = _entrada(tmp_path)
    runtime, simulada = RuntimeSimulado(entrada[0]), fachada_simulada()
    emitido = ciclo_simulado(tmp_path, entrada, runtime=runtime, fachada=simulada)

    ordem = [p for p in runtime.passos if p != "porta"]
    assert ordem == ["imagem", "volume", "criar", "inspecao", "ambiente", "configuracao", "espaco", "restaurar",
                     "bancos", "checar", "info", "iniciar", "encerrar", "info", "log", "remover", "remover_volume",
                     "instancias", "volumes"]
    assert len(simulada.chamadas) == 1 and simulada.chamadas[0].startswith("d3-efemero-")
    elos = pacote.conferir_elos(emitido)
    c2 = elos.recibo_c2
    assert c2["imagem_digest"] == DIGEST and c2["configuracao_sha256"] == "ef" * 32
    assert c2["ultima_transacao"] == {"antes": 22, "depois": 22} and c2["servidor"]["formato_store"] == FORMATO_BLOCK
    assert c2["privilegios_leitor"] == list(recibos.PRIVILEGIOS_LEITOR)
    assert c2["sondagem_escrita"] == {"instrucao": "sondagem_escrita_inocua", "resultado": "recusada"}
    operacional = recibos.validar_recibo_operacional((emitido / pacote.RECIBO_OPERACIONAL).read_bytes())
    assert operacional["autorizacao_manutencao"] == AUTORIZACAO_MANUTENCAO  # P7 fica registrada
    assert not list(tmp_path.glob(".d3-*")) and entrada[0].read_bytes() == BYTES_L0
    # A fachada recebe o nome do contêiner da tentativa; o ciclo nunca fala com servidor algum.
    criar = next(c for c in runtime.comandos if c[0] == "run")
    assert simulada.chamadas[0] == criar[criar.index("--name") + 1]


def _recusado(tmp_path, elo, criterio, *, runtime=None, fachada=None, entrada=None, criou=True, **mudancas):
    entrada = entrada or _entrada(tmp_path)
    runtime = runtime if runtime is not None else RuntimeSimulado(entrada[0])
    with recusa(elo, criterio) as info:
        ciclo_simulado(tmp_path, entrada, runtime=runtime, fachada=fachada, **mudancas)
    assert not (tmp_path / "pacote").exists() and not list(tmp_path.glob(".d3-*"))  # sem pacote, sem temporário
    assert not list(tmp_path.rglob("l1.json")) and not list(tmp_path.rglob("*.sig"))
    if criou:  # a instância e o volume são destruídos também na recusa
        assert runtime.passos.count("remover") >= 1 and runtime.passos.count("remover_volume") >= 1
        assert runtime.passos.index("remover") > runtime.passos.index("criar")
    else:
        assert "criar" not in runtime.passos and "volume" not in runtime.passos
    assert info.value.__cause__ is None
    return runtime


# --- Autorização, licença e L0: nada é criado ------------------------------------------------


@pytest.mark.parametrize("autorizacao", [None, {}, {"referencia": "sem data"}, {"referencia": "", "data": "2026-11-29"}])
def test_sem_autorizacao_das_escritas_de_manutencao_a_copia_nao_e_aberta(tmp_path, autorizacao):
    runtime = _recusado(tmp_path, "autorizacao", "escritas_de_manutencao_sem_autorizacao_datada", criou=False,
                        autorizacao_manutencao=autorizacao)
    assert runtime.passos == []  # P7: sem autorização registrada, nem a imagem é consultada


def test_sem_autorizacao_de_emissao(tmp_path):
    _recusado(tmp_path, "autorizacao", "emissao_sem_autorizacao_datada", criou=False, autorizacao_emissao=None)


@pytest.mark.parametrize("aceite", [None, "", "commercial", "yes", "eval", "EVALUATION"])
def test_licenca_tem_de_ser_evaluation_aceita_explicitamente(tmp_path, aceite):
    runtime = _recusado(tmp_path, "conteiner", "licenca_nao_aceita", criou=False, aceite_licenca=aceite)
    assert runtime.passos == []


def test_l0_divergente_do_recibo_e_recusado_antes_de_qualquer_conteiner(tmp_path):
    entrada = _entrada(tmp_path)
    entrada[0].write_bytes(BYTES_L0 + b"x")
    runtime = _recusado(tmp_path, "l0", "tamanho_divergente", entrada=entrada, criou=False)
    assert runtime.passos == []


def test_perfil_d3_sobre_l0_sintetico_e_recusado_antes_de_qualquer_conteiner(tmp_path):
    runtime = _recusado(tmp_path, "l1", "perfil_incompativel_com_a_classe_do_dado", criou=False, perfil="d3")
    assert runtime.passos == []


def test_diretorio_de_saida_existente(tmp_path):
    (tmp_path / "pacote").mkdir()
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0])
    with recusa("conteiner", "diretorio_de_saida_existente"):
        ciclo_simulado(tmp_path, entrada, runtime=runtime)
    assert "criar" not in runtime.passos and list((tmp_path / "pacote").iterdir()) == []


# --- Contêiner -------------------------------------------------------------------------------


def test_digest_diferente_do_fixado(tmp_path):
    runtime = _recusado(tmp_path, "conteiner", "digest_da_imagem_diferente_do_fixado", criou=False,
                        imagem_digest="sha256:" + "ab" * 32)
    assert runtime.passos == []


@pytest.mark.parametrize("resposta, criterio", [
    (falhou(), "imagem_fixada_ausente_no_host"),
    (respondeu(f'{IMAGEM_ID}|["neo4j@sha256:{"00" * 32}"]\n'.encode()), "digest_da_imagem_diferente_do_fixado"),
    (respondeu(f"{IMAGEM_ID}|null\n".encode()), "digest_da_imagem_diferente_do_fixado"),
])
def test_imagem_fixada_ausente_ou_com_outro_digest_nao_gera_pull(tmp_path, resposta, criterio):
    entrada = _entrada(tmp_path)
    runtime = _recusado(tmp_path, "conteiner", criterio, entrada=entrada, criou=False,
                        runtime=RuntimeSimulado(entrada[0], imagem=resposta))
    assert runtime.passos == ["imagem"]  # a cadeia para; não tenta obter a imagem


def _inspecao(l0, *, rede="none", portas="{}", vinculos="{}", rw="false", imagem=IMAGEM_ID, privilegiado="false",
              origem=None):
    montagens = f'[{{"Destination":"/l0/l0.dump","RW":{rw},"Source":"{origem or l0}"}}]'
    return respondeu(f'"{rede}"|{portas}|{vinculos}|{montagens}|"{imagem}"|{privilegiado}\n'.encode())


@pytest.mark.parametrize("mudanca, criterio", [
    (dict(rede="bridge"), "interface_de_rede_alem_de_loopback"),
    (dict(rede="host"), "interface_de_rede_alem_de_loopback"),
    (dict(privilegiado="true"), "interface_de_rede_alem_de_loopback"),
    (dict(portas='{"7687/tcp":[{"HostIp":"0.0.0.0","HostPort":"7687"}]}'), "porta_publicada"),
    (dict(vinculos='{"7687/tcp":[{"HostPort":"7687"}]}'), "porta_publicada"),
    (dict(rw="true"), "l0_nao_montado_somente_leitura"),
    (dict(origem="/outro/artefato.dump"), "l0_nao_montado_somente_leitura"),
    (dict(imagem="sha256:" + "77" * 32), "digest_da_imagem_diferente_do_fixado"),
])
def test_ambiente_inspecionado_fora_da_definicao_e_recusado_antes_de_restaurar(tmp_path, mudanca, criterio):
    entrada = _entrada(tmp_path)
    runtime = _recusado(tmp_path, "conteiner", criterio, entrada=entrada,
                        runtime=RuntimeSimulado(entrada[0], inspecao=_inspecao(entrada[0].absolute(), **mudanca)))
    assert "restaurar" not in runtime.passos


@pytest.mark.parametrize("dentro, criterio", [
    (b"eth0\nlo\n==\n/dev/x /l0/l0.dump ext4 ro,relatime 0 0\n", "interface_de_rede_alem_de_loopback"),
    (b"==\n/dev/x /l0/l0.dump ext4 ro,relatime 0 0\n", "interface_de_rede_alem_de_loopback"),
    (b"lo\n==\n/dev/x /l0/l0.dump ext4 rw,relatime 0 0\n", "l0_nao_montado_somente_leitura"),
    (b"lo\n==\n", "l0_nao_montado_somente_leitura"),
])
def test_interface_extra_ou_l0_gravavel_vistos_de_dentro_recusam_antes_de_restaurar(tmp_path, dentro, criterio):
    entrada = _entrada(tmp_path)
    runtime = _recusado(tmp_path, "conteiner", criterio, entrada=entrada,
                        runtime=RuntimeSimulado(entrada[0], ambiente=respondeu(dentro)))
    assert "restaurar" not in runtime.passos and "configuracao" not in runtime.passos


# --- L0 dentro do contêiner ------------------------------------------------------------------


def test_espaco_insuficiente_para_a_copia_de_trabalho(tmp_path):
    entrada = _entrada(tmp_path)
    runtime = _recusado(tmp_path, "l0", "espaco_insuficiente_para_a_copia_de_trabalho", entrada=entrada,
                        runtime=RuntimeSimulado(entrada[0], espaco=respondeu(b"1048576\n")))
    assert "restaurar" not in runtime.passos
    assert conteiner.espaco_necessario(10) == conteiner.ESPACO_MINIMO
    assert conteiner.espaco_necessario(10 * 1024**3) == 80 * 1024**3


def test_artefato_que_nao_e_dump_do_banco_neo4j(tmp_path):
    entrada = _entrada(tmp_path)
    runtime = _recusado(tmp_path, "l0", "artefato_nao_e_dump_do_banco_neo4j", entrada=entrada,
                        runtime=RuntimeSimulado(entrada[0], restaurar=falhou()))
    assert "iniciar" not in runtime.passos


@pytest.mark.parametrize("bancos", [b"neo4j\nsystem\n", b"neo4j\noutro\n", b"system\n", b""])
def test_conteudo_alem_do_banco_neo4j(tmp_path, bancos):
    entrada = _entrada(tmp_path)
    runtime = _recusado(tmp_path, "l0", "conteudo_alem_do_banco_neo4j", entrada=entrada,
                        runtime=RuntimeSimulado(entrada[0], bancos=respondeu(bancos)))
    assert "iniciar" not in runtime.passos


# --- Store -----------------------------------------------------------------------------------


@pytest.mark.parametrize("mudancas, criterio, abriu", [
    (dict(checar=falhou()), "database_check_falhou", False),
    (dict(info=respondeu(info_store(recuperacao="true"))), "recuperacao_necessaria", False),
    (dict(info=respondeu(info_store(formato="record-aligned-1.1"))), "formato_diferente_do_declarado_no_recibo_l0",
     False),
    (dict(info=respondeu(b"nao e json\n")), "estado_do_store_ilegivel", False),
    (dict(info=respondeu(info_store(em_uso="true"))), "estado_do_store_ilegivel", False),
    (dict(info=[respondeu(info_store()), respondeu(info_store(recuperacao="true"))]), "recuperacao_necessaria", True),
    (dict(info=[respondeu(info_store()), respondeu(info_store(formato="block-block-1.2"))]),
     "formato_do_store_divergente", True),
    (dict(info=[respondeu(info_store()), respondeu(info_store(transacao=23))]), "ultima_transacao_divergente", True),
    (dict(log=respondeu(b"1\n3\n")), "migracao_ou_recuperacao_do_banco", True),
    (dict(log=respondeu(b"0\n0\n")), "log_do_banco_ausente", True),
    (dict(log=falhou(8)), "log_do_banco_ausente", True),
    (dict(encerrar=falhou(9)), "servidor_nao_encerrou", True),
])
def test_portoes_do_store_interrompem_sem_pacote(tmp_path, mudancas, criterio, abriu):
    entrada = _entrada(tmp_path)
    simulada = fachada_simulada()
    runtime = _recusado(tmp_path, "store", criterio, entrada=entrada, fachada=simulada,
                        runtime=RuntimeSimulado(entrada[0], **mudancas))
    assert ("iniciar" in runtime.passos) is abriu and bool(simulada.chamadas) is abriu


def test_formato_do_store_e_comparado_com_o_declarado_no_recibo_l0(tmp_path):
    origem = {"instancia": "instancia-ficticia", "banco": "neo4j", "versao_servidor": "0.0.0-ficticia",
              "edicao": "ficticia", "formato_store": "record-aligned-1.1"}
    entrada = _entrada(tmp_path, origem=origem)
    _recusado(tmp_path, "store", "formato_diferente_do_declarado_no_recibo_l0", entrada=entrada)


# --- Servidor e fachada ----------------------------------------------------------------------


def test_servidor_que_nao_inicia(tmp_path, monkeypatch):
    entrada = _entrada(tmp_path)
    relogio = iter(range(0, 10_000, 100))
    original = conteiner.iniciar_servidor
    monkeypatch.setattr(conteiner, "iniciar_servidor", lambda docker, nome: original(
        docker, nome, espera=250, pausa=lambda s: None, relogio=lambda: next(relogio)))
    runtime = _recusado(tmp_path, "servidor", "servidor_nao_iniciou", entrada=entrada,
                        runtime=RuntimeSimulado(entrada[0], porta=falhou()))
    assert runtime.passos.count("porta") >= 2 and "encerrar" not in runtime.passos


@pytest.mark.parametrize("abertura, elo, criterio", [
    ({**ABERTURA, "sondagem_escrita": {"instrucao": "sondagem_escrita_inocua", "resultado": "aceita"}},
     "servidor", "sondagem_de_escrita_aceita"),
    ({**ABERTURA, "privilegios_leitor": ["ACCESS", "MATCH", "SHOW CONSTRAINT", "WRITE"]},
     "servidor", "privilegios_do_leitor"),
    ({**ABERTURA, "privilegios_leitor": ["ACCESS", "MATCH"]}, "servidor", "privilegios_do_leitor"),
    ({**ABERTURA, "estado_acesso": {"status": "online", "acesso": "read-write"}},
     "servidor", "banco_nao_online_read_only"),
    ({"estado_acesso": ABERTURA["estado_acesso"]}, "fachada", "observacoes_da_fachada_invalidas"),
])
def test_observacoes_da_fachada_sao_reconferidas_pelo_ciclo(tmp_path, abertura, elo, criterio):
    """O ciclo não confia no processo da fachada: o que ele reporta passa pelas mesmas condições."""
    _recusado(tmp_path, elo, criterio, fachada=fachada_simulada(abertura))


def test_recusa_da_fachada_para_o_servidor_e_destroi_a_instancia(tmp_path):
    erro = RecusaD3("servidor", "sondagem_de_escrita_aceita")
    runtime = _recusado(tmp_path, "servidor", "sondagem_de_escrita_aceita", fachada=fachada_simulada(erro=erro))
    assert runtime.passos.index("encerrar") < runtime.passos.index("remover")
    assert runtime.passos.count("info") == 1  # nada é observado depois: a tentativa acabou


def test_falha_livre_da_fachada_vira_recusa_sem_mensagem_de_origem(tmp_path):
    segredo = "senha=abcd1234segredo em /caminho/privado"
    with recusa("emissor", "falha_interna.RuntimeError") as info:
        ciclo_simulado(tmp_path, _entrada(tmp_path), fachada=fachada_simulada(erro=RuntimeError(segredo)))
    assert "abcd1234" not in str(info.value) and not (tmp_path / "pacote").exists()


# --- Destruição e pós-coleta -----------------------------------------------------------------


def _limpeza_falhou(tmp_path, criterio, *, original, runtime=None, **mudancas):
    """A limpeza não pôde ser confirmada: recusa própria, com os recursos a remover e o diagnóstico original."""
    entrada = _entrada(tmp_path)
    runtime = runtime if runtime is not None else RuntimeSimulado(entrada[0], **mudancas)
    with pytest.raises(RecusaLimpezaD3) as info:
        ciclo_simulado(tmp_path, entrada, runtime=runtime)
    erro = info.value
    criar = next(c for c in runtime.comandos if c[0] == "run")
    nome = criar[criar.index("--name") + 1]
    volume = "d3-trabalho-" + nome.removeprefix("d3-efemero-")
    assert (erro.elo, erro.criterio) == ("limpeza", criterio) and erro.recursos == (nome, volume)
    if original is None:
        assert erro.original is None and "recusa original" not in str(erro)
    else:
        assert (erro.original.elo, erro.original.criterio) == original
        assert str(erro).endswith(f"[recusa original: {original[0]}/{original[1]}]")
    assert str(erro).startswith(f"cadeia D3 recusada: limpeza/{criterio} [recursos a remover: {nome}, {volume}]")
    assert str(tmp_path) not in str(erro) and erro.__cause__ is None
    assert erro.__context__ is None or erro.__suppress_context__  # nenhuma exceção de origem encadeada
    assert not (tmp_path / "pacote").exists() and not list(tmp_path.glob(".d3-*"))  # e nenhum pacote
    return runtime


@pytest.mark.parametrize("passo", ["instancias", "volumes"])
def test_instancia_ou_volume_remanescente_impede_o_pacote(tmp_path, passo):
    runtime = _limpeza_falhou(tmp_path, "instancia_ou_volume_remanescente", original=None,
                              **{passo: respondeu(b"0123abcd\n")})
    assert runtime.passos.count("remover") == 2 and runtime.passos.count("instancias") == 2  # tentou de novo
    assert runtime.passos.count("encerrar") == 1  # o ciclo tinha ido até o fim


# --- Limpeza no caminho de recusa (revisão da PR #488) ---------------------------------------


def test_recusa_com_remocao_malsucedida_sinaliza_a_limpeza_e_preserva_o_diagnostico(tmp_path):
    """`database check` falha, a remoção falha e os recursos continuam lá: o operador fica sabendo dos dois."""
    runtime = _limpeza_falhou(
        tmp_path, "instancia_ou_volume_remanescente", original=("store", "database_check_falhou"),
        checar=falhou(), remover=falhou(), remover_volume=falhou(),
        instancias=respondeu(b"0123abcd\n"), volumes=respondeu(b"d3-trabalho-x\n"))
    assert runtime.passos.count("instancias") == 2 and runtime.passos.count("volumes") == 2  # conferiu, duas vezes
    assert runtime.passos.count("remover") == 2 and "iniciar" not in runtime.passos


@pytest.mark.parametrize("sobra", ["instancias", "volumes"])
def test_recusa_com_um_unico_recurso_remanescente_ja_sinaliza(tmp_path, sobra):
    _limpeza_falhou(tmp_path, "instancia_ou_volume_remanescente", original=("store", "database_check_falhou"),
                    checar=falhou(), **{sobra: respondeu(b"0123abcd\n")})


def test_recusa_com_remocao_que_falha_uma_vez_e_depois_limpa_mantem_so_a_recusa_original(tmp_path):
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0], checar=falhou(), remover=[falhou()],
                              instancias=[respondeu(b"0123abcd\n")])
    with recusa("store", "database_check_falhou") as info:
        ciclo_simulado(tmp_path, entrada, runtime=runtime)
    assert not isinstance(info.value, RecusaLimpezaD3)
    assert runtime.passos.count("remover") == 2 and runtime.passos.count("instancias") == 2  # segunda conferência limpa
    assert runtime.passos[-1] == "volumes"  # a última coisa feita é conferir


def test_recusa_com_codigo_de_erro_na_remocao_mas_nada_remanescente_nao_inventa_falha(tmp_path):
    """Quem decide é a conferência: remoção que devolve erro sem deixar nada não vira recusa de limpeza."""
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0], checar=falhou(), remover=falhou(), remover_volume=falhou())
    with recusa("store", "database_check_falhou"):
        ciclo_simulado(tmp_path, entrada, runtime=runtime)
    assert runtime.passos.count("instancias") == 1 and runtime.passos.count("volumes") == 1


@pytest.mark.parametrize("mudancas", [
    dict(remover=RecusaD3("conteiner", "runtime_indisponivel")),
    dict(instancias=RecusaD3("conteiner", "runtime_indisponivel")),
    dict(remover_volume=RecusaD3("conteiner", "runtime_indisponivel"),
         volumes=RecusaD3("conteiner", "runtime_indisponivel")),
])
def test_recusa_com_runtime_indisponivel_na_limpeza(tmp_path, mudancas):
    runtime = _limpeza_falhou(tmp_path, "runtime_indisponivel", original=("store", "database_check_falhou"),
                              checar=falhou(), **mudancas)
    assert runtime.passos.count("remover") == 2  # tentou de novo antes de sinalizar


@pytest.mark.parametrize("mudancas", [
    dict(instancias=falhou()), dict(volumes=falhou()), dict(instancias=OSError("erro livre /caminho/privado")),
])
def test_recusa_com_conferencia_de_remanescentes_impossivel(tmp_path, mudancas):
    _limpeza_falhou(tmp_path, "remanescentes_nao_conferidos", original=("store", "database_check_falhou"),
                    checar=falhou(), **mudancas)


def test_recusa_da_fachada_com_limpeza_malsucedida_preserva_a_recusa_da_fachada(tmp_path):
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0], instancias=respondeu(b"0123abcd\n"))
    erro = RecusaD3("servidor", "sondagem_de_escrita_aceita")
    with pytest.raises(RecusaLimpezaD3) as info:
        ciclo_simulado(tmp_path, entrada, runtime=runtime, fachada=fachada_simulada(erro=erro))
    assert (info.value.original.elo, info.value.original.criterio) == ("servidor", "sondagem_de_escrita_aceita")
    assert runtime.passos.index("encerrar") < runtime.passos.index("remover")  # parou o servidor antes


def test_interrupcao_com_limpeza_malsucedida_tambem_sinaliza(tmp_path):
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0], checar=KeyboardInterrupt(), volumes=respondeu(b"d3-trabalho-x\n"))
    with pytest.raises(RecusaLimpezaD3) as info:
        ciclo_simulado(tmp_path, entrada, runtime=runtime)
    assert info.value.criterio == "instancia_ou_volume_remanescente" and info.value.original is None


def test_interrupcao_com_limpeza_bem_sucedida_e_propagada(tmp_path):
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0], checar=KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        ciclo_simulado(tmp_path, entrada, runtime=runtime)
    assert runtime.passos[-2:] == ["instancias", "volumes"] and not (tmp_path / "pacote").exists()


def test_toda_recusa_depois_de_criar_o_conteiner_confere_os_remanescentes(tmp_path):
    """O defeito apontado na revisão: no caminho de recusa a conferência não era feita."""
    for indice, mudancas in enumerate([dict(checar=falhou()), dict(restaurar=falhou()), dict(criar=falhou()),
                                       dict(volume=falhou()), dict(ambiente=respondeu(b"eth0\nlo\n==\n")),
                                       dict(log=respondeu(b"1\n3\n")), dict(encerrar=falhou(9))]):
        pasta = tmp_path / str(indice)
        pasta.mkdir()
        entrada = _entrada(pasta)
        runtime = RuntimeSimulado(entrada[0], **mudancas)
        with pytest.raises(RecusaD3) as info:
            ciclo_simulado(pasta, entrada, runtime=runtime)
        assert not isinstance(info.value, RecusaLimpezaD3)
        assert runtime.passos[-4:] == ["remover", "remover_volume", "instancias", "volumes"], mudancas


def test_runtime_real_inexistente_e_falha_de_limpeza_e_nao_silencio(tmp_path):
    """Com o executor real e um binário que não existe: a conferência não acontece, e isso é dito."""
    definicao = _definicao(tmp_path)
    assert conteiner.destruir_conferindo(conteiner.Docker(str(tmp_path / "nao-existe")), definicao) == \
        "runtime_indisponivel"
    falso = tmp_path / "runtime-que-falha"
    falso.write_text("#!/bin/sh\nexit 1\n")
    falso.chmod(0o755)
    assert conteiner.destruir_conferindo(conteiner.Docker(str(falso)), definicao) == "remanescentes_nao_conferidos"
    quieto = tmp_path / "runtime-sem-sobras"
    quieto.write_text("#!/bin/sh\nexit 0\n")
    quieto.chmod(0o755)
    assert conteiner.destruir_conferindo(conteiner.Docker(str(quieto)), definicao) is None


# --- Rótulo da tentativa é reservado (revisão da PR #488) ------------------------------------


@pytest.mark.parametrize("rotulos", [
    ("legia.d3.cadeia=outra",), ("legia.d3.fixture=1", "legia.d3.cadeia=outra"),
    {"legia.d3.cadeia": "0123456789abcdef"}, ("legia.d3.cadeia=0123456789abcdef",),
])
def test_rotulo_da_tentativa_nao_pode_ser_dado_por_quem_chama(tmp_path, rotulos):
    with recusa("conteiner", "rotulo_reservado_a_cadeia"):
        conteiner.rotulos_validos(rotulos)
    if not isinstance(rotulos, dict):
        with recusa("conteiner", "rotulo_reservado_a_cadeia"):  # o outro caminho de validação
            conteiner.Definicao(imagem_digest=DIGEST, l0=tmp_path / "l0.dump", tentativa="0123456789abcdef",
                                rotulos=rotulos)
    assert conteiner.rotulos_validos(("legia.d3.fixture=1", "legia.d3.cadeia.extra=1")) == (
        "legia.d3.fixture=1", "legia.d3.cadeia.extra=1")  # só a chave exata é reservada
    with recusa("conteiner", "definicao_invalida"):
        conteiner.rotulos_validos("legia.d3.fixture=1")  # texto solto não é lista de rótulos


def test_tentativa_de_trocar_o_rotulo_com_remocao_malsucedida_nao_cria_nada_nem_publica(tmp_path):
    """Regressão: com o rótulo trocado, a conferência não veria o contêiner e o volume que a remoção deixou."""
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0], remover=falhou(), remover_volume=falhou())
    with recusa("conteiner", "rotulo_reservado_a_cadeia"):
        ciclo_simulado(tmp_path, entrada, runtime=runtime, rotulos=("legia.d3.cadeia=outra", "legia.d3.fixture=1"))
    assert runtime.passos == []  # recusado antes de consultar a imagem: nenhum recurso existe para sobrar
    assert not (tmp_path / "pacote").exists() and not list(tmp_path.glob(".d3-*"))


def test_remanescentes_sao_procurados_pelo_mesmo_rotulo_que_os_recursos_receberam(tmp_path):
    """O par que a regressão quebrava: rótulo posto na criação e rótulo usado na conferência."""
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0], checar=falhou(), remover=falhou(), remover_volume=falhou(),
                              instancias=respondeu(b"0123abcd\n"))
    with pytest.raises(RecusaLimpezaD3):
        ciclo_simulado(tmp_path, entrada, runtime=runtime, rotulos=("legia.d3.fixture=1",))
    criar = next(c for c in runtime.comandos if c[0] == "run")
    volume = next(c for c in runtime.comandos if c[:2] == ["volume", "create"])
    filtros = {c[c.index("--filter") + 1] for c in runtime.comandos if "--filter" in c}
    for comando in (criar, volume):
        postos = [comando[i + 1] for i, a in enumerate(comando) if a == "--label"]
        da_cadeia = [r for r in postos if r.startswith("legia.d3.cadeia=")]
        assert len(da_cadeia) == 1 and filtros == {f"label={da_cadeia[0]}"}  # um só, e é o que se procura


@pytest.mark.parametrize("extra", [
    ["--label", "legia.d3.cadeia=outra"], ["--label=legia.d3.cadeia=outra"], ["-l", "legia.d3.cadeia=outra"],
    ["--label", "legia.d3.cadeia=0123456789abcdef"],  # repetido, mesmo com o valor certo
])
def test_comando_com_rotulo_da_tentativa_trocado_ou_repetido_e_recusado_estaticamente(tmp_path, extra):
    definicao = _definicao(tmp_path)
    for comando in (definicao.criar_conteiner(), definicao.criar_volume()):
        conteiner.validar_comando(comando)
        ponto = comando.index("--label") + 2  # logo depois do rótulo da tentativa: o runtime ficaria com o último
        with recusa("conteiner", "rotulo_reservado_a_cadeia"):
            conteiner.validar_comando(comando[:ponto] + extra + comando[ponto:])
    sem = [a for a in definicao.criar_conteiner() if a != "legia.d3.cadeia=0123456789abcdef"]
    sem.remove("--label")
    with recusa("conteiner", "rotulo_reservado_a_cadeia"):  # sem o rótulo, a conferência também ficaria cega
        conteiner.validar_comando(sem)
    with recusa("conteiner", "rotulo_reservado_a_cadeia"):  # rótulo de outra tentativa que não a do nome
        conteiner.validar_comando([a.replace("legia.d3.cadeia=0123456789abcdef", "legia.d3.cadeia=fedcba9876543210")
                                   for a in definicao.criar_conteiner()])


def test_recusa_de_limpeza_so_carrega_codigos():
    erro = RecusaLimpezaD3("valor livre /caminho", recursos=("d3-efemero-0123456789abcdef", "nome com /barra"),
                           original=RecusaD3("store", "database_check_falhou"))
    assert erro.criterio == "criterio_invalido" and erro.recursos == ("d3-efemero-0123456789abcdef",)
    assert "/caminho" not in str(erro) and "barra" not in str(erro)
    assert isinstance(erro, RecusaD3) and RecusaLimpezaD3("x", recursos=(), original="texto").original is None


def test_l0_alterado_durante_o_ciclo_e_recusado_depois_da_destruicao(tmp_path):
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0])
    original = runtime._padrao

    def adulterar(passo):
        if passo == "remover":
            entrada[0].write_bytes(BYTES_L0[:-1] + b"X")  # mesmo tamanho, outro conteúdo
        return original(passo)

    runtime._padrao = adulterar
    with recusa("pos_coleta", "l0_sha256_divergente"):
        ciclo_simulado(tmp_path, entrada, runtime=runtime)
    assert not (tmp_path / "pacote").exists() and not list(tmp_path.glob(".d3-*"))


def test_destruicao_remove_so_os_recursos_da_tentativa(tmp_path):
    entrada = _entrada(tmp_path)
    runtime = RuntimeSimulado(entrada[0])
    ciclo_simulado(tmp_path, entrada, runtime=runtime, rotulos=("legia.d3.fixture=1",))
    criar = next(c for c in runtime.comandos if c[0] == "run")
    nome = criar[criar.index("--name") + 1]
    tentativa = nome.removeprefix("d3-efemero-")
    assert [c for c in runtime.comandos if c[0] == "rm"] == [["rm", "--force", "--volumes", nome]]
    assert [c for c in runtime.comandos if c[:2] == ["volume", "rm"]] == [
        ["volume", "rm", "--force", f"d3-trabalho-{tentativa}"]]
    for comando in runtime.comandos:  # nenhum comando amplo, e os filtros são pelo rótulo da tentativa
        assert "prune" not in comando and "--all-volumes" not in comando
        if "--filter" in comando:
            assert comando[comando.index("--filter") + 1] == f"label=legia.d3.cadeia={tentativa}"
    assert "legia.d3.fixture=1" in criar and f"legia.d3.cadeia={tentativa}" in criar


# --- emissor em duas fases e fachada (sem servidor) ------------------------------------------


def test_coleta_com_metadados_do_administrador_exige_identidade_separada_e_uma_transacao_de_dados(tmp_path):
    from tests.cadeia_d3_fixtures import DriverInstancia, recibo_l0_dict

    driver = DriverInstancia()
    metadados = {"bancos": [{"name": "neo4j"}, {"name": "system"}],
                 "privilegios": [{"command": "GRANT MATCH {*} ON GRAPH `neo4j` NODE * TO `reader`"}],
                 "versao": [{"name": "Neo4j Kernel", "versions": ["0.0.0-ficticia"], "edition": "ficticia"}]}
    consultas = emissor.coletar(perfil="fixture", recibo=recibo_l0_dict(), driver=driver, raiz_coleta=tmp_path / "c",
                                versoes={}, metadados=metadados)
    assert driver.transacoes == 2 and driver.consultas[0] == "usuario_corrente"
    assert not {"bancos", "privilegios_papel_leitor", "versao_servidor"} & set(consultas)  # o leitor não as executa
    with recusa("fachada", "metadados_do_administrador_invalidos"):
        emissor.coletar(perfil="fixture", recibo=recibo_l0_dict(), driver=DriverInstancia(),
                        raiz_coleta=tmp_path / "d", versoes={}, metadados={"bancos": []})


def test_fonte_efemera_serve_ao_perfil_que_o_recibo_declara_e_fonte_desconhecida_nao():
    emissor.conferir_fonte("fixture", emissor.DriverEfemero(object()))
    emissor.conferir_fonte("d3", emissor.DriverEfemero(object()))
    with recusa("l1", "perfil_incompativel_com_a_fonte"):
        emissor.conferir_fonte("fixture", object())


@pytest.mark.parametrize("linhas, esperado", [
    ([{"access": "GRANTED", "action": "match", "graph": "neo4j", "segment": "NODE(*)"},
      {"access": "GRANTED", "action": "match", "graph": "neo4j", "segment": "RELATIONSHIP(*)"},
      {"access": "GRANTED", "action": "access", "graph": "neo4j"},
      {"access": "GRANTED", "action": "show_constraint", "graph": "neo4j"}], ["ACCESS", "MATCH", "SHOW CONSTRAINT"]),
    ([{"access": "GRANTED", "action": "access", "graph": "neo4j"}], ["ACCESS"]),
    ([], []),
])
def test_privilegios_efetivos_do_leitor(linhas, esperado):
    assert fachada.privilegios_efetivos(linhas) == esperado


@pytest.mark.parametrize("linha", [
    {"access": "GRANTED", "action": "write", "graph": "neo4j"},
    {"access": "GRANTED", "action": "match", "graph": "*"},
    {"access": "GRANTED", "action": "access", "graph": "system"},
    {"access": "GRANTED", "action": "execute", "graph": "*"},
    {"access": "DENIED", "action": "match", "graph": "neo4j"},
    {"access": "GRANTED", "action": "show_index", "graph": "neo4j"},
])
def test_privilegio_alem_dos_tres_e_recusa(linha):
    with recusa("servidor", "privilegios_do_leitor"):
        fachada.privilegios_efetivos([{"access": "GRANTED", "action": "access", "graph": "neo4j"}, linha])


def test_sondagem_e_instrucao_fixa_e_nomeada():
    assert recibos._padrao(recibos._IDENTIFICADOR)(fachada.SONDAGEM_NOME)
    assert fachada.SONDAGEM_CYPHER.startswith("CREATE ") and "$" not in fachada.SONDAGEM_CYPHER
    conteiner.validar_comando(["exec", "--interactive", "d3-efemero-0123456789abcdef", "bash", "-c", fachada._SH_PONTE])
    assert "127.0.0.1/7687" in fachada._SH_PONTE  # loopback de dentro do contêiner, nunca o do host


@pytest.mark.parametrize("saida, codigo", [
    (b"", 0), (b"nao e json\n", 1), (b"[]\n", 0), (b'{"ok": true}\n', 0),
    (b'{"ok": false, "elo": "x y", "criterio": "valor /caminho"}\n', 1),
    (b'{"ok": true, "abertura": {}}\n', 3),
])
def test_resposta_malformada_do_processo_da_fachada_e_recusa(monkeypatch, tmp_path, saida, codigo):
    feito = type("Feito", (), {"stdout": saida, "returncode": codigo})()
    monkeypatch.setattr(ciclo.subprocess, "run", lambda *a, **k: feito)
    with recusa("fachada", "processo_da_fachada_falhou"):
        ciclo.fachada_em_processo_isolado(conteiner_nome="d3-efemero-0123456789abcdef", perfil="fixture",
                                          recibo_l0=tmp_path / "r", raiz_coleta=tmp_path / "c", versoes={},
                                          runtime="docker")


def test_recusa_do_processo_da_fachada_chega_com_elo_e_criterio(monkeypatch, tmp_path):
    feito = type("Feito", (), {"stdout": b'{"ok": false, "elo": "servidor", "criterio": "privilegios_do_leitor"}\n',
                               "returncode": 1})()
    chamadas = []
    monkeypatch.setattr(ciclo.subprocess, "run", lambda *a, **k: chamadas.append((a, k)) or feito)
    with recusa("servidor", "privilegios_do_leitor"):
        ciclo.fachada_em_processo_isolado(conteiner_nome="d3-efemero-0123456789abcdef", perfil="fixture",
                                          recibo_l0=tmp_path / "r", raiz_coleta=tmp_path / "c", versoes={},
                                          runtime="docker")
    (_, opcoes), = chamadas
    assert b"senha" not in opcoes["input"] and b"password" not in opcoes["input"].lower()  # pedido sem segredo
    assert not any(nome.startswith("NEO4J") for nome in opcoes["env"])
