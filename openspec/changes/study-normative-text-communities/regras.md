# Regras operacionais do estudo

Documento versionado que fixa os critérios operacionais do fluxo antes de qualquer sorteio, vetorização ou execução empírica. Complementa `design.md` e `specs/normative-cluster-comparison/spec.md`: onde houver conflito, este documento prevalece, porque contém os critérios testáveis.

Status: **v1** (08/11/2026), com as decisões D1 a D5, D7, D9 e D11 confirmadas pela pessoa pesquisadora e D6 provisionada e verificada. A pré-condição de acesso está resolvida. Continuam em aberto D10 (alinhamento com a professora), D12 (escopo da leitura na revisão humana) e a identificação nominal dos dois avaliadores de D9. A tabela em `## 12. Decisões de produto e estado` traz o estado de cada uma.

**O que "congelada" significa, e em que momento.** A v1 é o documento vigente. O hash sha256 dela é registrado na tarefa 0.2, depois do portão de decisões (0.1), e é esse hash que o manifesto de toda execução carrega até a v2 existir. O congelamento que autoriza **sorteio e execução empírica** é o da **v2**, emitida pela tarefa 0.6, somente quando D12 estiver resolvida; até lá, o fluxo recusa sorteio e execução empírica e registra o bloqueio. O léxico de busca é artefato separado: é criado e congelado na tarefa 2.5, antes do sorteio, e o hash dele vai no manifesto. Nenhum hash de léxico é exigido no congelamento da v1, porque o léxico ainda não existe naquela altura, e a emissão da v2 não depende do léxico: depende só de D12.

**Rastro de alterações deste documento.** O congelamento vale para o momento do sorteio e da execução empírica, e nenhum dos dois ocorreu até 08/11/2026. As alterações abaixo foram feitas antes deles, para corrigir erros de medição, alinhar critérios divergentes entre os artifacts e registrar fatos verificados no ambiente; nenhuma delas reescreve resultado, porque não existe resultado. O congelamento efetivo é o da v2, que só é emitida quando D12 estiver resolvida; nesta data, D6, D9 e D11 estão resolvidas e D12 é a única decisão de produto ainda aberta que bloqueia o sorteio.

| Data | Alteração | Motivo |
|---|---|---|
| 08/11/2026 | Regra de prefixo do universo, com a composição medida (D11) | o grafo rotula 26.485 nós como `Norma`, mas só 8.764 são normas; sem a regra, a cobertura e o denominador da comparação ficam sem sentido |
| 08/11/2026 | Corrigida a contagem de isolamento no subgrafo normativo | o valor 26.325 e a consulta que o justificava estavam errados; a decomposição correta fecha em `26.485 = 159 + 16 + 26.310` |
| 08/11/2026 | Registrados `tipo` e `id_norma` como o que de fato são, e a precedência do cabeçalho sobre `data` | `tipo` vale a literal `"Norma"` em todas as nós e `id_norma` é identificador opaco; os ids "1" a "5" não têm data mas têm ano no cabeçalho |
| 08/11/2026 | Registrado o comportamento real das bibliotecas do ambiente | networkx 3.6.1 lança `ZeroDivisionError` em modularidade sem arestas; scikit-learn 1.8.0 devolve ARI e NMI perfeitos em partições constantes; o driver 6.1.0 aceita `default_access_mode` só na sessão |
| 08/11/2026 | D8 resolvida, com as versões efetivas | o manifesto precisa das versões do ambiente real |
| 08/11/2026 | Criada D12 (escopo da leitura na revisão) e dimensionada a carga de D9 | a carga medida e a concentração do texto na cauda mudam a decisão de capacidade |
| 08/11/2026 | D9 confirmada (dois avaliadores, cerca de 147 itens) e D11 confirmada (universo nas 8.764 normas numéricas) | decisões da pessoa pesquisadora, tomadas sobre a evidência medida |
| 08/11/2026 | D6 provisionada e verificada por execução | o perfil `legia_leitura` foi criado com o papel `reader`, e a leitura somente leitura foi provada por tentativas de escrita negadas |
| 08/11/2026 | Elegibilidade alinhada: aresta existente só é elegível com evidência textual recuperável no texto da norma de origem; destino fora do universo ou de id não canônico tem tratamento declarado | `design.md` e a spec exigiam evidência recuperável, as regras exigiam só tipo e destino; o conflito mudava o conjunto de arestas |
| 08/11/2026 | Contagem de arestas do limiar D5 definida (após a fixação do universo, só arestas com as duas extremidades dentro de `U_corpus`) e contagem do texto igual à ementa ajustada ao universo numérico (70 de 8.764, com a fonte) | o limiar de viabilidade dependia de uma contagem sem critério declarado |
| 08/11/2026 | Gramática e janela do cabeçalho do chunk 0 declaradas, com exemplos e contraexemplos | o teste de cabeçalho não reconhecível e a identidade não tinham oráculo único |
| 08/11/2026 | Ordem de congelamento reescrita: hash da v1 em 0.2, léxico congelado em 2.5, congelamento efetivo na v2 | a v1 era declarada congelada antes de existir o portão e exigia o hash de um arquivo que só nascia em 2.5 |
| 08/11/2026 | Desfecho da partição degenerada unificado com D5: métrica não informativa **e** estado inconclusivo do resultado principal | regras, spec e design admitiam dois desfechos para o mesmo caso |
| 08/11/2026 | Campo de alcance declarado com valor `nao_determinado`, léxico com formas explícitas e padrão de casamento, ordem dos chunks por campos legíveis, classificação de bloqueio por tarefa e escolha de reuso do extrator | lacunas de oráculo em 2.4, 2.5, 1.3 e 2.3, e a classificação de bloqueio era imprecisa |

## 1. Identidade do documento

- Versão do documento: `regras-v1`, com hash sha256 do arquivo registrado no manifesto de cada execução.
- Regras, léxico e parâmetros são congelados **antes** do primeiro sorteio e antes de qualquer execução empírica. Alteração posterior exige nova versão do documento e nova execução; não se reescreve resultado anterior. O congelamento tem três etapas, nesta ordem: (i) o hash da v1 do documento de regras é registrado na tarefa 0.2, junto com o hash da lista de stopwords efetiva; (ii) o léxico de busca é criado e congelado na tarefa 2.5, com hash próprio, antes do sorteio; (iii) a **v2** do documento de regras é emitida na tarefa 0.6, somente com D12 resolvida, e é o hash da v2 que autoriza o sorteio e a execução empírica, substituindo o da v1 no manifesto. Nenhuma execução empírica ocorre antes de (iii).
- O que aqui está escrito não pode ser escolhido em função de resultado observado (ARI, NMI, número de comunidades). Escolha posterior aos resultados é violação do plano e deve ser registrada como tal.

## 2. Universo e pergunta

