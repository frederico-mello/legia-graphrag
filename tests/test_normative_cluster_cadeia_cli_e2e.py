"""Tres CLIs reais em processos isolados; fixture so substitui o gerador exportado."""
import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
AGORA = '2026-11-17T12:00:00+00:00'
EXPORTAR_FIXTURE = r'''
import runpy, sys
from dataclasses import replace
from src.normative_cluster import retrato_sintetico as fonte
base = fonte.gerar_grafo_sintetico()
modo = sys.argv.pop(1)
n = 30 if modo == 'viavel' else 2
grupos = [range(i,i+10) for i in (1,11,21)] if n == 30 else []
pares = [(o,d) for g in grupos for o in g for d in g if o < d]
temas = ('ensino docente graduacao disciplina','orcamento financeiro dotacao despesa',
         'servidor carreira aposentadoria vencimento')
normas, chunks = [], []
for i in range(1,n+1):
    texto = 'de a o as' if modo == 'zero' else temas[(i-1)//10]+'. '+ ' '.join(
        f'Revoga a Lei {d}/2000.' for o,d in pares if o == i)
    normas.append(dict(base.normas[0],id_norma=str(i),full_text=texto,ementa='Ementa sintetica distinta.'))
    chunks.append(dict(id_norma=str(i),chunk_id=f'{i}-chunk-0000',split=0,texto=f'LEI Nº {i}/2000'))
relacoes = tuple(dict(id_origem=str(o),id_destino=str(d),tipo='REVOGA',propriedades={}) for o,d in pares)
fixture = replace(base,normas=tuple(normas),chunks=tuple(chunks),next_chunk=(),relacoes_normativas=relacoes)
fonte.gerar_grafo_sintetico = lambda semente: fixture
sys.argv[0] = 'src.normative_cluster'
runpy.run_module('src.normative_cluster',run_name='__main__',alter_sys=True)
'''
COMPARAR_SEM_REFIT = r'''
import runpy, sys
from sklearn.feature_extraction.text import TfidfVectorizer
from src.normative_cluster import vetorizacao
def proibido(*args,**kwargs):
    raise AssertionError('refit TFIDF no consumidor persistido')
vetorizacao.vetorizar = proibido
TfidfVectorizer.fit = proibido
TfidfVectorizer.fit_transform = proibido
sys.argv[0] = 'src.normative_cluster'
runpy.run_module('src.normative_cluster',run_name='__main__',alter_sys=True)
'''


