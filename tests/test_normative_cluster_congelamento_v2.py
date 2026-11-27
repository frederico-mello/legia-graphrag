"""Selecao v2 somente por metadados ficticios monkeypatched; nao ativa repo."""
from pathlib import Path
import hashlib

import pytest
from src.normative_cluster import congelamento as cg

CAMPOS=('REGRAS_V2_SHA256','REGRAS_V2_EMITIDA_EM_UTC','COMMIT_REGRAS_V2','CAMINHO_REGRAS_V2','VERSAO_REGRAS_V2')


@pytest.fixture(autouse=True)
def referencia_inativa_da_fixture(monkeypatch):
    # Testar o mecanismo pre-ativacao sem alterar as referencias reais no disco.
    for nome in cg.CAMPOS_ATIVACAO_V2:
        monkeypatch.delattr(cg, nome, raising=False)


@pytest.fixture
def ativa(tmp_path,monkeypatch):
    pasta=tmp_path/'congelado';pasta.mkdir()
    copia=pasta/'regras_v2.md';copia.write_bytes(cg.ler_regras_v1())
    monkeypatch.setattr(cg,'_caminho_v2',lambda:copia)
    valores=(hashlib.sha256(copia.read_bytes()).hexdigest(),'2026-11-17T20:00:00Z','a'*40,copia,'v2')
    for nome,valor in zip(CAMPOS,valores):monkeypatch.setattr(cg,nome,valor,raising=False)
    return copia


def test_v1_sem_campos_identico():
    assert not any(hasattr(cg,n) for n in CAMPOS)
    b=cg.bloco_congelamento()
    assert b['regras']['versao']=='v1' and 'emitida_em_utc' not in b['regras']
    assert b['lexico']['verificado_contra']=='regras.md, seção 9, v1'


@pytest.mark.parametrize('nome',CAMPOS)
def test_metadado_parcial_recusa(monkeypatch,nome):
    monkeypatch.setattr(cg,nome,None,raising=False)
    with pytest.raises(cg.CongelamentoDivergente):cg.bloco_congelamento()


def test_v2_manifest_e_guarda(ativa):
    b=cg.bloco_congelamento()
    assert b['regras']['versao']=='v2' and b['regras']['emitida_em_utc']=='2026-11-17T20:00:00Z'
    assert b['regras']['congelada_em_commit']=='a'*40
    assert b['lexico']['verificado_contra']=='regras.md, seção 9, v2'
    cg.exigir_v2({'congelamento':b})
    with pytest.raises(cg.CongelamentoDivergente):cg.exigir_v2({'congelamento':{'regras':{'versao':'v1'}}})


@pytest.mark.parametrize('caso',['ausente','alterada','data','versao','caminho','commit','hash','link'])
def test_v2_invalida_sem_fallback(ativa,monkeypatch,caso):
    if caso=='ausente':ativa.unlink()
    elif caso=='alterada':ativa.write_bytes(b'alterada')
    elif caso=='link':ativa.unlink();ativa.symlink_to(cg.CAMINHO_REGRAS_V1)
    else:
        nome={'data':'REGRAS_V2_EMITIDA_EM_UTC','versao':'VERSAO_REGRAS_V2','caminho':'CAMINHO_REGRAS_V2',
              'commit':'COMMIT_REGRAS_V2','hash':'REGRAS_V2_SHA256'}[caso]
        monkeypatch.setattr(cg,nome,'invalido')
    with pytest.raises(cg.CongelamentoDivergente):cg.bloco_congelamento()


def test_v1_sorteio_recusado():
    with pytest.raises(cg.CongelamentoDivergente):cg.exigir_v2({'congelamento':cg.bloco_congelamento()})


def test_copia_sozinha_nao_ativa(tmp_path):
    copia=tmp_path/'regras_v2.md';copia.write_bytes(b'fixture')
    assert cg.bloco_congelamento()['regras']['versao']=='v1'


