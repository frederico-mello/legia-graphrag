"""Cadeia D3, grupo 2: determinismo da exportação, emissor, envelope, perfis e comparador (2.1-2.3, 2.6, 2.7)."""

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import subprocess
import sys

import pytest

from src.normative_cluster import entrada_l1
from src.normative_cluster.acesso import CONSULTAS, CONSULTAS_OFFLINE, AcessoLeitura
from src.normative_cluster.cadeia_d3 import emissor, pacote
from src.normative_cluster.cadeia_d3.comparador import comparar_empacotamentos, hashes_comparados
from src.normative_cluster.diretorio import serializar_json
from src.normative_cluster.exportacao import exportar_retrato
from tests.cadeia_d3_fixtures import (
    INSTANTE_RETRATO, DriverInstancia, empacotar_fixture, escrever_l0, grafo_d3, recusa,
)

REPO = Path(__file__).resolve().parents[1]


def _exportar(raiz: Path, nome: str, *, instancia: str, hora: int, ambiente="origem", **acesso_kw) -> Path:
    acesso = AcessoLeitura(DriverInstancia(instancia=instancia), "neo4j", host="servidor.invalid",
                           ambiente=ambiente, **acesso_kw)
    return exportar_retrato(acesso, raiz / nome, "retrato", versoes={},
                            agora=datetime(2026, 11, 29, hora, tzinfo=timezone.utc))


def _diferencas(a, b, prefixo=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for chave in sorted(set(a) | set(b))
                for d in _diferencas(a.get(chave), b.get(chave), f"{prefixo}/{chave}")]
    return [] if a == b else [prefixo]


def _manifesto(retrato: Path) -> dict:
    return json.loads((retrato / "manifest.json").read_bytes())


# --- 2.1 análise da decisão 5, reproduzida ------------------------------------------------


def test_caminho_origem_atual_nao_e_reprodutivel_pelos_motivos_da_decisao_5(tmp_path):
    """Mesmo grafo, duas exportações pelo caminho `origem` de hoje: o que varia, e por quê."""
    a = _exportar(tmp_path, "a", instancia="instancia-a", hora=1)
    b = _exportar(tmp_path, "b", instancia="instancia-b", hora=2)
    assert _diferencas(_manifesto(a), _manifesto(b)) == [
        "/arquivos/relacoes_tema.jsonl/sha256", "/data_utc", "/snapshot_id"]
    assert (a / "relacoes_tema.jsonl").read_bytes() != (b / "relacoes_tema.jsonl").read_bytes()
    for igual in ("normas.jsonl", "relacoes_normativas.jsonl"):
        assert (a / igual).read_bytes() == (b / igual).read_bytes()

    # Motivo 1: `data_utc` é o relógio da exportação. Mesma instância, outra hora: só ele muda.
    c = _exportar(tmp_path, "c", instancia="instancia-a", hora=2)
    assert _diferencas(_manifesto(a), _manifesto(c)) == ["/data_utc"]
    # Motivo 2: `elementId(b)` depende da instância e entra no conteúdo; o `snapshot_id` vai junto.
    d = _exportar(tmp_path, "d", instancia="instancia-b", hora=1)
    assert _diferencas(_manifesto(a), _manifesto(d)) == ["/arquivos/relacoes_tema.jsonl/sha256", "/snapshot_id"]
    assert "elementId(b)" in CONSULTAS["extrair_relacoes_tema"]
    assert "elementId(b)" not in CONSULTAS_OFFLINE["extrair_relacoes_tema"]


