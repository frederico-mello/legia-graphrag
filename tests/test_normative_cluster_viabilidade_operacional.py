"""Diagnostico preliminar operacional: nao executa nem libera o estudo."""
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.normative_cluster import __main__ as cli
from src.normative_cluster import grafo
from src.normative_cluster.acesso import AcessoLeitura
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico

AGORA = datetime(2026, 11, 17, 12, tzinfo=timezone.utc)


def fonte(tmp_path, n):
    base = gerar_grafo_sintetico()
    pares = [(i, i + 1) for i in range(1, n, 2)]
    if n == 29: pares.append((29, 28))
    normas = tuple(dict(base.normas[0], id_norma=str(i), full_text=
                        next((f"Revoga a Lei {d}/2000." for o, d in pares if o == i), f"Corpo sintetico {i}."),
                        ementa=f"Ementa sintetica {i}.") for i in range(1, n + 1))
    chunks = tuple({"id_norma": str(i), "chunk_id": f"{i}-chunk-0000", "split": 0,
                    "texto": f"LEI Nº {i}/2000"} for i in range(1, n + 1))
    rs = tuple({"id_origem": str(o), "id_destino": str(d), "tipo": "REVOGA", "propriedades": {}} for o, d in pares)
    base = replace(base, normas=normas, chunks=chunks, next_chunk=(), relacoes_normativas=rs)
    a = AcessoLeitura(FakeDriver(base), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    return exportar_retrato(a, tmp_path / "fonte", "entrada", agora=AGORA, versoes={})


def rodar(entrada, raiz, capsys, ident="saida", extra=()):
    codigo = cli.main(["avaliar-viabilidade", "--retrato", str(entrada), "--raiz", str(raiz),
                       "--exec-id", ident, "--agora", AGORA.isoformat(), "--json", *extra])
    captura = capsys.readouterr()
    return codigo, captura.out, captura.err


@pytest.mark.parametrize("n,incidentes,arestas,estado", [(0, 0, 0, "inconclusivo"), (3, 2, 1, "inconclusivo"),
                                                        (29, 29, 15, "inconclusivo"), (30, 30, 15, "limiar_atendido")])
def test_diagnostico_completo_zero_inconclusivo( tmp_path, capsys, n, incidentes, arestas, estado):
    entrada = fonte(tmp_path, n)
    codigo, out, err = rodar(entrada, tmp_path / "saida", capsys)
    assert codigo == 0 and err == ""
    stdout = json.loads(out)
    assert stdout["estado_viabilidade"] == estado and stdout["resultado_principal"] == "nao_executado"


def test_recusa_especifica_grafo_compativel_valueerror():
    with pytest.raises(grafo.ContratoGrafoInvalido):
        grafo.construir_grafo_induzido(["1", "1"], [])
    assert issubclass(grafo.ContratoGrafoInvalido, ValueError)


def test_schema_repeticao_hashes_permissoes_e_uma_conclusao(tmp_path, capsys, monkeypatch):
    import hashlib
    import stat
    from src.normative_cluster.diretorio import DiretorioExecucao
    entrada = fonte(tmp_path, 3)
    antes = {p.name: p.read_bytes() for p in entrada.iterdir()}
    concluir = DiretorioExecucao.concluir
    chamadas = []
    def contar(d, m):
        chamadas.append(m)
        return concluir(d, m)
    monkeypatch.setattr(DiretorioExecucao, "concluir", contar)
    resultados = []
    for ident in ("a", "b"):
        code, out, err = rodar(entrada, tmp_path / "saida", capsys, ident)
        assert code == 0 and err == ""
        stdout = json.loads(out)
        assert set(stdout) == {"estado", "operacao", "ambiente", "sintetico", "snapshot_id", "fase", "estado_viabilidade", "resultado_principal", "destino"}
        pasta = Path(stdout["destino"])
        assert sorted(p.name for p in pasta.iterdir()) == ["config.json", "manifest.json", "viabilidade.json"]
        m = json.loads((pasta / "manifest.json").read_bytes())
        v = json.loads((pasta / "viabilidade.json").read_bytes())
        assert set(v) == {"schema_version", "sintetico", "ambiente", "snapshot_id", "fase", "estado", "viavel", "motivos", "limiares", "unidades", "universos_preliminares", "arestas", "contagens", "cobertura", "resultado_principal", "decisao_humana_necessaria", "bloqueios"}
        assert v["universos_preliminares"] == {"u_corpus": ["1", "2", "3"], "u_cmp": ["1", "2"], "isolados": ["3"]}
        assert v["arestas"] == [["1", "2"]] and v["cobertura"] == {"numerador": 2, "denominador": 3, "percentual": 100 * 2 / 3}
        assert v["motivos"] == ["|U_cmp| = 2 abaixo do mínimo de 30", "arestas elegíveis do grafo induzido = 1 abaixo do mínimo de 10"]
        assert [c["id"] for c in m["verificacoes"]] == ["V1", "V2", "V3", "V4", "V5"]
        assert all(c["resultado"] == "ok" for c in m["verificacoes"])
        assert stat.S_IMODE(pasta.stat().st_mode) == 0o700
        for nome in ("config.json", "viabilidade.json"):
            b = (pasta / nome).read_bytes()
            assert m["arquivos"][nome] == {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "registros": 1}
            assert m["varredura_credenciais"]["arquivos"][nome] == {"escopo": "sistema", "achados": []}
            assert stat.S_IMODE((pasta / nome).stat().st_mode) == 0o600
        assert m["entrada"]["manifesto_sha256"] == hashlib.sha256(antes["manifest.json"]).hexdigest()
        resultados.append((pasta / "viabilidade.json").read_bytes())
    assert len(chamadas) == 2 and resultados[0] == resultados[1]
    assert antes == {p.name: p.read_bytes() for p in entrada.iterdir()}
    code, out, _ = rodar(entrada, tmp_path / "saida", capsys, "a")
    assert code == 5 and out == ""


@pytest.mark.parametrize("campo", ["nos", "u_cmp", "isolados", "arestas", "contagens", "registros"])
def test_v4_adulteracao_grafo_sem_reserva(tmp_path, capsys, monkeypatch, campo):
    from src.normative_cluster import viabilidade_local as v
    entrada = fonte(tmp_path, 3)
    original = v.construir_grafo_induzido
    def adulterar(*args):
        g = original(*args)
        valor = dict(g.contagens, arestas_simples=99) if campo == "contagens" else ()
        return replace(g, **{campo: valor})
    monkeypatch.setattr(v, "construir_grafo_induzido", adulterar)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 4 and out == "" and not raiz.exists()


@pytest.mark.parametrize("nome", ["config.json", "viabilidade.json"])
@pytest.mark.parametrize("fase", ["write", "read", "segredo"])
def test_falhas_produtos(tmp_path, capsys, monkeypatch, nome, fase):
    from src.normative_cluster.diretorio import DiretorioExecucao
    entrada = fonte(tmp_path, 3)
    escrever, ler, scan = DiretorioExecucao.escrever, DiretorioExecucao.ler, DiretorioExecucao.relatorio_varredura
    instancias = []
    def escrita(d, n, b, **kw):
        if n == nome and fase == "write":
            escrever(d, n, b[:3], **kw)
            raise OSError("nao-ecoar")
        return escrever(d, n, b, **kw)
    def leitura(d, n):
        b = ler(d, n)
        return b + b"x" if n == nome and fase == "read" else b
    def varrer(d):
        if fase == "segredo" and not instancias:
            instancias.append(d)
            with (d.temporario / nome).open("ab") as f: f.write(b"\npassword: segredo-sintetico123\n")
        return scan(d)
    monkeypatch.setattr(DiretorioExecucao, "escrever", escrita)
    monkeypatch.setattr(DiretorioExecucao, "ler", leitura)
    monkeypatch.setattr(DiretorioExecucao, "relatorio_varredura", varrer)
    code, out, err = rodar(entrada, tmp_path / "saida", capsys)
    assert code == {"write": 1, "read": 4, "segredo": 7}[fase] and out == ""
    assert "nao-ecoar" not in err and "segredo-sintetico123" not in err
    if fase == "segredo": assert list(instancias[0].destino.iterdir()) == []


@pytest.mark.parametrize("fase", ["manifest", "scan", "rename", "permissao"])
def test_finalizacao_residuos_e_permissao_saida(tmp_path, capsys, monkeypatch, fase):
    from src.normative_cluster.diretorio import DiretorioExecucao
    import os
    entrada = fonte(tmp_path, 3)
    escrever = DiretorioExecucao.escrever
    def falha(*args, **kw): raise OSError("falha sintetica")
    def escrita(d, nome, b, **kw):
        if fase == "permissao": raise PermissionError("saida")
        if fase == "manifest" and nome == "manifest.json": falha()
        return escrever(d, nome, b, **kw)
    monkeypatch.setattr(DiretorioExecucao, "escrever", escrita)
    if fase == "scan": monkeypatch.setattr(DiretorioExecucao, "relatorio_varredura", falha)
    if fase == "rename": monkeypatch.setattr(os, "rename", falha)
    code, out, _ = rodar(entrada, tmp_path / "saida", capsys)
    assert code == {"manifest": 1, "scan": 1, "rename": 5, "permissao": 6}[fase] and out == ""
    base = tmp_path / "saida" / "normative-cluster-comparison"
    assert list((base / "saida").iterdir()) == []
    assert any(p.name.startswith(".tmp-") for p in base.iterdir())


@pytest.mark.parametrize("bug", [False, True])
def test_recusa_real_grafo_quatro_bug_um(tmp_path, capsys, monkeypatch, bug):
    from src.normative_cluster import viabilidade_local as v
    entrada = fonte(tmp_path, 3)
    if bug:
        def falhar(*args): raise ValueError("bug-nao-ecoar")
        monkeypatch.setattr(v, "construir_grafo_induzido", falhar)
    else:
        original = v.derivar_registros
        def invalido(*args):
            rs = original(*args); rs[0]["situacao_no_grafo_induzido"] = "incluida"; return rs
        monkeypatch.setattr(v, "derivar_registros", invalido)
    raiz = tmp_path / "saida"
    code, out, err = rodar(entrada, raiz, capsys)
    assert code == (1 if bug else 4) and out == "" and not raiz.exists() and "bug-nao-ecoar" not in err


@pytest.fixture(autouse=True)
def etapas_posteriores_proibidas(monkeypatch):
    from src.normative_cluster import agrupamento, comunidades, comparacao, vetorizacao
    def proibido(*args, **kw): pytest.fail("analise posterior executada")
    for m, n in ((agrupamento, "selecionar_k"), (comunidades, "detectar_comunidades"),
                 (comparacao, "comparar_particoes"), (vetorizacao, "vetorizar")):
        monkeypatch.setattr(m, n, proibido)


def test_precedencia_real_guarda_io_e_sobreposicao(tmp_path, capsys, monkeypatch):
    from src.normative_cluster import viabilidade_local as v
    entrada = fonte(tmp_path, 0)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, entrada, capsys)
    assert code == 6 and out == ""
    m = json.loads((entrada / "manifest.json").read_bytes()); m["ambiente"] = "real"
    (entrada / "manifest.json").write_text(json.dumps(m))
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 9 and out == "" and not raiz.exists()
    def guarda(): raise cli.cg.CongelamentoDivergente("nao-ecoar")
    monkeypatch.setattr(v, "bloco_congelamento", guarda)
    code, out, err = rodar(entrada, raiz, capsys)
    assert code == 3 and out == "" and "nao-ecoar" not in err


