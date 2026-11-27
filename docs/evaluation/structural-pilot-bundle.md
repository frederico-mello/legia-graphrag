# Pacote congelado do piloto estrutural

## Produtor futuro: somente contrato

O produtor recebe o escopo de leitura explicitamente autorizado, a identidade
do retrato imutável e as versões da captura e do protocolo. Antes de produzir
qualquer ranking, sela catálogo, versão e ordem do quadro original, gabarito
canônico, elegibilidade, exclusões justificadas e IDs do piloto: as primeiras
até seis temáticas elegíveis na ordem original, sem sorteio, reposição ou
tuning. Se houver adjudicação, registra referência da evidência e justificativa
prévia, sem exigir avaliador humano.

Em uma única captura consistente, em somente leitura, entrega as entradas
comuns aos dois braços. Identidades do grafo, catálogo, índice, modelo vetorial
e saídas devem estar verificavelmente ligadas ao mesmo retrato. Se houver
componentes ou páginas distintos, comprova a conclusão de cada operação no
mesmo retrato. Uma versão igual ou dois horários próximos não provam o vínculo.
Para uma origem real, usa o resultado do casamento temático do próprio Neo4j,
inclusive temas sem pares, e as três vias completas antes de `LIMIT 50`; não
reconstrói o casamento com regex Python nem usa uma amostra já cortada.

O produtor não gera rankings A/B. Os recibos requerem evidência de origem e
critério de confiança aprovados separadamente. Nem um hash nem um total calculado
das linhas já recebidas atesta completude ou autorização. Nenhum produtor real,
coletor, acesso à origem, piloto ou rodada estão implementados aqui.

## Formato v1 e perfil admitido

Dois documentos JSON locais em UTF-8, com chaves fechadas e sem membros
duplicados. `digest(valor)` é SHA-256, hex minúsculo, dos bytes ASCII de
`json.dumps(valor, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
allow_nan=False)`; listas mantêm ordem, números são os representados por essa
serialização Python, e não se aceita score não finito. O importador v1 admite
somente o perfil fictício `synthetic`; `real` é recusado, sem conversão. Um
perfil real futuro exige autorização e regras próprias de confiança.

- Pacote: `manifest`, `manifest_sha256`, `units`. O digest do manifesto não
  inclui `manifest_sha256`. O manifesto tem `schema` (`structural-pilot-bundle/v1`),
  `identity`, `pilot_ids`, `cohort_sha256` e `unit_sha256` (mapa nome → digest
  do objeto `{state, rows}` inteiro). Só `state: complete` com recibo é apto;
  `failed` é falha explícita. Unidade ausente não é vazio; fonte não prevista
  fica fora da agenda e não tem materialização.
- `identity` contém `kind`, `corpus`, `snapshot`, `capture`, `origin`, `dataset`,
  `code`, `protocol`, `extractor`, `normalization`, `index`, `model`, `backend`,
  `alpha`, `beta`, `top_k`, `theme_limit`, `vector_limit`, `vector_min`.
  O perfil v1 mantém `structural-noise-offline/v1`, `custom`, α=0,6, β=0,4,
  `top_k=5`, limites temático 50 e vetorial 10, mínimo vetorial 0,55
  (o filtro não é aplicado pelo importador). Seu `code` é
  `fixture:contract/v1`, não um commit do comparador. Extrator e normalização
  são `fixture:annotations/v1` e `fixture:collapse-whitespace/v1`.
  As outras identidades de origem/retrato usam o namespace `fixture:`.
- Registro independente: `schema` (`structural-pilot-origin-receipts/v1`),
  mesma `identity`, `cohort_sha256`, `cohort_phase` (`pre-ranking`) e `receipts`.
  O digest do documento inteiro
  é fornecido por canal local confiável, fora do pacote. Cada recibo, indexado
  pela chave da unidade, tem `operation` (tipo de operação versionado),
  `parameters`, `window`, `state`, `count` e `rows_sha256`. `complete` indica
  que a operação terminou na janela declarada, sem truncamento fora do contrato.
  `count` e o digest das linhas são cotejados com o pacote; recibo e manifesto
  também têm de coincidir com a cobertura derivada da coorte e agenda. A janela
  é `{"limit":null}` para operações completas sem corte e `{"limit":10}` para
  a lista vetorial comum pré-filtro. Todos os recibos fictícios herdam a
  identidade e, portanto, a captura e o vínculo índice/modelo do registro.

