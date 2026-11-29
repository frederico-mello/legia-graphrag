# Design

## Context

Ver `proposal.md` para a motivação e a decisão do pesquisador de **27/11/2026**. Referências normativas: `openspec/changes/study-normative-text-communities/regras.md` (D1/D2/D5/D11/D13, universos, evidência e cadeia de congelamento), suas cópias imutáveis em `src/normative_cluster/congelado/`, e **D3 operacional** de `docs/ops/README.md`, seção 1. Esta D3 operacional não é a D3 histórica de representação textual das regras.

O código já está em main. Entretanto, `leitura_local.py`, `leitor_preparacao.py`, `preparacao_relacoes.py`, `preparacao_vetores.py`, `viabilidade_local.py` e `comparacao_operacional.py` têm fronteiras sintéticas explícitas. Existência desses módulos não comprova execução empírica nem autenticação GPG. Esta change planeja somente a integração mínima necessária, sem duplicar algoritmos ou levantar guardas por renomear dados reais como sintéticos.

Após o merge do PR #467 em main (`f884096`), `.planning/REQUIREMENTS.md` reserva MOD-02 para avaliação de retrieval em estágio não especificado (OQ 3), `.planning/ROADMAP.md` reescopa a Fase 2 para a estrutura das normas, e `.planning/PROJECT.md`/`STATE.md` registram OQ 7 respondida como “não” e OQ 3 parcialmente respondida. Esses registros corroboram a decisão do pesquisador de 27/11/2026; esta change não os altera nem depende de edição concorrente. O quadro remoto foi consultado apenas para acompanhamento, sem atualização nesta entrega.

## Goals / Non-Goals

**Goals:** fechar o contrato de um marco único de diagnóstico estrutural normativo; distinguir base congelada, população utilizável e população comparável; integrar L1 autenticado às APIs existentes; garantir igualdade de bytes e inconclusão honesta.

**Non-Goals:** usar retrieval como proxy da estrutura, criar vínculos por similaridade, corrigir a origem ou retomar integralmente a Frente B. Sorteio 2.7, julgamentos 2.8/2.9, D10, provisionamento da cadeia D3, alteração de congelados, avaliação das 54 perguntas e publicação do artigo em quarentena ficam fora deste marco.

## Decisions

### 1. Universo congelado com denominadores explícitos

Usar a lista congelada das **8.764 normas com `id_norma` numérico** como base D11, e não 26.485 nós `:Norma`, nem 54 perguntas. Aplicar as regras existentes sem modificá-las: prefixos não normativos são auditados e excluídos; D13 exclui texto igual à ementa; identidade/cabeçalho, colisões e texto ausente seguem a auditoria congelada.

No vocabulário do código, `auditoria.ResultadoAuditoria.u_corpus` é o conjunto **utilizável após exclusões**, não uma promessa de 8.764 sobreviventes. Registrar separadamente `base_numerica_n=8764`, IDs/hashes da base, `u_corpus` utilizável, excluídos por motivo e `u_cmp` pós-vetor-zero. As 70 exclusões por texto igual à ementa e os 8.694 textos utilizáveis são observações históricas, não valores a forçar após os demais filtros. Listas e contagens devem fechar com o pacote congelado. Pacote divergente é recusado, não “corrigido” para reproduzir contagens.

`U_cmp` contém apenas normas ligadas por aresta elegível no grafo induzido final, com texto vetorizável; a cobertura principal é `|U_cmp|/|U_corpus utilizável|`, acompanhada da base 8.764. Não generalizar ARI/NMI a U_corpus.

Alternativa rejeitada: usar perguntas `in_scope` ou todos os nós `:Norma`; ambas mudariam a unidade decidida e o denominador.

### 2. D3 é a fronteira de leitura do perfil pré-registrado

Consumir L1 já emitido por **dump L0 → contêiner efêmero RO + fachada C2 → pacotes L1 assinados GPG**, conforme `docs/ops/README.md`, seção 1. Produção/disponibilização operacional de L0/C2/L1 é dependência externa, não tarefa de provisionamento deste estágio.

