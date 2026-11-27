# Implementação e evidências — 27/11/2026

## Escopo aplicado

- `tests/normative_emissao_fixtures.py`: contextos de base e temporário exclusivo, fixture `tmp_path` importada somente nos dois módulos sintéticos que desviavam o destino, helper de snapshot externo.
- `tests/conftest.py`: preparação autouse restrita aos arquivos `test_normative_cluster_emissao*`, criando a base mesmo quando não existe no CI; não muda o `tmp_path` dos demais módulos.
- `test_normative_cluster_emissao_{sintetica,integracao_sintetica}.py`: importação da fixture local, mantendo todos os casos e asserções existentes.
- `test_normative_cluster_emissao_{leitor,integracao_nucleo}.py`: skip só quando `NORMATIVE_SNAPSHOT` não está no ambiente; caminhos configurados continuam sendo lidos/validados, sem dado fabricado.
- `tests/test_normative_emissao_fixtures.py`: 6 regressões de criação, limpeza, preservação da base compartilhada, raiz padrão e ausência/presença de variável de snapshot.

`base.mkdir(parents=True, exist_ok=True)` prepara a base; `TemporaryDirectory` remove somente a árvore exclusiva criada pelo helper. A base compartilhada só recebe `rmdir` se este contexto a criou e estiver vazia. Não se remove recursivamente `/tmp/opencode` ou conteúdo alheio. Nenhuma edição em produção, CI, requirements ou `.planning/`.

## Verificações locais

Interpretador: `/home/frederico/workspace/legia-graphrag/.venv/bin/python` no worktree 136, Linux, Python 3.12.3/pytest 9.0.3. Sem instalação, nova venv ou provisão Neo4j.

1. `PYTHONPATH=src <interpretador> -m pytest tests/test_normative_emissao_fixtures.py tests/test_normative_cluster_emissao_sintetica.py::test_excecao_interna_convertida_e_copia_removida -q -rs` → **8 passed em 0,06 s**, incluindo os 2 casos OSError/ValueError reproduzidos.
2. `PYTHONPATH=src <interpretador> -m pytest tests/test_normative_cluster_emissao_integracao_nucleo.py tests/test_normative_cluster_emissao_leitor.py tests/test_normative_cluster_emissao_sintetica.py tests/test_normative_cluster_emissao_integracao_sintetica.py tests/test_normative_cluster_emissao_materializacao.py -q -rs` → **194 passed / 11 skipped em 0,32 s**. Os 11 skips são exclusivamente `insumo externo ausente: NORMATIVE_SNAPSHOT nao configurado`; as 18 falhas sintéticas anteriores passam sem relaxar a guarda.

## Integridade

Comparação byte a byte de blobs `6084b15:<path>` com o worktree passou. Hashes antes = depois:

| Objeto | SHA-256 |
|---|---|
| v1 | `17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261` |
| v2 | `c02a186cc5d13ed1d7d885707b4f9523dcf9848f49c47cb1ce6f96a08056d7ba` |
| léxico | `54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7` |
| stopwords efetivas (189 entradas, 1136 bytes em memória) | `9be1ef71969d341eaf98c20d1addcbd94b1e239e696637501c18ecd052fdbe51` |

Também preservado o fonte `stopwords.py`: `360f0cbaa84906c56e4d562f6afd44eb8c0e3c1d6255731e08b51827bd353ef4`. `git diff bc9b9e0 -- src/ .github/ requirements.txt .planning/` vazio; `git diff --check` aprovado.

## Suíte completa

Comando: `PYTHONPATH=src /home/frederico/workspace/legia-graphrag/.venv/bin/python -m pytest tests/ -q -rs`. O único acréscimo ao comando obrigatório é `-rs`, para listar motivos dos skips sem selecionar/excluir testes. Log local: `/tmp/opencode/normative-harness-fixed-pytest.log`.

**Resultado final: exit 0, 2545 casos = 2527 passed + 0 failed + 18 skipped; 475 subtests passed, 8 warnings, 73,64 s.** Os 6 casos a mais que na execução anterior são as novas regressões do helper, todos aprovados; as 18 falhas sintéticas foram corrigidas do lado de teste, e os 11 casos de snapshot externo continuam coletados e condicionados, não removidos.

Skips por motivo, conforme `-rs`:

| Casos | Origem | Motivo |
|---:|---|---|
| 11 | `tests/normative_emissao_fixtures.py:44`, chamados pelos 10 parâmetros de `test_vertical_registro_vivo` e `test_snapshot_integral` | insumo externo ausente: NORMATIVE_SNAPSHOT nao configurado |
| 1 | `tests/test_normative_cluster_leitura_segura.py:72` | modo dos ancestrais externos nao integra o contrato |
| 5 | `_pytest/unittest.py:502` (skips de integração existentes) | Neo4j local indisponível |
| 1 | `tests/test_vector_retriever.py` | teste de integração: requer Neo4J autenticado e Ollama em rede local |

**Ressalva explícita sobre a meta de skips:** 17 são insumo externo/infra; 1 é skip histórico de contrato, não Neo4j nem falta de insumo. Ele já existia antes da correção e foi preservado sem ampliar o escopo; não foi removido nem rotulado como infraestrutura para artificialmente cumprir a meta. Nenhum novo skip sintético introduzido. Os 8 warnings são os 6 avisos de Gradio theme/launch e os 2 avisos runpy já observados anteriormente.

## Fechamento local

Tarefa 2.5 da consolidação marcada após zero falhas; 1.1 e 3.x continuam desmarcadas por falta de autorização de publicação. Ambas changes permanecem ativas até o fluxo pós-merge autorizado. Nenhum push/PR/merge remoto, pacote instalado, snapshot fabricado ou servidor provisionado.

## Follow-up de review da PR #466

Após autorização posterior de publicação, a PR foi aberta para main. O review `PRRT_kwDORlYhpM684Vwv` apontou que imports analíticos em `src/normative_cluster/__main__.py` impediam `versoes` de emitir o diagnóstico documentado em ambiente incompleto. Autorização específica do orquestrador 133 (`session-send:79745e44-b48f-41cd-b258-212d32319cb1`) permite alterar exclusivamente esse arquivo de produção e seu teste de versões; a guarda e demais produção permanecem fora do escopo.

Operadores e exceções de comparação, vetorização, viabilidade e preparação de relações agora são importados nos seus handlers, depois de `parse_args`. Assim `versoes`, ajuda global e ajuda dos subcomandos não precisam importar bibliotecas analíticas. Não há contrato novo: restaura-se diagnóstico de dependência ausente com código 2 já documentado, portanto `skip_specs: true` continua válido.

Regressão de subprocesso inicia um interpretador novo, instala um bloqueador real de imports para sklearn/numpy/scipy/networkx/pandas (sem stubs ou módulos pré-carregados), simula metadados ausentes de scikit-learn e executa o entrypoint via `runpy`. Confere código 2 e diagnóstico sem traceback para `versoes --json`, e código 0 para as seis ajudas, sem tentar importar análise. Não depende de sklearn instalado. `test_normative_cluster_versoes.py` e `test_normative_cluster_cli.py`: **23 passed, 17 subtests passed em 0,63 s** no interpretador existente.

Conforme orientação posterior, registrar evidência no thread, mas deixar sua resolução ao revisor; não resolver automaticamente.
