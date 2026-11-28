import io
import json
import tarfile

import pytest

from src.normative_cluster import backup_rq1, stage1
from src.normative_cluster.acesso import AMBIENTE_COPIA_OFFLINE, HOST_COPIA_OFFLINE, AcessoLeitura
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.entrada_exploratoria import ENVELOPE, ler_exploratorio, selar_retrato
from src.normative_cluster.entrada_l1 import ler_l1
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from src.normative_cluster.validacao_retrato import LeituraLocalRecusada


@pytest.mark.parametrize("desvio", [None, "link", "travessia", "duplicata"])
def test_copia_seletiva(tmp_path, monkeypatch, desvio):
    monkeypatch.setattr(backup_rq1, "LIMITE_BYTES", 1024)
    backup = tmp_path / "fixture.tar.gz"
    raiz = backup_rq1.RAIZ_TAR
    store = f"{raiz}/data/databases/neo4j/store"

    def membro(tar, nome, tipo=tarfile.REGTYPE):
        meta = tarfile.TarInfo(nome)
        meta.type = tipo
        if tipo == tarfile.REGTYPE:
            meta.size = 3
            tar.addfile(meta, io.BytesIO(b"abc"))
        else:
            meta.linkname = "../fora"
            tar.addfile(meta)

    with tarfile.open(backup, "w:gz") as tar:
        membro(tar, store)
        membro(tar, f"{raiz}/data/transactions/neo4j/log")
        membro(tar, f"{raiz}/data/databases/system/auth")
        membro(tar, f"{raiz}/conf/neo4j.conf")
        if desvio == "link":
            membro(tar, f"{raiz}/data/databases/neo4j/link", tarfile.SYMTYPE)
        elif desvio == "travessia":
            membro(tar, f"{raiz}/data/databases/neo4j/../../fora")
        elif desvio == "duplicata":
            membro(tar, store)
    destino = tmp_path / "store-local"
    with pytest.raises(ValueError, match="SHA-256"):
        backup_rq1.preparar(backup, destino)
    monkeypatch.setattr(backup_rq1, "BACKUP_SHA256", sha256_bytes(backup.read_bytes()))
    if desvio:
        with pytest.raises(ValueError, match="membro|caminho"):
            backup_rq1.preparar(backup, destino)
        assert not destino.exists()
        return

    digest = backup_rq1.preparar(backup, destino)
    backup_rq1.verificar_copia(destino, digest)
    assert {p.name for p in destino.rglob("*") if p.is_file()} == {"store", "log", backup_rq1.RECIBO_STORE}
    (destino / "data/databases/neo4j/store").write_bytes(b"xyz")
    with pytest.raises(ValueError, match="hash ou tamanho"):
        backup_rq1.verificar_copia(destino, digest)


@pytest.fixture
def pacote(tmp_path):
    acesso = AcessoLeitura(FakeDriver(gerar_grafo_sintetico()), "sintetico",
                          host=HOST_COPIA_OFFLINE, ambiente=AMBIENTE_COPIA_OFFLINE)
    retrato = exportar_retrato(acesso, tmp_path / "entrada", "exploratorio-rq1", versoes={})
    return retrato, selar_retrato(retrato, "1" * 64)


def test_perfil_exploratorio_reensaio_e_recusa_d3(pacote, tmp_path):
    entrada, digest = pacote
    args = dict(envelope_sha256=digest)
    a = stage1.executar_exploratorio(entrada, tmp_path / "saida", "a", **args)
    b = stage1.executar_exploratorio(entrada, tmp_path / "saida", "b", **args)
    assert a.name == "exploratorio-rq1-a"
    hashes = stage1.comparar_reensaios(a, b)
    assert set(hashes) - {"manifest.json"} == {"exploratorio-rq1-" + p for p in stage1.PRODUTOS}
    base = json.loads((a / "exploratorio-rq1-universos.json").read_bytes())
    assert "base_numerica_referencia_n" not in base
    assert base["base_d11_derivada"]["n"] == len(base["base_numerica"])
    assert base["base_d11_derivada"]["sha256"] == sha256_bytes(serializar_json(base["base_numerica"]))
    proveniencia = json.loads((a / "manifest.json").read_bytes())["proveniencia"]
    assert proveniencia["backup_sha256"] == backup_rq1.BACKUP_SHA256
    assert proveniencia["atestacao_d3"] is False
    assert "Ensaio exploratório independente de D3" in (a / "exploratorio-rq1-relatorio.md").read_text()
    with pytest.raises(LeituraLocalRecusada, match="assinatura_ausente"):
        ler_l1(entrada, chave_publica=tmp_path / "chave", fingerprint="A" * 40, base_sha256="1" * 64, perfil="d3")


@pytest.mark.parametrize("alteracao,erro", [("backup_sha256", "proveniencia_backup"),
                                             ("base_d11", "base_d11_derivada"),
                                             ("payload", "hash_normas.jsonl")])
def test_integridade_antes_da_analise(pacote, alteracao, erro):
    entrada, digest = pacote
    if alteracao == "payload":
        normas = entrada / "normas.jsonl"
        normas.write_bytes(normas.read_bytes() + b"x")
    else:
        envelope = entrada / ENVELOPE
        objeto = json.loads(envelope.read_bytes())
        objeto[alteracao] = "0" * 64
        envelope.write_bytes(serializar_json(objeto))
        with pytest.raises(LeituraLocalRecusada, match="hash_envelope"):
            ler_exploratorio(entrada, digest)
        digest = sha256_bytes(envelope.read_bytes())
    with pytest.raises(LeituraLocalRecusada, match=erro):
        ler_exploratorio(entrada, digest)


def test_metadados_offline_fora_da_transacao_de_dados(tmp_path):
    driver = FakeDriver(gerar_grafo_sintetico())
    acesso = AcessoLeitura(driver, "sintetico", host=HOST_COPIA_OFFLINE, ambiente=AMBIENTE_COPIA_OFFLINE)
    meta = {"bancos": [], "privilegios": [{"command": "GRANT ACCESS ON DATABASE neo4j TO reader"}], "versao": []}
    retrato = exportar_retrato(acesso, tmp_path / "entrada", "exploratorio-rq1", versoes={}, metadados_offline=meta)
    manifesto = json.loads((retrato / "manifest.json").read_bytes())
    assert manifesto["acesso"]["transacoes_de_leitura"] == 2
    assert driver.consultas[0] == "usuario_corrente"
    assert {"bancos", "privilegios_papel_leitor", "versao_servidor"}.isdisjoint(driver.consultas)
    assert "data_utc" not in manifesto
    entrada = ler_exploratorio(retrato, selar_retrato(retrato, "1" * 64))
    assert entrada.base_numerica