Na integração futura, verificar assinatura GPG com chave pública/fingerprint de emissor explicitamente confiável pelo operador (não aceitar chave só porque veio no pacote), hashes, inventário, identificador de L0 e proveniência C2 antes de materializar a entrada analítica. Registrar fingerprint e hashes, nunca credenciais/chaves privadas. Sem procedência, parar. Nenhuma conexão ao Neo4j original, tentativa de escrita, conta RBAC viva como fallback ou projeção GDS.

Alternativa rejeitada: reusar a CLI de exportação real diretamente contra a origem; os gates históricos de acesso não substituem D3.

Em 28/11/2026 o pesquisador autorizou a preparação de um [ensaio exploratório independente](ensaio-exploratorio-rq1.md), com cópia local do backup de 18/11, identidade pelo SHA-256 do arquivo e base D11 derivada. A tarefa 5.2 continua reservada ao L1 D3.

### 3. Reuso por etapa, sem nova implementação dos algoritmos

Todos os caminhos abaixo são relativos a `src/normative_cluster/`.

| Etapa | Módulos reais e uso previsto |
|---|---|
| Exportação/contrato | `exportacao.exportar_retrato`, `contrato.py` (registros, serialização JSONL, snapshot e checks), `diretorio.py` (hashes/saídas protegidas). Reusar o contrato de `manifest.json`, `normas.jsonl`, `relacoes_normativas.jsonl`, `relacoes_tema.jsonl` na materialização L1; não chamar o acesso à origem. |
| Congelamento | `congelamento.bloco_congelamento`, `congelado/regras_v1.md`, `congelado/regras_v2.md`, `stopwords.py`, `lexico_verificacao.py` e `lexico.py`. Conferir bytes e referências ativas antes de analisar; v1 é histórica e v2 ativa, sem fallback permissivo. `emissao.py`/`emissao_versionada.py` são procedimentos existentes de emissão, não tarefas a repetir. |
| Auditoria | `auditoria.auditar_normas`, `identidade.py` e `texto.py`: composição por prefixo, cabeçalho do chunk 0, índice/colisões, seleção de texto, exclusões e fechamento dos denominadores. |
| Relações/evidência | `relacoes.derivar_registros`, `extrator.py`, `detectores.py`, `janelas.py` e `lexico.py`: resolver identidades e recuperar evidência pelas regras congeladas, com motivos e fila de recusas. `preparacao_relacoes.py` serve de referência de orquestração sintética, não leitor L1 pronto. |
| Grafo induzido | `grafo.construir_grafo_induzido`: somente `ALTERA`/`REVOGA` elegíveis, extremos dentro de U_corpus, sem autorrelações, simples, não direcionado e não ponderado; preservar direção e proveniência nos registros auditados. Arestas simples, não menções ou registros duplicados, contam para D5. |
| Vetorização | `vetorizacao.py`, `texto.py`, `stopwords.py`, `parametros.py`: um fit TF-IDF no corpus utilizável, `full_text` com fallback chunks, tokens 2+, n-gramas (1,2), min_df=1, max_df=1.0, L2 e float64. Excluir vetores zero de ambas as partições e fixar U_cmp final sem ciclo de refit. `preparacao_vetores.py` fornece serialização CSR e desenho pós-zero existente. |
| Agrupamento textual | `agrupamento.avaliar_viabilidade` e `selecionar_k`: k-means seed 42, n_init=10, k=2..min(10,n−1), maior silhouette cosseno, empate pelo menor k; amostra interna fixa de até 2.000 IDs para silhouette. Essa amostra computacional não é o sorteio humano 2.7 nem usa as 54 perguntas. |
| Comunidades | `comunidades.detectar_comunidades`: NetworkX Louvain, resolution=1.0, seed=42, weight=None; modularidade no mesmo grafo, guardada antes da chamada se não houver arestas; classificação de degenerescência. |
| Comparação | `comparacao.comparar_particoes`: mapas ID→rótulo, mesmos IDs de U_cmp, ARI/NMI aritmético somente quando informativos; tamanhos, grupos e contingência. `comparacao_operacional.py` é referência da composição/validação dos produtos, ainda sintética. |
| Caracterização | `caracterizacao.caracterizar`, `estado_resultado_principal` e `renderizar_relatorio`: universo/viabilidade, advertência de granularidade, métricas e casos por ID; top termos TF-IDF, vínculos e anos apenas quando disponíveis. Evidência automática não é validação jurídica/humana. |
| Ambiente | `versoes.coletar_versoes` e `parametros.PARAMETROS_DO_ESTUDO`: registrar versões e parâmetros efetivos; não só valores declarados. |

