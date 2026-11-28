# Pré-registro — Diagnóstico e Mitigação de Ruído Estrutural em GraphRAG Jurídico: Um Estudo Controlado de Recuperação de Legislação

- **Data do pré-registro:** 2026-11-27
- **Decisão de origem:** o pesquisador decidiu em 27/11/2026 manter o título da proposta enviada ao professor. RQ1 corresponde ao Estágio 1 (`openspec/changes/stage1-normative-degradation/`) e RQ2 ao Estágio 2/MOD-02 (esta change).
- **Protocolo de referência da RQ2:** `openspec/changes/archive/2026-11-27-study-structural-noise-legal-retrieval/` (D1–D5, `implementation.md`), com os parâmetros fixados em `design.md` (E1) desta change.
- **Congelamento:** antes de qualquer execução real, o SHA-256 deste arquivo é registrado no manifesto. Depois disso, mudanças só entram pela tabela de desvios (seção 7).

## 1. Declaração sobre resultados vistos

Até 2026-11-27, **nenhum resultado real da RQ1 ou da RQ2 foi visto**. Não houve leitura de pacotes L1/L0, do Neo4j ou do retrato real para nenhum dos dois estágios, nem chamada de LLM para este estudo. As únicas saídas observadas do harness `src/evaluation/structural_study` vêm de fixtures sintéticas dos testes. Elas demonstram o mecanismo e não são resultados empíricos. As observações históricas já conhecidas estão listadas na seção 2 e não são usadas como previsão.

## 2. Observações já vistas (exploratórias, não usadas como previsão)

Estas observações foram vistas antes do pré-registro. Elas motivam o estudo, mas **não** contam como confirmação de nenhuma hipótese e não são reexecutadas como resultado deste estudo.

| ID | Observação | Fonte |
|---|---|---|
| O1 | No retrato bruto da Frente B, 159 de 8.764 normas numéricas (1,8%) tinham relação `REVOGA`/`ALTERA` não autorrelativa; universo comparável `U_cmp = 74` (0,87% do universo elegível). | `docs/ops/README.md`, §2 |
| O2 | 66,9% dos nós `:Norma` têm prefixo não normativo `not-`/`pag-`/`grad-`. | `docs/ops/README.md`, §2; `.planning/PROJECT.md` → Context |
| O3 | Pós-restauração: 42.720 arestas `DISCUTE_SOBRE` criadas por substring do nome do tema, 28 `Tema`, 134 `REVOGA` e 5 `ALTERA`. O ramo `Tema` concatena as vias direta e indireta sem `ORDER BY` antes de `LIMIT 50`, e a expansão de “pesquisa” satura o limite. | `data/eval/graph_state_post_restore.md` |
| O4 | Ablação de α com 1 réplica: F1 retrieval-only monotônico até α=1,0; timeouts de cerca de 603 s nos modos `hybrid`/`graph`. | `docs/paper/paper_metrics.md` (em quarentena pré-auditoria) |

**Quarentena:** a afirmação histórica de “99,5% de arestas inválidas” (`data/eval/graph_integrity.md` e documentos derivados) **não deve ser usada** como evidência, motivação ou comparação neste estudo.

## 3. RQ1 — hipóteses do Estágio 1

O contrato de execução é o de `stage1-normative-degradation`: norma como unidade, `U_corpus`/`U_cmp` congelados, D3, $0 LLM, D5. Esta seção apenas pré-registra a interpretação.

### H1.1 — Origem da esparsidade normativa

