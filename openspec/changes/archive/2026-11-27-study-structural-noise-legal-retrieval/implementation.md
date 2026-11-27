# Harness offline de ablação estrutural

## Uso e escopo

Entrada opt-in pela API Python de `src.evaluation.structural_study`. O harness usa a biblioteca padrão, não instancia clientes e não é chamado pelo produto. O manifesto identifica a base auditada e o commit de referência da implementação; nesta entrega sem commit, o código do harness está na worktree e não faz parte de `HEAD`. Não há leitor de retrato real: até uma autorização simulada completa é recusada para entradas declaradas reais.

1. `structural_inputs.load_versioned_dataset()` lê e verifica estaticamente o CSV auditado: 127 registros, 54 legislativas, 14 temáticas e 5 de artigo. Isso não calcula elegibilidade no corpus real. Para o replay, use `parse_dataset` em bytes sintéticos e `freeze_cohort` com catálogo sintético, antes de qualquer resultado. Um formato não coberto pelo parser conservador requer adjudicação prévia documentada ou exclusão; não se aceita referência resolvida parcialmente.
2. Construa um `Study` com `Manifest`, `GraphFixture`, coorte congelada e uma `QueryInput` por pergunta elegível, em ordem do CSV. Cada consulta recebe texto, entidades e termos já extraídos/anotados na fixture, candidatos vetoriais materializados e as saídas comuns das rotas agendadas. A fixture representa `BELONGS_TO` em `Chunk.norm` e modela as duas subformas de `DISCUTE_SOBRE` com relações separadas. O hash do retrato inclui os textos e as relações. `Source()` significa vazio legítimo; `Source(error=...)` significa falha.
3. Use `run_pilot(study)` para executar os IDs pré-fixados da fixture e `describe(study, pairs)` para obter manifesto, trilhas, escores e gate em uma estrutura serializável como JSON. `run_synthetic_complete(study, pilot, authorize_simulation=True)` só simula a rodada completa quando o piloto correto satisfaz o limiar. Reutiliza os pares do piloto e não os conta em duplicidade.

O estudo confere se os IDs do piloto correspondem exatamente às primeiras até seis temáticas elegíveis, distintas e em ordem do CSV. Antes de resumir ou reutilizar um par no gate, o harness refaz o replay determinístico a partir dos insumos congelados e rejeita saídas divergentes, ainda que os hashes de entrada coincidam. Uma expressão temática inválida registra falha operacional da rota nos dois braços; a consulta não recebe escore nem conta para o gate, e os próximos IDs continuam em processamento.

## Controles verificados

- **Rotas.** O alvo espelha `src/retrieval/cypher.py` em memória. Os caminhos alternativos de `src/retrieval/hybrid.py` e `src/retrieval/entities.py` não são acionados como consequência do ranking ou do braço: consultas estruturadas usam a agenda direta; a rota semântica é comum quando pré-agendada. O adaptador não executa o extrator de entidades, ANN, parser Cypher ou roteador de produção; regex da fixture usa Python, não o dialeto do Neo4j.
- **Cortes e fusão.** A ordem comum por norma/tema é aplicada antes do limite de 50 pares. As normas são projetadas em chunks reais da fixture; os candidatos já em chunks preservam seu ID. São espelhados o peso temático comum de `src/retrieval/chunks.py` e a fusão de `src/retrieval/ranking.py`, com normalização, média de scores do grafo por chunk, autoridade por tipo e pesos efetivos. O protocolo aplica desempate por ID em scores não arredondados, deduplica por texto e corta a lista em cinco chunks antes de projetá-la a normas únicas. A procedência é registrada sem dar bônus ou multiplicar o peso por par.
- **Análise descritiva.** A unidade é a pergunta, pareada por ID. O checklist de `statistical-analysis` foi usado apenas para conferir alinhamento dos pares, deltas B−A, numeradores/denominadores, falhas e apresentação dos resultados nulos e dos trade-offs. Não há cálculo de significância, inferência adicional ou dependência da skill em runtime.
- **Gate.** A fixture cobre tanto o cenário que libera a simulação quanto cenários de recusa: sinais em consultas diferentes, proveniência também obtida em outra fonte, menos de dois pares qualificadores e execução incompleta ou sem autorização simulada. Aprovar a simulação verifica a regra operacional, não a qualidade da recuperação.

## Verificação local

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider \
  tests/test_structural_noise_inputs.py \
  tests/test_structural_noise_retrieval.py \
  tests/test_structural_noise_study.py
DO_NOT_TRACK=1 OPENSPEC_TELEMETRY=0 openspec validate \
  study-structural-noise-legal-retrieval --type change --strict
```

Os testes usam recuperação sintética; a leitura do CSV verifica somente integridade e contagens estáticas. Nenhum resultado permite inferência sobre a UNESP.

## Evidência histórica, separada

`data/eval/graph_state_post_restore.md` descreve a restauração e a saturação de um limite, não relevância. `docs/paper/paper_metrics.md` reporta ablação de pesos, não a intervenção deste harness. Nenhum dos dois foi usado como saída, comparação entre braços ou estimativa de efeito.