A adaptação futura deverá manter separados os leitores sintéticos e a entrada empírica autenticada, preservando seus contratos e testes. APIs algorítmicas recebem os mesmos tipos já existentes, depois da verificação L1. TF-IDF, k-means e Louvain **não são LLM**: nenhum gerador, API de embeddings ou inferência generativa entra no fluxo.

Alternativa rejeitada: reimplementar clustering/comparação ou usar `src/graph_analysis/` com fallback GDS; introduziria outro contrato e risco de projeção na origem.

### 4. Reprodutibilidade por bytes, não apenas equivalência estatística

Os wrappers existentes usam `exec_id`, relógio e ambiente sintético em produtos. Não basta executá-los duas vezes e comparar rótulos com tolerância. A integração futura separará:

- **Bundle determinístico:** auditoria, universos/listas, exclusões, grafo, vocabulário/CSR, seleção k, partições, contingência, métricas/estado e caracterização/resumo. Ordem estável de IDs/arestas/grupos e serialização canônica existente. Dados ausentes continuam ausentes. Identidade lógica derivada dos L1 e configuração; sem caminho absoluto ou relógio corrente nos bytes.
- **Manifesto determinístico:** schema, decisão 2026-11-27, SHA do código, identidade/hash de L0/L1, hashes das assinaturas recebidas, fingerprint confiável, versões efetivas Python/dependências numéricas, parâmetros, seed/threads/backend, hashes das regras v1 histórica/v2 ativa, stopwords e léxico, e SHA-256 de cada produto. O manifesto não contém seu próprio hash; o checksum do manifesto fica em arquivo separado.
- **Recibo operacional separado:** horário real, diretório e identificador local da tentativa; não faz parte das saídas determinísticas comparadas. Não gerar nova assinatura GPG como saída comparável em cada reensaio: verificar as assinaturas dos mesmos L1.

Fixar ambiente numérico (versões, plataforma/BLAS e threads, incluindo limites de paralelismo) no ensaio. Rodar dois processos em diretórios distintos sobre os mesmos L1/configuração; comparar **todos** os hashes de produtos e manifesto, sem tolerância. Diferença é falha de aceite, mesmo se ARI coincidir. Não prometer identidade de floats entre arquiteturas/versões diferentes.

Alternativa rejeitada: retirar diferenças silenciosamente depois do cálculo ou aceitar igualdade aproximada. Metadados variáveis são separados por contrato antes da serialização.

### 5. Resultado inconclusivo é entrega válida, não sucesso científico parcial

Aplicar D5 no U_cmp pós-zero: menos de 30 normas ou 10 arestas simples elegíveis impede ARI/NMI. Partições vazias, constantes ou todas unitárias e ausência de k avaliável também tornam o resultado principal inconclusivo. Modularidade sem arestas é `None`, nunca zero; conjuntos de IDs distintos são erro de contrato. Reportar motivo, cobertura e limitações mesmo sem métricas.

As medições históricas de composição/esparsidade da Frente B (incluindo `captura-2026-11-26f`, U_cmp=74 reportado em `docs/ops/README.md`, seção 2) entram com data/proveniência como contexto, não como resultados automaticamente reexecutados em L1. Não escolher k por ARI/NMI, densificar o grafo ou remover isolados para obter resultado desejado. A granularidade é advertida antes das métricas; baixa concordância não prova degradação causal nem erro jurídico.