def test_caminho_copia_offline_e_reprodutivel_mas_e_o_que_o_perfil_d3_recusa(tmp_path):
    from src.normative_cluster.acesso import AMBIENTE_COPIA_OFFLINE, HOST_COPIA_OFFLINE

    def offline(nome, instancia, hora):
        acesso = AcessoLeitura(DriverInstancia(instancia=instancia), "neo4j", host=HOST_COPIA_OFFLINE,
                               ambiente=AMBIENTE_COPIA_OFFLINE)
        return exportar_retrato(acesso, tmp_path / nome, "retrato", versoes={},
                                agora=datetime(2026, 11, 29, hora, tzinfo=timezone.utc))

    a, b = offline("a", "instancia-a", 1), offline("b", "instancia-b", 2)
    assert (a / "manifest.json").read_bytes() == (b / "manifest.json").read_bytes()
    assert "data_utc" not in _manifesto(a)
    assert _manifesto(a)["ambiente"] not in entrada_l1._AMBIENTES.values()


# --- 2.2 caminho de emissão D3 ------------------------------------------------------------


def test_consultas_deterministicas_com_ambiente_origem_reproduzem_o_manifesto(tmp_path):
    """O ramo `d3` da decisão 5, exercitado abaixo do emissor (que recusa `d3` sobre dado sintético)."""
    a = _exportar(tmp_path, "a", instancia="instancia-a", hora=3, consultas_deterministicas=True)
    b = _exportar(tmp_path, "b", instancia="instancia-b", hora=3, consultas_deterministicas=True)
    assert (a / "manifest.json").read_bytes() == (b / "manifest.json").read_bytes()
    assert _manifesto(a)["ambiente"] == entrada_l1._AMBIENTES["d3"] == "origem"
    assert all(":" not in json.loads(linha)["id_destino_no"]
               for linha in (a / "relacoes_tema.jsonl").read_bytes().splitlines())


def test_padrao_de_acesso_leitura_nao_muda(tmp_path):
    assert AcessoLeitura(DriverInstancia(), "neo4j", host="h", ambiente="origem").consultas_deterministicas is False
    with pytest.raises(ValueError):
        AcessoLeitura(DriverInstancia(), "neo4j", host="h", ambiente="origem", consultas_deterministicas=1)
    retrato = _exportar(tmp_path, "a", instancia="instancia-a", hora=1)
    assert all(json.loads(linha)["id_destino_no"].startswith("4:instancia-a:")
               for linha in (retrato / "relacoes_tema.jsonl").read_bytes().splitlines())


def test_emissao_usa_instante_do_recibo_l0_host_logico_e_ambiente_do_perfil(tmp_path):
    antes = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    emitido = empacotar_fixture(tmp_path, operacional={})  # relógio real no recibo operacional
    manifesto = _manifesto(emitido)
    assert manifesto["data_utc"] == INSTANTE_RETRATO and antes not in manifesto["data_utc"]
    assert manifesto["origem"]["host"] == emissor.HOST_LOGICO_D3
    assert manifesto["origem"]["database"] == "neo4j"
    assert manifesto["ambiente"] == entrada_l1._AMBIENTES["fixture"] == "sintetico"
    assert manifesto["acesso"]["transacoes_de_leitura"] == 1 and manifesto["acesso"]["sessoes"] == 1
    assert sorted(p.name for p in emitido.iterdir()) == sorted(
        [*pacote.ARQUIVOS_COMPARADOS, pacote.RECIBO_L0, pacote.RECIBO_OPERACIONAL])
    assert not (emitido / "l1.json.sig").exists()  # a emissão não assina
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []  # nada temporário sobra
    assert all(oct(p.stat().st_mode & 0o777) == "0o600" for p in emitido.iterdir())


# --- 2.3 envelope -------------------------------------------------------------------------