def executar(comando):
    r = subprocess.run(comando, cwd=REPO, env=dict(os.environ), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert r.stderr == ''
    obj = json.loads(r.stdout)
    assert obj['estado'] == 'concluido' and obj['ambiente'] == 'sintetico'
    destino = Path(obj['destino'])
    assert destino.is_dir()
    return destino, obj


def conferir_arquivos(pasta):
    manifesto = json.loads((pasta/'manifest.json').read_bytes())
    assert manifesto['estado'] == 'concluido'
    assert set(p.name for p in pasta.iterdir()) == set(manifesto['arquivos']) | {'manifest.json'}
    assert manifesto['congelamento']['regras']['versao'] == 'v1'
    for nome, meta in manifesto['arquivos'].items():
        dados = (pasta/nome).read_bytes()
        assert meta['sha256'] == hashlib.sha256(dados).hexdigest() and meta['bytes'] == len(dados)
        if nome.endswith('.jsonl'):
            quantidade = len(dados.splitlines())
        elif nome.endswith('.csv'):
            with (pasta/nome).open(encoding='utf-8',newline='') as f:
                quantidade = len(list(csv.DictReader(f)))
        elif nome.endswith('.txt'):
            quantidade = len(dados.splitlines())
        else:
            quantidade = 1
        assert meta['registros'] == quantidade
    return manifesto


@pytest.mark.parametrize('modo,estado', [('viavel','ok'),('zero','inconclusivo')])
def test_exportar_vetores_comparar_cli_persistida_repetivel(tmp_path, modo, estado):
    resultados = []
    for ident in ('a','b'):
        raiz = tmp_path/ident
        comum = ['--agora',AGORA,'--json']
        base, out_base = executar([sys.executable,'-c',EXPORTAR_FIXTURE,modo,'exportar','--fonte','sintetica',
            '--exec-id','base','--raiz',str(raiz),*comum])
        m_base = conferir_arquivos(base)
        bytes_base = {p.name:p.read_bytes() for p in base.iterdir()}
        vetores, out_vetores = executar([sys.executable,'-m','src.normative_cluster','preparar-vetores',
            '--retrato',str(base),'--exec-id','vetores','--raiz',str(raiz),*comum])
        m_vetores = conferir_arquivos(vetores)
        bytes_vetores = {p.name:p.read_bytes() for p in vetores.iterdir()}
        assert m_vetores['entrada']['manifesto_sha256'] == hashlib.sha256(bytes_base['manifest.json']).hexdigest()
        assert m_vetores['entrada']['snapshot_id'] == m_base['snapshot_id'] == out_base.get('snapshot_id',m_base['snapshot_id'])
        for nome, meta in m_vetores['entrada']['arquivos'].items():
            assert meta == m_base['arquivos'][nome]
        saida, stdout = executar([sys.executable,'-c',COMPARAR_SEM_REFIT,'comparar-agrupamentos',
            '--preparacao',str(vetores),'--exec-id','comparacao','--raiz',str(raiz),*comum])
        m_saida = conferir_arquivos(saida)
        assert len(stdout) == len(out_vetores) == 9
        assert stdout['estado_principal']['estado'] == estado and stdout['resultado_empirico'] == 'nao_executado'
        assert m_saida['entrada']['manifesto_preparacao_sha256'] == hashlib.sha256(bytes_vetores['manifest.json']).hexdigest()
        assert m_saida['entrada']['snapshot_id'] == m_vetores['snapshot_id'] == m_base['snapshot_id']
        for nome, meta in m_saida['entrada']['arquivos'].items():
            assert meta == {k:m_vetores['arquivos'][nome][k] for k in ('sha256','bytes','registros','unidade_quantidade')}
        assert set(p.name for p in saida.iterdir()) == {'config.json','normas_atribuidas.csv','contingencia.csv',
            'metricas.json','caracterizacao.json','resumo.md','manifest.json'}
        metricas = json.loads((saida/'metricas.json').read_bytes())
        car = json.loads((saida/'caracterizacao.json').read_bytes())
        assert metricas['estado_principal'] == stdout['estado_principal']
        assert car['resultado']['estado_principal'] == stdout['estado_principal']
        assert car['escopo'] == 'automatico_limitado_sem_retrato_base'
        assert car['disponibilidade_fontes']['anos'] == 'indisponiveis'
        with (saida/'normas_atribuidas.csv').open(encoding='utf-8',newline='') as f:
            atribuicoes = list(csv.DictReader(f))
        with (saida/'contingencia.csv').open(encoding='utf-8',newline='') as f:
            contingencia = list(csv.DictReader(f))
        if modo == 'viavel':
            assert len(atribuicoes) == sum(int(x['contagem']) for x in contingencia) == 30
            from collections import Counter
            from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score
            textual = [int(x['grupo_textual']) for x in atribuicoes]
            comunidades = [int(x['comunidade']) for x in atribuicoes]
            assert [x['id_norma'] for x in atribuicoes] == metricas['populacao']['ids'] == sorted(str(i) for i in range(1,31))
            assert Counter(zip(textual,comunidades)) == {
                (int(x['rotulo_textual']),int(x['rotulo_comunidade'])):int(x['contagem']) for x in contingencia}
            cp = metricas['comparacao']
            assert cp['tamanhos_textual'] == {str(k):v for k,v in Counter(textual).items()}
            assert cp['tamanhos_comunidades'] == {str(k):v for k,v in Counter(comunidades).items()}
            assert cp['metrica_informativa'] is True
            assert cp['ari'] == pytest.approx(adjusted_rand_score(textual,comunidades),abs=1e-12)
            assert cp['nmi_aritmetico'] == pytest.approx(normalized_mutual_info_score(textual,comunidades,average_method='arithmetic'),abs=1e-12)
            assert metricas['populacao']['arestas_simples'] == 135
            assert all(c['ano']=='indisponível' for c in car['resultado']['casos'])
            assert all(v['conferencia_humana']=='pendente (julgamento humano da tarefa 2.8)'
                for c in car['resultado']['casos'] for v in c['vinculos'])
        else:
            assert out_vetores['estado_viabilidade'] == 'inconclusivo'
            assert stdout['estado_principal']['motivo'] and not atribuicoes and not contingencia
            assert metricas['selecao_k'] is metricas['comunidades'] is metricas['comparacao'] is None
            assert car['resultado']['metricas']['ari'] is car['resultado']['metricas']['nmi_aritmetico'] is None
        resumo = (saida/'resumo.md').read_text(encoding='utf-8')
        assert resumo.startswith('# Resultado sintético — não é resposta empírica do estudo')
        assert 'AV' in resumo and 'indisponíveis' in resumo
        assert resumo.index('## Causa de granularidade') < resumo.index('## Métricas')
        assert bytes_base == {p.name:p.read_bytes() for p in base.iterdir()}
        assert bytes_vetores == {p.name:p.read_bytes() for p in vetores.iterdir()}
        assert sorted(p.name for p in (raiz/'normative-cluster-comparison').iterdir()) == ['base','comparacao','vetores']
        resultados.append(({p.name:p.read_bytes() for p in base.iterdir()},
                           {p.name:p.read_bytes() for p in vetores.iterdir()},
                           {p.name:p.read_bytes() for p in saida.iterdir()}))
    # Mesmo ID/instante/schema e ambiente: nao mascarar diferencas com remocao de campos.
    assert resultados[0] == resultados[1]
