"""Cadeia D3, grupo 1: recibos L0, C2 e operacional, e verificador de cadeia para terceiros."""

from pathlib import Path
import json
import os
import re
import shutil

import pytest

from src.normative_cluster import entrada_l1
from src.normative_cluster.cadeia_d3 import assinatura, emissor, pacote, recibos, verificador
from src.normative_cluster.cadeia_d3.comparador import hashes_comparados
from src.normative_cluster.cadeia_d3.recusa import RecusaD3
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from tests.cadeia_d3_fixtures import (
    BYTES_L0, OPERACIONAL, DriverInstancia, chaveiro, empacotar_fixture, escrever_l0,
    fontes_do_fingerprint, recibo_l0_dict,
)
from tests.stage1_l1_fixtures import reassinar

MENSAGEM = re.compile(r"cadeia D3 recusada: [A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def recusa(elo, criterio=None):
    """Contexto que exige `RecusaD3` do elo dado, com mensagem feita só de códigos."""
    class _Contexto:
        def __enter__(self):
            self._cm = pytest.raises(RecusaD3)
            self.info = self._cm.__enter__()
            return self.info

        def __exit__(self, *args):
            saida = self._cm.__exit__(*args)
            erro = self.info.value
            assert MENSAGEM.fullmatch(str(erro)), str(erro)
            assert erro.elo == elo, str(erro)
            if criterio is not None:
                assert erro.criterio.startswith(criterio), str(erro)
            return saida
    return _Contexto()


def _l0(recibo: dict) -> bytes:
    return recibos.serializar_recibo(recibo)


# --- 1.1 recibo L0 -------------------------------------------------------------------------


def test_recibo_l0_completo_e_aceito_e_confere_com_os_bytes(tmp_path):
    l0, caminho = escrever_l0(tmp_path)
    recibo = recibos.validar_recibo_l0(caminho.read_bytes())
    recibos.conferir_l0(l0, recibo)
    assert recibo["l0"] == {"id": recibo["l0"]["id"], "sha256": sha256_bytes(BYTES_L0), "bytes": len(BYTES_L0)}
    assert entrada_l1._IDENTIFICADOR.fullmatch(recibo["l0"]["id"])  # o consumidor aceita o rótulo
    # Requisito "Captura L0": instante, versão e edição da origem, método, executor, estado e autorização.
    assert {"instante_retrato_utc", "origem", "metodo", "executor", "estado_origem", "autorizacao"} <= set(recibo)


@pytest.mark.parametrize("campo", sorted(recibo_l0_dict()))
def test_recibo_l0_sem_um_campo_e_recusado(campo):
    recibo = recibo_l0_dict()
    del recibo[campo]
    with recusa("l0", "recibo_incompleto"):
        recibos.validar_recibo_l0(_l0(recibo))


@pytest.mark.parametrize("mudanca, criterio", [
    ({"extra": "x"}, "recibo_com_campo_extra"),
    ({"classe_dado": "real"}, "recibo_campo_invalido.classe_dado"),
    ({"estado_origem": "desconhecido"}, "recibo_campo_invalido.estado_origem"),
    ({"instante_retrato_utc": {"valor": "2026-13-40T00:00:00Z", "fonte": "x"}}, "recibo_campo_invalido"),
    ({"autorizacao": {"referencia": "sem data"}}, "recibo_campo_invalido.autorizacao"),
    ({"origem": {**recibo_l0_dict()["origem"], "banco": "system"}}, "recibo_campo_invalido.origem"),
    ({"origem": {**recibo_l0_dict()["origem"], "senha_origem": "x"}}, "recibo_campo_invalido.origem"),
    ({"executor": "senha=abcd1234"}, "recibo_com_credencial"),
    ({"executor": "bolt://neo4j:segredo1@origem.invalid"}, "recibo_com_credencial"),
    ({"executor": "bolt://neo4j@origem.invalid"}, "recibo_com_credencial"),
    ({"limitacoes": ["dump em /var/lib/neo4j/dumps"]}, "recibo_com_caminho_absoluto"),
    ({"metodo": {"procedimento": "dump", "ferramenta": "~/bin/neo4j-admin", "versao_ferramenta": "0"}},
     "recibo_com_caminho_absoluto"),
])
def test_recibo_l0_invalido_e_recusado_sem_ecoar_o_valor(mudanca, criterio):
    with recusa("l0", criterio) as info:
        recibos.validar_recibo_l0(_l0(recibo_l0_dict(**mudanca)))
    assert "abcd1234" not in str(info.value) and "segredo1" not in str(info.value)


def test_recibo_l0_precisa_estar_na_forma_canonica():
    with recusa("l0", "recibo_nao_canonico"):
        recibos.validar_recibo_l0(json.dumps(recibo_l0_dict()).encode())
    with recusa("l0", "recibo_json_chave_duplicada"):
        recibos.validar_recibo_l0(_l0(recibo_l0_dict())[:-2] + b',\n  "executor": "outro"\n}\n')


def test_l0_com_hash_ou_tamanho_divergente_e_recusado(tmp_path):
    l0, caminho = escrever_l0(tmp_path)
    recibo = recibos.validar_recibo_l0(caminho.read_bytes())
    l0.write_bytes(BYTES_L0[:-1] + b"X")
    with recusa("l0", "sha256_divergente"):
        recibos.conferir_l0(l0, recibo)
    l0.write_bytes(BYTES_L0 + b"X")
    with recusa("l0", "tamanho_divergente"):
        recibos.conferir_l0(l0, recibo)


def test_l0_que_e_link_simbolico_ou_nao_regular_e_recusado(tmp_path):
    l0, caminho = escrever_l0(tmp_path)
    recibo = recibos.validar_recibo_l0(caminho.read_bytes())
    link = tmp_path / "link.dump"
    link.symlink_to(l0)
    with recusa("l0", "link_simbolico"):
        recibos.conferir_l0(link, recibo)
    with recusa("l0", "arquivo_nao_regular"):
        recibos.conferir_l0(tmp_path, recibo)
    fifo = tmp_path / "fifo.dump"
    os.mkfifo(fifo)
    with recusa("l0", "arquivo_nao_regular"):
        recibos.conferir_l0(fifo, recibo)
    with recusa("l0", "artefato_ausente"):
        recibos.conferir_l0(tmp_path / "nao-existe.dump", recibo)


def test_l0_que_muda_durante_a_leitura_e_recusado(tmp_path, monkeypatch):
    l0, caminho = escrever_l0(tmp_path)
    recibo = recibos.validar_recibo_l0(caminho.read_bytes())
    original = recibos._ler_bloco
    estado = {"mexeu": False}

    def ler_e_mexer(fd):
        bloco = original(fd)
        if not estado["mexeu"]:
            estado["mexeu"] = True
            with open(l0, "ab") as arquivo:  # outro processo escreve no artefato durante a leitura
                arquivo.write(b"escrita concorrente")
        return bloco

    monkeypatch.setattr(recibos, "_ler_bloco", ler_e_mexer)
    with recusa("l0", "alterado_durante_leitura"):
        recibos.conferir_l0(l0, recibo)


# --- 1.2 recibo C2 e 1.3 recibo operacional ------------------------------------------------


@pytest.fixture(scope="module")
def dois_pacotes(tmp_path_factory):
    """Dois empacotamentos do mesmo L0, em instâncias, diretórios e contextos operacionais distintos."""
    raiz = tmp_path_factory.mktemp("recibos")
    entrada = escrever_l0(raiz / "entrada")
    primeiro = empacotar_fixture(raiz / "a", entrada=entrada)
    segundo = empacotar_fixture(raiz / "b", "outro-nome", entrada=entrada,
                                driver=DriverInstancia(instancia="instancia-b"), operacional={})
    return raiz, entrada, primeiro, segundo


def test_c2_id_e_derivado_do_recibo_e_aceito_pelo_consumidor(dois_pacotes):
    _, _, primeiro, segundo = dois_pacotes
    dados = (primeiro / pacote.RECIBO_C2).read_bytes()
    identificador = recibos.id_c2(dados)
    assert identificador == "c2-" + sha256_bytes(dados) and len(identificador) == 67
    assert entrada_l1._IDENTIFICADOR.fullmatch(identificador)
    assert json.loads((primeiro / "l1.json").read_bytes())["c2"]["id"] == identificador
    # Dois recibos iguais geram o mesmo identificador.
    assert (segundo / pacote.RECIBO_C2).read_bytes() == dados
    assert recibos.id_c2((segundo / pacote.RECIBO_C2).read_bytes()) == identificador


def test_qualquer_campo_alterado_muda_o_c2_id(dois_pacotes):
    dados = (dois_pacotes[2] / pacote.RECIBO_C2).read_bytes()
    recibo = recibos.validar_recibo_c2(dados)
    vistos = {recibos.id_c2(dados)}

    def variantes(valor):
        if isinstance(valor, dict):
            for chave in valor:
                for novo in variantes(valor[chave]):
                    yield {**valor, chave: novo}
        elif isinstance(valor, list):
            yield valor + ["x"]
        elif isinstance(valor, bool):
            yield not valor
        elif isinstance(valor, int):
            yield valor + 1
        else:
            yield valor + "x"

    total = 0
    for alterado in variantes(recibo):
        total += 1
        vistos.add(recibos.id_c2(recibos.serializar_recibo(alterado)))
    assert total >= len(recibo) and len(vistos) == total + 1


def test_recibo_c2_nao_tem_relogio_host_conteiner_nem_caminho(dois_pacotes):
    raiz, entrada, primeiro, _ = dois_pacotes
    dados = (primeiro / pacote.RECIBO_C2).read_bytes()
    recibo = recibos.validar_recibo_c2(dados)
    assert set(recibo) == {
        "schema_version", "l0", "recibo_l0_sha256", "imagem_digest", "servidor", "configuracao_sha256",
        "ultima_transacao", "recovery_required", "estado_acesso", "privilegios_leitor", "consultas_executadas",
        "sondagem_escrita", "verificacoes", "snapshot_id", "manifesto_sha256", "emissor",
    }
    texto = dados.decode()
    proibidos = [OPERACIONAL["host"], OPERACIONAL["operador"], OPERACIONAL["conteiner"], str(raiz), str(entrada[0]),
                 str(primeiro), "2031-05-06", os.uname().nodename, str(os.getpid())]
    assert not [valor for valor in proibidos if valor in texto]
    assert not re.search(r"\d{4}-\d{2}-\d{2}", texto)  # nenhuma data, nem a do retrato


@pytest.mark.parametrize("mudanca, elo, criterio", [
    ({"host": "maquina"}, "c2", "recibo_com_campo_extra"),
    ({"servidor": {"versoes": ["0"], "edicao": "emitido em 2026-11-29T10:00:00Z", "formato_store": "b"}},
     "c2", "recibo_com_relogio"),
    ({"servidor": {"versoes": ["0"], "edicao": "e", "formato_store": "/var/lib/neo4j/data"}},
     "c2", "recibo_com_caminho_absoluto"),
    ({"recovery_required": True}, "store", "recuperacao_necessaria"),
    ({"ultima_transacao": {"antes": 1, "depois": 2}}, "store", "ultima_transacao_divergente"),
    ({"estado_acesso": {"status": "online", "acesso": "read-write"}}, "servidor", "banco_nao_online_read_only"),
    ({"privilegios_leitor": ["ACCESS", "MATCH", "SHOW CONSTRAINT", "WRITE"]}, "servidor", "privilegios_do_leitor"),
    ({"sondagem_escrita": {"instrucao": "sondagem", "resultado": "aceita"}}, "servidor", "sondagem_de_escrita_aceita"),
    ({"consultas_executadas": ["consulta_livre"]}, "c2", "recibo_campo_invalido.consultas_executadas"),
    ({"verificacoes": {f"C{i}": "ok" if i != 7 else "falhou" for i in range(1, 13)}}, "fachada", "verificacao_c1_c12"),
])
def test_recibo_c2_invalido_e_recusado(dois_pacotes, mudanca, elo, criterio):
    recibo = recibos.validar_recibo_c2((dois_pacotes[2] / pacote.RECIBO_C2).read_bytes())
    with recusa(elo, criterio):
        recibos.validar_recibo_c2(recibos.serializar_recibo({**recibo, **mudanca}))


@pytest.mark.parametrize("campo", ["recibo_l0_sha256", "imagem_digest", "configuracao_sha256", "snapshot_id",
                                   "manifesto_sha256", "servidor", "emissor"])
def test_recibo_c2_incompleto_e_recusado(dois_pacotes, campo):
    recibo = recibos.validar_recibo_c2((dois_pacotes[2] / pacote.RECIBO_C2).read_bytes())
    del recibo[campo]
    with recusa("c2", "recibo_incompleto"):
        recibos.validar_recibo_c2(recibos.serializar_recibo(recibo))


def test_recibo_operacional_fica_separado_dos_arquivos_comparados(dois_pacotes):
    raiz, entrada, primeiro, segundo = dois_pacotes
    operacional = recibos.validar_recibo_operacional((primeiro / pacote.RECIBO_OPERACIONAL).read_bytes())
    assert operacional["relogio_utc"] == "2031-05-06T07:08:09Z" and operacional["host"] == OPERACIONAL["host"]
    assert operacional["caminhos"] == {"l0": str(entrada[0]), "recibo_l0": str(entrada[1]), "pacote": str(primeiro)}
    assert pacote.RECIBO_OPERACIONAL not in pacote.ARQUIVOS_COMPARADOS

    def folhas(valor):
        if isinstance(valor, dict):
            for item in valor.values():
                yield from folhas(item)
        elif valor is not None:
            yield str(valor)

    comparados = {nome: (primeiro / nome).read_bytes().decode() for nome in pacote.ARQUIVOS_COMPARADOS}
    for campo in recibos.CAMPOS_FORA_DA_COMPARACAO:  # relógio, host, operador, identificadores, caminhos
        for valor in folhas(operacional[campo]):
            assert not [nome for nome, texto in comparados.items() if valor in texto], campo
    # Contextos operacionais diferentes: recibos operacionais diferentes, arquivos comparados idênticos.
    assert (primeiro / pacote.RECIBO_OPERACIONAL).read_bytes() != (segundo / pacote.RECIBO_OPERACIONAL).read_bytes()
    assert hashes_comparados(primeiro) == hashes_comparados(segundo)


def test_recibo_operacional_tem_esquema_fechado(dois_pacotes):
    operacional = json.loads((dois_pacotes[2] / pacote.RECIBO_OPERACIONAL).read_bytes())
    with recusa("operacional", "recibo_com_campo_extra"):
        recibos.validar_recibo_operacional(recibos.serializar_recibo({**operacional, "snapshot_id": "x"}))
    with recusa("operacional", "recibo_com_credencial"):
        recibos.validar_recibo_operacional(recibos.serializar_recibo({**operacional, "operador": "token=abcd1234"}))


# --- 1.4 verificador de cadeia para terceiros ----------------------------------------------


@pytest.fixture(scope="module")
def assinado(tmp_path_factory, dois_pacotes):
    raiz = tmp_path_factory.mktemp("cadeia")
    _, entrada, primeiro, segundo = dois_pacotes
    publico = raiz / "emissor.asc"
    with chaveiro(publico, subchave=True) as (home, fingerprint):
        fontes = fontes_do_fingerprint(raiz / "fontes", fingerprint)
        origem = raiz / "pacote"
        shutil.copytree(primeiro, origem)
        base = emissor.base_d11_derivada((origem / "normas.jsonl").read_bytes())[1]
        assinatura.assinar(origem, reempacotamento=segundo, gnupg_home=home, chave_local=fingerprint,
                           chave_publica=publico, fontes_fingerprint=fontes, base_sha256=base,
                           confirmar=lambda atestado: True)
        yield {"pacote": origem, "publico": publico, "fontes": fontes, "home": home, "fingerprint": fingerprint,
               "l0": entrada[0], "raiz": raiz}


@pytest.fixture
def copia(assinado, tmp_path):
    destino = tmp_path / "pacote"
    shutil.copytree(assinado["pacote"], destino)
    return destino


def _verificar(assinado, caminho, **mudancas):
    argumentos = {"chave_publica": assinado["publico"], "fontes_fingerprint": assinado["fontes"], **mudancas}
    return verificador.verificar_cadeia(caminho, **argumentos)


def _reescrever(caminho: Path, mudar) -> None:
    objeto = json.loads(caminho.read_bytes())
    mudar(objeto)
    caminho.write_bytes(serializar_json(objeto))


def test_cadeia_integra_e_recomputada_sem_acesso_a_l0(assinado, copia):
    relatorio = _verificar(assinado, copia)
    envelope = json.loads((copia / "l1.json").read_bytes())
    recibo_c2 = (copia / pacote.RECIBO_C2).read_bytes()
    assert relatorio["bytes_de_l0_conferidos"] is False
    assert relatorio["c2_id"] == envelope["c2"]["id"] == "c2-" + sha256_bytes(recibo_c2)
    assert json.loads(recibo_c2)["recibo_l0_sha256"] == sha256_bytes((copia / pacote.RECIBO_L0).read_bytes())
    assert relatorio["l0"]["sha256"] == sha256_bytes(BYTES_L0)
    assert relatorio["fingerprint_primario"] == assinado["fingerprint"] != relatorio["fingerprint_assinante"]
    # Quem tem o artefato também confere os bytes.
    assert _verificar(assinado, copia, l0=assinado["l0"])["bytes_de_l0_conferidos"] is True


def test_elo_assinatura_trocado(assinado, copia, tmp_path):
    with chaveiro(tmp_path / "outro.asc", nome="Outro Emissor <outro@example.invalid>") as (home, outro):
        reassinar(copia, home, outro)
        with recusa("assinatura"):  # a chave registrada não fez esta assinatura
            _verificar(assinado, copia)
        with recusa("assinatura", "emissor_nao_confiavel"):  # nem com a chave pública do outro emissor
            _verificar(assinado, copia, chave_publica=tmp_path / "outro.asc")
    (copia / "l1.json.sig").unlink()
    with recusa("assinatura", "assinatura_ou_envelope_ausente"):
        _verificar(assinado, copia)


def test_elo_envelope_trocado(assinado, copia):
    _reescrever(copia / "l1.json", lambda m: m["l0"].update(id="l0-outro"))
    with recusa("assinatura", "assinatura_invalida"):
        _verificar(assinado, copia)
    # Mesmo reassinado pelo emissor, um envelope que aponta para outro L0 não fecha com o recibo C2.
    outro = sha256_bytes(b"outro dump")
    _reescrever(copia / "l1.json", lambda m: (m["l0"].update(sha256=outro), m["c2"].update(l0_sha256=outro)))
    reassinar(copia, assinado["home"], assinado["fingerprint"])
    with recusa("c2", "l0_divergente_do_envelope"):
        _verificar(assinado, copia)


def test_elo_recibo_c2_trocado(assinado, copia):
    # Outro recibo C2, válido em si, no lugar do original.
    _reescrever(copia / pacote.RECIBO_C2, lambda r: r.update(configuracao_sha256="ee" * 32))
    recibos.validar_recibo_c2((copia / pacote.RECIBO_C2).read_bytes())
    with recusa("l1", "c2_id_divergente_do_recibo"):
        _verificar(assinado, copia)
    (copia / pacote.RECIBO_C2).unlink()
    with recusa("c2", "arquivo_ausente"):
        _verificar(assinado, copia)


def test_elo_recibo_l0_trocado(assinado, copia):
    # Outro recibo L0, válido em si e com o mesmo l0.sha256, mas com outra declaração do executor.
    _reescrever(copia / pacote.RECIBO_L0, lambda r: r.update(estado_origem="online"))
    recibos.validar_recibo_l0((copia / pacote.RECIBO_L0).read_bytes())
    with recusa("c2", "recibo_l0_divergente"):
        _verificar(assinado, copia)


def test_elo_recibo_l0_trocado_junto_com_o_recibo_c2(assinado, copia):
    # Trocar os dois recibos de forma coerente entre si ainda quebra o c2.id assinado.
    _reescrever(copia / pacote.RECIBO_L0, lambda r: r.update(executor="outro executor"))
    novo = sha256_bytes((copia / pacote.RECIBO_L0).read_bytes())
    _reescrever(copia / pacote.RECIBO_C2, lambda r: r.update(recibo_l0_sha256=novo))
    with recusa("l1", "c2_id_divergente_do_recibo"):
        _verificar(assinado, copia)


def test_elo_sha256_de_l0_trocado(assinado, copia, tmp_path):
    outro = tmp_path / "outro.dump"
    outro.write_bytes(BYTES_L0[:-1] + b"X")
    with recusa("l0", "sha256_divergente"):
        _verificar(assinado, copia, l0=outro)


def test_elo_manifesto_e_dados_trocados(assinado, copia):
    original = (copia / "normas.jsonl").read_bytes()
    (copia / "normas.jsonl").write_bytes(original.replace(b"a", b"b", 1))
    with recusa("l1", "arquivo_divergente_do_manifesto") as info:
        _verificar(assinado, copia)
    assert info.value.arquivos == ("normas.jsonl",)
    (copia / "normas.jsonl").write_bytes(original)
    _reescrever(copia / "manifest.json", lambda m: m.update(data_utc="2026-11-29T00:00:00Z"))
    with recusa("l1", "manifesto_divergente_do_envelope"):
        _verificar(assinado, copia)


def test_instante_e_versao_coerentes_entre_os_elos(assinado, copia):
    elos = pacote.conferir_elos(copia)
    assert elos.manifesto["data_utc"] == elos.recibo_l0["instante_retrato_utc"]["valor"]
    servidor = elos.manifesto["origem"]["versao_servidor"]
    assert (servidor["versoes"], servidor["edicao"]) == (elos.recibo_c2["servidor"]["versoes"],
                                                         elos.recibo_c2["servidor"]["edicao"])
    assert elos.recibo_c2["snapshot_id"] == elos.manifesto["snapshot_id"] == elos.envelope["c2"]["snapshot_id"]
    assert elos.recibo_c2["manifesto_sha256"] == sha256_bytes((copia / "manifest.json").read_bytes())


def test_fingerprint_exige_duas_fontes_distintas_que_concordem(assinado, copia, tmp_path):
    a, b = assinado["fontes"]
    assert verificador.fingerprint_por_duas_fontes([a, b]) == assinado["fingerprint"]
    agrupado = tmp_path / "agrupado.txt"  # como o gpg exibe: grupos de quatro, minúsculas toleradas
    agrupado.write_text(" ".join(re.findall("....", assinado["fingerprint"].lower())) + "\n")
    assert verificador.fingerprint_por_duas_fontes([a, agrupado]) == assinado["fingerprint"]
    link = tmp_path / "link.txt"
    link.symlink_to(a)
    divergente = fontes_do_fingerprint(tmp_path / "div", assinado["fingerprint"], segunda="A" * 40)
    invalido = fontes_do_fingerprint(tmp_path / "inv", "nao e um fingerprint")
    for fontes, criterio in [
        ([a], "fingerprint_exige_duas_fontes"),
        ([a, b, agrupado], "fingerprint_exige_duas_fontes"),
        (a, "fingerprint_exige_duas_fontes"),
        ([a, a], "fontes_do_fingerprint_nao_independentes"),
        ([a, link], "fontes_do_fingerprint_nao_independentes"),
        (divergente, "fingerprint_divergente_entre_fontes"),
        (invalido, "fingerprint_invalido"),
        ([a, tmp_path / "ausente.txt"], "fonte_do_fingerprint_ilegivel"),
    ]:
        with recusa("emissor", criterio):
            _verificar(assinado, copia, fontes_fingerprint=fontes)