- **Tipo de afirmação:** diagnóstica e descritiva. Atribui a origem plausível da esparsidade de `ALTERA`/`REVOGA`; não é causal.
- **Operacionalização:** sobre o `U_corpus` utilizável dos pacotes L1, aplicar `relacoes.derivar_registros` (`src/normative_cluster/relacoes.py`, regras congeladas v2, sem alteração) ao texto das normas e comparar os registros aceitos com as arestas presentes no grafo induzido. Reportar quatro contagens: (i) derivado e presente; (ii) derivado e ausente do grafo; (iii) presente e não derivado; (iv) recusas por `motivo`, no conjunto fechado de códigos e na precedência das regras. As recusas de identidade (destino não resolvido, ambíguo ou fora do universo) são separadas das demais. Calcular também **`concordancia_extratores = (i) / ((i) + (iii))`** sobre as arestas existentes, reportada **só de forma descritiva**, sem limiar nem papel de decisão. Quando (i) + (iii) = 0, ela é indefinida.
- **Fonte comum (ameaça à validade):** as arestas `ALTERA`/`REVOGA` do grafo foram criadas por regex sobre o texto das normas (`src/enrich/patterns.py`, `ALTERA_PATTERNS`/`REVOGA_PATTERNS`), e o extrator do estudo (`src/normative_cluster/detectores.py`) também é regex sobre o mesmo texto. Por isso, (i)/((i)+(iii)) mede a **concordância entre dois extratores regex**, e não o recall de nenhum deles. Erros correlacionados (por exemplo, a mesma formulação não coberta pelos dois) inflam a concordância sem indicar cobertura das relações reais. Essa ameaça é declarada no relatório junto com qualquer número de H1.1.
- **Rivais:**
  - (a) **esparsidade real**: o corpus contém poucas relações de alteração/revogação entre normas do universo;
  - (b) **artefato de extração na ingestão**: as relações existem no texto, mas a ingestão não as criou;
  - (c) **falha de resolução de identidade**: as citações existem, mas não se resolvem para IDs canônicos do universo.
- **Previsão (por rival):** (a) seria compatível com (ii) < (i) e recusas que não se concentram em identidade; (b) seria compatível com (ii) maior que (i); (c) prevê que as recusas de identidade sejam a classe de recusa mais frequente. As contagens (i)–(iii) e `concordancia_extratores` são descritas para (a) e (b), mas **não decidem** entre eles.
- **Resultado incompatível:** com (c), recusas de identidade não são a classe de recusa mais frequente. Sem revisão humana, **nenhum** resultado do extrator é incompatível com (a) ou com (b): como os dois extratores são regex sobre o mesmo texto, (ii) < (i) pode refletir cegueira comum, e (ii) > (i) pode refletir falsos positivos do extrator do estudo.
- **Resultado indeterminado:** sem revisão humana (2.7–2.9, fora do escopo), (a)×(b) fica **sempre indeterminado**, qualquer que seja o valor de `concordancia_extratores`. (c) continua testável pelas recusas de identidade. H1.1 inteira é indeterminada quando o gate D3 do Estágio 1 falha ou o pacote L1 é recusado.
- **Rival principal a declarar no relatório:** a fonte comum dos dois extratores (regex sobre o mesmo texto), que impede distinguir (a) de (b) e pode inflar a concordância por erros correlacionados.

### H1.2 — Concordância entre agrupamento textual e comunidades normativas

- **Tipo de afirmação:** descritiva, de associação entre partições; não é causal nem jurídica.
- **Operacionalização (pela spec do Estágio 1):** ARI e NMI entre a partição TF-IDF + k-means e a partição Louvain sobre o mesmo `U_cmp`, com o estado D5. **Critério de decisão: nulo por permutação de rótulos**, com 1.000 permutações e seed 42, preservando os tamanhos dos grupos, sobre o mesmo `U_cmp`. Dele saem os percentis `P2,5`, `P50` (mediana) e `P97,5` da distribuição nula de ARI e de NMI, além da fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`). Todos esses valores são **estritamente descritivos, sem valor-p** (não constituem teste de significância). O critério anterior (`NMI > P97,5`) falha sob artefato puro de granularidade porque, como a permutação preserva os tamanhos dos grupos, o próprio nulo de NMI já absorve a inflação causada pela fragmentação, fazendo com que um artefato puro produza `NMI_obs` dentro do intervalo nulo elevado, e não acima de `P97,5` (ver análise pré-dados na seção 8). O nulo não é calculado nos estados D5 inconclusivos. A distribuição dos tamanhos das comunidades e a advertência de granularidade acompanham o relatório como contexto descritivo.
- **Rivais:**
  - (a) **estrutura temática**: as comunidades normativas acompanham grupos textuais; `ARI_obs > P97,5(ARI_nulo)`;
  - (b) **artefato de granularidade**: `ARI_obs ∈ [P2,5; P97,5]` **e** `NMI_obs ∈ [P2,5; P97,5]` **e** `P50(NMI_nulo) ≥ 0,25` **e** fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`) `≥ 0,50` — isto é, NMI elevado reproduzido integralmente pelo nulo que preserva tamanhos, acompanhado de alta fragmentação e ARI compatível com zero. O histórico informado é de 70/91 com modularidade 0,91 (`docs/implementation-log.md` registra 91 comunidades e modularidade 0,910), citado apenas como contexto já visto, não confirmação;
  - (c) **inconclusivo por D5**: `|U_cmp| < 30`, menos de 10 arestas simples elegíveis ou partições degeneradas.