def test_io_entrada_um_e_ajuda_retrato_base(tmp_path, capsys, monkeypatch):
    from src.normative_cluster import viabilidade_local as v
    def ilegivel(*args): raise PermissionError("entrada")
    monkeypatch.setattr(v, "ler_retrato_sintetico", ilegivel)
    code, out, _ = rodar(tmp_path / "entrada", tmp_path / "saida", capsys)
    assert code == 1 and out == "" and not (tmp_path / "saida").exists()
    assert cli.main(["avaliar-viabilidade", "--help"]) == 0
    texto = capsys.readouterr().out
    assert "retrato-base" in texto and "nao produtos" in texto


def test_zero_schema_e_texto_inconclusivo(tmp_path, capsys):
    entrada = fonte(tmp_path, 0)
    code, out, _ = rodar(entrada, tmp_path / "saida", capsys)
    assert code == 0
    d = json.loads((Path(json.loads(out)["destino"]) / "viabilidade.json").read_bytes())
    assert d["cobertura"] == {"numerador": 0, "denominador": 0, "percentual": None}
    assert d["viavel"] is False and d["decisao_humana_necessaria"] is True
    assert len(d["motivos"]) == 2 and d["bloqueios"] == ["vetorizacao_e_etapas_analiticas_nao_executadas", "execucao_empirica_nao_autorizada"]
    code = cli.main(["avaliar-viabilidade", "--retrato", str(entrada), "--raiz", str(tmp_path / "texto"), "--exec-id", "saida"])
    texto = capsys.readouterr().out
    assert code == 0 and "inconclusivo" in texto and "estudo nao executado" in texto and "abaixo do mínimo" in texto