Alternativa rejeitada: publicar ARI/NMI parciais ou perfeitos de partições constantes como resultado principal.

### 6. Nulo por permutação de rótulos (critério de decisão da H1.2)

Refinamento aprovado pelo pesquisador em **2026-11-27**, antes de qualquer dado, registrado no pré-registro de `openspec/changes/stage2-controlled-retrieval-ablation/preregistration.md`. Quando D5 é satisfeito, permutar 1.000 vezes os rótulos da partição TF-IDF + k-means sobre os IDs de U_cmp em ordem estável, com gerador determinístico de seed 42. A partição Louvain fica fixa. A permutação preserva os tamanhos dos grupos e o conjunto de IDs. Cada permutação passa por `comparacao.comparar_particoes` ou pelas mesmas funções de ARI/NMI aritmético. O produto determinístico contém os 1.000 pares (ARI, NMI), `P2,5`, `P50` (mediana) e `P97,5` de cada métrica, o método de percentil fixado, a posição dos valores observados e a fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`). Todos esses valores são estritamente descritivos, não teste de significância: não há valor-p. Nos estados D5 inconclusivos, o nulo não é calculado, e sua ausência é registrada com o mesmo motivo. O produto entra no bundle determinístico da decisão 4, com SHA-256 no manifesto (seed, número de permutações, gerador e versão), e precisa ter identidade de bytes e SHA-256 idêntico entre os dois reensaios.

Alternativa rejeitada: permutar sem preservar tamanhos ou recalcular o nulo com outra semente; a primeira não controla a granularidade e a segunda quebra a identidade de bytes.

## Risks / Trade-offs

- L1/assinaturas/proveniência indisponíveis → bloquear somente execução empírica; preparar integração e testes offline futuros sem acessar a origem.
- U_cmp pequeno e seleção por conectividade → reportar cobertura e inconclusão, sem extrapolação às 8.764 normas.
- Leitores sintéticos não suportam entrada empírica → adaptar a fronteira explicitamente; nunca adulterar flags `sintetico` nem declarar caminho pronto.
- Flutuações numéricas de BLAS/threads → fixar ambiente e provar hashes; divergência permanece falha visível.
- Texto operacional legado ainda menciona n=54 → decisão datada nesta change prevalece para seu escopo; correções de outros documentos pertencem a trabalho separado.
- Sem revisão humana → resultados são hipóteses/diagnóstico automático; não estimar precisão/recall jurídico nem completar a Frente B por inferência.

## Migration Plan

A integração L1 do Apply consta da PR #481. A execução pré-registrada depende do L1 D3 específico e de autorização própria. A preparação exploratória de 28/11 usa uma cópia separada e termina antes da execução do pesquisador. O procedimento local está em [Ensaio exploratório RQ1](ensaio-exploratorio-rq1.md). Migração de banco e alteração de congelados ficam fora desta preparação.

## Open Questions

- **Open Question 3 — parcialmente respondida:** o Estágio 1 está definido sobre a estrutura das normas. Em qual estágio futuro ocorrerá a avaliação de retrieval com as 54 perguntas `in_scope` continua não especificado e não bloqueia este contrato.
- **Open Question 7:** respondida pelo pesquisador em **27/11/2026: não**. #456 mede ablação pareada de retrieval por tema e não é o Estágio 1. Registro de decisão fechada, não pendência a reabrir.

## Contrato do adaptador offline no Apply

O comando `python -m src.normative_cluster.stage1 executar` recebe um diretório L1,
uma raiz local de resultados e um identificador de execução. O operador informa
`--perfil fixture|d3`, `--chave-publica`, `--fingerprint` da chave primária
e `--base-sha256`. Esse último é o SHA-256 de uma referência **externa ao
pacote**, representada como lista JSON de IDs D11 ordenados lexicograficamente,
serializada por `diretorio.serializar_json` (UTF-8, indentação de dois espaços,
LF final). O perfil `d3` exige 8.764 IDs e o hash dessa lista. `fixture` usa a
contagem real do pacote de teste e exibe 8.764 apenas como referência do estudo.
A autorização específica de 5.2 permanece um requisito operacional.

O contrato L1 v1 contém os seguintes arquivos.

- `l1.json` e `l1.json.sig` formam o envelope e sua assinatura GPG binária destacada
  sobre os bytes exatos. O envelope tem `schema_version: "1"`, `perfil`,
  `l0: {id, sha256}`, `c2: {id, modo, l0_sha256, snapshot_id}` e
  `manifesto_retrato: {bytes, sha256}`. C2 declara `modo: "efemero_ro"` e
  vincula o hash de L0 ao snapshot do retrato. A chave primária é fixada
  independentemente do pacote. Uma assinatura feita por subchave é aceita
  quando seu fingerprint primário corresponde ao configurado. O chaveiro é
  isolado e temporário. A autenticação verifica a atestação assinada do emissor.
  O adaptador não abre L0 nem reexecuta a coleta C2.
- `manifest.json` segue o contrato de exportação do retrato na versão 1,
  estado concluído, ambiente `sintetico` em fixture ou `origem` no perfil D3.
  Declara exatamente `normas.jsonl`, `relacoes_normativas.jsonl` e
  `relacoes_tema.jsonl`. Hash e tamanho precedem a leitura dos registros.
  Contagens, inventário, tipos, extremos, rótulos, ordem dos chunks e snapshot
  são conferidos sobre os dados locais. O manifesto só é consultado depois de
  autenticado. Seus campos de host, acesso e versões de exportação não são
  propagados pelo diagnóstico.
- As referências de v2, stopwords e léxico no retrato devem coincidir com as
  cópias locais conferidas. A cópia v1 histórica também precisa estar íntegra.
  A leitura sintética anterior conserva suas próprias guardas de ambiente.

A etapa textual recebe todos os IDs de U_corpus auditado, inclusive isolados.
O analisador de tokens identifica vetores zero antes do fit. O único fit usa
os textos restantes. U_cmp é a lista ordenada dos extremos em arestas elegíveis
após exclusão dos vetores zero. A mesma seleção de linhas da CSR alimenta o
agrupamento textual. A cobertura usa o total auditado pré-zero no denominador.
A concordância descritiva entre extratores usa pares simples de U_corpus pré-zero.
A interseção vem do grafo induzido por relações com evidência. Pares presentes
sem sustentação entram em (iii). A busca textual por todos os IDs do corpus
permite contar os pares ausentes em (ii), sem acrescentá-los ao grafo.

D5 controla ARI, NMI e o nulo. Quando a comparação é possível, o produto do
nulo usa PCG64 (NumPy, seed 42) e percentil linear. A posição observada é
abaixo, dentro (incluindo os extremos) ou acima do intervalo P2,5–P97,5.
Quando ela é inconclusiva, esses produtos registram o motivo, e uma
modularidade indisponível é serializada como nula. A caracterização mantém
a advertência de granularidade antes das métricas e rotula o contexto da
Frente B com a captura e a data histórica.

O comparador `python -m src.normative_cluster.stage1 comparar DIR_A DIR_B`
confere integridade e igualdade exata de todos os produtos do inventário e
do manifesto. O inventário inclui auditoria, universos, exclusões, grafo,
relações, concordância dos extratores, vetores CSR, partições, métricas,
nulo, caracterização e relatório. `manifest.sha256` é o checksum externo
do manifesto. Relógio, PID, caminhos e ID local ficam em `recibo.json`,
fora da comparação. A execução restringe as bibliotecas BLAS e OpenMP a
uma thread e registra suas versões efetivas, arquitetura, versões Python
e numéricas e o SHA do checkout, junto ao hash dos fontes Python do pacote.

Para reproduzir com dados fictícios, a partir do checkout, com Python, as
dependências de `requirements.txt` e GnuPG instalados, execute:

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONPATH=src \
python -m pytest -q -s \
  tests/test_normative_cluster_stage1.py::test_reensaio_processos_distintos
```

