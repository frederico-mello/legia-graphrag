# Design

## Context

O protocolo de origem é a change arquivada `openspec/changes/archive/2026-11-27-study-structural-noise-legal-retrieval/` (#456). As decisões D1–D5 dessa change foram sincronizadas em `openspec/specs/retrieval-evaluation/spec.md` e são a referência normativa deste estágio. O harness offline em `main` está em `src/evaluation/structural_study.py` (`Study`, `run_pilot`, `describe`, `run_synthetic_complete`) e se apoia em `structural_inputs.py` (`load_versioned_dataset`, `access_gate`, `Manifest`), `structural_retrieval.py` (adaptador do ramo Tema e braços), `structural_pilot_bundle.py` e `structural_pilot_rehearsal.py`. O modo de uso está em `implementation.md` da change arquivada.

A decisão do pesquisador de 27/11/2026 mantém o título da proposta e divide o artigo em RQ1 (Estágio 1, `stage1-normative-degradation`) e RQ2 (este Estágio 2, MOD-02). Antes dela, a Open Question 3 deixava o estágio de retrieval sem especificação. Esta change responde à OQ 3 **somente** para o Estágio 2.

## Goals / Non-Goals

**Goals:** transformar o protocolo arquivado no marco do Estágio 2 sem mudar nenhum de seus parâmetros; pré-registrar hipóteses e análise antes de qualquer resultado real; separar observações já vistas de previsões; tornar explícito que, sem autorização, o resultado se limita a um mecanismo em fixture.

**Non-Goals:** implementar ou executar nesta entrega; reimplementar o harness; alterar `src/retrieval/` ou o grafo; ajustar α/β, k, limite ou gabarito; avaliar respostas geradas; inferir causalidade sobre a UNESP; definir datas, prioridades ou estágios posteriores.

## Decisions

### E1. Reuso integral do protocolo D1–D5 e do harness

Os braços, cortes e escores são exatamente os de D1–D5 arquivados:

| Elemento | Valor fixado | Origem |
|---|---|---|
| Braço A | ramo `Tema` com `REGULAMENTA` + `(Tema)<-[:DISCUTE_SOBRE]-(Artigo)` nas duas subformas de retorno à norma | D1 |
| Braço B | suprime **somente** a via indireta `DISCUTE_SOBRE` do ramo `Tema` de `src/retrieval/cypher.py`, antes da deduplicação e do corte; `REGULAMENTA` e as demais rotas são preservadas | D1 |
| Roteamento | adaptador opt-in, agenda fixada por consulta, sem agente, fallback diferencial, reranker remoto ou geração | D1 |
| Fusão | α=0,6 / β=0,4 (`src/retrieval/constants.py`), mesma regra de `src/retrieval/ranking.py` | D2 |
| Corte temático | deduplicação por par `(Norma, Tema)` e ordenação comum por ID canônico da norma e chave estável do tema **antes** do `LIMIT 50` | D2 |
| Saída | k=5 chunks, desempate por ID estável e projeção para normas canônicas únicas | D2/D5 |
| Gabarito | `data/raw/testes-rag-annotated.csv`, SHA-256 `30fb935760d703dc685ee130ed648f89ce365cc686ead0043bab86b289864019`; 127 registros; 54 legislativas `in_scope` (14 `tema`, 5 `artigo`) | D3 |
| Gabarito suplementar (B-11) | `data/raw/testes-rag-tema-11.csv`, SHA-256 `b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223`; 30 perguntas (22 expostas em 11 `Tema` alcançáveis em `_COMMON_THEMES` com `\|E(q)\|=1` e 22 normas distintas + 8 controles `CTRL-01..CTRL-08`; `estudos` excluído pré-dados para manter `src/retrieval/` intacto) | Desvio pré-dados B-11 |
| Piloto | Coorte primária: até 6 primeiras temáticas elegíveis na ordem do CSV. Coorte suplementar B-11: 6 pilotos estratificados em 6 `Tema` distintos (`PES-01`, `NOR-01`, `FUN-01`, `LIC-01`, `REC-01`, `ATE-01`); avanço com ≥ 2 mesmas consultas com contribuição exclusiva indireta **e** mudança no top-5 | D4 / B-11 |
| Análise | Precisão e recall por norma canônica, deltas B−A, melhora/empate/piora, médias macro por pergunta, grupos por exposição e tipo; coorte B-11 acrescenta regra `R2_B2`, diagnóstico de sobreposição de pools e enumeração $2^{C_{\text{val}}}$ ($7 \le C_{\text{val}} \le 11$) condicional a $H_0^{\text{inv}}$ com fallback descritivo (e fail-closed descritivo se $C_{\text{val}} < 7$) | D5 / B-11 |

A implementação futura chama as APIs do harness. Não copia o adaptador nem cria outro caminho de ranking. Qualquer acréscimo fica confinado a `src/evaluation/` e aos testes.

### E2. Gate de acesso pelo fluxo D3

A leitura do retrato real só pode acontecer por `dump L0 → contêiner efêmero RO + fachada C2 → pacotes L1 assinados GPG` (`docs/ops/README.md`, §1). O pacote materializado é admitido pelos contratos de `structural_pilot_bundle.py`/`structural_retrieval.prepare_materialized`, e o `access_gate` registra autorização, identidade do retrato e viabilidade sem escrita. Sem autorização futura explícita para a rodada real, o gate falha por desenho. Nesse caso, o relatório é classificado como `synthetic_offline_mechanism_only` (rótulo que `describe` já emite) e não tira conclusões sobre a UNESP. Conexão direta ao Neo4j, RBAC vivo e escrita no grafo nunca são alternativas.

### E3. Pré-registro congelado antes dos resultados

`preregistration.md` é congelado nesta change com a data de 2026-11-27 e declara que nenhum resultado real da RQ1 ou da RQ2 foi visto. Antes de qualquer execução real, o manifesto do estudo registra o SHA-256 do pré-registro, e uma divergência entre o arquivo e o hash bloqueia a comparação. Observações já vistas (O1–O4) ficam em seção própria, rotuladas como exploratórias, e não são usadas como previsão. H2a é declarada como informada por O3. A afirmação histórica de “99,5% de arestas inválidas” está em quarentena e não aparece como evidência.

### E4. Estimando e controle procedimental

- **Estimando:** média, entre as perguntas válidas, de B−A em precisão e em recall das normas anotadas, no retrato congelado, válida apenas para este sistema e este protocolo, reportada separadamente para a coorte primária (`30fb9357…`) e para a coorte suplementar B-11 (`b9acf0ea…`) no total e por grupo exposto/não exposto e por tipo, como o harness já faz (`_groups`).
- **Controle procedimental:** nas perguntas não expostas (coorte primária e os 8 controles `CTRL-01..CTRL-08` da coorte suplementar B-11), os braços recebem os mesmos insumos. Por isso B−A deve ser **exatamente 0** em precisão e recall, comparado em frações exatas. Qualquer desvio é um erro de protocolo, invalida a rodada e não pode ser interpretado como efeito.
- **Contagens:** melhora/empate/piora por métrica, separadas por grupo exposto e não exposto.
- **Inferência por coorte:** na coorte primária de 54 `in_scope`, nenhuma estatística de significância, intervalo inferencial ou correção post hoc (leitura 100% descritiva). Na coorte suplementar B-11 (nominal $C_{\text{val}} = 11$ componentes válidos não vazios após elegibilidade e falhas), aplicam-se a regra operacional descritiva reforçada `R2_B2` para H2a, o diagnóstico pré-registrado de sobreposição de pools de candidatos entre componentes (sem consultar métricas) e, quando $7 \le C_{\text{val}} \le 11$, a enumeração determinística de permutação de sinais ($2^{C_{\text{val}}}$ inversões, sem seed) sob o nulo de referência $H_0^{\text{inv}}$ com Bonferroni $\alpha_{\text{Bonf}} = 0{,}025$ bilateral para $\Delta|R\cap G|$ (H2a, mantendo $\Delta P$ descritivo) e $\Delta R$ (H2b); toda leitura formal fica condicionada a $H_0^{\text{inv}}$ com fallback obrigatório para análise de sensibilidade descritiva quando houver sobreposição substancial de pools ou assimetria incompatível (e sem garantia geral de erro Tipo I fora do gerador sintético da seção 8.4). Componentes parciais ($m_c = 1$) permanecem sem imputação, vazios são descartados sem padding, fusões multitema reduzem $C_{\text{val}}$, $C_{\text{val}} < 7$ falha de forma fechada para relato apenas descritivo sem valor-p e $C_{\text{val}} > 11$ bloqueia até desvio.

### E5. Desvios

Qualquer desvio do pré-registro ou do protocolo, como mudança de rota, exclusão não prevista, falha operacional ou correção de defeito, entra na tabela de desvios de `preregistration.md` com data, motivo, responsável e impacto antes que o resultado afetado seja interpretado. Desvio não registrado invalida a interpretação do resultado afetado.

### E6. Relação com o Estágio 1

H1.1 e H1.2 pertencem à RQ1. São pré-registradas aqui para que o artigo tenha um registro único e datado. O contrato de execução continua em `stage1-normative-degradation`. O nulo por permutação de H1.2 (1.000 permutações, seed 42, tamanhos preservados, mesmo `U_cmp`) é o critério de decisão da hipótese desde o refinamento de 2026-11-27, aprovado pelo pesquisador antes de qualquer dado, emitindo `P2,5`, `P50` (mediana) e `P97,5` de ARI e NMI além da fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`) como medidas descritivas sem valor-p. Seu contrato de execução foi acrescentado a `stage1-normative-degradation` na mesma PR.

## Risks / Trade-offs

- Só 14 perguntas temáticas e um gabarito não exaustivo → H2c é explícita; o piloto pode falhar e restringir o resultado à fixture.
- Análise de poder, MDE e detectabilidade pré-dados (seção 8 de `preregistration.md`) mostra exposição estática concentrada em poucos `Tema` no CSV original (`documentos`, $C=1$), justificando a coorte suplementar pré-registrada da Variante B-11 (`data/raw/testes-rag-tema-11.csv`, SHA-256 `b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223`, $C=11, m=2, n=22$ expostas + 8 controles, sem tocar em `src/retrieval/` nem na coorte original de 54); a calibração da seção 8.4 (estimativas externas não verificadas; não constituem calibração estabelecida) vale apenas no gerador sintético simulado, e no retrato real braços determinísticos sobre seleção deliberada podem compartilhar pools de candidatos entre componentes, razão pela qual a enumeração $2^{C_{\text{val}}}$ fica condicionada a $H_0^{\text{inv}}$ com diagnóstico pré-registrado de sobreposição e fallback descritivo.
- Duas normas de 2025 na coorte B-11 (`Por 48/2025` em `CRE-02` e `Res 13/2025` em `DIR-02`, ambas fora do piloto D4) → seguem estritamente a regra pré-registrada `reference_not_in_catalog` sem substituição pós-dados caso ausentes no corte L1 autorizado.
- Ordem do `LIMIT` de produção não reproduzível → a ordenação comum circunscreve a conclusão ao protocolo, sem equivalência com a produção.
- O3 já é conhecida → H2a é rotulada como hipótese informada por O3, não como previsão cega.
- Autorização ou pacotes D3 indisponíveis → o marco é entregue como mecanismo em fixture, sem inferência empírica.

## Migration Plan

Não há migração. Esta entrega contém somente artefatos documentais e o congelamento do dataset suplementar `data/raw/testes-rag-tema-11.csv`. Um futuro Apply acrescenta ao harness em `src/evaluation/` (e seus testes em `tests/`) o controle procedimental, o hash do pré-registro e o suporte ao perfil suplementar B-11 (`R2_B2`, diagnóstico de sobreposição de pools entre componentes e enumeração $2^{C_{\text{val}}}$ condicional a $H_0^{\text{inv}}$ com política para $C_{\text{val}} \neq 11$ e fallback descritivo). A execução real exige uma autorização separada.

## Open Questions

- **OQ 3:** respondida para o Estágio 2 pela decisão do pesquisador de 27/11/2026, que mantém o título; MOD-02 é a RQ2. Nenhum estágio além deste foi definido.
- **Nulo por permutação (H1.2):** resolvido na mesma PR pelo refinamento aprovado em 2026-11-27 e incorporado a `stage1-normative-degradation`.
