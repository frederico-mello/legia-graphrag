"""Cadeia D3, grupo 2: etapa de assinatura e autoverificação pelo consumidor (2.4 e 2.5).

Todas as chaves são efêmeras, geradas em diretório temporário próprio e descartadas ao final.
Também cobre as linhas "Assinatura" e "Autoverificação" da tabela de recusas (decisão 7).
"""

from dataclasses import replace
from pathlib import Path
import shutil
import subprocess

import pytest

from src.normative_cluster.cadeia_d3 import assinatura, emissor, pacote, recibos
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.entrada_l1 import ler_l1
from tests.cadeia_d3_fixtures import (
    DriverInstancia, chaveiro, empacotar_fixture, escrever_l0, fontes_do_fingerprint, grafo_d3, recusa,
)
from tests.stage1_l1_fixtures import gpg


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """Dois empacotamentos do mesmo L0 e três emissores descartáveis (primária, subchave e um estranho)."""
    raiz = tmp_path_factory.mktemp("assinatura")
    entrada = escrever_l0(raiz / "entrada")
    primeiro = empacotar_fixture(raiz / "a", entrada=entrada)
    segundo = empacotar_fixture(raiz / "b", entrada=entrada, driver=DriverInstancia(instancia="instancia-b"))
    d11 = emissor.base_d11_derivada((primeiro / "normas.jsonl").read_bytes())[1]
    with chaveiro(raiz / "primaria.asc", nome="Emissor Primaria <p@example.invalid>") as (home_p, fp_p), \
            chaveiro(raiz / "subchave.asc", subchave=True, nome="Emissor Subchave <s@example.invalid>") as (home_s, fp_s):
        # Uma segunda chave, não registrada, dentro do chaveiro do emissor com subchave.
        gpg(home_s, "--pinentry-mode", "loopback", "--passphrase", "", "--quick-generate-key",
            "Estranho <e@example.invalid>", "ed25519", "sign", "0")
        estranho = next(linha.split(":")[9] for linha in gpg(
            home_s, "--with-colons", "--fingerprint", "Estranho <e@example.invalid>").decode().splitlines()
            if linha.startswith("fpr:"))
        yield {
            "raiz": raiz, "entrada": entrada, "primeiro": primeiro, "segundo": segundo, "d11": d11,
            "primaria": (home_p, fp_p, raiz / "primaria.asc", fontes_do_fingerprint(raiz / "fp-p", fp_p)),
            "subchave": (home_s, fp_s, raiz / "subchave.asc", fontes_do_fingerprint(raiz / "fp-s", fp_s)),
            "estranho": estranho,
        }


@pytest.fixture
def alvo(base, tmp_path):
    destino = tmp_path / "pacote"
    shutil.copytree(base["primeiro"], destino)
    return destino


def _assinar(base, alvo, emissor_="subchave", **mudancas):
    home, fingerprint, publico, fontes = base[emissor_]
    argumentos = dict(reempacotamento=base["segundo"], gnupg_home=home, chave_local=fingerprint,
                      chave_publica=publico, fontes_fingerprint=fontes, base_sha256=base["d11"],
                      confirmar=lambda atestado: True)
    argumentos.update(mudancas)
    return assinatura.assinar(alvo, **argumentos)


def _sem_assinatura(alvo: Path) -> None:
    assert not (alvo / "l1.json.sig").exists() and not list(alvo.parent.rglob("*.sig"))


# --- 2.4 etapa de assinatura --------------------------------------------------------------


def test_assinatura_com_chave_primaria_e_aceita_pelo_consumidor(base, alvo):
    home, fingerprint, publico, _ = base["primaria"]
    resultado = _assinar(base, alvo, "primaria")
    assert resultado["fingerprint_primario"] == resultado["fingerprint_assinante"] == fingerprint
    entrada = ler_l1(alvo, chave_publica=publico, fingerprint=fingerprint, base_sha256=base["d11"], perfil="fixture")
    assert entrada.proveniencia["assinatura_sha256"] == resultado["assinatura_sha256"]
    assert (alvo / "l1.json.sig").stat().st_size <= 64 * 1024


def test_assinatura_por_subchave_e_aceita_porque_a_primaria_e_a_registrada(base, alvo):
    _, fingerprint, _, _ = base["subchave"]
    resultado = _assinar(base, alvo)
    assert resultado["fingerprint_primario"] == fingerprint != resultado["fingerprint_assinante"]