### Unidades e vínculos

| Chave | Linhas, na ordem relevante |
|---|---|
| `catalog` | `{id, reference}`; ID canônico único e referência mínima para auditar a resolução. |
| `cohort` | `{position, type, expected, exclusion, adjudication}`; posições lógicas únicas e crescentes do quadro legislativo. O ID é `dataset:position`; tipos `tema`, `artigo`, `demais`. Elegível: conjunto não vazio de IDs canônicos únicos e `exclusion:null`; excluída: motivo e `expected:[]`. Adjudicação é `null` ou `{evidence, rationale}`. |
| `queries` | Uma linha `{id, text, entities, terms, routes}` por ID do piloto na ordem selada. Entidades são `{kind, value}`; rotas são `{kind, parameter}`, em ordem: entidades estruturadas `tema`, `norma`, `artigo`, `orgao` com valor não vazio; sem elas, rota `semantic` se houver termos; sem termos, nenhuma rota de grafo. O vetor é sempre comum e previsto. |
| `q/<posição>/vector` | `{rank, norm, chunk, score, origin}` na ordem da fonte (ranks consecutivos desde 1 e chunks únicos). |
| `q/<posição>/r/<ordem>/common` | `{rank, norm, chunk, score, origin}` na ordem da fonte; `chunk:null` indica candidato de norma. Só para rota não temática. |
| `q/<posição>/r/<ordem>/match` | Chaves estáveis de temas casados. Só para rota temática; `<ordem>` é 1-based. |
| `q/<posição>/r/<ordem>/{regulamenta,norm-article,chunk-article}` | Respectivamente `{norm, theme}`, `{norm, theme, article}`, `{norm, theme, article, bridge}`. Cada linha identifica uma proveniência; registros distintos podem compartilhar o par Norma–Tema. `bridge` referencia chunk cujo `BELONGS_TO` é a norma registrada. |
| `articles` | Inventário mínimo de chaves estáveis dos artigos citados nas proveniências, distinguindo homônimos. |
| `chunks/<norm>` | `{id, norm_type, usable, content_sha256}` para as normas mencionadas pelas fontes. A chave da unidade dá o `BELONGS_TO`. Uma lista vazia precisa de recibo. `usable:false` e `content_sha256:null` distinguem conteúdo ausente/inutilizável; quando utilizável, o fingerprint representa a equivalência do conteúdo sob a normalização versionada. |

O selo de coorte é o digest de `{catalog, cohort, pilot_ids}`, usando as
listas de linhas dessas duas unidades. `operation` é o último segmento da
chave seguido de `/v1`, exceto a projeção, que usa `chunks/v1`. Parâmetros são
`{}` para catálogo, coorte, consultas e artigos, `{norm}` para projeção,
`{id, text}` para vetor e `{id, route, parameter}` para rotas de grafo
(`route` é a ordem 1-based da invocação). Isso vincula o resultado da
operação a suas entradas sem adivinhar rotas ausentes.

Dentro de cada invocação temática, ambas as vias indiretas demonstram a
mesma relação `DISCUTE_SOBRE` quando usam a mesma chave estável de artigo.
Cada vínculo Norma–Artigo ou Chunk–Artigo observado deve, portanto, alcançar
todos os temas casados que alguma dessas vias demonstra para aquele artigo
na mesma invocação. Isso não exige que ambas tenham os mesmos vínculos,
nem infere vínculos não observados, temas não casados ou resultados de outra
invocação. Trata-se de uma checagem da evidência interna do pacote, não de
uma prova de completude da origem: hashes e recibos não tornam observáveis
arestas omitidas por todas as vias.

Capturar só o necessário para auditar a resolução, a projeção e a deduplicação
sem alterar seus critérios. Não incluir credenciais, URI, ementas, texto
integral ou textos de chunks. Se a representação não preservar a equivalência
exigida pelo protocolo, não considerar o pacote apto. Os diagnósticos trazem
apenas código e região estrutural fixa, sem copiar valores do pacote.

## Uso local com a fixture