- **O que conta como norma**: o grafo rotula 26.485 nós como `Norma`, mas a composição é medida e não é homogênea: 8.764 com `id_norma` numérico, 16.716 com prefixo `not-` (notícias), 940 com prefixo `pag-` (páginas) e 65 com prefixo `grad-` (graduação). Notícias e páginas não são normas e seu texto não é normativo, portanto **entram no `U_corpus` apenas os nós com `id_norma` numérico**, com os demais registrados na auditoria e nas contagens. A exclusão segue o comportamento já adotado em `src/enrich/norms.py:106` e `src/graph_analysis/corpus_stats.py:108`, que divergem entre si e por isso precisam de uma regra única.
- **Universo bruto (`U_corpus`)**: as normas do retrato com identidade válida (seção 4) e texto utilizável (seção 6), independentemente de terem ou não relação. O conjunto de candidatos a norma é o dos nós do retrato com rótulo `Norma` e `id_norma` numérico, e é declarado antes de qualquer filtro de identidade ou texto.
- **Universo de comparação (`U_cmp`)**: subconjunto de `U_corpus` com ao menos uma aresta elegível (seção 3) depois da auditoria.
- **Elegibilidade é propriedade da aresta, não do universo.** A elegibilidade (seção 3) é avaliada sobre o retrato e não depende de `U_corpus` nem de `U_cmp`, para não haver circularidade: uma aresta é elegível ou não por seus próprios atributos e pela evidência recuperada. Depois que `U_corpus` e `U_cmp` estiverem fixados, a contagem usada pelo limiar de viabilidade é feita **sobre o grafo induzido**: contam-se **apenas as arestas elegíveis cujas duas extremidades estão em `U_corpus`**. Aresta elegível com uma extremidade fora de `U_corpus` é registrada na auditoria com o motivo da exclusão e **não entra** na contagem do limiar. O limiar "arestas elegíveis >= 10" da seção 7 usa essa contagem.
- ARI, NMI, tabela de contingência, modularidade e a comparação textual são calculados **somente** sobre `U_cmp`. Agrupamento textual sobre `U_corpus` é opcional, rotulado como exploratório, sem ARI, sem NMI e sem número de comunidades.
- Toda saída declara `|U_corpus|`, `|U_cmp|`, `arestas elegíveis` e a **cobertura** `|U_cmp| / |U_corpus|` em porcentagem, junto de ARI e NMI. O denominador é o de **normas** (8.764 antes da auditoria de texto e identidade), e não o de nós rotulados `Norma` (26.485), para que a cobertura não esconda a composição do corpus. O número de arestas elegíveis declarado é o da contagem sobre o grafo induzido, descrita acima, e não o total de arestas elegíveis do retrato.
- **Texto igual à ementa, no universo aplicável**: entre as 8.764 normas de `id_norma` numérico, **70** têm `full_text` igual à `ementa` (0,80% do denominador), medido em 08/11/2026 (`regras.md`, seção 15) e confirmado pela pessoa pesquisadora em 08/11/2026. O total de 14.815 é a contagem sobre os 26.485 nós rotulados `Norma` e inclui ids fora do universo, por isso não é o número aplicável à cobertura.
- **Prefixo dos extremos**: as duas relações normativas cujo extremo tem prefixo `not-` ou `pag-` são registradas na auditoria e tratadas como não elegíveis, porque não relacionam duas normas.
- Pergunta declarada, na forma exata usada em relatório e apresentação: "Entre as normas auditadas da UNESP ligadas por relações normativas elegíveis, até que ponto o agrupamento textual de seus textos coincide com as comunidades formadas por essas relações?".
- Limiar de viabilidade: `|U_cmp| < 30` ou arestas elegíveis `< 10` produz estado **inconclusivo**: sem ARI, sem NMI, sem comparação entre partições. A contagem de arestas elegíveis é a do grafo induzido, com as duas extremidades em `U_corpus` (acima). O diagnóstico é registrado e a decisão humana é solicitada. O fluxo não troca a pergunta e não reporta métrica parcial como principal.

## 3. Tipos de relação elegíveis

- Elegíveis no primeiro marco: `ALTERA` e `REVOGA`, com origem e destino entre normas, direção preservada, destino resolvido conforme a seção 4 e **evidência textual recuperável no texto da norma de origem**, conforme os critérios abaixo.
- **Critérios de elegibilidade de uma aresta existente.** Todos precisam ser satisfeitos; a ausência de qualquer um deixa a aresta fora do grafo do estudo, registrada na auditoria com o motivo:
  1. **Tipo**: `ALTERA` ou `REVOGA` (D2).
  2. **Origem e destino são nós do retrato com rótulo `Norma` e `id_norma` numérico**, isto é, candidatos a norma. Extremo com prefixo `not-`, `pag-` ou `grad-` não é norma: a aresta é registrada como não elegível, com o motivo.
  3. **Destino resolvido de modo único**: a referência extraída do texto resolve para uma chave canônica (seção 4) que corresponde a **exatamente um** nó do índice de identidade (seção 4, população do índice). Colisão de chave, identificador não canônico no formato `X/AAAA` e ausência de ano deixam a referência não resolvida, e a aresta fica fora, registrada como pendente. O fallback por número cru é vetado (seção 4).
  4. **Evidência textual recuperável na norma de origem**: o texto da norma de origem (campo `full_text` ou, na falta dele, os chunks ordenados, seção 6) contém uma **janela de evidência** que sustenta a operação, a direção e o destino resolvido, conforme a regra determinística abaixo. **Sem evidência recuperável, a aresta não é elegível**, mesmo que tipo e destino resolvam.
  5. **Não é autorrelação**, tratada mais abaixo, nesta seção.
  6. **Alcance registrado** (seção 5), com o valor `nao_determinado` quando o texto não o determina.
- **Regra determinística de evidência (critério 4).** A evidência é reconhecida por regra única, sem interpretação do implementador:
  - **Janela**: a **sentença** que contém a forma de operação, delimitada por `.`, `!`, `?`, `;` ou quebra de linha; quando não há delimitador, o campo inteiro é o limite. A sentença é cortada no primeiro delimitador à esquerda e à direita da forma, e os delimitadores ficam dentro da janela.
  - **Forma de operação**: uma das formas declaradas no léxico da seção 9 (`lexico_busca.json`), com o casamento `\b<forma>\b` sobre o texto normalizado. A evidência só conta quando o `tipo_sugerido` da forma casa com o tipo da aresta. Forma com `tipo_sugerido` nulo (verbo apenas de busca) não serve de evidência.
  - **Identificadores da janela**: resolvem-se todos os identificadores da sentença pela seção 4 (extrator derivado + chave canônica). A sentença com **zero** identificador resolvido não gera evidência.
  - **Par e direção**: o par de identificadores da evidência é montado assim:
    - **Voz ativa** (`A altera B`, "altera a Lei X"): a norma de origem da evidência é a própria norma cujo texto contém a sentença, e o identificador resolvido da sentença é o **destino**. Direção: origem → destino.
    - **Voz passiva**, da lista fechada `fica revogada por`, `é revogada por`, `revogada por`, `derogada por`, `fica alterada por`, `é alterada por`, `alterada por`: o identificador resolvido da sentença é o **sujeito**, isto é, a origem, e o destino é a norma cujo texto contém a sentença. Direção: identificador → origem.
  - **Mais de um identificador resolvido na sentença**: a sentença serve de evidência apenas para o par cujo destino seja o identificador resolvido designado pela direção acima e cujo outro extremo seja a norma de origem; os demais identificadores da sentença são registrados como **menções concorrentes**, sem gerar aresta por si sós.
  - **Conferência com a aresta existente**: a evidência sustenta uma aresta existente (origem `O`, destino `D`) quando a sentença produz o par `(O, D)` ou `(O', D)` em que `O'` é a norma cujo texto contém a sentença, e a direção coincide com a da aresta. Sentença que produz par com outro destino, ou com direção invertida, não sustenta a aresta; a aresta fica pendente e o motivo é registrado.
  - **Registro**: toda evidência aceita carrega campo de origem, posição no campo (início e fim da sentença) e o texto da janela, para que a decisão seja auditável sem reler o documento.
- **A origem da evidência é o texto da norma de origem**, e não o nome da aresta, o rótulo do tipo ou a confiança herdada do grafo: uma aresta herdada cujo texto de origem não sustenta a relação é reclassificada como pendente e registrada com o motivo. Essa exigência é metodológica e pode reduzir o conjunto elegível a zero; nesse caso vale a regra de estado inconclusivo da seção 7, e o resultado não é improvisado com aresta substituta.
- Não elegíveis no primeiro marco, com motivo:
  - `REGULAMENTA`: no esquema vigente (`docs/graph-schema.md:32` e `:142`, `src/semantic/regulamenta.py:15-25`) é relação Norma-Tema criada por ocorrência textual. Não existe extrator Norma-Norma de regulamentação, portanto não há aresta normativa de regulamentação a eleger. Declarar regulamentação como tipo prioritário sem extrator é inconsistente; fica fora do marco até existir especificação de extração.
  - `SUPERSEEDS`: substituição sem operação verificável. O padrão "dispõe sobre" (`src/enrich/patterns.py:77-79`) não prova relação normativa.
  - `RELATED_TO`, `APLICA_A`: sem semântica normativa definida.
  - Norma-Tema por ocorrência textual, similaridade ou órgão: associação temática, nunca vínculo normativo.