def test_chave_com_fingerprint_primario_nao_registrado_nao_assina(base, alvo):
    with recusa("assinatura", "chave_com_fingerprint_primario_nao_registrado"):
        _assinar(base, alvo, chave_local=base["estranho"])
    _sem_assinatura(alvo)
    with recusa("assinatura", "chave_local_indisponivel"):
        _assinar(base, alvo, chave_local="0" * 40)
    _sem_assinatura(alvo)


def test_exibe_o_que_sera_atestado_e_nao_assina_sem_confirmacao(base, alvo):
    exibido = []
    with recusa("assinatura", "atestado_nao_confirmado"):
        _assinar(base, alvo, confirmar=lambda atestado: exibido.append(atestado))  # devolve None, não True
    _sem_assinatura(alvo)
    elos = pacote.conferir_elos(alvo)
    (atestado,) = exibido
    assert atestado["l0_id"] == elos.envelope["l0"]["id"] and atestado["l0_sha256"] == elos.envelope["l0"]["sha256"]
    assert atestado["snapshot_id"] == elos.manifesto["snapshot_id"]
    assert atestado["contagens"] == elos.manifesto["contagens"] and atestado["contagens"]["nos_norma"] == 2
    assert atestado["recibo_l0_sha256"] == sha256_bytes((alvo / pacote.RECIBO_L0).read_bytes())


def test_assinatura_em_modo_texto_e_descartada(base, alvo):
    def modo_texto(home, chave, envelope, saida):
        gpg(home, "--textmode", "--local-user", chave, "--detach-sign", "--output", str(saida), str(envelope))

    with recusa("autoverificacao", "assinatura_deve_ser_binaria"):
        _assinar(base, alvo, assinador=modo_texto)
    _sem_assinatura(alvo)


def test_assinatura_dupla_e_descartada_e_pacote_ja_assinado_nao_e_reassinado(base, alvo):
    def dupla(home, chave, envelope, saida):
        gpg(home, "--local-user", chave, "--local-user", base["estranho"], "--detach-sign",
            "--output", str(saida), str(envelope))

    with recusa("autoverificacao", "assinatura_invalida"):
        _assinar(base, alvo, assinador=dupla)
    _sem_assinatura(alvo)
    # Uma assinatura por L1: o pacote assinado não recebe outra, e a primeira fica intacta.
    _assinar(base, alvo)
    original = (alvo / "l1.json.sig").read_bytes()
    with recusa("assinatura", "pacote_ja_assinado"):
        _assinar(base, alvo)
    assert (alvo / "l1.json.sig").read_bytes() == original


def test_assinatura_nao_destacada_ou_que_falha_e_descartada(base, alvo):
    def embutida(home, chave, envelope, saida):
        gpg(home, "--local-user", chave, "--sign", "--output", str(saida), str(envelope))

    with recusa("autoverificacao"):
        _assinar(base, alvo, assinador=embutida)
    _sem_assinatura(alvo)

    def falha(home, chave, envelope, saida):
        raise subprocess.CalledProcessError(2, "gpg")

    with recusa("assinatura", "falha_ao_assinar"):
        _assinar(base, alvo, assinador=falha)
    _sem_assinatura(alvo)


@pytest.mark.parametrize("arquivo", ["normas.jsonl", "manifest.json", "l1.json", "recibo-c2.json", "recibo-l0.json"])
def test_pacote_alterado_entre_a_conferencia_e_a_assinatura_nao_e_assinado(base, alvo, arquivo):
    def alterar(atestado):
        with open(alvo / arquivo, "ab") as destino:
            destino.write(b" ")
        return True

    with recusa("assinatura", "pacote_alterado_entre_conferencia_e_assinatura"):
        _assinar(base, alvo, confirmar=alterar)
    _sem_assinatura(alvo)


def test_fingerprint_registrado_precisa_vir_de_duas_fontes_que_concordem(base, alvo, tmp_path):
    _, fingerprint, _, fontes = base["subchave"]
    with recusa("emissor", "fingerprint_divergente_entre_fontes"):
        _assinar(base, alvo, fontes_fingerprint=fontes_do_fingerprint(tmp_path / "f", fingerprint,
                                                                      segunda=base["estranho"]))
    with recusa("emissor", "fingerprint_exige_duas_fontes"):
        _assinar(base, alvo, fontes_fingerprint=fontes[:1])
    with recusa("emissor", "fontes_do_fingerprint_nao_independentes"):
        _assinar(base, alvo, fontes_fingerprint=(fontes[0], fontes[0]))
    _sem_assinatura(alvo)