- **Previsão (por rival):** (a) `ARI_obs > P97,5(ARI_nulo)`; (b) `ARI_obs ∈ [P2,5; P97,5]` **e** `NMI_obs ∈ [P2,5; P97,5]` **e** `P50(NMI_nulo) ≥ 0,25` **e** fração de comunidades Louvain de tamanho 2 `≥ 0,50`; (c) D5 impede o cálculo de ARI/NMI e do nulo.
- **Resultado incompatível:** com (a), `ARI_obs ≤ P97,5`; com (b), `ARI_obs` fora de `[P2,5; P97,5]` **ou** `NMI_obs` fora de `[P2,5; P97,5]` **ou** `P50(NMI_nulo) < 0,25` **ou** fração de comunidades de tamanho 2 `< 0,50`; com (c), D5 satisfeito.
- **Resultado indeterminado:** D5 satisfeito sem enquadramento em (a) nem em (b), cobrindo explicitamente três casos: (1) `ARI_obs < P2,5`; (2) `ARI_obs ∈ [P2,5; P97,5]` com `NMI_obs > P97,5` (associação residual acima da granularidade sem reflexo em ARI, descrita sem escolher rival); (3) `ARI_obs ∈ [P2,5; P97,5]` com `NMI_obs ∈ [P2,5; P97,5]` mas sem inflação de granularidade (`P50(NMI_nulo) < 0,25` ou fração de comunidades de tamanho 2 `< 0,50`). Nesses casos o relatório descreve os números, os percentis (`P2,5`, `P50`, `P97,5`) e `frac_comunidades_tam2`, e não escolhe um rival.
- **Nulo por permutação (critério de decisão):** o contrato de execução está em `stage1-normative-degradation` (requisito “Nulo por permutação com tamanhos preservados”). A saída é determinística e entra no bundle com hash. Deixou de ser análise exploratória adicional pelo refinamento de 2026-11-27 (seção 7).

## 4. RQ2 — hipóteses do Estágio 2 (MOD-02)

**Unidade:** pergunta legislativa elegível do quadro de 54 `in_scope`, pareada por ID (versão do CSV + posição lógica 1-based). **Grupos:** exposto (ao menos um par alcançável pela via indireta no ramo tratado de A, antes do limite) e não exposto, classificados sem consultar métricas. **Métricas:** precisão e recall das normas canônicas anotadas nos 5 chunks finais (D5). **Estimando:** seção 5.

### H2a — Ruído por deslocamento

- **Rótulo:** hipótese **informada por O3**, não é previsão cega.
- **Tipo de afirmação:** contraste controlado dentro do sistema. O efeito vem de desligar a via indireta sob o protocolo fixado e não generaliza para o roteador de produção nem para outros corpora.
- **Operacionalização:** no grupo exposto, a média por pergunta de B−A em precisão, mais as contagens de melhora/empate/piora. Para cada pergunta exposta, reportar junto com ΔP a **decomposição** Δ|R∩G| e Δ|R∖G| (B−A), em que R são as normas canônicas recuperadas nos 5 chunks finais e G as normas anotadas no gabarito. As contagens de melhora/empate/piora também são reportadas **agregadas por Tema distinto exposto**, com o número de Temas distintos e pela regra fixa de atribuição da seção 5.
- **Previsão:** no grupo exposto, B ≥ A em precisão: média de ΔP ≥ 0 e melhora ≥ piora.
- **Resultado incompatível:** média de ΔP < 0 **e** piora > melhora no grupo exposto.
- **Resultado indeterminado:** sinais divergentes entre a média e as contagens; todos os pares empatados (ver H2c); menos de 2 pares expostos válidos; gate de acesso ou de piloto não atingido (resultado só em fixture); **todo ΔP > 0 do grupo exposto vem de perguntas com Δ|R∩G| = 0**, isto é, o ganho vem apenas da saída de normas não anotadas, e “não anotada” não equivale a irrelevante (artefato do gabarito incompleto); **todo o sinal do grupo exposto vem de um único componente temático** (seção 5), caso em que o resultado é indeterminado para generalização dentro do corpus.
- **Rival:** a via indireta traz normas anotadas que a direta não alcança, o que faz B < A em precisão; ou o deslocamento no `LIMIT 50` não chega ao top-5 e produz empates.