A fixture gera e assina um único L1 em chaveiro descartável, executa dois
processos em diretórios distintos, imprime os hashes comuns e verifica a
recusa de divergência deliberada. As assinaturas são reutilizadas nos dois
processos. A criação de outra fixture gera outra assinatura e, portanto,
outro hash de manifesto.

## Desvio pós-exploratório aprovado em 28/11/2026

O ensaio exploratório de 28/11/2026 sobre o backup de 18/11 ficou inconclusivo por D5, com `|U_cmp| = 0` e zero arestas elegíveis. O diagnóstico pós-resultados identificou no caminho compartilhado do Estágio 1 a ausência da etapa histórica `normalizar_direcao_relacoes`, introduzida na Frente B pelo commit local `b940c47`, que nunca foi mesclado na main.

O pesquisador aprovou em 28/11/2026 portar essa etapa **depois de observado o resultado exploratório do corpus**. O desvio afeta também o perfil pré-registrado D3. A etapa é aplicada antes da derivação e testa o critério existente nos dois sentidos. Inverte apenas quando a evidência sustenta exclusivamente o sentido inverso. As regras congeladas v2, o critério de evidência, os limiares D5, os parâmetros e as seeds são preservados.

A validação desta correção usa somente fixtures. A nova rodada real cabe ao pesquisador, usa a entrada já conferida e é identificada separadamente da rodada original. A tarefa 5.2 continua aberta. O rótulo legado `regras-v1` nos registros derivados fica anotado como pendência.