def test_divergencia_entre_empacotamentos_bloqueia_a_assinatura(base, alvo, tmp_path):
    grafo = grafo_d3()
    divergente = empacotar_fixture(tmp_path / "div", entrada=base["entrada"],
                                   driver=DriverInstancia(replace(grafo, relacoes_tema=grafo.relacoes_tema[:1])))
    with recusa("reprodutibilidade", "divergencia_entre_empacotamentos"):
        _assinar(base, alvo, reempacotamento=divergente)
    with recusa("reprodutibilidade", "empacotamentos_no_mesmo_diretorio"):
        _assinar(base, alvo, reempacotamento=alvo)
    _sem_assinatura(alvo)


def test_pacote_sem_recibos_da_cadeia_nao_e_assinado_como_d3(base, alvo):
    """Separação do caminho exploratório: sem recibo L0 e recibo C2 produzidos pela cadeia, não há assinatura."""
    (alvo / pacote.RECIBO_C2).unlink()
    with recusa("c2", "arquivo_ausente"):
        _assinar(base, alvo)
    shutil.copy(base["primeiro"] / pacote.RECIBO_C2, alvo / pacote.RECIBO_C2)
    (alvo / pacote.RECIBO_L0).unlink()
    with recusa("l0", "arquivo_ausente"):
        _assinar(base, alvo)
    _sem_assinatura(alvo)


def test_recibo_c2_trocado_nao_fecha_com_o_c2_id_do_envelope(base, alvo):
    recibo = recibos.validar_recibo_c2((alvo / pacote.RECIBO_C2).read_bytes())
    (alvo / pacote.RECIBO_C2).write_bytes(serializar_json({**recibo, "configuracao_sha256": "ee" * 32}))
    with recusa("l1", "c2_id_divergente_do_recibo"):
        _assinar(base, alvo)
    _sem_assinatura(alvo)


# --- 2.5 autoverificação ------------------------------------------------------------------


def test_ponta_a_ponta_pacote_emitido_e_aceito_pelo_consumidor(base, alvo):
    home, fingerprint, publico, _ = base["subchave"]
    resultado = _assinar(base, alvo)
    entrada = ler_l1(alvo, chave_publica=publico, fingerprint=fingerprint, base_sha256=base["d11"], perfil="fixture")
    proveniencia = entrada.proveniencia
    assert proveniencia["perfil"] == "fixture"
    assert proveniencia["c2"]["modo"] == "efemero_ro"
    assert proveniencia["c2"]["l0_sha256"] == proveniencia["l0"]["sha256"] == resultado["l0_sha256"]
    assert proveniencia["c2"]["snapshot_id"] == entrada.registros.snapshot_id == resultado["snapshot_id"]
    assert proveniencia["c2"]["id"] == "c2-" + sha256_bytes((alvo / pacote.RECIBO_C2).read_bytes())
    assert proveniencia["l1_sha256"] == resultado["l1_sha256"]
    assert proveniencia["fingerprint_primario"] == fingerprint
    # Os recibos e o recibo operacional acompanham o pacote e não atrapalham o consumidor.
    assert {pacote.RECIBO_L0, pacote.RECIBO_C2, pacote.RECIBO_OPERACIONAL} <= {p.name for p in alvo.iterdir()}
    with pytest.raises(Exception):  # o mesmo pacote não passa como `d3`
        ler_l1(alvo, chave_publica=publico, fingerprint=fingerprint, base_sha256=base["d11"], perfil="d3")


def test_pacote_adulterado_faz_a_emissao_falhar_na_autoverificacao(base, alvo):
    def assinar_e_adulterar(home, chave, envelope, saida):
        assinatura.assinar_destacado_binario(home, chave, envelope, saida)
        dados = (alvo / "normas.jsonl").read_bytes()
        (alvo / "normas.jsonl").write_bytes(dados.replace(b"a", b"b", 1))  # depois da conferência final

    with recusa("autoverificacao", "hash_normas.jsonl"):
        _assinar(base, alvo, assinador=assinar_e_adulterar)
    _sem_assinatura(alvo)


def test_consumidor_que_recusa_o_pacote_emitido_registra_falha(base, alvo):
    with recusa("autoverificacao", "base_numerica_d11"):  # referência D11 externa diferente
        _assinar(base, alvo, base_sha256="0" * 64)
    _sem_assinatura(alvo)
    with recusa("autoverificacao"):  # chave pública registrada que não é a do signatário
        _assinar(base, alvo, chave_publica=base["primaria"][2])
    _sem_assinatura(alvo)
