# Proposal

## Why

Em **27/11/2026**, o pesquisador decidiu manter o título da proposta enviada ao professor: **“Diagnóstico e Mitigação de Ruído Estrutural em GraphRAG Jurídico: Um Estudo Controlado de Recuperação de Legislação”**. O artigo tem duas perguntas de pesquisa:

- **RQ1**: diagnóstico da estrutura das normas. É o Estágio 1, especificado em `openspec/changes/stage1-normative-degradation/`.
- **RQ2**: estudo controlado de recuperação e mitigação de ruído estrutural. Passa a ser o **MOD-02**, que antes estava apenas reservado (Open Question 3).

O protocolo da RQ2 já existe e foi arquivado com a #456 em `openspec/changes/archive/2026-11-27-study-structural-noise-legal-retrieval/` (`proposal.md`, `design.md` D1–D5, `implementation.md`). O harness offline correspondente está em `main` (`src/evaluation/structural_study.py` e módulos irmãos). Esta change transforma o protocolo em marco entregável do Estágio 2. Ela fixa o pré-registro das hipóteses antes de qualquer resultado real e condiciona a execução no corpus real a uma autorização futura explícita.

## What Changes

- Especificar o **MOD-02** como Estágio 2 do Modelo 1: ablação pareada A/B da via indireta `DISCUTE_SOBRE` no ramo `Tema` de `src/retrieval/cypher.py`, sem geração de respostas, reutilizando o harness `src/evaluation/structural_study` (com `structural_inputs`, `structural_retrieval`, `structural_pilot_bundle` e `structural_pilot_rehearsal`) sem reimplementá-lo.
- Manter sem alteração os parâmetros do protocolo arquivado: braço A com as duas vias e braço B sem a via indireta apenas nesse ponto; α=0,6/β=0,4; k=5 chunks; ordenação comum antes do `LIMIT 50`; gabarito primário `data/raw/testes-rag-annotated.csv` (SHA-256 `30fb935760d703dc685ee130ed648f89ce365cc686ead0043bab86b289864019`); 54 legislativas `in_scope` como quadro primário 100% descritivo; piloto com até 6 temáticas elegíveis na ordem do CSV.
- Congelar e pré-registrar a **coorte suplementar da Variante B-11** (`data/raw/testes-rag-tema-11.csv`, SHA-256 `b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223`, 30 perguntas: 22 expostas em 11 `Tema` alcançáveis em `_COMMON_THEMES` + 8 controles `CTRL-01..CTRL-08`, piloto estratificado em 6 `Tema` distintos, exclusão pré-dados de `estudos` para manter `src/retrieval/` intacto), com regra operacional descritiva `R2_B2` para H2a e enumeração determinística de permutação de sinais nos $C_{\text{val}}$ componentes válidos não vazios ($7 \le C_{\text{val}} \le 11$, $2^{C_{\text{val}}}$ inversões e $2^{11} = 2.048$ no nominal, $\alpha_{\text{Bonf}} = 0{,}025$; fail-closed descritivo sem valor-p se $C_{\text{val}} < 7$) sobre médias de componente de $\Delta|R\cap G|$ (H2a) e $\Delta R$ (H2b), condicionada ao modelo nulo de invariância conjunta $H_0^{\text{inv}}$ com diagnóstico de sobreposição de pools e fallback obrigatório para análise de sensibilidade descritiva.
- Exigir que o gate de acesso use o **fluxo D3** (`docs/ops/README.md`, §1) em modo somente leitura. Sem autorização futura explícita, o único resultado possível é a **demonstração de mecanismo em fixture sintética**.
- Acrescentar o **pré-registro** (`preregistration.md`, de 2026-11-27): hipóteses H1.1, H1.2, H2a, H2b e H2c com previsão, resultado incompatível, resultado indeterminado e rival; estimando; controle procedimental; contagens por grupo; coorte primária sem teste de significância e regime inferencial específico da coorte B-11; multiplicidade declarada; registro de desvios. Também separa as observações já vistas (O1–O4), que são exploratórias e não servem como previsão.
- Atualizar `.planning/` (REQUIREMENTS, ROADMAP, PROJECT, STATE): MOD-02 especificado, nova fase após a Fase 2 sem datas, OQ 3 respondida para o Estágio 2.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `retrieval-evaluation`: acrescenta os requisitos do estudo controlado da RQ2 como marco do Estágio 2: pré-registro congelado antes dos resultados, estimando e controle procedimental, classificação do escopo do resultado (empírico autorizado ou só mecanismo em fixture), registro de desvios e coorte suplementar B-11 (`data/raw/testes-rag-tema-11.csv`, `R2_B2` e enumeração $2^{C_{\text{val}}}$ para $7 \le C_{\text{val}} \le 11$ sob $\alpha_{\text{Bonf}} = 0{,}025$, condicionada a $H_0^{\text{inv}}$ com diagnóstico de sobreposição de pools, fallback descritivo e fail-closed para $C_{\text{val}} < 7$). Os requisitos já sincronizados da ablação pareada (seções “Ablação pareada de expansão temática direta” a “Trilha de candidatos e relatório de efeitos pareados”) permanecem como estão e são referenciados, não duplicados.

## Impact

- Código: nenhum código de produção muda. Uma futura etapa Apply poderá acrescentar ao harness de avaliação em `src/evaluation/` (e seus testes em `tests/`) a verificação do controle procedimental, a emissão do pré-registro congelado no manifesto e o suporte ao perfil suplementar B-11. `src/retrieval/`, `data/raw/testes-rag-annotated.csv` e o contrato `theme-retrieval` não mudam.
- Dados: nenhum acesso a Neo4j, L0 ou L1, e nenhuma chamada de LLM nesta entrega. A execução real depende de autorização futura explícita e dos pacotes D3.
- Estágio 1: pelo refinamento aprovado pelo pesquisador em 2026-11-27, antes de qualquer dado, a H1.2 usa como critério de decisão um nulo por permutação de rótulos que preserva os tamanhos (1.000 permutações, seed 42, mesmo `U_cmp`). A mesma PR ajusta `stage1-normative-degradation` para incluir esse nulo e não muda o resto daquela change.
- Fora de escopo: datas, prioridades e estágios além do Estágio 2; revisão humana (2.7–2.9); avaliação de respostas geradas; publicação de resultados; uso da afirmação histórica de “99,5% de arestas inválidas”, que está em quarentena.