def test_v4_caso_duplicatas_auto_fora_universo(tmp_path, capsys):
    base = gerar_grafo_sintetico()
    textos = {"1": "Revoga e altera a Lei 2/2000.", "2": "Revoga a Lei 1/2000.",
              "3": "Revoga a Lei 4/2000.", "4": "Corpo excluido.", "5": "Corpo isolado."}
    ns = tuple(dict(base.normas[0], id_norma=i, full_text=t, ementa=t if i == "4" else "ementa") for i,t in textos.items())
    cs = tuple({"id_norma": i, "chunk_id": i+"-chunk-0000", "split": 0, "texto": f"LEI Nº {i}/2000"} for i in textos)
    pares = [("1","2","REVOGA"),("1","2","REVOGA"),("1","2","ALTERA"),("2","1","REVOGA"),("1","1","REVOGA"),("3","4","REVOGA")]
    rs = tuple({"id_origem":o,"id_destino":d,"tipo":t,"propriedades":{}} for o,d,t in pares)
    base = replace(base,normas=ns,chunks=cs,next_chunk=(),relacoes_normativas=rs)
    a = AcessoLeitura(FakeDriver(base), "sintetico", host="sintetico.invalid", ambiente="sintetico")
    entrada = exportar_retrato(a,tmp_path/"fonte","entrada",versoes={})
    code,out,_ = rodar(entrada,tmp_path/"saida",capsys)
    assert code == 0
    d = json.loads((Path(json.loads(out)["destino"])/"viabilidade.json").read_bytes())
    assert d["arestas"] == [["1","2"]] and d["universos_preliminares"]["isolados"] == ["3","5"]
    assert d["contagens"]["registros_que_entram"] == 4 and d["contagens"]["arestas_simples"] == 1
    assert d["contagens"]["relacoes_consolidadas"] == 3 and d["contagens"]["autorrelacoes_excluidas"] == 1
    assert d["contagens"]["extremo_fora_de_u_corpus"] == 1


