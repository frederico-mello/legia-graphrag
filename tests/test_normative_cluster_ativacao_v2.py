"""Referencia documental v2 ativa; sem origem, credenciais ou sorteio."""
import hashlib
from pathlib import Path

from src.normative_cluster import congelamento as cg


def test_referencia_real_v2_e_v1_historica_preservada():
    copia=cg.CAMINHO_REGRAS_V2.read_bytes()
    assert hashlib.sha256(copia).hexdigest()==cg.REGRAS_V2_SHA256=='c02a186cc5d13ed1d7d885707b4f9523dcf9848f49c47cb1ce6f96a08056d7ba'
    assert hashlib.sha1(b'blob '+str(len(copia)).encode()+b'\0'+copia).hexdigest()=='52ea5e8fb79f58716532a00d081209235d25d255'
    assert b'**Registro da sele' not in copia
    assert hashlib.sha256(cg.ler_regras_v1()).hexdigest()==cg.REGRAS_V1_SHA256=='17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261'
    bloco=cg.bloco_congelamento()
    assert bloco['regras']==dict(documento='regras.md',versao='v2',
        copia='src/normative_cluster/congelado/regras_v2.md',sha256=cg.REGRAS_V2_SHA256,
        congelada_em_commit='fd4c3da1d6f226a0bb626c97c63e6e511333a4fb',
        validada=True,emitida_em_utc='2026-11-17T19:35:29Z')
    assert bloco['lexico']['verificado_contra']=='regras.md, seção 9, v2'
    assert bloco['lexico']['sha256']=='54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7'
    cg.exigir_v2({'congelamento':bloco})