def test_envelope_tem_exatamente_as_chaves_que_ler_l1_aceita(tmp_path):
    emitido = empacotar_fixture(tmp_path)
    dados = (emitido / "l1.json").read_bytes()
    envelope = json.loads(dados)
    assert set(envelope) == {"schema_version", "perfil", "l0", "c2", "manifesto_retrato"} == pacote.CHAVES_ENVELOPE
    assert dados == serializar_json(envelope) and len(dados) <= 64 * 1024
    entrada_l1._proveniencia_l0_c2(envelope)  # o consumidor aceita os blocos l0 e c2 como emitidos
    assert envelope["c2"]["modo"] == "efemero_ro" and envelope["c2"]["l0_sha256"] == envelope["l0"]["sha256"]
    assert envelope["c2"]["snapshot_id"] == _manifesto(emitido)["snapshot_id"]
    assert envelope["manifesto_retrato"]["bytes"] == (emitido / "manifest.json").stat().st_size
    # Os mesmos conjuntos fechados do consumidor: chave a mais em l0 ou c2 reprova nos dois lados.
    for bloco in ("l0", "c2"):
        extra = {**envelope, bloco: {**envelope[bloco], "extra": "x"}}
        with pytest.raises(entrada_l1.LeituraLocalRecusada):
            entrada_l1._proveniencia_l0_c2(extra)
        with recusa("l1", f"envelope_{bloco}"):
            pacote.validar_envelope(serializar_json(extra))


def test_envelope_com_chave_extra_ou_acima_de_64_kib_e_recusado(tmp_path):
    dados = (empacotar_fixture(tmp_path) / "l1.json").read_bytes()
    envelope = json.loads(dados)
    assert pacote.validar_envelope(dados) == envelope
    with recusa("l1", "envelope_chaves"):  # o consumidor não fecha o topo; o emissor fecha
        pacote.validar_envelope(serializar_json({**envelope, "recibo_c2": "x"}))
    with recusa("l1", "envelope_chaves"):
        pacote.validar_envelope(serializar_json({k: v for k, v in envelope.items() if k != "perfil"}))
    with recusa("l1", "envelope_manifesto_retrato"):
        pacote.validar_envelope(serializar_json(
            {**envelope, "manifesto_retrato": {**envelope["manifesto_retrato"], "caminho": "x"}}))
    with recusa("l1", "envelope_tamanho"):
        pacote.validar_envelope(dados + b" " * (64 * 1024))
    with recusa("l1", "envelope_nao_canonico"):
        pacote.validar_envelope(json.dumps(envelope).encode())
    with recusa("l1", "envelope_c2"):  # c2.id precisa ter a forma derivada do recibo
        pacote.validar_envelope(serializar_json({**envelope, "c2": {**envelope["c2"], "id": "c2-fixture-rq1"}}))


# --- 2.6 perfil cruzado e base D11 --------------------------------------------------------


def _nada_emitido(pasta: Path, driver: DriverInstancia | None = None) -> None:
    assert not (pasta / "pacote").exists()
    assert not list(pasta.rglob("*.sig")) and not list(pasta.rglob("l1.json"))
    if driver is not None:
        assert driver.sessoes == []  # recusado antes de qualquer sessão


def test_perfil_d3_pedido_sobre_dado_sintetico_e_recusado(tmp_path):
    driver = DriverInstancia()
    with recusa("l1", "perfil_incompativel_com_a_classe_do_dado"):  # recibo L0 declara dado sintético
        empacotar_fixture(tmp_path, perfil="d3", driver=driver)
    _nada_emitido(tmp_path, driver)
    # Mesmo com um recibo que se declare real, a fonte sintética não emite `d3`.
    real = escrever_l0(tmp_path / "real", classe_dado="origem")
    with recusa("l1", "perfil_incompativel_com_a_fonte"):
        empacotar_fixture(tmp_path, perfil="d3", entrada=real, driver=driver)
    _nada_emitido(tmp_path, driver)


def test_perfil_fixture_pedido_sobre_entrada_marcada_como_real_e_recusado(tmp_path):
    driver = DriverInstancia()
    real = escrever_l0(tmp_path / "real", classe_dado="origem")
    with recusa("l1", "perfil_incompativel_com_a_classe_do_dado"):
        empacotar_fixture(tmp_path, perfil="fixture", entrada=real, driver=driver)
    _nada_emitido(tmp_path, driver)
    with recusa("l1", "perfil_incompativel_com_a_fonte"):  # `fixture` só sai de fonte sintética
        empacotar_fixture(tmp_path, perfil="fixture", driver=object())
    with recusa("l1", "perfil_invalido"):
        empacotar_fixture(tmp_path, perfil="exploratorio", driver=driver)
    _nada_emitido(tmp_path, driver)