Execute da raiz do repositório, usando os dois arquivos fictícios entregues.
O digest de referência, abaixo, pertence ao registro desta fixture, não ao
pacote importado. Não gere a referência a partir de um registro não confiável
para fazê-lo passar na validação.

```python
from pathlib import Path

from src.evaluation.structural_pilot_bundle import BundleError, load_bundle

fixture = Path("tests/fixtures/structural_pilot_bundle")
try:
    bundle = load_bundle(
        fixture / "bundle.json",
        receipts_path=fixture / "origin.json",
        trusted_receipts_sha256="f996e124ef09461b9020189bdbb6229acdad97b0e2e8a952fcd6a701d2e7068e",
    )
except BundleError as error:
    print(error.code, error.section)
else:
    print(bundle["manifest"]["pilot_ids"])
```

A fixture imprime `['fixture:ordered-1:5', 'fixture:ordered-1:9']`. Os recibos
fictícios atestam apenas o cenário construído para teste. A verificação
determina se o pacote é coerente com essa evidência fornecida e com o
contrato. Não determina a origem de texto arbitrário nem pode impedir alguém de
forjar uma nova âncora fictícia fora da fronteira de confiança. Não reetiquete
dados reais. O método lê os dois caminhos já indicados, não resolve referências
externas, não autoriza acesso e não executa ranking ou replay. Não há integração
com o comparador nem alteração de seu gate sintético.

## Duas decisões no relatório futuro

| Aptidão do pacote | Resultado do piloto | Exemplo e consequência |
|---|---|---|
| Inviável ou incompleto | Não executado | A origem não atestou a via Chunk–Artigo. Não é um piloto abaixo do limiar. |
| Apto | Não executado | O pacote passou na validação, mas não houve autorização de replay. Não é um piloto abaixo do limiar. |
| Apto | Inconclusivo ou inválido | Uma falha operacional impediu a comparação válida; não se registra a falha como vazio ou zero. |
| Apto | Válido, abaixo do limiar | Uma consulta teve só contribuição exclusiva indireta; outra teve só mudança no top 5. Nenhuma tem os dois sinais, logo nenhuma qualifica. |
| Apto | Válido, limiar atingido | Duas consultas distintas apresentaram, cada uma, os dois sinais. Resultado de viabilidade, não de melhora ou significância. |

Contribuição exclusiva significa via indireta de A após o corte temático,
sem via direta no insumo e sem obtenção por outra fonte híbrida. A mudança
considera a lista ordenada de normas únicas dos até cinco chunks finais,
por composição, ordem ou ambas. Nenhuma seleção, parâmetro ou limiar é ajustado
em função do resultado. A rodada completa exige autorização separada, limiar
atingido e o mesmo retrato; cobrir apenas o piloto não basta. Nenhuma linha da
tabela relata evento ou execução real.

## Revisão do comparador e integração pendente

A revisão local verificada do comparador é
`91139c6977f1d4985ce88839ad8ad3b27ce30db2`, árvore
`df74da7b43f4ce11506b836856dad28ad3d5f80f`, com pai
`ffd3aefd9669be9d88dd198c9b2852a14c161b54`. É o `HEAD` da branch
`openspec/study-structural-noise-legal-retrieval` na worktree limpa
`legia-graphrag-108`. `git show` e `git ls-tree` confirmaram os três módulos
`src/evaluation/structural_{inputs,retrieval,study}.py` e os testes do
comparador na revisão. A base deste importador não mudou.

O comparador confirma `structural-noise-offline/v1`, `custom`, α=0,6, β=0,4,
top-5, limite temático 50, limite vetorial 10 e mínimo vetorial 0,55.
O `QueryInput` tem posições para consulta, entidades, termos, vetor e fontes
comuns materializadas. Um mapeamento separado seria necessário para usar o
pacote no comparador, mas só mapear essas entradas comuns não basta:

- `replay_pair(manifest, graph, query)` não recebe resultados temáticos
  materializados. `_prepare` produz `Prepared` internamente chamando `_expand`,
  que usa regex Python nos nomes da `GraphFixture`. `Prepared.profile` guarda
  hits, não todos os temas casados (um tema sem pares não aparece no perfil).
- `Study` requer um `QueryInput` por pergunta elegível, não só pelo piloto.
  `run_pilot` e a validação de pares no relatório (`_index`) chamam
  `replay_pair` novamente. Chamar `_arm` diretamente com um `Prepared`
  fabricado não atende ao fluxo público com gate e validação de pares.