- **Autorrelação**: sempre auditada em sua totalidade e sempre **excluída** do grafo do estudo. Autorrelação não relaciona duas normas distintas e distorce modularidade, Louvain e ARI. O resultado da inspeção é registrado e a contagem é reportada; não entra como aresta.
- O filtro de elegibilidade considera **tipo, rótulo do alvo e evidência**: só entra o relacionamento cujo alvo tem rótulo `Norma` e cuja norma de origem sustenta a relação (critérios 1 a 6 acima). Assim, Norma-Tema nunca entra no arquivo de relações normativas.
- Inventário completo de tipos (contagem por tipo no retrato) é gravado antes do sorteio, incluindo os tipos não elegíveis, para que os estratos e denominadores sejam auditáveis.

## 4. Identidade e resolução de referências

- **Identidade da norma alvo**: extraída do **cabeçalho do chunk 0** (`split = 0`), por posição no texto, e não pela ordem dos padrões de `parse_citations`. O cabeçalho é o trecho que nomeia a própria norma no início do texto. A existência do chunk 0 está confirmada para as 26.485 nós pelo rótulo `Chunk`, e o campo `split` é inteiro no dado vivo, de modo que a seleção do cabeçalho usa `split = 0` como inteiro. Na leitura, o adaptador converte `split` para inteiro e registra o tipo bruto de cada valor, porque o código legado aceita as duas formas (`src/enrich/norms.py:88`: `c.split = 0 OR c.split = '0'`).

**Gramática do cabeçalho.** "Cabeçalho reconhecível" tem um significado único, definido por regras fixas:

- **Janela**: o trecho candidato está dentro da menor destas janelas do chunk 0: as **3 primeiras linhas não vazias** ou os **500 primeiros caracteres** do texto.
- **Forma**: `<TIPO> [ÓRGÃO] [Nº|N°|N.º] <NÚMERO>` na linha do cabeçalho, com o tipo vindo da lista fechada da chave canônica (abaixo), comparado em minúsculas e sem acentos. O token `ÓRGÃO` é **opcional**, vem da lista fechada `unesp`, `universidade estadual paulista`, comparado em minúsculas e sem acentos, e **não** participa da chave canônica; a sua presença é registrada. O legado já aceita `unesp` opcional (`src/evaluation/metrics.py:51-56`), e a contagem de identidades reconhecidas apenas porque a forma admitiu o token de órgão é medida e registrada na auditoria.
- **Número**: sequência de dígitos, com separador de milhar opcional (`10.261` e `10261` dão o mesmo número `10261`).
- **Ano**: o primeiro número de 4 dígitos que aparece depois do número na mesma linha do cabeçalho; se o número vier na forma `<N>/<AAAA>`, o ano é `<AAAA>` e o número é `<N>`.
- **Ausência de ano**: tipo e número reconhecidos, ano ausente → **identidade incompleta**. A norma é excluída de `U_corpus` com o motivo "ano ausente" registrado, e o ano nunca é convertido em ano padrão (seção 4, chave canônica).
- **Exemplos**:
  - "LEI Nº 10.261, DE 1968" → `lei`, `10261`, `1968`.
  - "DECRETO Nº 63.689, DE 1990" → `decreto`, `63689`, `1990`.
  - "INSTRUÇÃO NORMATIVA Nº 5/2010" → `instrucao_normativa`, `5`, `2010`.
  - "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982" → `resolucao`, `9`, `1982`.
  - "Lei Complementar nº 123, de 2023" → `lei_complementar`, `123`, `2023`.
- **Contraexemplos**, que não produzem cabeçalho reconhecível:
  - "LEI" isolado, sem número → não reconhecível.
  - "Artigo 5º" → não é cabeçalho de norma, porque não traz tipo da lista fechada.
  - "LEI Nº 10.261" sem ano → cabeçalho **incompleto**: tipo e número são lidos, e a identidade é incompleta pelo motivo "ano ausente".
- **Propriedades do nó e o que elas não são**: o nó `Norma` tem `id_norma`, `tipo`, `data`, `orgao`, `id_documento`, `created_at`, `ementa`, `full_text` e `ementa_embedding`. O campo `tipo` vale a literal `"Norma"` em todas as 26.485 nós, ou seja, **não é o tipo jurídico** (Lei, Decreto, Resolução, Portaria). O `id_norma` é um identificador numérico opaco, não o número da norma. Portanto tipo, número e **ano** da norma são extraídos **somente do cabeçalho**: o campo `data` **não** completa a identidade e nunca vira ano. `data` é registrada como campo de **corroborância**, e a divergência entre `data` e o ano do cabeçalho é registrada na auditoria, sem alterar a identidade. A contagem de normas afetadas pela regra do ano (cabeçalho com tipo e número mas sem ano parseável, e cabeçalho com ano divergente de `data`) é medida e registrada na auditoria, como motivo de exclusão próprio, antes do sorteio.
- Se o cabeçalho não for reconhecível, a identidade é ausente: a norma é excluída de `U_corpus` e o motivo é registrado na auditoria. Cabeçalho reconhecível mas **incompleto** (ano ausente, ver a gramática acima) produz identidade incompleta, também excluída, com motivo distinto do anterior.
- **Chave canônica**: tripla `(tipo normalizado, número normalizado, ano de 4 dígitos)`.
  - Tipo normalizado por lista fechada: `lei`, `lei_complementar`, `decreto`, `deliberacao`, `resolucao`, `portaria`, `instrucao_normativa`.
  - Número normalizado: remove separador de milhar e zeros à esquerda não significativos. `10.261` e `10261` produzem a mesma chave `10261`.
  - Ano: ausente na referência significa **não resolvida**. Nunca converter ano ausente em 2000.
- **Órgão** é registrado quando disponível, mas não participa da chave: a documentação descreve o campo como UNESP e variantes (`docs/graph-schema.md:55`), que não discriminam.
- **Índice de identidade e população da colisão**: o índice que resolve chave canônica → nó é montado sobre os **candidatos a norma com identidade completa**, isto é, nós com rótulo `Norma`, `id_norma` numérico e cabeçalho com tipo, número e ano parseáveis (gramática acima), **antes** do filtro de texto. A colisão é propriedade da identidade, e não do texto: norma sem texto utilizável continua podendo ser destino de referência legítima, e notícia ou página que traga um cabeçalho de norma não entra no índice, porque não é candidata a norma (D11). A população do índice, o número de chaves e as colisões encontradas são registrados na auditoria antes do sorteio.
- **Colisão de chave**: se duas ou mais normas da população do índice compartilham a mesma chave canônica, todas ficam como candidatas ambíguas, sem resolução, e nenhuma aresta é criada. Não se resolve "mantendo a primeira identidade" (`src/enrich/norms.py:123-130`).
- **Fallback canônico vetado**: número cru aceito como identificador (`src/enrich/norms.py:186-188`) não é usado no fluxo novo. "Lei 74" sem ano não liga a um nó de id `74`. O risco é concreto: existem nós com `id_norma` "1", "2", "3", "4" e "5" e **data nula**, e são exatamente alvos possíveis de um fallback por número cru.
- **Identificadores não canônicos**: o formato `X/AAAA` aparece em `docs/graph-schema.md:52` e foi tratado como fantasma em `data/eval/graph_integrity.md`, com registro de nós fantasma em `data/eval/graph_state_post_restore.md:26`. Ids nesse formato não resolvem referência e são registrados na auditoria como padrão não canônico.
- **Extrator de referência: cópia isolada, não importação.** O fluxo novo tem seu próprio parser, copiado de `parse_citations` (`src/evaluation/metrics.py`), com as correções da seção 5 aplicadas na cópia. **Decisão técnica registrada em 08/11/2026**, por escolha delegada: a correção (c) exige distinguir "ano ausente", e a função legada **não expõe** essa informação: `parse_citations` mapeia ano ausente para `"0"` e `_norm_year` devolve 2000 (`src/evaluation/metrics.py:132` e `:71-72`), e `Citation.ano` é `int` sem marca de ausência (`:87`). Um wrapper só recuperaria essa informação reimplementando o parser, que é a cópia com outro nome; por isso a cópia é o caminho declarado e a importação é abandonada para o extrator. Justificativa: (c) é requisito testável (tarefa 2.3) e não há como cumpri-la por pós-processamento. Premissa verificável: a cópia coincide com o legado nos casos que o legado resolve corretamente. Critério de verificação: teste comparativo de equivalência para (a), (b) e (f), e teste divergente para (c) e (d). O módulo legado **não é alterado**, e a cópia fica isolada no pacote novo, sem `import src.enrich`, que falha fora do ambiente do projeto porque `src/enrich/__init__.py:8-9` importa `.cli`, que importa `neo4j` e chama `load_dotenv()` na importação (`src/embedder.py:39` faz o mesmo). **Contingência ampliada**: o motivo de copiar, e não importar, é a função legada não expor a informação que a correção exige; se isso mudar, ou se a cópia revelar dependência transitiva fora da biblioteca padrão, a decisão é reavaliada e registrada na tarefa 2.3 com a evidência que a motivou. Reuso de código não implica correção: os defeitos (a) a (f) da seção 5 são exatamente os casos que o extrator erra.
- A concatenação de ementa, `full_text` e chunks usada em `src/enrich/norms.py:273` não é reutilizada: a origem de cada menção se perderia. A aplicação de regex é **campo a campo**, e a proveniência registra o campo e a posição.

