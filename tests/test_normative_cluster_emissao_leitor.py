"""Selecao fail-closed das fontes de estado da emissao.

Preparacao fora do repositorio (Git somente na preparacao):
    NORMATIVE_SNAPSHOT=/tmp/opencode/prova-emissao-a/regras.md
    if (
        mkdir -p "$(dirname "$NORMATIVE_SNAPSHOT")" || exit 1
        if [ ! -e "$NORMATIVE_SNAPSHOT" ] && [ ! -L "$NORMATIVE_SNAPSHOT" ]; then
            tmp=$(mktemp "$(dirname "$NORMATIVE_SNAPSHOT")/.snapshot.XXXXXXXX") || exit 1
            trap 'rm -f "$tmp"' EXIT
            git show 37b2ec519fa74ec48cbbd8f2720ef044788c232f:openspec/changes/study-normative-text-communities/regras.md > "$tmp" || exit 1
            printf '%s  %s\n' 01c6f465e1bc9bf8fcd96fce776c00db649cb83882f4014b9f21256d1a7c1b02 "$tmp" | sha256sum -c || exit 1
            ln -T "$tmp" "$NORMATIVE_SNAPSHOT" || exit 1
        fi
        printf '%s  %s\n' 01c6f465e1bc9bf8fcd96fce776c00db649cb83882f4014b9f21256d1a7c1b02 "$NORMATIVE_SNAPSHOT" | sha256sum -c
    ); then
        export NORMATIVE_SNAPSHOT
    else
        echo 'Pre-condicao: preparacao do snapshot falhou' >&2
        false
    fi

Passe NORMATIVE_SNAPSHOT explicitamente ao ambiente isolado do pytest.
"""
import os
from pathlib import Path

import pytest

from src.normative_cluster import emissao, emissao_sintetica
from src.normative_cluster.lexico import ARQUIVO_LEXICO
from tests.test_normative_cluster_emissao_sintetica import X, LEXICO, COMMIT
from tests.normative_emissao_fixtures import snapshot_externo

DIGEST = '01c6f465e1bc9bf8fcd96fce776c00db649cb83882f4014b9f21256d1a7c1b02'
SHA = '37b2ec519fa74ec48cbbd8f2720ef044788c232f'


@pytest.mark.parametrize(('linha', 'esperado'), [
    ('| a | b |', ['a', 'b']),
    ('| a | b ||', ['a', 'b', '']),
    ('| a | b | |', ['a', 'b', '']),
    ('|---|---|', ['---', '---']),
    ('|---|---|---|', ['---', '---', '---']),
])
def test_colunas(linha, esperado):
    assert emissao._colunas(linha) == esperado


def test_celula_final_vazia_consumida():
    dados = b'''| Elo | Estado | Extra |
|---|---|---|
|0.1|fechada||
|(i)|executado||
|(ii)|executado||

## 12. Decisoes
| ID | Estado |
|---|---|
| D12 | DECIDIDA |
'''
    emissao.validar_condicoes(dados)


def test_colunas_e_linha_nao_consumida():
    dados = b'''| extra | Estado | Elo | a | b | c |
|---|---|---|---|---|---|
| x | fechada | 0.1 | a | b | c |
| x | executado | (i) | a | b | c |
| x | executado | (ii) | a | b | c |

## 12. Decisoes
| Estado | ID |
|---|---|
| ignorado | D5 | barra | adicional |
| DECIDIDA | D12 |
'''
    emissao.validar_condicoes(dados)


@pytest.mark.parametrize('dados', [
    X + b'\n| Elo | Estado |\n|---|---|\n',
    X.replace(b'| Elo | Estado |', b'| Outro | Estado |'),
    X.replace(b'| Elo | Estado |', b'| Elo | outro |'),
    X.replace(b'| Elo | Estado |', b'| Elo | Estado | Estado |').replace(b'|---|---|', b'|---|---|---|', 1),
    X.replace(b'| (i) | executado |', b''),
    X.replace(b'| (i) | executado |', b'| (i) | executado |\n| (i) | executado |'),
    X.replace(b'| (i) | executado |', b'| (i) | pendente |'),
    X.replace(b'## 12.', b'## 13.'),
    X + b'\n## 12. duplicada\n',
    X.replace(b'| D12 | DECIDIDA em fixture |', b'') + b'\nfora | D12 | DECIDIDA |\n',
    X.replace(b'| (i) | executado |', b'| (i) | executado | extra |'),
    X.replace(b'| D12 | DECIDIDA em fixture |', b'| D12 | DECIDIDA em fixture |\n\n| Estado | ID |\n|---|---|'),
    X.replace(b'| ID | Estado |', b'| ID | ID | Estado |').replace(b'|---|---|\n| D12', b'|---|---|---|\n| D12'),
])
def test_recusas(dados):
    with pytest.raises(emissao.EmissaoRecusada):
        emissao.validar_condicoes(dados)