### H2b — Perda de cobertura

- **Tipo de afirmação:** contraste controlado dentro do sistema, como em H2a.
- **Operacionalização:** no grupo exposto, a média por pergunta de B−A em recall, mais as contagens de melhora/empate/piora.
- **Previsão:** B < A em recall no grupo exposto: média de ΔR < 0 e piora > melhora.
- **Resultado incompatível:** média de ΔR > 0 **e** melhora > piora no grupo exposto.
- **Resultado indeterminado:** média de ΔR = 0, ou sinais divergentes entre a média e as contagens; todos os pares empatados (ver H2c); menos de 2 pares expostos válidos; gate não atingido.
- **Rival:** as normas exclusivas da via indireta não estão no gabarito (“não anotada” não equivale a irrelevante), e por isso a sua perda não altera o recall; ou a via direta já cobre as normas anotadas.

### H2c — Efeito indetectável neste desenho

- **Tipo de afirmação:** de viabilidade e detectabilidade do desenho; não é afirmação sobre ausência de efeito.
- **Operacionalização:** resultado do gate do piloto (até 6 temáticas; ≥ 2 mesmas consultas com contribuição exclusiva indireta **e** mudança no top-5) e, se houver rodada completa, o número de perguntas expostas válidas com delta não nulo em alguma métrica. Só 14 perguntas do quadro são temáticas.
- **Previsão:** é plausível que o gate do piloto falhe ou que poucos pares expostos tenham delta não nulo. Nesse caso o resultado fica restrito a mecanismo em fixture ou a descrição sem efeito detectável.
- **Resultado incompatível:** o gate passa **e** a rodada completa tem ao menos 2 perguntas expostas válidas com delta não nulo.
- **Resultado indeterminado:** sem autorização ou sem pacotes D3, o gate de acesso falha antes do piloto, e H2c não é confirmada nem refutada empiricamente (só mecanismo em fixture).
- **Rival:** o efeito existe, mas o gabarito não exaustivo e o truncamento em k=5 o escondem.

## 5. Estimando, controle e apresentação (RQ2)

- **Estimando:** média, entre as perguntas válidas, de B−A em precisão e em recall das normas anotadas, no retrato congelado. **Vale só para este sistema e este protocolo** (rota experimental, ordenação comum antes do `LIMIT 50`, α=0,6/β=0,4, k=5, gabarito com SHA-256 `30fb9357…`). Reportado no total, por grupo exposto/não exposto e por tipo (`tema`, `artigo`, demais), com o piloto separado e o recorte sem os IDs do piloto.
- **Controle procedimental:** nas perguntas não expostas, B−A = 0 **exatamente** (frações exatas) em precisão e recall. Qualquer desvio é erro de protocolo: a rodada não é interpretada e o caso vai para a seção 7.
- **Contagens:** melhora/empate/piora por métrica, **separadas** por grupo exposto e não exposto, com denominadores (quadro, elegíveis, exclusões por motivo, pares válidos e falhos). Falha não é contada como zero.
- **Decomposição do ΔP:** para cada pergunta exposta, Δ|R∩G| e Δ|R∖G| (B−A) acompanham ΔP, para separar o ganho por normas anotadas recuperadas do ganho apenas pela saída de normas não anotadas (regra de indeterminação da H2a).
- **Não independência por Tema:** a exposição vem dos pares tema–artigo (28 `Tema`), e perguntas do mesmo Tema compartilham os mesmos pares indiretos. Por isso, as perguntas expostas não são casos independentes: o **número efetivo de casos independentes se aproxima do número de Temas distintos expostos**. As contagens de melhora/empate/piora são reportadas também agregadas por Tema distinto exposto, com o número de Temas distintos, pela regra fixa abaixo. Se todo o sinal do grupo exposto vier de um único componente temático, o resultado é registrado como indeterminado para generalização dentro do corpus.
  - **Temas de exposição de uma pergunta, E(q):** o conjunto ordenado dos IDs de `Tema` dos pares com origem indireta (`DISCUTE_SOBRE` via norma ou via chunk) no perfil do braço A antes do `LIMIT 50`, unido sobre **todas** as rotas `direct:tema` da pergunta. É o mesmo perfil que define a exposição e é calculado sem consultar métricas. Pergunta exposta tem E(q) não vazio.
  - **Componente temático:** as perguntas expostas formam um grafo em que duas perguntas se ligam quando E(q) ∩ E(q′) ≠ ∅. Cada componente conexo é um componente temático, identificado pelo menor ID de `Tema` da união de seus E(q). Toda pergunta exposta pertence a **exatamente um** componente, e o delta da pergunta inteira entra nele **uma única vez**. Uma pergunta multitema não é contada em cada Tema nem só no último ramo. O número de componentes temáticos é a estimativa declarada do número efetivo de casos independentes. Também se reportam o número de Temas distintos (|∪ E(q)|) e o número de perguntas multitema (|E(q)| ≥ 2).
  - **Tabela por Tema (descritiva):** cada Tema de ∪ E(q) lista suas perguntas, com as multitema marcadas e repetidas em cada um de seus Temas. Essa tabela não tem papel de decisão.
  - **Sinal por componente e sinais mistos:** para cada métrica (P na H2a, R na H2b), o componente recebe as contagens de melhora/empate/piora de suas perguntas e uma direção: **melhora** se melhora > piora; **piora** se piora > melhora; **misto** se melhora = piora > 0; **empate** se todas as perguntas empatam. Um componente misto continua contribuindo com as contagens de suas perguntas para as contagens do grupo exposto, sem ser reclassificado.
  - **“Todo o sinal vem de um único componente”:** para a métrica da hipótese, todas as perguntas expostas com delta ≠ 0 pertencem a um mesmo componente temático, inclusive quando só há um componente com delta ≠ 0 e os demais empatam. Com zero perguntas de delta ≠ 0, vale a regra de empates (H2c), e não esta.