## 5. Escopo do marco mínimo: defeitos corrigidos e não suportados

Defeitos verificados por leitura de código e por execução literal, sem tocar em dados:

### Corrigidos no fluxo derivado

| ID | Defeito | Origem | Correção no fluxo novo |
|---|---|---|---|
| (a) | Número com e sem separador de milhar não casa: `Lei 10261/1968` contra cabeçalho `LEI Nº 10.261, DE 1968` | `src/evaluation/metrics.py:89-92` | Normalização de número da seção 4 |
| (b) | Auto-identidade pela primeira citação: `cits[0]` do chunk 0 pode ser a norma citada, não o cabeçalho | `src/enrich/norms.py:115-120`, `src/evaluation/metrics.py:125-150` | Identidade por cabeçalho do chunk 0 |
| (c) | Ano ausente vira 2000 | `src/evaluation/metrics.py:71-78` e `:132` | Ano ausente deixa a referência não resolvida |
| (d) | Colisão retém a primeira identidade | `src/enrich/norms.py:123-130` | Colisão vira candidata ambígua |
| (e) | Fallback canônico liga "Lei 74" a id `74` | `src/enrich/norms.py:186-188` | Fallback vetado |
| (f) | Instrução Normativa nunca resolve: extração devolve `('Instrução Normativa', '5/2010')` e `parse_citations` não tem tipo canônico | `src/enrich/patterns.py:13`, `src/evaluation/metrics.py:24` | Registrada como não resolvida e contada; sem extrator novo no marco |

Nota sobre (f): é correção de rótulo e de contagem, e não de resolução. `instrucao_normativa` é tipo de **identidade** (cabeçalho, seção 4) e não tipo de referência alcançável pelo extrator; a correção é registrar como não resolvida e contada, sem extrator novo. A lista fechada de tipos da chave canônica continua contendo `instrucao_normativa`, porque serve à identidade.

### Fora do marco, declarados como não suportados

- **Dispositivo** e escopo da revogação parcial: o extrator atual captura apenas tipo e número (`src/enrich/patterns.py:15-65`), sem ano, dispositivo ou alcance. Nenhuma aresta do estudo afirma revogação integral quando o texto indica revogação parcial.
- **Destino externo**: referência a norma fora do corpus permanece "fora do corpus", registrada, sem resolução e sem aresta.
- **Órgão como desambiguador**: não usado (seção 4).
- **Alcance da operação**: a aresta registra o que o texto sustenta, no campo `alcance`, com valor de um conjunto fechado: `integral`, `parcial`, `dispositivo_especifico` ou `nao_determinado`. `nao_determinado` é o valor padrão e significa que o texto não determina o alcance; ele **nunca** é reportado como revogação integral. Só se atribui `integral` quando o trecho de evidência sustenta a revogação do instrumento inteiro; menção a artigo, parágrafo, item ou dispositivo recebe `dispositivo_especifico` ou `parcial`. O campo é gravado no registro da aresta (seção 10), e a ausência do campo é tratada como `nao_determinado`.

Cada item fora do marco produz um teste que **demonstra a ausência de suporte**, e não uma aresta inventada. O relatório lista esses casos como limitação. **Oráculo do teste de alcance (tarefa 2.4)**: para toda aresta elegível, o valor de `alcance` pertence ao conjunto fechado acima, com `nao_determinado` como padrão; nenhuma saída afirma revogação integral para aresta cujo `alcance` seja diferente de `integral`. O teste falha se o campo `alcance` estiver ausente do registro ou se uma aresta com `alcance` diferente de `integral` produzir afirmação de revogação integral.

## 6. Representação textual

- **Campo vetorizado**: `full_text`. **Fallback**: concatenação ordenada dos chunks (por `split` e por índice), marcada como origem `chunks`. Sem `full_text` e sem chunks, a norma não tem texto utilizável.
- **Texto igual à ementa** (comparação após remoção de espaços nas extremidades) é sinal de conteúdo ausente: registrado na auditoria como condição e excluído de `U_corpus` e de `U_cmp`. **Regra confirmada pela pessoa pesquisadora em 08/11/2026.** Contagem aplicável ao universo: **70 das 8.764 normas de `id_norma` numérico** (0,80%), medido em 08/11/2026 (`regras.md`, seção 15). O total de 14.815 é a contagem sobre os 26.485 nós rotulados `Norma` e inclui ids fora do universo; ele é reportado como total do grafo e **não** como número do universo. A auditoria regenera a contagem por prefixo e exige que a soma por prefixo feche com o total de nós rotulados `Norma`.
- **Normalização**: minúsculas, remoção de acentos por NFKD, espaços colapsados, pontuação preservada como separador.
- **Tokenização**: `token_pattern = (?u)\b\w{2,}\b` (descarta tokens de um caractere).
- **N-gramas**: `(1, 2)`.
- **Pesos**: TF-IDF, `min_df=1`, `max_df=1.0`, `norm='l2'`, `sublinear_tf=False`, `use_idf=True`.
- **Stopwords**: lista de `src/enrich/keywords.py:18` (até `:209`), usada com a entrada duplicada `às` removida; a duplicata está em `:20` e `:208`. O **arquivo de stopwords efetivo** é o derivado gerado pelo fluxo, em `<diretório-de-execução>/stopwords_efetivas.txt`, com **uma palavra por linha**, na ordem da lista legada depois de remover a duplicata, sem espaços nas extremidades e com quebra de linha ao fim de cada linha. O hash sha256 é calculado sobre esse arquivo, que vai para o manifesto junto com o hash. O teste de 0.2 falha quando a lista derivada divergir do valor congelado. A alteração é declarada aqui para que o hash não esconda uma modificação silenciosa.
- **Textos duplicados** são mantidos no vetor e registrados. `KMeans` pode devolver menos grupos que o `k` pedido: o **k efetivo** é registrado por candidato, com regra de validade (seção 7).
- `KMeans(random_state=42, n_init=10)`; `k` de 2 a `min(10, n-1)`, com `n` do universo de comparação.
- **Silhouette cosseno** avaliado na mesma amostra fixa de identificadores de `U_cmp`, até 2.000, ordenada lexicograficamente e sorteada com `numpy.random.default_rng(42)`.
- Todos os parâmetros acima são **fixados antes** de qualquer sorteio e de qualquer execução empírica.

## 7. Casos degenerados, limiares e validade das métricas