@pytest.mark.parametrize("campo", ["contagens", "universos", "arestas", "limiares", "snapshot", "schema", "bool_int"])
def test_projecao_adulterada_recusada_antes_reserva(tmp_path, capsys, monkeypatch, campo):
    from src.normative_cluster import viabilidade_local as v
    entrada = fonte(tmp_path, 3)
    original = v._diagnostico
    def adulterar(*args):
        d = original(*args)
        if campo == "contagens": d["contagens"]["arestas_simples"] = 99
        elif campo == "universos": d["universos_preliminares"]["u_cmp"] = []
        elif campo == "arestas": d["arestas"] = []
        elif campo == "limiares": d["limiares"]["min_u_cmp"] = 1
        elif campo == "snapshot": d["snapshot_id"] = "outro"
        elif campo == "schema": d["extra"] = True
        else: d["contagens"]["arestas_simples"] = True
        return d
    monkeypatch.setattr(v, "_diagnostico", adulterar)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 4 and out == "" and not raiz.exists()


def test_permissao_validacao_saida_seis(tmp_path, capsys, monkeypatch):
    from src.normative_cluster import viabilidade_local as v
    entrada = fonte(tmp_path, 3)
    def negar(*args): raise PermissionError("EACCES saida")
    monkeypatch.setattr(v, "preparar_destino", negar)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 6 and out == "" and not raiz.exists()