def test_guarda_valida_copia_antes_manifesto(ativa,monkeypatch):
    ativa.write_bytes(b'adulterada')
    class NaoConsultar(dict):
        def get(self,*a):pytest.fail('manifesto consultado antes copia')
    with pytest.raises(cg.CongelamentoDivergente,match='copia v2 divergente'):cg.exigir_v2(NaoConsultar())


def test_archive_documento_vivo_nao_e_lido(ativa,monkeypatch):
    original=Path.read_bytes
    def ler(p):
        if p.name=='regras.md':pytest.fail('leu documento vivo')
        return original(p)
    monkeypatch.setattr(Path,'read_bytes',ler)
    assert cg.bloco_congelamento()['regras']['versao']=='v2'


def test_produtores_leitores_v2_e_recusa_v1(tmp_path,monkeypatch,ativa):
    from src.normative_cluster.acesso import AcessoLeitura
    from src.normative_cluster.driver_sintetico import FakeDriver
    from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
    from src.normative_cluster.exportacao import exportar_retrato
    from src.normative_cluster.leitura_local import ler_retrato_sintetico,LeituraLocalRecusada
    from src.normative_cluster.preparacao_relacoes import preparar_relacoes
    from src.normative_cluster.viabilidade_local import avaliar_retrato
    from src.normative_cluster.preparacao_vetores import preparar_vetores
    from src.normative_cluster.leitor_preparacao import ler_preparacao_sintetica
    from src.normative_cluster.comparacao_operacional import comparar_preparacao
    import json
    a=AcessoLeitura(FakeDriver(gerar_grafo_sintetico()),'sintetico',host='sintetico.invalid',ambiente='sintetico')
    # Referencia v1 de fixture produzida antes de metadados ficticios v2.
    valores={n:getattr(cg,n) for n in CAMPOS}
    for n in CAMPOS:monkeypatch.delattr(cg,n)
    velho=exportar_retrato(a,tmp_path/'v1','base',versoes={})
    for n,v in valores.items():monkeypatch.setattr(cg,n,v,raising=False)
    with pytest.raises(LeituraLocalRecusada):ler_retrato_sintetico(velho)
    base=exportar_retrato(a,tmp_path/'v2','base',versoes={})
    recebido=ler_retrato_sintetico(base)
    assert recebido.manifesto['congelamento']['regras']['versao']=='v2'
    preparar_relacoes(base,tmp_path/'v2','relacoes')
    avaliar_retrato(base,tmp_path/'v2','viabilidade')
    vetores=Path(preparar_vetores(base,tmp_path/'v2','vetores').resumo['destino'])
    recebido=ler_preparacao_sintetica(vetores)
    assert recebido.manifesto['congelamento']['regras']['emitida_em_utc']=='2026-11-17T20:00:00Z'
    resultado=comparar_preparacao(vetores,tmp_path/'v2','comparacao')
    assert resultado.resumo['estado_principal']['estado']=='inconclusivo'
    for d in (tmp_path/'v2'/'normative-cluster-comparison').iterdir():
        m=json.loads((d/'manifest.json').read_bytes())
        assert m['congelamento']['regras']['versao']=='v2'
        assert m['congelamento']['lexico']['verificado_contra']=='regras.md, seção 9, v2'


@pytest.mark.parametrize('manifesto',[None,{}, {'congelamento':None},{'congelamento':[]},
    {'congelamento':{'regras':None}},{'congelamento':{'regras':{'versao':'v2','sha256':'0'*64}}}])
def test_manifesto_malformado_recusado(ativa,manifesto):
    with pytest.raises(cg.CongelamentoDivergente):cg.exigir_v2(manifesto)


def test_lexico_e_stopwords_v2_nao_relaxados(ativa):
    from src.normative_cluster.lexico_verificacao import LexicoDivergente
    with pytest.raises(cg.CongelamentoDivergente):cg.bloco_congelamento(stopwords_bytes=b'fixture')
    with pytest.raises(LexicoDivergente):cg.bloco_congelamento(lexico_bytes=b'{}')