- **Grafo sem arestas** (`m = 0`): modularidade é `None` (ausente não vira zero). No ambiente do projeto, `networkx` 3.6.1 **lança `ZeroDivisionError`** ao calcular modularidade de um grafo sem arestas, e não devolve 0; a implementação precisa proteger `m == 0` **antes** de chamar a biblioteca, e registrar `None`. `src/graph_analysis/communities.py:127` e `:134` chamam Louvain e modularidade sem `weight`, o que usa o atributo `weight` quando presente; o fluxo novo passa `weight=None` explicitamente nas duas chamadas, para que comunidades e modularidade usem o mesmo grafo sem peso.
- **Partição degenerada**: (i) uma única comunidade; (ii) todas as comunidades unitárias; (iii) k efetivo menor que 2 no lado textual.
- **ARI e NMI** são calculados somente quando as duas partições têm pelo menos 2 rótulos distintos e nenhuma delas é toda unitária. Caso contrário a métrica é **não informativa**: nenhum valor de ARI ou NMI é produzido nem reportado, o motivo é registrado, e o **estado do resultado principal é inconclusivo** (D5), com a decisão humana solicitada. As duas frases descrevem o mesmo desfecho, uma do ponto de vista da métrica e outra do ponto de vista do fluxo, e não duas alternativas. Partições constantes (uma classe) produzem ARI e NMI artificialmente perfeitos: confirmado no ambiente do projeto, com `scikit-learn` 1.8.0, o par constante sai com ARI = 1,0 e NMI = 1,0. Por isso a classificação de degenerada acontece **antes** do cálculo, e não depois de olhar o valor. No mesmo ambiente, singletons contra duas classes balanceadas saem com ARI = 0,0 e NMI = 0,46, o que confirma a inflação do NMI com classes unitárias e a necessidade de reportar o número de grupos de cada partição.
- O **número de grupos** de cada partição é reportado junto ao NMI, porque o NMI infla com muitas classes unitárias.
- **Coincidência com componentes**: registrada como coincidência, com o número de comunidades e o número de componentes reportados lado a lado. Quando o número de comunidades iguala o número de componentes não unitários, a coincidência é marcada como **trivial por construção** e não é tratada como rejeição automática nem como concordância substantiva.
- **Causa de granularidade declarada**: quando o número de comunidades do grafo for maior que o `k` máximo testado no lado textual, a concordância baixa entre as partições é esperada por construção, porque a granularidade estrutural não é comparável com a granularidade textual. O relatório declara essa causa junto de ARI e NMI, para que a leitura "baixa concordância" não seja tomada como achado substantivo. O limite de `k` e o número de comunidades entram no relatório como grandezas, e não só como métricas.
- **Estado inconclusivo**: quando `|U_cmp| < 30` ou arestas elegíveis `< 10` (contagem sobre o grafo induzido, seção 2) ou o caso degenerado se aplica, o fluxo registra diagnóstico, não produz métrica principal e sinaliza que a decisão é humana. No caso degenerado, o desfecho é o mesmo da métrica não informativa: nenhum valor de ARI ou NMI é produzido e o resultado principal fica inconclusivo, e não há caminho em que a métrica seja parcial e reportada como principal. O design e a spec usam a mesma regra: registrar e interromper o resultado principal, sem sucesso parcial e sem troca automática da pergunta.
- `weight=None` é passado explicitamente também ao cálculo de modularidade, para que communities e modularidade usem o mesmo grafo.

## 8. Amostragem e revisão humana

- **Gate obrigatório**: avaliador(es) confirmado(s) e tamanho final da amostra registrados **antes** de qualquer sorteio. Sem avaliador, o sorteio não acontece e o bloqueio é registrado sem simular revisão.
- Planilha inicial: todas as autorrelações do retrato; até 30 relações por tipo elegível das demais; até 30 documentos de `U_corpus` sorteados sem condicionar a aresta ou verbo; até 30 pares candidatos capturados e até 30 não capturados, em quadros separados.
- Sorteio: `numpy.random.default_rng(42)`, identificadores ordenados lexicograficamente antes do sorteio, reposição proibida. População e denominadores são registrados antes do sorteio.
- Registro de julgamento por item: identificador do item, tipo, decisão (confirmada, duvidosa, não confirmada), direção, destino, alcance, evidência com trecho e localização, avaliador, data e discrepância.
- Com um avaliador, declarar. Com dois, manter as divergências e não resolvê-las por média.
- Os quadros têm denominadores próprios. A proporção confirmada do quadro não capturado não é recuperação do corpus.
- **Escala confirmada em 08/11/2026 (D9)**: dois avaliadores e o plano inicial da seção 8, com cerca de **147 itens** e cerca de **294 julgamentos**. A carga medida que sustenta essa confirmação, e a proposta de escala alternativa, estão em `design.md`, seção 4; a alternativa fica registrada como referência, não como plano vigente.
- **Populações e carga medidas em 08/11/2026**, para a decisão de capacidade (D9): autorrelações 25 (87.224 caracteres em 25 documentos); relações elegíveis `REVOGA` 104 arestas em 104 documentos de origem, mediana 1.479 caracteres por origem; `ALTERA` 2 arestas em 2 documentos; documentos de `U_corpus` 8.694 utilizáveis, mediana 940 caracteres; pares capturados 114 pares sobre 159 documentos; pares não capturados, dependentes da busca. O plano inicial soma cerca de **147 itens**, ou cerca de **294 julgamentos** com dois avaliadores. O detalhamento e a proposta de escala estão em `design.md`, seção 4.
- **Discrepância de contagem registrada, a verificar no retrato (N12).** Os números acima não fecham entre si com os dados disponíveis, e **nenhum número novo é inventado aqui**: a seção 15 dá 134 `REVOGA` e 5 `ALTERA`, ou seja 139 relações `Norma`→`Norma`; menos 25 autorrelações, sobram **114** relações não autorrelativas, o que coincide com os 114 pares não ordenados distintos. Tirando as 2 relações cujo extremo tem prefixo `not-` ou `pag-`, esperam-se **112** por tipo. Já as contagens de carga dão `REVOGA` 104 e `ALTERA` 2, ou **106**, e o caminho entre 112 e 106 não está registrado. A **autoridade é o inventário da auditoria**, gravado antes do sorteio (seção 3), que regenera a contagem por tipo sobre o retrato congelado e é lá que a soma fecha. Enquanto isso, a carga de D9 (147 itens, 294 julgamentos) é **provisória**: ela é recalculada a partir do inventário antes do sorteio, e qualquer diferença em relação aos 147 itens é registrada como revisão de escala **antes** do sorteio, com decisão registrada, e nunca em função de julgamento já observado.
- **Escopo da leitura na revisão humana, pendente de decisão (D12)**: a regra deve declarar se o avaliador lê o documento inteiro ou apenas o trecho que sustenta o julgamento. O texto do corpus é fortemente concentrado na cauda: de 8.694 documentos utilizáveis, 976 passam de 5.000 caracteres e concentram 15,9 dos 24,5 milhões de caracteres, e 17 passam de 50.000. A escolha muda o esforço em uma a duas ordens de grandeza e muda o que se pode afirmar depois. Enquanto D12 não for decidida, o quadro de julgamento registra o campo de escopo efetivamente lido, para que o resultado não esconda a escolha.

## 9. Léxico da busca e regra de correspondência

- O léxico vive em arquivo versionado `lexico_busca.json`, com hash sha256 no manifesto, e é **congelado antes do sorteio** (tarefa 2.5). Ele nasce na tarefa 2.5, e não antes: o hash do léxico não faz parte do congelamento da v1 das regras (seção 1).
- **Estrutura do arquivo**: `versao`, `data` e a lista `verbos`, com um objeto por verbo, contendo `lema` (string), `formas` (lista de strings) e `tipo_sugerido` (`ALTERA`, `REVOGA` ou `nulo`).
- **Flexões: enumeração explícita, sem geração automática.** Cada verbo traz no arquivo a lista completa de suas formas, e a busca casa com as formas declaradas. Não há gerador de flexão: forma que não estiver no arquivo não casa. Acrescentar verbo ou forma exige reescrever o arquivo e refazer o congelamento. As formas são gravadas em **minúsculas e sem acentos**, e a carga do arquivo aplica a mesma normalização da seção 6, para que `substituido` e `substituído` casem com a mesma forma.
- **Conteúdo inicial do léxico**, que é o que nasce congelado na tarefa 2.5; a lista é a fonte, e o arquivo `lexico_busca.json` a serializa:

| `lema` | `formas` (minúsculas, sem acentos) | `tipo_sugerido` |
|---|---|---|
| `revoga` | `revoga`, `revogam`, `revogou`, `revogaram`, `revogando`, `revogado`, `revogada`, `revogados`, `revogadas`, `revoga-se`, `revogam-se` | `REVOGA` |
| `deroga` | `deroga`, `derogam`, `derogou`, `derogaram`, `derogando`, `derogado`, `derogada`, `derogados`, `derogadas`, `deroga-se`, `derogam-se` | `REVOGA` |
| `altera` | `altera`, `alteram`, `alterou`, `alteraram`, `alterando`, `alterado`, `alterada`, `alterados`, `alteradas`, `altera-se`, `alteram-se` | `ALTERA` |
| `modifica` | `modifica`, `modificam`, `modificou`, `modificaram`, `modificando`, `modificado`, `modificada`, `modificados`, `modificadas`, `modifica-se`, `modificam-se` | `ALTERA` |
| `substitui` | `substitui`, `substituem`, `substituiu`, `substituiram`, `substituindo`, `substituido`, `substituida`, `substituidos`, `substituidas`, `substitui-se`, `substituem-se` | `ALTERA` |
| `regulamenta` | `regulamenta`, `regulamentam`, `regulamentou`, `regulamentaram`, `regulamentando`, `regulamentado`, `regulamentada`, `regulamentados`, `regulamentadas`, `regulamenta-se`, `regulamentam-se` | `nulo` |
| `acresce` | `acresce`, `acrescem`, `acrescenta`, `acrescentam`, `acrescentou`, `acrescentaram`, `acrescentado`, `acrescentada`, `acrescentados`, `acrescentadas`, `acresce-se`, `acrescenta-se` | `nulo` |
| `extingue` | `extingue`, `extinguem`, `extinguiu`, `extinguiram`, `extinguindo`, `extinto`, `extinta`, `extintos`, `extintas`, `extingue-se`, `extinguem-se` | `nulo` |

- **Formas passivas de operação**, usadas só pela regra de evidência (seção 3), e não pela busca de candidatos: `fica revogada por`, `e revogada por`, `revogada por`, `derogada por`, `fica alterada por`, `e alterada por`, `alterada por`. Elas não entram em `lexico_busca.json`; estão declaradas aqui e na seção 3.
- **Mapa verbo para tipo sugerido**: `revoga` e `deroga` sugerem `REVOGA`; `altera`, `modifica` e `substitui` sugerem `ALTERA`; `regulamenta`, `acresce` e `extingue` são verbos **apenas de busca**, com `tipo_sugerido` nulo, porque o esquema vigente não tem tipo de relação correspondente para eles. Verbo apenas de busca nunca produz aresta elegível, e a coluna de divergência de tipo não se aplica a ele.
- **Padrão de casamento**: a forma casa com `\b<forma>\b` sobre o texto normalizado da seção 6 (minúsculas, remoção de acentos por NFKD, espaços colapsados, pontuação como separador). A fronteira de palavra impede que "revoga" case com "revogação" ou "revogado", e é por isso que as formas variantes estão enumeradas uma a uma. O casamento é por forma declarada, e não por radical.


- **Aplicação**: campo a campo (ementa, `full_text` e cada chunk), nunca concatenada. Janela de **captura de par**: a sentença que contém a forma de operação, com a mesma delimitação da regra de evidência (seção 3); sentença sem identificador resolvido não gera par.
- **Chave de correspondência**: par `(origem, destino)` montado pela regra de direção da seção 3, e registrado como par não ordenado, ordenado lexicograficamente e sem tipo, para a comparação com as arestas. Se a aresta elegível tem tipo diferente do sugerido pelo verbo, o par corresponde e a divergência de tipo é registrada em coluna própria.
- **Capturado**: par presente no conjunto de arestas elegíveis. **Não capturado**: par encontrado pela busca e ausente desse conjunto. Par com tipo divergente conta como capturado com divergência.
- **Incerteza**: intervalo de Wilson de 95% para proporção simples, por quadro e por estrato. Para estratos, contam-se e reportam-se as proporções por estrato, sem inferência global. Nenhuma estimativa vale para o corpus.
- A busca é amostra de omissões, não medida de recuperação global.

## 10. Contrato do retrato

Diretório do retrato, escrito por execução, com criação exclusiva e sem sobrescrita:

- `manifest.json`: `schema_version`, `snapshot_id`, `estado` (`concluido` ou `falhou`), `data_utc`, origem (`host`, `database`, `versao_servidor`, sem URI com credencial), parâmetros, versões de ferramentas, arquivos com sha256, contagens por tipo e por condição.
- `normas.jsonl`: `id_norma`, `tipo`, `numero`, `ano`, `orgao`, `ementa`, `full_text`, `chunks` com `split`, `ordem` e `texto`, `origem` de cada campo. Os tipos são declarados: `id_norma` string, `tipo` string, `numero` string normalizado, `ano` inteiro de 4 dígitos ou nulo, `orgao` string ou nulo, `ementa` string, `full_text` string, e em cada chunk `split` inteiro, `ordem` inteiro e `texto` string.
- `relacoes_normativas.jsonl`: `id_origem`, `id_destino`, `tipo`, atributos preservados (`weight`) e `origem` (grafo existente), sem evidência, porque o grafo atual não a carrega. A ausência de evidência no retrato é um fato do grafo de origem, e não uma dispensa: a evidência é recuperada do texto da norma de origem na auditoria, e é ela que habilita a elegibilidade (seção 3).
- **Registros derivados de relação** (saída da auditoria, tarefa 2.2): `id_origem`, `id_destino`, `tipo`, `elegivel` (booleano), `motivo` (string, presente quando `elegivel` é falso), `evidencia` (campo de origem, posição e trecho recuperado), `alcance` (valor da seção 5), `fonte`, `metodo`, `versao`, `regra_resolucao`, `revisao` e `decisao_de_uso`.
- `relacoes_tema.jsonl`: todo Norma-Tema e toda associação temática, em arquivo separado, para que a exclusão seja verificável por construção.
- **Escopo de nós e relações**: o retrato inclui os nós com rótulo `Norma` **que não são `Chunk`** (os 256.607 nós `Chunk` têm rótulo próprio e não são normas), e as relações cuja origem e destino são `Norma`. `BELONGS_TO` liga `Chunk` a `Norma` e, por isso, não é relação normativa: entra no inventário de tipos, não no arquivo de relações normativas. `MENTIONS` (para `Conceito`), `DISCUTE_SOBRE` e `REGULAMENTA` (para `Tema`), `HAS_ARTIGO` (para `Artigo`) e `APLICA_A` (para `Orgao`) ficam no inventário, fora do grafo normativo.
- **Checks de consistência** (todos obrigatórios, com resultado no manifesto):
  1. identificadores únicos de norma e **constraint UNIQUE confirmada por leitura** (`src/enrich/constraints.py:18`), sem presumir que exista;
  2. contagens de nós e de relações por tipo, conferidas contra o manifesto;
  3. hash sha256 de cada arquivo registrado e conferido na leitura;
  4. toda relação aponta para nós existentes no retrato;
  5. `relacoes_normativas.jsonl` não contém nenhum alvo com rótulo diferente de `Norma`;
  6. ids no formato não canônico `X/AAAA` listados como tal;
  7. ausência de escrita na origem: o acesso usa sessão e transação em modo de leitura e um driver falso nos testes registra o modo de cada sessão.
- **Consistência da origem**: o retrato é extraído em transação de leitura única, para que a extração veja um estado coerente. Se a transação única não for viável na instância configurada, o extração para e registra a limitação, sem aceitar retrato inconsistente como congelado.
- **Ordem dos chunks**: ordem primária pelo campo `split`, lido como **inteiro** e convertido na leitura, com o valor bruto e o seu tipo registrados, porque o código legado aceita `0` e `'0'` (`src/enrich/norms.py:88`). O empate de `split` é desfeito pelo índice embutido no `id` do chunk, no formato `{norma_id}-chunk-{idx:04d}` (`docs/graph-schema.md:77`), lido como inteiro; se o `id` não tiver esse formato, o desempate é o `id` em ordem lexicográfica, com o valor bruto registrado. `NEXT_CHUNK` (`src/graph_ops_safety.py:29`) é registrado como fonte secundária de corroboração: o retrato compara a cadeia `NEXT_CHUNK` com a ordem declarada e registra a divergência na auditoria quando elas divergem, **sem reordenar** os chunks, porque a ordem declarada prevalece. Com isso, o fallback textual da seção 6 sai em ordem reprodutível, e o tipo de cada campo fica registrado no retrato.