def test_texto_nao_rele_resultado_publicado(tmp_path, capsys, monkeypatch):
    entrada = fonte(tmp_path, 3)
    original = Path.read_bytes
    def nao_reler(caminho):
        if caminho.name == "viabilidade.json":
            pytest.fail("releitura apos publicacao")
        return original(caminho)
    monkeypatch.setattr(Path, "read_bytes", nao_reler)
    code = cli.main(["avaliar-viabilidade", "--retrato", str(entrada), "--raiz", str(tmp_path / "saida"), "--exec-id", "texto"])
    texto = capsys.readouterr().out
    assert code == 0 and "inconclusivo" in texto and "abaixo do mínimo" in texto


@pytest.mark.parametrize("campo,valor", [
    ("schema_version", "2"), ("sintetico", 1), ("ambiente", "real"), ("fase", "final"),
    ("estado", "limiar_atendido"), ("viavel", 0), ("motivos", []),
    ("unidades", {"arestas": "registros", "registros": "informativa"}),
    ("cobertura", {"numerador": True, "denominador": 3, "percentual": 100 * 2 / 3}),
    ("resultado_principal", "ok"), ("decisao_humana_necessaria", 1), ("bloqueios", []),
])
def test_schema_inteiro_projecao_conferido(tmp_path, capsys, monkeypatch, campo, valor):
    from src.normative_cluster import viabilidade_local as v
    entrada = fonte(tmp_path, 3)
    original = v._diagnostico
    def adulterar(*args):
        d = original(*args); d[campo] = valor; return d
    monkeypatch.setattr(v, "_diagnostico", adulterar)
    raiz = tmp_path / "saida"
    code, out, _ = rodar(entrada, raiz, capsys)
    assert code == 4 and out == "" and not raiz.exists()


@pytest.mark.parametrize('adulteracao',['motivo','extra','ausente','original_bool','aresta_tipo','situacao_tipo'])
def test_registro_estendido_schema_exato_todas_situacoes(adulteracao):
    from src.normative_cluster import viabilidade_local as v
    registros=[
        {'id_origem':'1','id_destino':'2','tipo':'REVOGA','decisao_de_uso':'entra_no_grafo_induzido','elegivel':True},
        {'id_origem':'1','id_destino':'2','tipo':'REVOGA','decisao_de_uso':'entra_no_grafo_induzido','elegivel':True},
        {'id_origem':'1','id_destino':'1','tipo':'REVOGA','decisao_de_uso':'nao_elegivel','motivo':'autorrelacao','elegivel':False},
        {'id_origem':'2','id_destino':'1','tipo':'ALTERA','decisao_de_uso':'nao_elegivel','motivo':'sem_evidencia_textual','elegivel':False},
        {'id_origem':'1','id_destino':'3','tipo':'REVOGA','decisao_de_uso':'elegivel_fora_do_grafo_induzido','motivo':'destino_fora_do_universo_corpus','elegivel':True},
    ]
    for universo in (['1','2'],['1','2','3']):
        g=grafo.construir_grafo_induzido(universo,registros)
        v._validar_grafo(universo,registros,g)
        for i in range(len(registros)):
            saidas=[dict(r) for r in g.registros]
            r=saidas[i]
            if adulteracao=='motivo':r['motivo_grafo']='inventado'
            elif adulteracao=='extra':r['extra']=0
            elif adulteracao=='ausente':del r['motivo_grafo']
            elif adulteracao=='original_bool':r['elegivel']=int(r['elegivel'])
            elif adulteracao=='aresta_tipo':r['aresta']=tuple(r['aresta']) if r['aresta'] is not None else []
            else:r['situacao_no_grafo_induzido']=True
            with pytest.raises(v.ViabilidadeInconsistente,match='registro_estendido'):
                v._validar_grafo(universo,registros,replace(g,registros=tuple(saidas)))