- A projeção e a deduplicação do comparador usam `Chunk.text`. O pacote
  minimizado guarda indicação de conteúdo utilizável e fingerprints, não os
  textos. Substituir textos por valores artificiais não é uma entrada
  suportada nem preserva a identidade do retrato do comparador.

A tarefa 3.2 fica bloqueada: é necessária uma interface explícita e
autorizada do comparador que consuma materializações por invocação e aceite
uma representação de conteúdo fiel ao protocolo sem refazer o casamento.
Também precisa tratar o escopo somente piloto sem exigir insumos inexistentes.
Nenhum mapeamento parcial, mudança de protocolo ou contorno do gate foi feito.
O gate continua recusando replay não sintético com
`offline_build_no_real_reader`, inclusive com autorização simulada.

Na revisão isolada sob `/tmp/opencode`, passaram 22 regressões fictícias de
`test_structural_noise_{inputs,retrieval,study}.py`, incluindo a recusa do
gate. O caso `test_versioned_csv_static_audit` foi excluído e o CSV não foi
materializado. Nenhum código foi trazido para esta worktree.
# Evolução sintética: pacote e recibos v2

O contrato v1 continua aceito por `load_bundle`, sem reinterpretar
`content_sha256`. O comparador materializado exige `structural-pilot-bundle/v2`
e `structural-pilot-origin-receipts/v2`; não há migração implícita nem upgrade
por troca de rótulo. Em v2:

- Ambas as identidades usam `code: fixture:contract/v2` e
  `content_profile: structural-chunk-content/v1`. `code` identifica o
  contrato, não a revisão Git do comparador, que continua no `Manifest`.
- Cada operação de recibo usa `/v2`. Em `chunks/{norm}`, os parâmetros
  contêm `norm` e `content_profile`. A identidade comum vincula captura,
  retrato e perfil; o recibo vincula a projeção por norma e o hash das linhas
  com `usable` e `content_fingerprint`. O pin do ledger continua independente.
- `content_fingerprint` substitui `content_sha256` somente em v2. Chunks
  utilizáveis têm fingerprint SHA-256 hexadecimal minúsculo; não utilizáveis,
  `usable: false` e `content_fingerprint: null`. Nenhuma linha leva texto de
  chunk. A referência explícita que alcançaria a projeção ainda precisa ter
  conteúdo utilizável; não se admite substituição por outro chunk.

Para `structural-chunk-content/v1`, `usable` equivale a `bool(text.strip())`.
O conteúdo normalizado equivale a `' '.join(text.split())` na revisão de
referência. O conjunto de whitespace é fixo: U+0009–000D, U+001C–0020,
U+0085, U+00A0, U+1680, U+2000–200A, U+2028, U+2029, U+202F, U+205F e
U+3000. Não se altera caixa nem se aplica normalização Unicode adicional.
O hash usa bytes ASCII de `structural-chunk-content/v1`, um byte NUL e o
conteúdo normalizado em UTF-8 estrito, sem BOM ou quebra de linha acrescentados.
Texto de referência não representável é recusado. Vetores conhecidos (inclusive
whitespace Unicode e texto composto/decomposto) estão em
`tests/fixtures/structural_pilot_bundle/content-vectors.json`.

`freeze_bundle` usa o mesmo validador offline de `load_bundle` e retém uma
cópia imutável validável do pacote, dos recibos e do pin; não retém os caminhos
nem consulta o disco no replay. O importador não executa ranking nem replay.
O comparador oferece `prepare_materialized`, `replay_materialized_pair` e
`Study.from_materialized`, com `Manifest` sintético correspondente à identidade
do pacote e com revisão do comparador identificada separadamente. O estudo
congela a coorte inteira, mas executa apenas o piloto e não abre rodada completa.

O validador não tem texto para recalcular fingerprints ou distinguir por si
só um digest bruto de um digest normalizado válido na forma. Contra um recibo
prévio e um pin independente, detecta mudança no digest; quem controla e
falsifica também o pin pode apresentar bytes internamente coerentes. A
verificação offline não prova origem, completude externa nem normalização de
texto ausente e não concede autorização.