QUADRO = X.split(b'## 1. Cadeia', 1)[0]
SEM_QUADRO = X[len(QUADRO):]


@pytest.mark.parametrize('dados', [
    X.replace(b'## ', b'# '),
    SEM_QUADRO,
    b'## 1. Cadeia\n' + QUADRO + SEM_QUADRO,
    b'## 7. Outra\n' + QUADRO + SEM_QUADRO,
    QUADRO + X,
    X + b'\n## 7. Outra\n' + QUADRO,
    X.replace(b'| Elo | Estado |', b'| Elo | Elo | Estado |').replace(
        b'|---|---|', b'|---|---|---|', 1),
], ids=['sem-fronteira', 'sem-quadro', 'secao-1', 'outra-secao',
        'duplicado-preambulo', 'copia-fora', 'elo-duplicado'])
def test_localizacao_fail_closed(dados):
    with pytest.raises(emissao.EmissaoRecusada):
        emissao.validar_condicoes(dados)


def test_tabelas_nao_candidatas_nao_interferem():
    cadeia = b'| Elo | Tarefa |\n|---|---|\n| (i) | 0.2 |\n\n'
    historica = b'\n| ID | Historico |\n|---|---|\n| D12 | antiga |\n'
    emissao.validar_condicoes(cadeia + X + historica)


def test_titulo_repetido_nao_interfere():
    emissao.validar_condicoes(X + b'\n## 1. duplicada\n')


def test_snapshot_integral():
    snapshot = snapshot_externo()
    if not os.environ['NORMATIVE_SNAPSHOT'] or not snapshot.is_file():
        pytest.fail(
            'Pre-condicao: NORMATIVE_SNAPSHOT deve apontar para o snapshot existente.\n'
            'Consulte a receita de preparacao no inicio de '
            'tests/test_normative_cluster_emissao_leitor.py.',
            pytrace=False,
        )
    dados = snapshot.read_bytes()
    from src.normative_cluster.diretorio import sha256_bytes
    assert sha256_bytes(dados) == DIGEST
    emissao.validar_condicoes(dados)
    chamadas = []
    assert emissao.EmissaoRecusada is emissao_sintetica.EmissaoRecusada
    with emissao_sintetica.ensaiar_emissao(snapshot, DIGEST, SHA, ARQUIVO_LEXICO.read_bytes(), chamadas.append) as resultado:
        copia = resultado['copia']
        assert copia.read_bytes() == dados
        assert chamadas == [dados]
        assert not resultado['ativa']
    assert not copia.exists()


@pytest.mark.parametrize('dados', [
    X + b'\n| Elo | Estado |\n|---|---|\n',
    b'## 1. Cadeia\n' + QUADRO + SEM_QUADRO,
    b'## 7. Outra\n' + QUADRO + SEM_QUADRO,
], ids=['concorrente', 'deslocado-1', 'deslocado-7'])
def test_ambiguidade_antes_callback_e_gravacao(tmp_path, monkeypatch, dados):
    origem = tmp_path / 'x'
    origem.write_bytes(dados)
    from src.normative_cluster.diretorio import sha256_bytes
    def proibido(*args, **kwargs):
        pytest.fail('efeito antes da validacao')
    criados = []
    aberturas = []
    abrir = os.open
    def vigiar(path, flags, *args, **kwargs):
        if Path(path).parent in criados and flags & os.O_CREAT:
            aberturas.append(Path(path))
        return abrir(path, flags, *args, **kwargs)
    monkeypatch.setattr(os, 'open', vigiar)
    original = emissao_sintetica.TemporaryDirectory
    def temporario(**kwargs):
        obj = original(**kwargs)
        criados.append(Path(obj.name))
        return obj
    monkeypatch.setattr(emissao_sintetica, 'TemporaryDirectory', temporario)
    with pytest.raises(emissao.EmissaoRecusada):
        with emissao_sintetica.ensaiar_emissao(origem, sha256_bytes(dados), COMMIT, LEXICO, proibido):
            pass
    assert len(criados) == 1 and not criados[0].exists() and not aberturas