## 11. Saídas, diretório e proteções

- **Diretório padrão**: fora da árvore versionada do repositório: `${LEGIAG_ESTUDO_HOME:-~/legia-graphrag-estudos}/normative-cluster-comparison/<exec-id>/`. Se a pessoa pesquisadora preferir caminho dentro do repositório, o fluxo exige cobertura verificada por `git check-ignore` (hoje `.gitignore:56-59` cobre apenas arquivos gerados dentro de `data/eval/`) e um teste que falhe quando a saída não estiver ignorada.
- **Permissões**: diretórios 0700, arquivos 0600, verificadas por teste.
- **Criação exclusiva**: recusa de diretório existente, sem sobrescrita. Escrita em diretório temporário e renomeação atômica ao final. O manifesto carrega `estado`, de modo que diretório parcial de execução interrompida seja identificado e a limpeza seja decisão explícita da pessoa pesquisadora, nunca automática.
- **Confinamento**: caminhos confinados à raiz configurada, symlinks rejeitados, caminho externo recusado. `resolve_safe_path` (`src/utils/sanitize.py:116-138`) foi escopado para entrada não confiável e **não** é reutilizado para saídas.
- **Segredos**: registrar host e nome do banco, nunca a URI completa (`src/legia_graphrag.py:133` monta a URI na mensagem de erro). As saídas passam por varredura de credenciais, com teste.
- **CSV**: células iniciadas por `=`, `+`, `-` ou `@` recebem prefixo de escape, para evitar injeção de fórmula em planilha.
- **Compatibilidade com o estudo anterior**: as saídas não colidem com `data/eval/communities.csv` nem com `data/eval/` de forma geral (`openspec/specs/graph-analysis/spec.md:62`).

## 12. Decisões de produto e estado

| ID | Decisão | Valor decidido | Dono | Prazo | Estado | Quem fica bloqueado |
|---|---|---|---|---|---|---|
| D1 | Universo da comparação e redação da pergunta | `U_cmp` como universo de comparação, `U_corpus` como exploratório, cobertura reportada (seção 2) | pesquisadora | antes do sorteio | DECIDIDA em 08/11/2026 | 2.6, 2.7, 3.x |
| D2 | Tipos elegíveis | `ALTERA` e `REVOGA`; regulamentação fora do marco (seção 3) | pesquisadora | antes do sorteio | DECIDIDA em 08/11/2026 | 2.2, 2.7, 3.x |
| D3 | Representação textual | `full_text`, fallback em chunks, parâmetros fixos da seção 6 | pesquisadora | antes do sorteio | DECIDIDA em 08/11/2026 | 3.3, 3.4 |
| D4 | Escopo do marco mínimo | Corrigir (a) a (f); dispositivo, alcance, destino externo e órgão fora (seção 5) | pesquisadora | antes da implementação | DECIDIDA em 08/11/2026 | 2.3, 2.4 |
| D5 | Limiares de viabilidade e degenerescência | `|U_cmp| >= 30`, arestas `>= 10`, predicados da seção 7 | pesquisadora | antes da implementação | DECIDIDA em 08/11/2026 | 3.4 a 3.6 |
| D6 | Credencial de leitura da origem | usuário de banco dedicado somente leitura, com credencial separada da aplicação | pesquisadora e operação | antes da primeira leitura | PROVISIONADA e VERIFICADA em 08/11/2026: perfil `legia_leitura` com o papel nativo `reader`, escrita negada por execução e acesso ao banco `system` negado. A autorização do provisionamento e do teste de escrita é confirmação direta da pesquisadora ao coordenador, dada **depois** dos atos; não há registro de autorização prévia documentada | 1.1, 1.2 |
| D7 | Issue e cronograma no Project nº 35 | criar 4 issues desta change e vinculá-las ao Project nº 35 com Status e Data; a autorização não cobre push nem PR do repositório | pesquisadora | antes do Apply | DECIDIDA em 08/11/2026 | nada no código |
| D8 | Dependências e versões efetivas | registradas em 08/11/2026: Python 3.12.3, driver neo4j 6.1.0, scikit-learn 1.8.0, networkx 3.6.1, scipy 1.17.1, pandas 3.0.2, numpy 2.4.4, python-dotenv 1.2.2; servidor Neo4j 2026.04.0 enterprise, base `neo4j` | implementação | antes do congelamento | RESOLVIDA em 08/11/2026 | 0.3 |
| D9 | Disponibilidade de avaliador(es) e tamanho da amostra | dois avaliadores, amostra inicial da seção 8, **confirmado em 08/11/2026**: cerca de 147 itens, ou 294 julgamentos com dois avaliadores; quadro documentado em `design.md`, seção 4. A carga de 147 itens é **provisória** e é recalculada no inventário da auditoria antes do sorteio (discrepância de contagem registrada em `regras.md`, seção 8) | pesquisadora | antes do sorteio | DECIDIDA em 08/11/2026, por confirmação direta da pesquisadora (a primeira resposta foi "não sei", a confirmação veio depois) | 2.6 a 2.9 |
| D10 | Alinhamento com a professora sobre o recorte | recorte sem classificação e sem regras de associação | pesquisadora | antes da entrega | EM ABERTO | 4.6 |
| D12 | Escopo da leitura na revisão humana | declarar se o avaliador lê o documento inteiro ou apenas o trecho que sustenta o julgamento, e registrar o escopo efetivamente lido em cada item | pesquisadora | antes do sorteio | EM ABERTO; a escala de D9 foi confirmada em 08/11/2026 com 147 itens e dois avaliadores, e a definição do escopo ficou como última decisão antes do sorteio | 2.6 a 2.9 |
| D11 | Prefixos no universo | entrar no `U_corpus` apenas as normas com `id_norma` numérico, excluindo `not-` (16.716), `pag-` (940) e `grad-` (65); registrar os excluídos na auditoria | pesquisadora | antes do sorteio | DECIDIDA e CONFIRMADA pela pessoa pesquisadora em 08/11/2026, por confirmação direta | 2.1, 3.1 |
| D13 | Texto igual à ementa | norma cujo `full_text` é igual à `ementa` é registrada na auditoria e **excluída** de `U_corpus` e de `U_cmp`; contagem aplicável ao universo: 70 das 8.764 normas de `id_norma` numérico (seção 15) | pesquisadora | antes do sorteio | DECIDIDA e CONFIRMADA pela pessoa pesquisadora em 08/11/2026, por confirmação direta | 2.1, 3.1 |

**Rastreabilidade (D7):** as issues da change e os itens correspondentes no Project nº 35 (`legia-graphrag`, frederico-mello) são:

| Issue | Escopo | Item no Project nº 35 | Status | Data |
|---|---|---|---|---|
| #452 | Portão de decisões e credencial de leitura | item 297802674 | Em Andamento | 2026-11-11 |
| #453 | Acesso somente leitura e retrato congelado | item 297802688 | A Fazer | 2026-11-11 |
| #454 | Auditoria de dados, relações e revisão humana | item 297802612 | A Fazer | 2026-11-11 |
| #455 | Agrupamento textual, comunidades, comparação e validação | item 297802716 | A Fazer | 2026-11-17 |

As datas são as datas-alvo do plano de estudo, não compromissos. A criação das issues não cobre push nem PR do repositório.

**Provisionamento da credencial de leitura (D6):** executado e verificado em 08/11/2026. O perfil `legia_leitura` foi criado no servidor Neo4j 2026.04.0 enterprise com senha de 32 caracteres gerada aleatoriamente e recebeu o papel nativo `reader`. A verificação por execução mostrou: `SHOW CURRENT USER` devolve `["reader", "PUBLIC"]` e nenhum papel `admin`; a leitura devolve 26.485 nós `Norma` e 139 relações normativas; `CREATE`, `MERGE`, `DELETE` e `LOAD CSV ... CREATE` são negados com `permission/access denied`; o acesso ao banco `system` é negado; e a contagem do grafo é inalterada depois das tentativas. O risco residual do papel `PUBLIC`, que executa procedimentos de gerenciamento de conexões, foi eliminado com `DENY EXECUTE PROCEDURE`, reversível com `REVOKE DENY` e sem efeito sobre o `PUBLIC` compartilhado. A senha não foi registrada em nenhum artefato e não é versionada. O procedimento completo está em `design.md`, seção 1, e a tarefa 1.1 pode ser executada.

