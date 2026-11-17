"""Vertical interna pre-vetorizacao; nao e produto, schema publico ou decisao empirica."""

import copy
import json
from dataclasses import replace

import pytest

from src.normative_cluster import agrupamento, comunidades, comparacao, vetorizacao
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.agrupamento import avaliar_viabilidade
from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.diretorio import serializar_json
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.grafo import construir_grafo_induzido
from src.normative_cluster.leitura_local import LeituraLocalRecusada, ler_retrato_sintetico
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.relacoes import derivar_registros
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico


@pytest.fixture(autouse=True)
def nao_executar_analise(monkeypatch):
    def proibido(*args, **kwargs):
        pytest.fail("etapa analitica posterior chamada pela prova de viabilidade")
    for modulo, nome in ((agrupamento, "selecionar_k"), (vetorizacao, "vetorizar"),
                         (comunidades, "detectar_comunidades"), (comparacao, "comparar_particoes")):
        monkeypatch.setattr(modulo, nome, proibido)


def fonte(tmp_path, n, pares, *, excluidos=(), invertida=False):
    base = gerar_grafo_sintetico()
    normas, chunks = [], []
    for i in range(1, n + 1):
        operacoes = [f"{'Altera' if t == 'ALTERA' else 'Revoga'} a Lei {d}/2000."
                     for o, d, t in pares if o == i]
        corpo = "\n".join(dict.fromkeys(operacoes)) or f"Corpo sintetico neutro {i}."
        normas.append(dict(base.normas[0], id_norma=str(i), full_text=corpo,
                           ementa=corpo if i in excluidos else f"Ementa sintetica {i}."))
        chunks.append({"id_norma": str(i), "chunk_id": f"{i}-chunk-0000", "split": 0,
                       "texto": f"LEI Nº {i}/2000"})
    relacoes = [{"id_origem": str(o), "id_destino": str(d), "tipo": t, "propriedades": {}}
                for o, d, t in pares]
    if invertida:
        normas.reverse()
        chunks.reverse()
        relacoes.reverse()
    grafo = replace(base, normas=tuple(normas), chunks=tuple(chunks), next_chunk=(),
                    relacoes_normativas=tuple(relacoes))
    acesso = AcessoLeitura(FakeDriver(grafo), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    return exportar_retrato(acesso, tmp_path / "fonte", "entrada", versoes={})


def derivar(caminho):
    entrada = ler_retrato_sintetico(caminho)
    auditoria = auditar_normas(entrada.normas)
    registros = derivar_registros(entrada.normas, auditoria, entrada.relacoes_normativas, carregar_lexico())
    return auditoria, registros


def diagnostico_interno(grafo):
    resultado = avaliar_viabilidade(len(grafo.u_cmp), len(grafo.arestas))
    # Projecao de prova, nao formato publico de viabilidade.json nem liberacao de gates.
    return {"sintetico": True, "fase": "anterior_vetorizacao", "resultado_principal": "nao_executado",
            "limiar_preliminar_atendido": resultado.viavel, "motivos": list(resultado.motivos),
            "nos_corpus": list(grafo.nos), "incidentes_antes_vetorizacao": list(grafo.u_cmp),
            "isolados": list(grafo.isolados), "arestas_simples": [list(a) for a in grafo.arestas]}


@pytest.mark.parametrize("n,pares,incidentes,arestas,viavel,motivos", [
    (0, [], 0, 0, False, ["|U_cmp| = 0 abaixo do mínimo de 30",
                          "arestas elegíveis do grafo induzido = 0 abaixo do mínimo de 10"]),
    (3, [(1, 2, "REVOGA")], 2, 1, False, ["|U_cmp| = 2 abaixo do mínimo de 30",
                                           "arestas elegíveis do grafo induzido = 1 abaixo do mínimo de 10"]),
    (29, [(i, i + 1, "REVOGA") for i in range(1, 28, 2)] + [(29, 28, "REVOGA")],
     29, 15, False, ["|U_cmp| = 29 abaixo do mínimo de 30"]),
    (30, [(i, i + 1, "REVOGA") for i in range(1, 30, 2)], 30, 15, True, []),
])
def test_vertical_fronteiras_factiveis_e_releitura(tmp_path, n, pares, incidentes, arestas, viavel, motivos):
    caminho = fonte(tmp_path, n, pares)
    antes = {p.name: p.read_bytes() for p in caminho.iterdir()}
    aud, registros = derivar(caminho)
    grafo = construir_grafo_induzido(aud.u_corpus, registros)
    assert len(grafo.nos) == n and len(grafo.u_cmp) == incidentes and len(grafo.arestas) == arestas
    assert grafo.contagens["arestas_simples"] == arestas
    assert grafo.contagens["registros_que_entram"] == len(pares)
    esperado_pares = sorted({tuple(sorted((str(o), str(d)))) for o, d, _ in pares})
    assert list(grafo.arestas) == esperado_pares
    prova = diagnostico_interno(grafo)
    assert prova["limiar_preliminar_atendido"] is viavel and prova["motivos"] == motivos
    assert prova["incidentes_antes_vetorizacao"] == sorted({i for a in esperado_pares for i in a})
    assert prova["isolados"] == (["3"] if n == 3 else [])
    arquivo = tmp_path / "diagnostico-interno.json"
    arquivo.write_bytes(serializar_json(prova))
    assert json.loads(arquivo.read_bytes()) == prova
    assert prova["resultado_principal"] == "nao_executado"
    assert antes == {p.name: p.read_bytes() for p in caminho.iterdir()}
    outro = fonte(tmp_path / "reordenada", n, pares, invertida=True)
    aud2, regs2 = derivar(outro)
    assert serializar_json(diagnostico_interno(construir_grafo_induzido(aud2.u_corpus, regs2))) == arquivo.read_bytes()


@pytest.mark.parametrize("nos,arestas,viavel,motivos", [
    (29, 10, False, ["|U_cmp| = 29 abaixo do mínimo de 30"]),
    (30, 9, False, ["arestas elegíveis do grafo induzido = 9 abaixo do mínimo de 10"]),
    (30, 10, True, []),
])
def test_bordas_escalares_sem_fabricar_grafo(nos, arestas, viavel, motivos):
    # Estes pares escalares nao sao alegados como grafos com todos os nos incidentes.
    resultado = avaliar_viabilidade(nos, arestas)
    assert resultado.viavel is viavel and list(resultado.motivos) == motivos


def test_duplicatas_direcoes_tipos_auto_e_fora_do_universo(tmp_path):
    pares = [(1, 2, "REVOGA"), (1, 2, "REVOGA"), (2, 1, "REVOGA"),
             (1, 2, "ALTERA"), (1, 1, "REVOGA"), (3, 4, "REVOGA")]
    aud, registros = derivar(fonte(tmp_path, 5, pares, excluidos=(4,)))
    originais = copy.deepcopy(registros)
    assert aud.u_corpus == ("1", "2", "3", "5")
    fora = next(r for r in registros if r["id_origem"] == "3")
    assert fora["decisao_de_uso"] == "elegivel_fora_do_grafo_induzido"
    assert fora["motivo"] == "destino_fora_do_universo_corpus"
    grafo = construir_grafo_induzido(aud.u_corpus, registros)
    assert grafo.arestas == (("1", "2"),) and grafo.u_cmp == ("1", "2")
    assert grafo.isolados == ("3", "5")
    assert grafo.contagens == {"nos_corpus": 4, "isolados_antes_da_exclusao": 2, "u_cmp": 2,
        "arestas_simples": 1, "registros_que_entram": 4, "relacoes_registradas": 6,
        "relacoes_incluidas": 1, "relacoes_consolidadas": 3, "autorrelacoes_excluidas": 1,
        "nao_elegiveis": 0, "extremo_fora_de_u_corpus": 1}
    assert registros == originais  # grafo acrescenta situacao na copia, nao reescreve decisao 2.2.
    assert next(r for r in grafo.registros if r["situacao_no_grafo_induzido"] == "incluida")["tipo"] == "ALTERA"
    assert diagnostico_interno(grafo)["motivos"] == ["|U_cmp| = 2 abaixo do mínimo de 30",
        "arestas elegíveis do grafo induzido = 1 abaixo do mínimo de 10"]


@pytest.mark.parametrize("caso", ["autorrelacao", "situacao", "universo_duplicado"])
def test_recusas_reais_do_grafo_sem_retorno_parcial(tmp_path, caso):
    aud, registros = derivar(fonte(tmp_path, 2, [(1, 2, "REVOGA")]))
    universo = aud.u_corpus
    if caso == "autorrelacao": registros[0]["id_destino"] = "1"
    elif caso == "situacao": registros[0]["situacao_no_grafo_induzido"] = "incluida"
    else: universo = (*universo, universo[0])
    with pytest.raises(ValueError):
        construir_grafo_induzido(universo, registros)
    # A API apenas retorna em memoria; nao ha promessa de exportacao atomica aqui.


@pytest.mark.parametrize("ambiente", ["real", "invalido"])
def test_entrada_recusada_antes_do_consumidor(tmp_path, monkeypatch, ambiente):
    caminho = fonte(tmp_path, 2, [(1, 2, "REVOGA")])
    m = json.loads((caminho / "manifest.json").read_bytes())
    m["ambiente"] = "real" if ambiente == "real" else None
    (caminho / "manifest.json").write_bytes(serializar_json(m))
    def proibido(*args): pytest.fail("auditoria chamada apos recusa de entrada")
    monkeypatch.setitem(derivar.__globals__, "auditar_normas", proibido)
    with pytest.raises(LeituraLocalRecusada):
        derivar(caminho)
