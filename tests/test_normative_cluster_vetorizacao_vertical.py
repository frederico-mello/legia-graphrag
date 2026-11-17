"""Cadeia interna pos-zero sintetica, fit U_corpus decidido; sem produto publico."""
import copy
from dataclasses import replace

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer

from src.normative_cluster import agrupamento, comunidades, comparacao
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.agrupamento import avaliar_viabilidade
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.grafo import construir_grafo_induzido
from src.normative_cluster.leitura_local import ler_retrato_sintetico
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.relacoes import derivar_registros
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from src.normative_cluster.vetorizacao import MOTIVO_VETOR_ZERO, vetorizar


@pytest.fixture(autouse=True)
def sem_etapas_posteriores(monkeypatch):
    def proibido(*args, **kwargs): pytest.fail("etapa posterior chamada")
    for m, n in ((agrupamento, "selecionar_k"), (comunidades, "detectar_comunidades"), (comparacao, "comparar_particoes")):
        monkeypatch.setattr(m, n, proibido)


def fonte(tmp_path, textos, pares, *, invertida=False):
    base = gerar_grafo_sintetico()
    ns = [dict(base.normas[0], id_norma=i, full_text=t, ementa=f"Ementa sintetica distinta {i}.") for i,t in textos.items()]
    cs = [{"id_norma": i, "chunk_id": i+"-chunk-0000", "split": 0, "texto": f"LEI Nº {i}/2000"} for i in textos]
    rs = [{"id_origem": o, "id_destino": d, "tipo": "REVOGA", "propriedades": {}} for o,d in pares]
    if invertida: ns.reverse(); cs.reverse(); rs.reverse()
    base = replace(base, normas=tuple(ns), chunks=tuple(cs), next_chunk=(), relacoes_normativas=tuple(rs))
    a = AcessoLeitura(FakeDriver(base), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    return exportar_retrato(a, tmp_path/"fonte", "entrada", versoes={})


def cadeia(caminho):
    entrada = ler_retrato_sintetico(caminho)
    aud = auditar_normas(entrada.normas)
    registros = derivar_registros(entrada.normas, aud, entrada.relacoes_normativas, carregar_lexico())
    inicial = construir_grafo_induzido(aud.u_corpus, registros)
    # Tuplas fixadas ANTES do fit; todos os IDs corpus, inclusive isolados, sao recebidos.
    corpus_inicial, cmp_inicial = tuple(aud.u_corpus), tuple(inicial.u_cmp)
    normas = tuple(n for n in entrada.normas if n["id_norma"] in corpus_inicial)
    vetores = vetorizar(normas)
    zeros = {e["id_norma"] for e in vetores.excluidos}
    corpus_poszero = tuple(i for i in corpus_inicial if i not in zeros)
    final = construir_grafo_induzido(corpus_poszero, registros)
    posicao = {i: p for p, i in enumerate(vetores.ids)}
    matriz_comparacao = None if vetores.matriz is None else vetores.matriz[[posicao[i] for i in final.u_cmp]]
    via = avaliar_viabilidade(len(final.u_cmp), len(final.arestas))
    return inicial, final, vetores, matriz_comparacao, via, registros, corpus_inicial, cmp_inicial


def test_zero_em_alvo_e_isolado_inicial_um_fit_idf_corpus(tmp_path, monkeypatch):
    textos = {"1": "Revoga a Lei 2/2000.", "2": "de a o as", "3": "Revoga a Lei 4/2000.",
              "4": "Pesquisa ensino sintetico.", "5": "de a o as", "10": "jabuticabaisolada"}
    pares = [("1","2"), ("3","4")]
    caminho = fonte(tmp_path, textos, pares)
    antes = {p.name:p.read_bytes() for p in caminho.iterdir()}
    fit = TfidfVectorizer.fit_transform
    chamadas = []
    idfs = []
    def contar(self, documentos, *args, **kwargs):
        documentos = list(documentos); chamadas.append(documentos)
        matriz = fit(self, documentos, *args, **kwargs)
        idfs.append(dict(zip(self.get_feature_names_out(), self.idf_)))
        return matriz
    monkeypatch.setattr(TfidfVectorizer, "fit_transform", contar)
    inicial, final, v, matriz, via, regs, corpus, cmp = cadeia(caminho)
    assert corpus == ("1","10","2","3","4","5") and cmp == ("1","2","3","4")
    assert inicial.arestas == (("1","2"),("3","4")) and inicial.isolados == ("10","5")
    assert v.excluidos == ({"id_norma":"2","motivo":MOTIVO_VETOR_ZERO}, {"id_norma":"5","motivo":MOTIVO_VETOR_ZERO})
    assert final.nos == ("1","10","3","4") and final.u_cmp == ("3","4") and final.isolados == ("1","10")
    assert final.arestas == (("3","4"),) and final.contagens["arestas_simples"] == 1
    assert len(chamadas) == 1 and len(chamadas[0]) == 4 and "jabuticabaisolada" in chamadas[0]
    assert idfs[0]["jabuticabaisolada"] == pytest.approx(np.log(5 / 2) + 1)
    assert "jabuticabaisolada" in v.vocabulario and matriz.shape == (2,len(v.vocabulario))
    # IDF do termo exclusivo do isolado usa N=4 sobreviventes corpus, nao N=2 comparacao.
    col = v.vocabulario.index("jabuticabaisolada")
    assert matriz[:,col].nnz == 0 and v.ids == ("1","10","3","4")
    for linha, ident in enumerate(final.u_cmp):
        delta = matriz[linha] - v.matriz[v.ids.index(ident)]
        assert delta.nnz == 0
    assert np.all(v.matriz.multiply(v.matriz).sum(axis=1).A1 > 0)
    assert list(via.motivos) == ["|U_cmp| = 2 abaixo do mínimo de 30", "arestas elegíveis do grafo induzido = 1 abaixo do mínimo de 10"]
    assert all(r["decisao_de_uso"] == "entra_no_grafo_induzido" for r in regs)
    assert final.registros[0]["situacao_no_grafo_induzido"] == "extremo_fora_de_u_corpus"
    assert antes == {p.name:p.read_bytes() for p in caminho.iterdir()}


@pytest.mark.parametrize("zero", [False,True])
def test_trinta_para_vinte_oito_recalcula_limiar(tmp_path,zero):
    pares = [(str(i),str(i+1)) for i in range(1,30,2)]
    textos = {str(i): f"Revoga a Lei {i+1}/2000." if i%2 else f"Pesquisa sintetica documento {i}." for i in range(1,31)}
    if zero: textos["2"] = "de a o as"
    inicial,final,v,matriz,via,regs,corpus,cmp = cadeia(fonte(tmp_path,textos,pares))
    assert avaliar_viabilidade(len(inicial.u_cmp),len(inicial.arestas)).viavel
    assert len(final.u_cmp) == (28 if zero else 30) and len(final.arestas) == (14 if zero else 15)
    assert via.viavel is (not zero)
    assert list(via.motivos) == (["|U_cmp| = 28 abaixo do mínimo de 30"] if zero else [])
    assert matriz.shape[0] == len(final.u_cmp) and set(final.u_cmp) <= set(v.ids)
    assert final.isolados == (("1",) if zero else ())


def test_reproducao_csr_ordem_identidade_e_fallback(tmp_path):
    textos={"1":"Revoga a Lei 2/2000.","2":"de a o as","10":"Pesquisa sintetica duplicada.","3":"Pesquisa sintetica duplicada."}
    a=cadeia(fonte(tmp_path/"a",textos,[("1","2")]))
    b=cadeia(fonte(tmp_path/"b",textos,[("1","2")],invertida=True))
    va,vb=a[2],b[2]
    assert va.ids==vb.ids==("1","10","3") and va.vocabulario==vb.vocabulario
    assert va.duplicados==vb.duplicados==(("10","3"),)
    assert np.array_equal(va.matriz.indptr,vb.matriz.indptr) and np.array_equal(va.matriz.indices,vb.matriz.indices)
    np.testing.assert_allclose(va.matriz.data,vb.matriz.data,rtol=0,atol=1e-12)
    assert a[1]==b[1] and a[4]==b[4]
    # Fallback e API existente; nao modificar retrato exportado para misturar identidades.
    fallback=vetorizar([{"id_norma":"1","full_text":"","ementa":"e","chunks":[
        {"chunk_id":"1-chunk-0001","split":1,"texto":"ensino"},
        {"chunk_id":"1-chunk-0000","split":0,"texto":"pesquisa"}]}])
    assert fallback.ids==("1",) and fallback.origem_texto=={"1":"chunks"}
    assert fallback.vocabulario==("ensino","pesquisa","pesquisa ensino")


def test_vazio_api_e_recusas_reais_sem_etapas_posteriores():
    ns=[{"id_norma":"1","full_text":"de a o as","ementa":"e","chunks":[]},
        {"id_norma":"2","full_text":"x y z","ementa":"e","chunks":[]}]
    v=vetorizar(ns)
    assert v.estado=="inconclusivo" and v.matriz is None and v.ids==()
    assert [e["id_norma"] for e in v.excluidos]==["1","2"]
    assert v.motivo=="vocabulário vazio: nenhum texto restou com termo após stopwords e tokens de 2+ caracteres"
    with pytest.raises(ValueError): vetorizar([ns[0],copy.deepcopy(ns[0])])
    with pytest.raises(ValueError): construir_grafo_induzido(["1"],[{"id_origem":"1","id_destino":"1","tipo":"REVOGA","decisao_de_uso":"entra_no_grafo_induzido"}])


def test_universo_vazio_e_exclusoes_antes_fit(tmp_path, monkeypatch):
    vazio = cadeia(fonte(tmp_path / "vazio", {}, []))
    assert vazio[6] == vazio[7] == vazio[1].nos == vazio[1].u_cmp == ()
    assert vazio[2].matriz is None and vazio[3] is None and not vazio[4].viavel
    # APIs em memoria: auditoria e a dona das exclusoes por identidade/texto.
    normas = [
        {"id_norma":"1","full_text":"termoidentidadeausente","ementa":"e","chunks":[]},
        {"id_norma":"2","full_text":"termoigualementa","ementa":"termoigualementa",
         "chunks":[{"chunk_id":"2-chunk-0000","split":0,"texto":"LEI Nº 2/2000"}]},
        {"id_norma":"10","full_text":"pesquisa ensino","ementa":"e",
         "chunks":[{"chunk_id":"10-chunk-0000","split":0,"texto":"LEI Nº 10/2000"}]},
    ]
    aud = auditar_normas(normas)
    fixado = tuple(aud.u_corpus)
    assert fixado == ("10",)
    recebidos = []
    original = TfidfVectorizer.fit_transform
    def observar(self, documentos, *args, **kwargs):
        documentos = list(documentos); recebidos.extend(documentos)
        assert fixado == ("10",)  # fixacao anterior ao ajuste
        return original(self, documentos, *args, **kwargs)
    monkeypatch.setattr(TfidfVectorizer,"fit_transform",observar)
    v = vetorizar([n for n in normas if n["id_norma"] in fixado])
    assert recebidos == ["pesquisa ensino"] and v.ids == fixado
    assert "termoidentidadeausente" not in v.vocabulario and "termoigualementa" not in v.vocabulario