## Desvio: o retrato D3 tem o mesmo conteúdo do ensaio exploratório (29/11/2026)

Registro de **29/11/2026**, feito depois de visto o resultado exploratório e antes da execução D3, aprovado pelo pesquisador na mesma data.

A instância principal do estudo é o DBMS do Neo4j Desktop no host Avell, versão `2026.04.0`. Em 28/11/2026 o pesquisador a restaurou a partir do backup de 18/11 (`neo4j-completo-verificado-20261118.tar.gz`, SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66`). É o mesmo arquivo que serviu de insumo ao [ensaio exploratório](ensaio-exploratorio-rq1.md). O retrato D3 a ser capturado dessa instância deriva, portanto, do mesmo conteúdo.

Consequências:

- A execução da tarefa 5.2 rodará sobre conteúdo cujo resultado exploratório **já foi visto**: a rodada original, inconclusiva por D5, e a rodada pós-correção de direção, executada e lida pelo pesquisador em 28/11/2026.
- A interpretação segue o pré-registro (`openspec/changes/stage2-controlled-retrieval-ablation/preregistration.md`, seções 1, 2, 3, 6 e 7, desvio de 2026-11-29). O enquadramento de H1.2 no rival (a) pelo critério original é reportado como já observado e não conta como confirmação. As únicas previsões confirmatórias de H1.2 na execução D3 são as dos itens 1 (vetorização mascarada, rival de circularidade) e 2 (nulo estratificado por tipo × década, rival de proximidade editorial), lidas em conjunção. O item 5 acrescenta a H1.1 a classificação de evidência bilateral dos pares ausentes e a consistência temporal.
- A cadeia D3 atesta a **integridade e a origem dos bytes**. Ela **não atesta independência do conteúdo** em relação ao ensaio exploratório.

As análises dos itens 1, 2 e 5 ainda não existem no código: são implementadas e validadas em fixtures no grupo 8 de `tasks.md`, antes de qualquer dado D3, e a tarefa 5.2 passa a depender delas. As regras congeladas v2, o critério de evidência, os parâmetros, as seeds e os limiares D5 são preservados. A change `d3-provenance-chain-provisioning` não é alterada por este registro.