- **Sem teste de significância:** nenhum valor-p, intervalo inferencial, bootstrap inferencial ou correção post hoc. A análise é descritiva e pareada por pergunta.
- **Escopo do resultado:** sem autorização futura explícita e gate D3 aprovado, o relatório recebe o rótulo `synthetic_offline_mechanism_only` e não permite inferência sobre a UNESP.

## 6. Multiplicidade declarada

- **Contrastes primários da RQ2 (2):** ΔP no grupo exposto (H2a) e ΔR no grupo exposto (H2b).
- **Descrições secundárias:** as mesmas 2 métricas no total, no grupo não exposto (controle), por tipo (3 tipos) e com e sem os IDs do piloto, além do piloto separado. São no máximo 2 × (1 total + 2 grupos + 3 tipos) × 2 recortes = 24 médias descritivas, mais o piloto. Somam-se, no grupo exposto, a decomposição Δ|R∩G|/Δ|R∖G| por pergunta e as contagens de melhora/empate/piora agregadas por componente temático (com o número de componentes, de Temas distintos e de perguntas multitema), além da tabela descritiva por Tema. Essas descrições não são contrastes adicionais: só podem tornar a H2a indeterminada (seção 4) ou limitar a generalização. Tudo é apresentado na íntegra, sem seleção posterior.
- **RQ1:** H1.1 com quatro contagens, as recusas por motivo e `concordancia_extratores`, descritiva e **sem regra de decisão nem limiar**; só (c) tem regra de decisão (recusas de identidade como classe mais frequente). H1.2 com 2 estatísticas observadas (ARI e NMI), cada uma comparada aos percentis `P2,5`, `P50` e `P97,5` do mesmo nulo (1.000 permutações, seed 42), que é calculado uma só vez, além da fração de comunidades de tamanho 2 (`frac_comunidades_tam2`). Os percentis e essa fração são descritivos e não geram valores-p.
- **Consequência:** como não há inferência, não se aplica correção. Isso vale também para os percentis do nulo de H1.2, que são limiares descritivos fixados antes dos dados. Nenhuma das comparações acima será chamada de “significativa”, e resultados nulos e trade-offs são relatados em todas.

## 7. Registro de desvios

Todo desvio deste pré-registro ou do protocolo é registrado **antes** de interpretar o resultado afetado. Resultado afetado por desvio não registrado não é interpretado.