def test_base_d11_derivada_diferente_da_esperada_recusa_antes_de_assinar(tmp_path):
    with recusa("l1", "base_d11_divergente_da_esperada"):
        empacotar_fixture(tmp_path, base_sha256_esperada="0" * 64)
    _nada_emitido(tmp_path)
    emitido = empacotar_fixture(tmp_path, "referencia")
    quantidade, base = emissor.base_d11_derivada((emitido / "normas.jsonl").read_bytes())
    aceito = empacotar_fixture(tmp_path, base_sha256_esperada=base)
    operacional = json.loads((aceito / pacote.RECIBO_OPERACIONAL).read_bytes())
    assert operacional["base_d11"] == {"quantidade": quantidade, "sha256": base}
    assert base not in (aceito / "l1.json").read_text()  # a referência D11 continua externa ao pacote


# --- 2.7 comparador de dois empacotamentos ------------------------------------------------

_PROCESSO = """
import sys
from pathlib import Path
from tests.cadeia_d3_fixtures import DriverInstancia, empacotar_fixture
pasta, l0, recibo, instancia = sys.argv[1:5]
empacotar_fixture(Path(pasta), entrada=(Path(l0), Path(recibo)), driver=DriverInstancia(instancia=instancia),
                  operacional={})
"""


def test_dois_processos_em_diretorios_distintos_produzem_hashes_identicos(tmp_path):
    l0, recibo = escrever_l0(tmp_path / "entrada")
    ambiente = {**os.environ, "PYTHONPATH": os.pathsep.join([str(REPO), str(REPO / "src")])}
    for nome, instancia in (("primeiro", "instancia-a"), ("segundo", "instancia-b")):
        subprocess.run([sys.executable, "-c", _PROCESSO, str(tmp_path / nome), str(l0), str(recibo), instancia],
                       check=True, cwd=tmp_path, env=ambiente, timeout=120)
    a, b = tmp_path / "primeiro" / "pacote", tmp_path / "segundo" / "pacote"
    comuns = comparar_empacotamentos(a, b)
    assert set(comuns) == set(pacote.ARQUIVOS_COMPARADOS) == {
        "l1.json", "manifest.json", "normas.jsonl", "relacoes_normativas.jsonl", "relacoes_tema.jsonl",
        "recibo-c2.json"}
    assert comuns == hashes_comparados(a) == hashes_comparados(b)
    # Fora da comparação, por contrato: o recibo operacional (processo, relógio e caminhos diferem).
    assert (a / pacote.RECIBO_OPERACIONAL).read_bytes() != (b / pacote.RECIBO_OPERACIONAL).read_bytes()


def test_divergencia_deliberada_entre_empacotamentos_e_falha_de_aceite(tmp_path):
    entrada = escrever_l0(tmp_path / "entrada")
    a = empacotar_fixture(tmp_path / "a", entrada=entrada)
    grafo = grafo_d3()
    outro = replace(grafo, relacoes_tema=grafo.relacoes_tema[:1])
    b = empacotar_fixture(tmp_path / "b", entrada=entrada, driver=DriverInstancia(outro))
    with recusa("reprodutibilidade", "divergencia_entre_empacotamentos") as info:
        comparar_empacotamentos(a, b)
    assert set(info.value.arquivos) == {"l1.json", "manifest.json", "relacoes_tema.jsonl", "recibo-c2.json"}
    with recusa("reprodutibilidade", "empacotamentos_no_mesmo_diretorio"):
        comparar_empacotamentos(a, a)
    (b / "recibo-c2.json").unlink()
    with recusa("reprodutibilidade", "arquivo_ausente"):
        comparar_empacotamentos(a, b)
