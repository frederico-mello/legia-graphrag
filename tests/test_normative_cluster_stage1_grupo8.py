"""Grupo 8 do Estágio 1 (desvio de 2026-11-29): máscara, nulo estratificado, evidência bilateral,
consistência temporal e inclusão no bundle. Somente fixtures fictícias; nenhum dado real é lido."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import os
import re
import subprocess
import sys

import pytest
from sklearn.feature_extraction.text import TfidfVectorizer

from tests.stage1_l1_fixtures import criar_emissor, pacote_fixture
from src.normative_cluster import agrupamento, analises_rivais, diagnostico_normativo, mascara, stage1
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.comparacao import comparar_particoes
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.pares import consolidar_pares, entradas_da_busca
from src.normative_cluster.texto import selecionar_texto

REPO = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).with_name("fixtures") / "stage1_grupo8"
NOVOS = {"vetorizacao_mascarada.json", "nulo_estratificado.json", "leitura_h12.json",
         "evidencia_bilateral.json", "consistencia_temporal.json"}
VALOR_P = re.compile(r"valor[-_ ]?p\b|p[-_ ]?valor|p[-_ ]?value", re.IGNORECASE)


@pytest.fixture(scope="module")
def chave(tmp_path_factory):
    publico = tmp_path_factory.mktemp("publico") / "emissor.asc"
    with TemporaryDirectory(prefix="rq1gpg-") as pasta:
        home = Path(pasta)
        try:
            yield home, publico, criar_emissor(home, publico, subchave=True)
        finally:
            subprocess.run(["gpgconf", "--homedir", pasta, "--kill", "gpg-agent"], check=True)


def opcoes(chave, base):
    return dict(chave_publica=chave[1], fingerprint=chave[2], base_sha256=base, perfil="fixture")


@pytest.fixture(scope="module")
def l1(tmp_path_factory, chave):
    return pacote_fixture(tmp_path_factory.mktemp("l1") / "fonte", chave[0], chave[2], grupo8=True)


@pytest.fixture(scope="module")
def bundle(tmp_path_factory, chave, l1):
    pacote, base = l1
    return stage1.executar(pacote, tmp_path_factory.mktemp("saida"), "grupo8", **opcoes(chave, base))


def objeto(caminho):
    return json.loads(Path(caminho).read_bytes())


def norma(ident, cabecalho, texto):
    return {"id_norma": ident, "data": None, "ementa": f"Ementa {ident}.", "full_text": texto,
            "chunks": [{"chunk_id": f"{ident}-chunk-0000", "split": 0, "texto": cabecalho}]}


def detectar(normas):
    aud = auditar_normas(normas)
    assert set(aud.u_corpus) == {n["id_norma"] for n in normas}
    return aud, entradas_da_busca(normas, aud.u_corpus, aud.indice, carregar_lexico())


# ---------------------------------------------------------------- 8.1: máscara


def test_definicao_da_mascara_tem_hash_fixado(monkeypatch):
    casos = objeto(FIXTURES / "mascara_v1.json")
    referencia = mascara.referencia_mascara()
    assert referencia["versao"] == casos["versao"] == "mascara-v1"
    assert referencia["sha256"] == mascara.MASCARA_SHA256 == casos["sha256"]
    assert referencia["sha256"] == sha256_bytes(serializar_json(mascara.DEFINICAO))
    alterada = deepcopy(mascara.DEFINICAO)
    alterada["remocao"]["substituto"] = ""
    monkeypatch.setattr(mascara, "DEFINICAO", alterada)
    with pytest.raises(mascara.MascaraAlterada, match="difere do fixado"):
        mascara.referencia_mascara()


def test_casos_fixados_da_mascara():
    """Janelas aceitas e recusadas saem; âncora só sai quando alcança a janela; o resto fica intacto."""
    casos = objeto(FIXTURES / "mascara_v1.json")["casos"]
    normas = [norma(c["id_norma"], c["cabecalho"], c["texto"]) for c in casos]
    original = deepcopy(normas)
    _, busca = detectar(normas)
    desfechos = {(e["desfecho"], e["motivo"]) for e in busca}
    assert {("par", None), ("abstencao", "sem_referencia"), ("abstencao", "voz_nao_coberta"),
            ("abstencao", "multiplas_referencias"), ("recusa", "forma_partida")} <= desfechos
    assert {e["voz"] for e in busca} >= {"ativa", "passiva", "nao_coberta"}
    documentos, registro = mascara.mascarar_normas(normas, busca)
    assert normas == original
    por_id = {d["id_norma"]: d for d in documentos}
    remocoes = {r["id_norma"]: r["campos"] for r in registro}
    for caso in casos:
        documento = por_id[caso["id_norma"]]
        assert documento == {"id_norma": caso["id_norma"], "full_text": caso["mascarado"], "chunks": []}, caso["caso"]
        trechos = [t for campo in remocoes.get(caso["id_norma"], []) for t in campo["removidos"]]
        assert sorted(t["origem"] for t in trechos) == caso["origens"], caso["caso"]
        # Toda janela do detector neste documento está entre os trechos removidos.
        janelas = {(e["inicio"], e["fim"]) for e in busca if e["norma"] == caso["id_norma"]}
        assert janelas == {(t["inicio"], t["fim"]) for t in trechos if t["origem"] == mascara.ORIGEM_JANELA}
        # Fora dos trechos removidos, o texto é o original, caractere a caractere e na mesma ordem: as partes
        # mantidas, unidas por um espaço em cada trecho removido maximal, reproduzem o documento mascarado.
        mantido, cursor = [], 0
        for inicio, fim in sorted((t["inicio"], t["fim"]) for t in trechos):
            if inicio > cursor or not mantido:
                mantido.append(caso["texto"][cursor:inicio])
            cursor = max(cursor, fim)
        mantido.append(caso["texto"][cursor:])
        assert " ".join(mantido) == documento["full_text"], caso["caso"]
        if not trechos:
            assert documento["full_text"] == caso["texto"] == selecionar_texto(normas[casos.index(caso)])[0]


def test_mascara_por_chunk_e_recusas_de_contrato():
    chunks = [{"chunk_id": "7-chunk-0001", "split": 1, "texto": "Revoga a Lei 8/2000. Segundo trecho"},
              {"chunk_id": "7-chunk-0000", "split": 0, "texto": "LEI Nº 7/2000\nPrimeiro trecho"}]
    com_chunks = {"id_norma": "7", "data": None, "ementa": "e", "full_text": None, "chunks": chunks}
    normas = [com_chunks, norma("8", "LEI Nº 8/2000", "Texto sem menção.")]
    _, busca = detectar(normas)
    documentos, registro = mascara.mascarar_normas(normas, busca)
    assert documentos[0]["full_text"] == "LEI Nº 7/2000\nPrimeiro trecho   Segundo trecho"
    assert [c["campo"] for c in registro[0]["campos"]] == ["chunk:7-chunk-0001"]
    assert documentos[1]["full_text"] == selecionar_texto(normas[1])[0]
    assert mascara.contagens_da_mascara(registro) == {
        "documentos_com_remocao": 1, "janelas_removidas": 1, "ancoras_removidas": 0}
    with pytest.raises(ValueError, match="fora do campo"):
        mascara.mascarar_campo("abc", [(1, 9)])
    with pytest.raises(ValueError, match="fora do universo"):
        mascara.mascarar_normas(normas[1:], busca)
    assert mascara.mascarar_campo("a<a href=x>b</a>c", [(1, 5)]) == (
        "a c", [{"inicio": 1, "fim": 5, "origem": "janela_do_detector"}, {"inicio": 1, "fim": 16, "origem": "ancora_html"}])


def test_comparacao_mascarada_no_mesmo_u_cmp(bundle):
    m = objeto(bundle / "vetorizacao_mascarada.json")
    universos, particoes = objeto(bundle / "universos.json"), objeto(bundle / "particoes.json")
    manifesto = objeto(bundle / "manifest.json")
    assert m["estado"] == "ok" and m["motivo"] is None
    assert m["u_cmp"] == universos["u_cmp"] and m["u_cmp_sem_vetor"] == []
    assert sorted(m["selecao_k"]["rotulos_textuais"]) == sorted(universos["u_cmp"])
    assert m["particao_comunidades_sha256"] == sha256_bytes(serializar_json(particoes["comunidades"]["particao"]))
    assert m["comparacao"]["tamanhos_comunidades"] == objeto(bundle / "metricas.json")["comparacao"]["tamanhos_comunidades"]
    assert m["parametros_tfidf"] == objeto(bundle / "vetores.json")["parametros"] == manifesto["parametros_tfidf_efetivos"]
    nulo = m["nulo"]
    assert (nulo["permutacoes"], nulo["seed"], len(nulo["distribuicao"])) == (1000, 42, 1000)
    assert set(nulo["resumo"]["ari"]) == {"P2,5", "P50", "P97,5", "observado", "posicao_observada"}
    assert nulo["resumo"]["ari"]["observado"] == m["comparacao"]["ari"]
    # A âncora da norma 5 alcança a janela da menção; a da norma 8, sem menção, fica.
    documentos = {d["id_norma"]: [t["origem"] for c in d["campos"] for t in c["removidos"]] for d in m["aplicacao"]["documentos"]}
    assert sorted(documentos["5"]) == ["ancora_html", "janela_do_detector"] and "8" not in documentos
    assert m["aplicacao"]["contagens"] == {"documentos_com_remocao": 26, "janelas_removidas": 27, "ancoras_removidas": 1}
    referencia = manifesto["analises_desvio_2026_11_29"]["mascara"]
    assert m["mascara"] == referencia == mascara.referencia_mascara()
    assert referencia["sha256"] == mascara.MASCARA_SHA256 and referencia["definicao"] == mascara.DEFINICAO


def test_mascara_nao_altera_texto_original_nem_produtos_existentes(bundle, l1, chave, tmp_path, monkeypatch):
    """Sem máscara aplicada, só mudam os produtos que dependem dela; o primeiro ajuste vê o texto original."""
    pacote, base = l1
    ajuste_original = TfidfVectorizer.fit_transform
    ajustes = []

    def ajuste(vetor, documentos, *args, **kwargs):
        ajustes.append(tuple(documentos))
        return ajuste_original(vetor, documentos, *args, **kwargs)

    def sem_mascara(normas, entradas):
        return [{"id_norma": n["id_norma"], "full_text": selecionar_texto(n)[0], "chunks": []}
                for n in sorted(normas, key=lambda n: n["id_norma"])], []

    monkeypatch.setattr(TfidfVectorizer, "fit_transform", ajuste)
    monkeypatch.setattr(diagnostico_normativo, "mascarar_normas", sem_mascara)
    sem = stage1.executar(pacote, tmp_path / "saida", "sem-mascara", **opcoes(chave, base))
    assert len(ajustes) == 2 and ajustes[0] == ajustes[1]
    dependentes = {"vetorizacao_mascarada.json", "leitura_h12.json", "relatorio.md"}
    for nome in stage1.PRODUTOS - dependentes:
        assert (sem / nome).read_bytes() == (bundle / nome).read_bytes(), nome
    identica = objeto(sem / "vetorizacao_mascarada.json")
    assert identica["comparacao"] == objeto(bundle / "metricas.json")["comparacao"]
    assert identica["nulo"]["distribuicao"] == objeto(bundle / "nulo_permutacao.json")["distribuicao"]
    assert objeto(bundle / "vetorizacao_mascarada.json")["comparacao"] != identica["comparacao"]


def test_indeterminado_quando_norma_do_u_cmp_fica_sem_vetor(bundle, chave, tmp_path):
    padrao, base_padrao = pacote_fixture(tmp_path / "padrao", chave[0], chave[2])
    pacote, base = pacote_fixture(tmp_path / "fonte", chave[0], chave[2], so_mencao=(1,))
    destino = stage1.executar(pacote, tmp_path / "saida", "vetor-zero", **opcoes(chave, base))
    m = objeto(destino / "vetorizacao_mascarada.json")
    assert m["estado"] == "indeterminado" and "mesmo U_cmp não pode ser mantido" in m["motivo"]
    assert m["u_cmp_sem_vetor"] == ["1"] and "1" in m["u_cmp"]
    assert {"id_norma": "1", "motivo": "texto vazio"} in m["exclusoes_pos_mascara"]
    assert not {"selecao_k", "comparacao", "nulo"} & set(m)
    # A análise sem máscara segue produzida, sem valores substitutos no produto mascarado.
    assert objeto(destino / "metricas.json")["estado_principal"]["estado"] == "ok"
    assert objeto(destino / "nulo_permutacao.json")["estado"] == "ok"
    leitura = objeto(destino / "leitura_h12.json")
    assert leitura["rival_d_circularidade"]["enquadramento"] == "indeterminado"
    assert leitura["conjuncao_rival_a"]["resultado"] == "indeterminado"
    assert "comparação mascarada não produzida (indeterminado)" in (destino / "relatorio.md").read_text()


@pytest.mark.parametrize("falha", ["sem_k", "particao_degenerada"])
def test_indeterminado_quando_d5_falha_apos_a_mascara(bundle, l1, chave, tmp_path, monkeypatch, falha):
    pacote, base = l1
    original = diagnostico_normativo.selecionar_k
    chamadas = []

    def selecionar(ids, matriz, **kwargs):
        chamadas.append(ids)
        if len(chamadas) == 1:
            return original(ids, matriz, **kwargs)
        if falha == "sem_k":
            return agrupamento.ResultadoSelecaoK("inconclusivo", "nenhum k avaliável", None, {}, (), None)
        return agrupamento.ResultadoSelecaoK("ok", None, 2, {i: 0 for i in ids}, (), None)

    monkeypatch.setattr(diagnostico_normativo, "selecionar_k", selecionar)
    destino = stage1.executar(pacote, tmp_path / "saida", falha, **opcoes(chave, base))
    assert len(chamadas) == 2 and chamadas[0] == chamadas[1]
    m = objeto(destino / "vetorizacao_mascarada.json")
    assert m["estado"] == "indeterminado" and m["motivo"].startswith("D5 não satisfeito após a máscara: ")
    assert "nulo" not in m and (falha == "sem_k") == ("comparacao" not in m)
    if falha == "particao_degenerada":
        assert m["comparacao"]["ari"] is m["comparacao"]["nmi_aritmetico"] is None
    for nome in stage1.PRODUTOS - {"vetorizacao_mascarada.json", "leitura_h12.json", "relatorio.md"}:
        assert (destino / nome).read_bytes() == (bundle / nome).read_bytes(), nome
    assert objeto(destino / "leitura_h12.json")["rival_d_circularidade"]["enquadramento"] == "indeterminado"


def test_estados_d5_inconclusivos_nao_calculam_as_analises_de_h12(chave, tmp_path, monkeypatch):
    pacote, base = pacote_fixture(tmp_path / "fonte", chave[0], chave[2], pares=9, grupo8=True)
    monkeypatch.setattr(diagnostico_normativo, "comparar_particoes", lambda *a: pytest.fail("comparação sob D5"))
    monkeypatch.setattr(diagnostico_normativo, "mascarar_normas", lambda *a: pytest.fail("máscara sob D5"))
    destino = stage1.executar(pacote, tmp_path / "saida", "d5", **opcoes(chave, base))
    principal = objeto(destino / "metricas.json")["estado_principal"]
    assert principal["estado"] == "inconclusivo"
    assert objeto(destino / "nulo_estratificado.json") == principal
    assert objeto(destino / "vetorizacao_mascarada.json") == {
        **principal, "mascara": mascara.referencia_mascara()}
    leitura = objeto(destino / "leitura_h12.json")
    assert leitura["criterio_original"]["estado"] == "inconclusivo"
    assert {leitura[r]["enquadramento"] for r in ("rival_d_circularidade", "rival_e_proximidade_editorial")} == {"indeterminado"}
    assert leitura["conjuncao_rival_a"]["resultado"] == "indeterminado"
    # H1.1 não depende de D5: as contagens de evidência e a consistência temporal continuam produzidas.
    assert objeto(destino / "evidencia_bilateral.json")["derivado_e_ausente"] >= 5
    assert "## Consistência temporal (descritiva)" in (destino / "relatorio.md").read_text()


# ---------------------------------------------------------------- 8.2: nulo estratificado


def _particoes(estratos):
    ids = sorted(estratos)
    rotulos = {ident: posicao % 3 for posicao, ident in enumerate(ids)}
    comunidades = {ident: posicao // 2 for posicao, ident in enumerate(ids)}
    registros = [{"id_norma": i, "tipo": tipo, "ano": ano} for i, (tipo, ano) in estratos.items()]
    return (SimpleNamespace(rotulos_textuais=rotulos), SimpleNamespace(particao=comunidades),
            comparar_particoes(rotulos, comunidades), registros)


def test_nulo_estratificado_permuta_so_dentro_do_estrato(monkeypatch):
    estratos = {f"{i:02d}": ("lei", 2000 + i % 10) for i in range(12)}            # lei × 200
    estratos.update({f"{i:02d}": ("resolucao", 1990 + i % 10) for i in range(12, 22)})  # resolucao × 199
    estratos.update({"22": ("resolucao", 2009), "23": ("portaria", 1999)})          # dois estratos unitários
    selecao, comunidades, observado, registros = _particoes(estratos)
    chamadas = []

    def comparar(textual, estrutural):
        chamadas.append((dict(textual), dict(estrutural)))
        return comparar_particoes(textual, estrutural)

    monkeypatch.setattr(diagnostico_normativo, "comparar_particoes", comparar)
    principal = {"estado": "ok", "motivo": None}
    produto = diagnostico_normativo._nulo_estratificado(selecao, comunidades, observado, principal, registros)
    assert produto["estado"] == "ok" and len(chamadas) == 1000 == len(produto["distribuicao"])
    assert (produto["permutacoes"], produto["seed"], produto["metodo_percentil"]) == (1000, 42, "linear")
    chave_estrato = {i: (tipo, ano // 10) for i, (tipo, ano) in estratos.items()}
    assert {(e["tipo"], e["decada"]): e["n"] for e in produto["estratos"]} == {
        ("lei", 200): 12, ("resolucao", 199): 10, ("resolucao", 200): 1, ("portaria", 199): 1}
    assert produto["frac_estratos_permutaveis"] == 22 / 24 and produto["normas_em_estratos_permutaveis"] == 22
    original = selecao.rotulos_textuais
    por_estrato = lambda rotulos: {e: Counter(r for i, r in rotulos.items() if chave_estrato[i] == e)
                                   for e in set(chave_estrato.values())}
    trocas = set()
    for permutada, fixa in chamadas:
        assert fixa == comunidades.particao                                   # partição de comunidades fixa
        assert permutada.keys() == original.keys()                             # IDs preservados
        assert por_estrato(permutada) == por_estrato(original)                 # nenhum rótulo sai do estrato
        assert Counter(permutada.values()) == Counter(original.values())       # tamanhos dos grupos preservados
        assert permutada["22"] == original["22"] and permutada["23"] == original["23"]  # unitários fixos
        trocas |= {i for i in original if permutada[i] != original[i]}
    assert trocas and trocas <= set(original) - {"22", "23"}
    for metrica in ("ari", "nmi_aritmetico"):
        assert set(produto["resumo"][metrica]) == {"P2,5", "P50", "P97,5", "observado", "posicao_observada"}
        assert produto["resumo"][metrica]["observado"] == getattr(observado, metrica)
    repetido = diagnostico_normativo._nulo_estratificado(selecao, comunidades, observado, principal, registros)
    assert serializar_json(repetido) == serializar_json(produto)
    assert not VALOR_P.search(serializar_json(produto).decode())


@pytest.mark.parametrize("pareadas,estado", [(5, "indeterminado"), (6, "ok")])
def test_nulo_estratificado_indeterminado_abaixo_de_metade(monkeypatch, pareadas, estado):
    """12 normas: `pareadas` em um estrato comum e as demais em estratos unitários; 50% exatos não é abaixo."""
    estratos = {f"{i:02d}": ("lei", 2000) for i in range(pareadas)}
    estratos.update({f"{i:02d}": ("lei", 1000 + 10 * i) for i in range(pareadas, 12)})
    selecao, comunidades, observado, registros = _particoes(estratos)
    if estado != "ok":
        monkeypatch.setattr(diagnostico_normativo, "comparar_particoes", lambda *a: pytest.fail("nulo degenerado"))
    produto = diagnostico_normativo._nulo_estratificado(
        selecao, comunidades, observado, {"estado": "ok", "motivo": None}, registros)
    assert produto["estado"] == estado and produto["frac_estratos_permutaveis"] == pareadas / 12
    assert produto["limiar_frac"] == 0.5 and len(produto["estratos"]) == 13 - pareadas
    if estado == "ok":
        assert len(produto["distribuicao"]) == 1000
    else:
        assert f"frac_estratos_permutaveis = {pareadas / 12}" in produto["motivo"]
        assert not {"resumo", "distribuicao"} & set(produto)
        leitura = analises_rivais.leitura_h12(
            {"estado": "ok", "resumo": {"ari": {"observado": 0.5, "P97,5": 0.1}}}, {"estado": "indeterminado"}, produto)
        assert leitura["rival_e_proximidade_editorial"]["enquadramento"] == "indeterminado"
        assert leitura["rival_e_proximidade_editorial"]["frac_estratos_permutaveis"] == pareadas / 12


def test_estrato_exige_identidade_auditada_e_decada_trunca_o_ano():
    assert [analises_rivais.decada(a) for a in (1989, 1990, 1999, 2000, 2009, 2010)] == [198, 199, 199, 200, 200, 201]
    with pytest.raises(ValueError, match="estrato indefinido"):
        analises_rivais.estratos_tipo_decada([{"id_norma": "1", "tipo": "lei", "ano": None}], ["1"])


def test_nulo_estratificado_no_bundle(bundle):
    e, simples = objeto(bundle / "nulo_estratificado.json"), objeto(bundle / "nulo_permutacao.json")
    auditoria = {r["id_norma"]: r for r in objeto(bundle / "auditoria.json")["registros"]}
    assert e["estado"] == "ok" and [(x["tipo"], x["decada"], x["n"]) for x in e["estratos"]] == [
        ("lei", 200, 15), ("resolucao", 199, 14), ("resolucao", 200, 1)]
    assert e["frac_estratos_permutaveis"] == 29 / 30
    for estrato in e["estratos"]:
        assert all((auditoria[i]["tipo"], auditoria[i]["ano"] // 10) == (estrato["tipo"], estrato["decada"]) for i in estrato["ids"])
    assert sorted(i for x in e["estratos"] for i in x["ids"]) == sorted(objeto(bundle / "universos.json")["u_cmp"])
    assert e["resumo"]["ari"]["observado"] == simples["resumo"]["ari"]["observado"]
    assert e["distribuicao"] != simples["distribuicao"] and simples["frac_comunidades_tam2"] == 1


# ---------------------------------------------------------------- 8.3: evidência bilateral


def _classificar(normas, arestas_existentes=0):
    _, busca = detectar(normas)
    return analises_rivais.classificar_evidencia(consolidar_pares(busca), arestas_existentes)


CASOS_EVIDENCIA = {
    "bilateral": (("LEI Nº 1/2000", "Revoga a Lei 2/2000."), ("LEI Nº 2/2000", "Revogada pela Lei 1/2000."), []),
    "so_ativa": (("LEI Nº 1/2000", "Revoga a Lei 2/2000."), ("LEI Nº 2/2000", "Texto."), []),
    "so_ativa_nos_dois_textos": (("LEI Nº 1/2000", "Revoga a Lei 2/2000."), ("LEI Nº 2/2000", "Revoga a Lei 1/2000."), []),
    "so_passiva": (("LEI Nº 1/2000", "Texto."), ("LEI Nº 2/2000", "Alterada pela Lei 1/2000."), []),
    "mesmo_documento": (("LEI Nº 1/2000", "Revoga a Lei 2/2000. Revogada pela Lei 2/2000."), ("LEI Nº 2/2000", "Texto."),
                        ["mesmo_documento_direcoes_opostas"]),
    # Ativa em 2 e passiva em 1 sustentam 2→1 em documentos distintos; a ativa 1→2 a mais não desfaz o bilateral.
    "bilateral_com_ativa_oposta": (("LEI Nº 1/2000", "Revoga a Lei 2/2000. Revogada pela Lei 2/2000."),
                                   ("LEI Nº 2/2000", "Revoga a Lei 1/2000."), []),
    "tipos_diferentes": (("LEI Nº 1/2000", "Revoga a Lei 2/2000."), ("LEI Nº 2/2000", "Alterada pela Lei 1/2000."),
                         ["tipos_diferentes"]),
}


@pytest.mark.parametrize("caso", sorted(CASOS_EVIDENCIA))
def test_classes_de_evidencia(caso):
    (cabecalho1, texto1), (cabecalho2, texto2), motivos = CASOS_EVIDENCIA[caso]
    produto = _classificar([norma("1", cabecalho1, texto1), norma("2", cabecalho2, texto2)])
    classe = {"so_ativa_nos_dois_textos": "so_ativa", "mesmo_documento": "residuo_nao_bilateral",
              "bilateral_com_ativa_oposta": "bilateral", "tipos_diferentes": "residuo_nao_bilateral"}.get(caso, caso)
    (par,) = produto["pares"]
    assert (par["par"], par["classe"], par["motivos_residuo"]) == (["1", "2"], classe, motivos)
    assert produto["derivado_e_ausente"] == 1 == produto[classe]
    assert sum(produto[c] for c in analises_rivais.CLASSES_EVIDENCIA) == 1
    assert produto["bilateral_ausente"] == produto["bilateral"] == (1 if classe == "bilateral" else 0)
    assert par["bilaterais"] == {"bilateral": [["1", "2", "REVOGA"]], "bilateral_com_ativa_oposta": [["2", "1", "REVOGA"]]}.get(caso, [])
    assert produto["frac_bilateral"] == float(produto["bilateral"])


def test_regra_bilateral_e_fechamento():
    normas = [norma("1", "LEI Nº 1/2000", "Revoga a Lei 2/2000."), norma("2", "LEI Nº 2/2000", "Revogada pela Lei 1/2000."),
              norma("3", "LEI Nº 3/2000", "Altera a Lei 4/2000."), norma("4", "LEI Nº 4/2000", "Texto.")]
    for existentes, satisfeita in ((0, True), (1, True), (2, False)):
        produto = _classificar(normas, existentes)
        assert (produto["bilateral_ausente"], produto["arestas_existentes"]) == (1, existentes)
        assert produto["regra"] == "bilateral_ausente >= (i) + (iii)" and produto["regra_satisfeita"] is satisfeita
        assert produto["leitura"] == ({"rival_a_esparsidade_real": "incompatível", "rival_b_artefato_de_extracao": "compatível"}
                                      if satisfeita else {"a_x_b": "indeterminado"})
        assert produto["derivado_e_ausente"] == 2 and produto["frac_bilateral"] == 0.5
        assert "reduz, mas não elimina, a fonte comum" in produto["ameaca_remanescente"]
    vazio = analises_rivais.classificar_evidencia([], 3)
    assert vazio["frac_bilateral"] is None and vazio["regra_satisfeita"] is False and vazio["pares"] == []


def test_evidencia_bilateral_no_bundle(bundle):
    b, h11 = objeto(bundle / "evidencia_bilateral.json"), objeto(bundle / "concordancia_extratores.json")
    grafo = objeto(bundle / "grafo.json")
    assert {tuple(p["par"]): (p["classe"], p["motivos_residuo"]) for p in b["pares"]} == {
        ("47", "48"): ("so_ativa", []), ("50", "51"): ("bilateral", []), ("52", "53"): ("so_ativa", []),
        ("54", "55"): ("so_passiva", []), ("56", "57"): ("residuo_nao_bilateral", ["mesmo_documento_direcoes_opostas"]),
        ("58", "59"): ("residuo_nao_bilateral", ["tipos_diferentes"])}
    assert (b["bilateral"], b["so_ativa"], b["so_passiva"], b["residuo_nao_bilateral"]) == (1, 2, 1, 2)
    assert b["derivado_e_ausente"] == h11["derivado_e_ausente"] == 6 == sum(b[c] for c in analises_rivais.CLASSES_EVIDENCIA)
    assert b["frac_bilateral"] == 1 / 6 and b["bilateral_ausente"] == 1
    assert b["arestas_existentes"] == h11["denominador"] == h11["derivado_e_presente"] + h11["presente_e_nao_derivado"]
    assert b["regra_satisfeita"] is False and b["leitura"] == {"a_x_b": "indeterminado"}
    assert b["unidade"] == "par não ordenado de normas do U_corpus" and b["ameaca_remanescente"] == analises_rivais.AMEACA_BILATERAL
    # Os pares ausentes não entram no grafo nem em U_cmp.
    ausentes = {i for p in b["pares"] for i in p["par"]}
    assert not ausentes & {i for a in grafo["arestas"] for i in a} and ausentes <= set(grafo["isolados"])
    assert not ausentes & set(objeto(bundle / "universos.json")["u_cmp"]) and len(grafo["arestas"]) == 15


# ---------------------------------------------------------------- 8.4: consistência temporal


def test_consistencia_temporal_conta_so_alteradora_anterior():
    registros = [
        {"id_origem": "1", "id_destino": "2", "tipo": "REVOGA", "aresta": ["1", "2"]},   # 1990 revoga 2000: violação
        {"id_origem": "3", "id_destino": "4", "tipo": "ALTERA", "aresta": ["3", "4"]},   # 2010 altera 2000: correta
        {"id_origem": "5", "id_destino": "6", "tipo": "REVOGA", "aresta": ["5", "6"]},   # anos iguais: não conta
        {"id_origem": "6", "id_destino": "5", "tipo": "ALTERA", "aresta": ["5", "6"]},   # consolidada, anos iguais
        {"id_origem": "1", "id_destino": "2", "tipo": "REVOGA", "aresta": ["1", "2"]},   # duplicata exata: uma relação
        {"id_origem": "2", "id_destino": "1", "tipo": "ALTERA", "aresta": None},          # fora do grafo: ignorada
    ]
    anos = {"1": 1990, "2": 2000, "3": 2010, "4": 2000, "5": 2005, "6": 2005, "7": 1995, "8": 1999}
    evidencia = {"pares": [{"bilaterais": [["7", "8", "REVOGA"]]}, {"bilaterais": [["3", "4", "ALTERA"]]}, {"bilaterais": []}]}
    produto = analises_rivais.consistencia_temporal(registros, evidencia, anos)
    arestas, bilaterais = produto["arestas_do_grafo"], produto["pares_bilaterais"]
    assert {k: arestas[k] for k in ("relacoes_dirigidas", "violacoes", "ordem_correta", "anos_iguais", "sem_ano")} == {
        "relacoes_dirigidas": 4, "violacoes": 1, "ordem_correta": 1, "anos_iguais": 2, "sem_ano": 0}
    assert arestas["casos"] == [{"origem": "1", "destino": "2", "tipo": "REVOGA", "ano_origem": 1990, "ano_destino": 2000}]
    assert (bilaterais["violacoes"], bilaterais["ordem_correta"], bilaterais["anos_iguais"]) == (1, 1, 0)
    assert bilaterais["casos"][0]["origem"] == "7" and bilaterais["pares_com_violacao"] == 1
    assert produto["papel"] == "descritivo, sem limiar nem papel de decisão"
    assert not {"limiar", "regra", "regra_satisfeita", "leitura", "enquadramento"} & (set(produto) | set(arestas))


def test_consistencia_temporal_no_bundle(bundle):
    t = objeto(bundle / "consistencia_temporal.json")
    arestas, bilaterais = t["arestas_do_grafo"], t["pares_bilaterais"]
    assert (arestas["relacoes_dirigidas"], arestas["violacoes"], arestas["ordem_correta"], arestas["anos_iguais"]) == (15, 1, 2, 12)
    assert arestas["casos"] == [{"origem": "27", "destino": "28", "tipo": "REVOGA", "ano_origem": 1995, "ano_destino": 2005}]
    assert (bilaterais["relacoes_dirigidas"], bilaterais["violacoes"]) == (1, 1)
    assert bilaterais["casos"] == [{"origem": "50", "destino": "51", "tipo": "REVOGA", "ano_origem": 1995, "ano_destino": 2010}]
    # A contagem não alimenta nenhuma leitura: os demais produtos não a citam.
    assert "temporal" not in json.dumps(objeto(bundle / "leitura_h12.json")) + json.dumps(objeto(bundle / "evidencia_bilateral.json")["leitura"])


# ---------------------------------------------------------------- 8.5: leitura por rival, bundle e relatório


def _simples(ari, superior):
    return {"estado": "ok", "resumo": {"ari": {"observado": ari, "P97,5": superior}}}


def _mascarada(ari, inferior, superior):
    return {"estado": "ok", "nulo": {"resumo": {"ari": {"observado": ari, "P2,5": inferior, "P97,5": superior}}}}


def _estratificado(superior):
    return {"estado": "ok", "frac_estratos_permutaveis": 0.9, "resumo": {"ari": {"P97,5": superior}}}


@pytest.mark.parametrize("ari_obs,ari_masc,p97_estrat,rival_d,rival_e,conjuncao", [
    (0.50, 0.40, 0.20, "a", "a", "sustentado"),                # passa nos dois controles
    (0.50, 0.05, 0.20, "d", "a", "nao_sustentado"),            # circularidade
    (0.50, 0.40, 0.50, "a", "e", "nao_sustentado"),            # igualdade não excede: proximidade editorial
    (0.50, 0.10, 0.60, "d", "e", "nao_sustentado"),            # (d) e (e) não se excluem
    (0.50, -0.20, 0.20, "indeterminado", "a", "indeterminado"),  # ARI_masc < P2,5
    (0.05, 0.05, 0.20, "indeterminado", "nenhum", "indeterminado"),  # critério original não vale; demais casos
    (0.05, 0.40, 0.20, "a", "nenhum", "nao_sustentado"),
    (0.50, 0.10, 0.20, "d", "a", "nao_sustentado"),            # ARI_masc no limite superior fica dentro
])
def test_leitura_por_rival(ari_obs, ari_masc, p97_estrat, rival_d, rival_e, conjuncao):
    leitura = analises_rivais.leitura_h12(_simples(ari_obs, 0.10), _mascarada(ari_masc, -0.10, 0.10), _estratificado(p97_estrat))
    d, e = leitura["rival_d_circularidade"], leitura["rival_e_proximidade_editorial"]
    assert (d["enquadramento"], e["enquadramento"], leitura["conjuncao_rival_a"]["resultado"]) == (rival_d, rival_e, conjuncao)
    assert d["incompativel_com_a"] is (ari_masc <= 0.10) and e["incompativel_com_a"] is (ari_obs <= p97_estrat)
    assert d["incompativel_com_d"] is not (rival_d == "d") and e["incompativel_com_e"] is not (rival_e == "e")
    original = leitura["criterio_original"]
    assert "já observado" in original["rotulo"] and "O6" in original["rotulo"] and "sem valor confirmatório" in original["rotulo"]
    assert original["ari_obs_acima_de_p97_5"] is (ari_obs > 0.10)
    assert leitura["conjuncao_rival_a"]["regra"] == "ARI_masc > P97,5(nulo_masc) e ARI_obs > P97,5(nulo_estratificado)"


@pytest.mark.parametrize("d_ok,e_ok", [(False, True), (True, False), (False, False)])
def test_controle_indeterminado_impede_sustentar_o_rival_a(d_ok, e_ok):
    indisponivel = {"estado": "indeterminado", "motivo": "motivo declarado"}
    leitura = analises_rivais.leitura_h12(
        _simples(0.5, 0.1), _mascarada(0.4, -0.1, 0.1) if d_ok else indisponivel,
        _estratificado(0.2) if e_ok else indisponivel)
    assert leitura["conjuncao_rival_a"]["resultado"] == "indeterminado"
    assert leitura["rival_d_circularidade"]["enquadramento"] == ("a" if d_ok else "indeterminado")
    assert leitura["rival_e_proximidade_editorial"]["enquadramento"] == ("a" if e_ok else "indeterminado")


def test_inventario_manifesto_e_ausencia_de_teste_de_significancia(bundle):
    manifesto = objeto(bundle / "manifest.json")
    assert manifesto["schema_version"] == stage1.SCHEMA_VERSION == "3"
    assert set(manifesto["arquivos"]) == stage1.PRODUTOS == stage1.PRODUTOS_POR_SCHEMA["3"]
    assert stage1.PRODUTOS - stage1.PRODUTOS_POR_SCHEMA["2"] == NOVOS
    for nome in NOVOS:
        dados = (bundle / nome).read_bytes()
        assert manifesto["arquivos"][nome] == {"bytes": len(dados), "sha256": sha256_bytes(dados)}
    desvio = manifesto["analises_desvio_2026_11_29"]
    assert desvio["nulo_mascarado"] == manifesto["nulo_permutacao"]
    assert desvio["nulo_estratificado"] == {
        **manifesto["nulo_permutacao"], "estratos": ["tipo", "decada"], "decada": "ano // 10",
        "estratos_unitarios": "fixos", "limiar_frac_estratos_permutaveis": 0.5}
    assert (manifesto["nulo_permutacao"]["permutacoes"], manifesto["nulo_permutacao"]["seed"]) == (1000, 42)
    for nome in sorted(stage1.PRODUTOS | {"manifest.json"}):
        assert not VALOR_P.search((bundle / nome).read_text()), nome
    leitura = objeto(bundle / "leitura_h12.json")
    assert leitura["rival_d_circularidade"]["enquadramento"] == "a"
    assert leitura["rival_e_proximidade_editorial"]["enquadramento"] == "e"
    assert leitura["conjuncao_rival_a"]["resultado"] == "nao_sustentado"
    assert leitura["criterio_original"]["ari_obs_acima_de_p97_5"] is True


def test_relatorio_do_grupo8_confere_com_o_snapshot(bundle):
    relatorio = (bundle / "relatorio.md").read_text()
    h11 = relatorio[relatorio.index("## Evidência bilateral"):relatorio.index("## Universo e viabilidade")]
    h12 = relatorio[relatorio.index("## H1.2 — leitura por rival"):relatorio.index("## Casos rastreáveis")]
    assert h11 + h12 == (FIXTURES / "relatorio_grupo8.md").read_text()
    ordem = ["## Concordância entre extratores", "## Evidência bilateral", "## Consistência temporal", "## Causa de granularidade",
             "## Métricas", "## H1.2 — leitura por rival", "### Critério original — já observado (O6)",
             "### Rival (d)", "### Rival (e)", "### Conjunção para o rival (a)", "## Casos rastreáveis"]
    assert [relatorio.index(t) for t in ordem] == sorted(relatorio.index(t) for t in ordem)


def _bundle_antigo(origem, destino, schema):
    """Reescreve um bundle atual no inventário de um schema anterior, com manifesto e checksum coerentes."""
    destino.mkdir()
    manifesto = objeto(origem / "manifest.json")
    manifesto["schema_version"] = schema
    manifesto["arquivos"] = {n: m for n, m in manifesto["arquivos"].items() if n in stage1.PRODUTOS_POR_SCHEMA[schema]}
    for nome in [*manifesto["arquivos"], "recibo.json"]:
        (destino / nome).write_bytes((origem / nome).read_bytes())
    dados = serializar_json(manifesto)
    (destino / "manifest.json").write_bytes(dados)
    (destino / "manifest.sha256").write_bytes(stage1._checksum(sha256_bytes(dados)))


def test_comparador_aceita_bundles_anteriores_e_recusa_inventario_incompleto(bundle, tmp_path):
    for schema in ("1", "2"):
        a, b = tmp_path / f"a{schema}", tmp_path / f"b{schema}"
        _bundle_antigo(bundle, a, schema)
        _bundle_antigo(bundle, b, schema)
        assert set(stage1.comparar_reensaios(a, b)) == stage1.PRODUTOS_POR_SCHEMA[schema] | {"manifest.json"}
        with pytest.raises(stage1.ReensaioDivergente, match="SHA-256 divergente"):
            stage1.comparar_reensaios(a, bundle)
    incompleto = tmp_path / "incompleto"
    _bundle_antigo(bundle, incompleto, "2")
    manifesto = objeto(incompleto / "manifest.json")
    manifesto["schema_version"] = "3"
    dados = serializar_json(manifesto)
    (incompleto / "manifest.json").write_bytes(dados)
    (incompleto / "manifest.sha256").write_bytes(stage1._checksum(sha256_bytes(dados)))
    with pytest.raises(stage1.ReensaioDivergente, match="inventário do bundle divergente"):
        stage1.comparar_reensaios(incompleto, bundle)


def test_reensaio_do_grupo8_em_processos_distintos(l1, chave, bundle, tmp_path):
    pacote, base = l1
    env = dict(os.environ, PYTHONPATH=str(REPO), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    saidas = []
    for i in (1, 2):
        cwd = tmp_path / f"processo{i}"
        cwd.mkdir()
        r = subprocess.run([
            sys.executable, "-m", "src.normative_cluster.stage1", "executar", str(pacote), str(cwd / "saida"),
            f"ensaio{i}", "--perfil", "fixture", "--chave-publica", str(chave[1]), "--fingerprint", chave[2],
            "--base-sha256", base,
        ], cwd=cwd, env={**env, "PYTHONHASHSEED": str(i)}, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stderr
        saidas.append(Path(r.stdout.strip()))
    assert objeto(saidas[0] / "recibo.json")["pid"] != objeto(saidas[1] / "recibo.json")["pid"]
    hashes = stage1.comparar_reensaios(*saidas)
    assert set(hashes) == stage1.PRODUTOS | {"manifest.json"} and NOVOS <= set(hashes)
    # O processo do próprio teste produz os mesmos produtos; o manifesto registra o ambiente numérico de cada
    # processo e por isso só é comparado entre os dois processos equivalentes.
    for nome in stage1.PRODUTOS:
        assert (bundle / nome).read_bytes() == (saidas[0] / nome).read_bytes(), nome
    produto = saidas[1] / "vetorizacao_mascarada.json"
    produto.write_bytes(produto.read_bytes() + b"\n")
    with pytest.raises(stage1.ReensaioDivergente, match="integridade divergente em vetorizacao_mascarada.json"):
        stage1.comparar_reensaios(*saidas)