| Data | Desvio | Motivo | Responsável | Impacto nos resultados |
|---|---|---|---|---|
| 2026-11-27 | Refinamento antes de qualquer dado: H1.1 passa a prever (ii) < (i) para (a) e ganha `recall_extrator = (i)/((i)+(iii))`, proxy que supõe arestas do grafo corretas (< 0,5 → (a)×(b) indeterminado; ≥ 0,5 → (ii) baixo favorece (a)). H1.2 passa a ter o nulo por permutação (1.000 permutações, seed 42, tamanhos preservados, mesmo `U_cmp`) como critério de decisão, com P2,5/P97,5 no lugar dos termos vagos; o nulo deixa de ser exploratório. | Refinamento antes de qualquer dado, 2026-11-27, aprovado pela pesquisadora; remove termos vagos das regras de decisão. | Pesquisadora (aprovação); registro pelo worker de documentação | Nenhum resultado real visto; nenhum dado afetado. Change do Estágio 1 ajustada na mesma PR (#471). |
| 2026-11-27 | Refinamento antes de qualquer dado: H1.1 renomeia `recall_extrator` para `concordancia_extratores` (mesma definição (i)/((i)+(iii))), reportada só de forma descritiva; remove a regra “< 0,5 indeterminado / ≥ 0,5 favorece (a)”; sem revisão humana, (a)×(b) fica sempre indeterminado e (c) segue testável pelas recusas de identidade; a fonte comum (regex sobre o mesmo texto) passa a ser ameaça à validade declarada. | As arestas `ALTERA`/`REVOGA` do grafo vêm de regex (`src/enrich/patterns.py`) e o extrator do estudo (`src/normative_cluster/detectores.py`) também é regex sobre o mesmo texto; a razão mede concordância entre extratores, não recall, e erros correlacionados a inflam. | aprovado pelo pesquisador | Nenhum resultado real visto; nenhum dado afetado. A H1.1 deixa de poder favorecer (a) sem revisão humana. Change do Estágio 1 ganha requisito de concordância descritiva. |
| 2026-11-27 | Refinamento antes de qualquer dado: H2a passa a reportar, por pergunta exposta, Δ\|R∩G\| e Δ\|R∖G\| (B−A) junto com ΔP; fica indeterminada se todo ΔP > 0 do grupo exposto vier de perguntas com Δ\|R∩G\| = 0. | Ganho de precisão só pela saída de normas não anotadas pode ser artefato do gabarito incompleto (“não anotada” não equivale a irrelevante). | aprovado pelo pesquisador | Nenhum resultado real visto; nenhum dado afetado. Nova condição de indeterminação da H2a e novo cenário na spec do Estágio 2. |
| 2026-11-27 | Refinamento antes de qualquer dado: contagens de melhora/empate/piora também agregadas por Tema distinto exposto, com o número de Temas distintos; se todo o sinal do grupo exposto vier de um único Tema, registrar indeterminado para generalização dentro do corpus; o número efetivo de casos independentes é declarado próximo do número de Temas distintos expostos. | A exposição vem dos pares tema–artigo (28 `Tema`), e perguntas do mesmo Tema compartilham os mesmos pares indiretos; as perguntas expostas não são independentes. | aprovado pelo pesquisador | Nenhum resultado real visto; nenhum dado afetado. Nova condição de indeterminação para generalização e novo cenário na spec do Estágio 2. |
| 2026-11-27 | Refinamento antes de qualquer dado: fixa a atribuição por Tema. E(q) é o conjunto dos Temas com pares indiretos no perfil de A antes do `LIMIT 50`, unido sobre todas as rotas `direct:tema`. Perguntas com E(q) que se intersectam formam um componente temático, e cada pergunta entra uma única vez no seu componente. A direção por componente é melhora/piora/misto/empate. “Todo o sinal vem de um único Tema” passa a significar que todas as perguntas expostas com delta ≠ 0 estão em um único componente. A tabela por Tema é só descritiva. | Revisão da PR #476: `_expand` pode associar uma pergunta a vários Temas e `_routes` admite várias rotas de Tema; sem regra fixa, a condição de indeterminação dependeria de uma escolha feita depois dos dados. | aprovado pelo pesquisador | Nenhum resultado real visto; nenhum dado afetado. Substitui “Tema” por “componente temático” na condição de indeterminação e acrescenta o cenário multitema na spec do Estágio 2. |
| 2026-11-27 | Refinamento antes de qualquer dado: corrige o critério do Rival (b) de H1.2, substituindo `NMI > P97,5` por `ARI_obs ∈ [P2,5; P97,5]` e `NMI_obs ∈ [P2,5; P97,5]` e `P50(NMI_nulo) ≥ 0,25` e fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`) `≥ 0,50`, com inclusão de `P50` (mediana) e `frac_comunidades_tam2` no produto determinístico do nulo do Estágio 1. | Simulação pré-dados mostrou apenas 1,3% de detecção de artefato puro de granularidade sob a regra anterior (`NMI > P97,5`), pois a permutação que preserva tamanhos já absorve a inflação de granularidade no próprio nulo de NMI (seção 8). | aprovado pelo pesquisador | Nenhum resultado real visto; nenhum dado afetado. Corrige o critério de decisão do Rival (b) de H1.2 e atualiza o contrato do nulo em `stage1-normative-degradation` na mesma PR. |
| 2026-11-27 | Registro antes de qualquer dado da análise de poder, MDE e detectabilidade pré-dados (seção 8), sem alterar nenhum parâmetro do protocolo da RQ2. | Documentar formalmente calibração do nulo de H1.2, identificabilidade de H1.1, funil estático de exposição da RQ2, régua de sensibilidade/MDE e teto estrutural de clusterização antes da execução empírica; eventual expansão de temas ou ajuste de H2a permanece em avaliação separada. | aprovado pelo pesquisador | Nenhum resultado real visto; nenhum dado afetado. Nenhum parâmetro da RQ2 alterado; reforça a leitura descritiva sem valor-p e a plausibilidade de H2c sob o quadro atual. |

## 8. Análise de poder, MDE e detectabilidade pré-dados

Nenhum resultado real da RQ1 ou da RQ2 foi visto para esta análise. Todo o diagnóstico pré-dados abaixo deriva exclusivamente de código estático (`src/retrieval/entities.py`, `src/evaluation/structural_inputs.py`), do CSV congelado (`data/raw/testes-rag-annotated.csv`) e da observação exploratória O3 (`data/eval/graph_state_post_restore.md`), executado em Python 3.12.3, NumPy 2.5.5 e SciPy 1.18.1.

### 8.1 RQ1 — H1.2 (simulação Monte Carlo do nulo por permutação)

Parâmetros da simulação: 400 estudos sintéticos × 1.000 permutações por estudo, seeds `42+N`, agrupamento textual k-means com `k=5`, comparando o regime fragmentado com o regime balanceado em tamanhos `N ∈ {30, 74, 150}`:

- **Calibração sob H0 (`align=0`):** a taxa de `ARI > P97,5` permaneceu entre `1,5%` e `3,0%` em todos os tamanhos `N ∈ {30, 74, 150}` nos dois regimes (fragmentado e balanceado).
- **Poder do Rival (a) no regime fragmentado:**
  - Para `N=74`, `C_L=29` e ~75% de pares de 2 nós: `41,7%` (IC 95% Wilson `[37,0%; 46,6%]`) em `align=0,35` (`E[ARI]=+0,025`, `P97,5=+0,024`) e `97,0%` `[94,8%; 98,3%]` em `align=0,55` (`E[ARI]=+0,062`).
  - Para `N=30` (piso D5, regime fragmentado, `C_L=12`): `69,5%` `[64,8%; 73,8%]` em `align=0,55` (`E[ARI]=+0,127`) e `98,3%` `[96,4%; 99,1%]` em `align=0,75`.
- **Diagnóstico do Rival (b):** em `N=74` sob H0, o nulo com tamanhos preservados produz `E[NMI_nulo]=0,340` (`P97,5=0,384`) no regime fragmentado contra `0,077` (`P97,5=0,137`) no regime balanceado. Por esse motivo, a regra anterior `NMI > P97,5` disparava em apenas `1,3%` `[0,6%; 2,9%]` sob artefato puro de granularidade, justificando a correção do Rival (b) registrada na seção 7.

### 8.2 RQ1 — H1.1 (identificabilidade e precisão descritiva)

- O contraste `(a) × (b)` tem **identificabilidade de 0%** sem revisão humana devido à fonte comum de erros correlacionados entre os dois extratores regex sobre o mesmo texto.
- O rival `(c)` apresenta alta precisão nas proporções estimadas: a meia-largura do IC 95% no pior caso (`p=0,50`) é de `±1,05 p.p.` em `n=8.764`, `±5,66 p.p.` em `n=300` recusas e `±3,10 p.p.` em `n=1.000`.

### 8.3 RQ2 — Auditoria estática de exposição, piloto D4 e sensibilidade

- **Funil estático de exposição** (CSV congelado × `src/retrieval/entities.py` × `src/evaluation/structural_inputs.py` × 28 `Tema` de O3):
  - `54` perguntas legislativas `in_scope` (`14` `tema`) → `41` sintaticamente limpas em `_references` sem adjudicação (`10` `tema`; `13` com falha sintática) → `22` extraem `tema:*`, das quais `16` não casam nenhum dos `28` `Tema` de O3 e `2` (`pos=53`, `pos=95`) casam apenas `Tema` com `DISCUTE_SOBRE = 0`.
  - Apenas `4` perguntas no quadro inteiro casam `Tema` com `DISCUTE_SOBRE > 0`: `pos=6` e `pos=25` em `documentos` (elegíveis), além de `pos=60` em `ensino` e `pos=101` em `credenciamento` (ambas com falha sintática e risco de ausência no catálogo UNESP). Sem adjudicação (ou caso as normas externas não estejam no catálogo), resulta `n_exposto = 2` em `C = 1` componente temático (`documentos`), tornando determinística (`100%`) a condição de indeterminação para generalização.
- **Gate do piloto D4:** nas 6 primeiras perguntas temáticas elegíveis (`pos=6, 7, 15, 19, 20, 25`), apenas `2` são expostas (`pos=6, 25`), ambas no mesmo componente `documentos` (portanto não independentes, conforme a seção 5). Definindo `p_shift` como a probabilidade marginal do evento qualificatório completo exigido por `_pilot_gate` em cada pergunta exposta (contribuição exclusiva indireta **e** mudança no top-5), um **modelo ilustrativo sob independência (i.i.d.)** produz `P(passar) = p_shift²`: `25,0%` para `p_shift=0,50` e `49,0%` para `p_shift=0,70`, exigindo `p_shift ≥ 0,894` para atingir `80%`. Como as duas perguntas compartilham o mesmo componente `documentos`, sob dependência positiva a probabilidade conjunta situa-se no intervalo `[p_shift²; p_shift]` (por exemplo, de `49,0%` sob independência até `70,0%` sob correlação positiva perfeita para `p_shift=0,70`, com limite comonotônico de `p_shift ≥ 0,80` para `80%`).
- **Régua de sensibilidade / MDE (teste t pareado, 80% de poder, α=0,05 bilateral / Bonferroni 0,025):**
  - `n=2` ⇒ `dz = 12,76 / 22,58`;
  - `n=3` ⇒ `dz = 3,26 / 4,94`;
  - `n=4` ⇒ `dz = 2,13 / 2,72`;
  - `n=14` ⇒ `dz = 0,81 / 0,91` (poder de `41,0%` para `dz=0,50`).
  - Para H2b com `|G|=1` (`33/41` das perguntas limpas; `7/10` das temáticas), o teste exato de sinais/McNemar tem poder `0,0%` para `n_discord ≤ 5` (menor valor-p possível = `0,0625`) e exige `17–20` pares discordantes para alcançar `80%` de poder com `p_dir=0,85`.
- **Teto estrutural de clusterização (`C_max = 12` `Tema` com `DISCUTE_SOBRE > 0` em O3):** no nível do cluster (`gl=11`), `MDE = 0,889` (`α=0,05`) / `1,008` (Bonferroni); com `ICC=0,50`, o piso assintótico (`m→∞`) é `dz = 0,63` (`ΔP = 0,13` para `SD=0,20`).
- **Simulação Monte Carlo das regras de H2a (`R=5.000`, `ICC=0,5`, seed `20261127`):** sob H0 com artefato de gabarito (`p_art=0,25`), a decomposição `Δ|R∩G|` combinada ao filtro `C ≥ 2` reduz as falsas confirmações de `43,9% → 0,0%` (`S1: n=2, C=1`), `56,6% → 5,2%` (`S2: n=3, C=2`) e `64,2% → 10,5%` (`S3: n=4, C=3`). O poder operacional sob H1 médio (`p_ganho=0,35`, `p_perda=0,05`) é de `0,0%` (`S1`), `31,8% [30,5%; 33,1%]` (`S2`) e `54,7% [53,3%; 56,1%]` (`S3`), reforçando que H2c é o desfecho provável sob o quadro atual e fundamentando a escolha descritiva sem valor-p.