**Proveniência dos atos de D6, e o que não está comprovado.** A autorização do provisionamento e do teste de escrita é uma **confirmação direta da pessoa pesquisadora ao coordenador**, dada em 08/11/2026 **depois** de os atos terem ocorrido; não há registro de autorização prévia documentada, e este documento não afirma que houve. A **instância e o banco exatos** dos atos não são comprovados por este documento: o que fica registrado é o servidor Neo4j 2026.04.0 enterprise e a base local `neo4j`, tal como declarado nos próprios atos. O endurecimento com `DENY EXECUTE PROCEDURE` foi executado e verificado por leitura depois dele, e a autorização específica para essa instrução **não está comprovada separadamente**; a lacuna é de proveniência, e não de estado técnico verificado. Nenhuma nova conexão ou novo teste foi feito para fechar essas lacunas, porque a rodada em que este texto foi escrito proíbe tocar na base. As confirmações de D9, D11 e D13 são diretas da pessoa pesquisadora ao coordenador em 08/11/2026; a política de autonomia foi confirmada na mesma sessão, por retransmissão identificada do agente Hermes (correlação 20261108-autonomy-unblock-6abc05c-r3), e essa confirmação não altera a autoria das decisões.

**Pre-condição de acesso resolvida.** A leitura da base não está mais bloqueada por credencial. O que segue bloqueado é de outra natureza: o retrato congelado, a auditoria, a revisão humana e o congelamento dependem da **execução** do fluxo, que é do escopo do Maestro, e não de provisão de acesso. As decisões de produto ainda em aberto são D10 (alinhamento com a professora), D12 (escopo da leitura na revisão humana) e a identificação nominal dos dois avaliadores de D9.

## 13. Fora do primeiro marco

Sensibilidades e remissões removíveis, comparação de versões do grafo, permutações, análise de pares, apresentação, artigo, classificação supervisionada, regras de associação, reuso do componente `communities.py` e qualquer caminho GDS. Cada item tem entrada na spec como análise opcional, sem tarefa no primeiro marco. A apresentação consome somente resultados e evidências disponíveis, e não é produzida por esta change.

## 14. Divergência declarada com a capacidade existente

`openspec/specs/graph-analysis/spec.md:51-53` define comunidades normativas com Louvain preferencialmente via GDS e fallback NetworkX. O estudo usa NetworkX apenas, por decisão de reprodutibilidade e de risco (a projeção GDS escreve no catálogo da instância original, em `src/graph_analysis/communities.py:60-75`). O estudo não substitui o comando existente, não é comparável a ele e não reaproveita suas saídas. A divergência é declarada, não é uma modificação silenciosa da capacidade existente.

## 15. Procedência das contagens citadas

Todas as contagens abaixo foram medidas por inspeção somente leitura em 08/11/2026, contra a base local `neo4j` (servidor Neo4j 2026.04.0 enterprise), por sessão em modo de leitura, e são coerentes com o snapshot pós-restore `data/eval/graph_state_post_restore.md:18-21`. O relatório pré-rebuild `data/eval/graph_analysis_report.md` traz números diferentes, porque mede outro estado do grafo. As contagens são **regeneradas no retrato congelado** e a aritmética é conferida ali.

| Medida | Valor | Procedimento |
|---|---|---|
| Nós com rótulo `Norma` | 26.485 | `MATCH (n:Norma) RETURN count(n)` |
| Composição por prefixo de `id_norma` | 8.764 numérico, 16.716 `not-`, 940 `pag-`, 65 `grad-` | `CASE WHEN n.id_norma STARTS WITH ...` |
| Nós `Chunk` | 256.607, rótulo próprio, não são normas | `MATCH (c:Chunk) RETURN labels(c)` |
| Relações `Norma` para `Norma` | `REVOGA` 134, `ALTERA` 5 | `MATCH (a:Norma)-[r:REVOGA|ALTERA]->(b:Norma)` |
| Autorrelações | 25 | `WHERE a.id_norma = b.id_norma` |
| Pares não ordenados distintos | 114 | par ordenado por `id_norma`, com `count(DISTINCT ...)` |
| Nós em pares não autorrelativos | 159 | `UNION` dos extremos dos 114 pares, deduplicada |
| Nós com apenas autorrelação | 16 | têm autorrelação e nenhuma relação normativa não autorrelativa |
| Normas isoladas no subgrafo normativo | 26.326 | `26.485 - 159`: sem relação normativa não autorrelativa, em ambas as direções |
| Normas sem nenhuma relação normativa, autorrelação incluída | 26.310 | `NOT (n)-[:REVOGA|ALTERA]-(:Norma)` |
| Componentes no subgrafo normativo | 45, todos não unitários, maior com 55 | componentes calculados sobre os 114 pares |
| Normas sem relação normativa de saída | 26.359 | `NOT (n)-[:REVOGA|ALTERA]->(:Norma)`: ausência de **saída** |
| Normas com relação normativa só recebida | 49 | têm entrada normativa e nenhuma saída normativa |
| Reconciliação do isolamento | 26.485 = 159 + 16 + 26.310 | soma verificada |
| Nós com `full_text` preenchido | 26.485 | — |
| `full_text` igual à `ementa` | 14.815: 14.589 `not-`, 152 `pag-`, 70 numéricos, 4 `grad-` | `trim(n.full_text) = trim(n.ementa)` |
| Ids não canônicos com barra | 0 | `n.id_norma CONTAINS '/'` |
| Ids numéricos de 1 a 3 dígitos com data nula | 5 (`"1"` a `"5"`) | `n.id_norma =~ '^\d{1,3}$'` |

Notas de leitura que evitam erro de interpretação:

- **"Isolado" significa isolado no subgrafo de relações normativas.** Nenhuma `Norma` está isolada no grafo: todas têm `APLICA_A` para `Orgao` e `BELONGS_TO` de `Chunk`. As 26.326 normas isoladas no subgrafo normativo são isoladas **nesse subgrafo**, e é esse o sentido usado em todo o plano.
- **A decomposição do isolamento fecha exatamente e o critério é único.** O isolamento é medido em **ambas as direções**, e a decomposição é `26.485 = 159 + 16 + 26.310`: 159 nós têm ao menos uma relação normativa **não autorrelativa**, 16 nós têm **apenas autorrelação** e 26.310 não têm relação normativa nenhuma. O critério adotado de isolamento é "sem relação normativa não autorrelativa, em qualquer direção", que dá 26.326 (`26.485 - 159`); se a autorrelação também for contada como vínculo, o número é 26.310. As três parcelas e a soma são regeneradas no retrato congelado, e a auditoria exige que a soma feche.
- **Erro corrigido em 08/11/2026**: uma versão anterior deste documento registrava 26.325 normas sem relação normativa e atribuía a procedência à consulta `NOT (n)-[:REVOGA|ALTERA]->(:Norma)`. Os dois números estavam errados. A consulta citada mede apenas ausência de aresta de **saída** e retorna 26.359, porque 49 nós têm relação normativa somente **recebida**. O valor 26.325 vinha de uma união mal deduplicada, que contava 160 nós em vez de 159. O número 26.326 do `design.md` era o correto e passa a ser o critério declarado aqui.
- Os extremos com prefixo `not-` e `pag-` existem em duas relações normativas e são registrados como não elegíveis.
- **Texto igual à ementa: o número aplicável ao universo é 70.** A contagem de 14.815 cobre os 26.485 nós rotulados `Norma` e se decompõe em 14.589 `not-`, 152 `pag-`, 4 `grad-` e **70 numéricos**. Como o universo é o dos 8.764 nós de `id_norma` numérico (D11), o número que entra no denominador da cobertura é **70 de 8.764 (0,80%)**, e não 14.815. A regra de exclusão foi confirmada pela pessoa pesquisadora em 08/11/2026 (D13).
