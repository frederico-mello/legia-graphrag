# Changelog da v2 — issue #506

## Compactação para três páginas (após a PR #507)

- Mantidas as seções I–VII, as decisões pré-registradas, a Fig. 1 e as
  26 referências. A redação foi condensada sem repetir parâmetros entre
  os métodos (IV–V) e as ameaças à validade (VI). As seções II e VI usam
  cabeçalhos em linha.
- Fig. 1 a `0.68\textwidth` em duas colunas, sem modificar o PDF
  vetorial. O Apêndice A usa uma Tabela I de uma coluna e fórmulas
  compactas, com as mesmas três consultas fictícias e médias exatas
  apenas das duas expostas válidas: −1/12 e −1/4.
- Abreviações de veículos e `IEEEtranBSTCTL` permitem manter todo o
  catálogo: `et al.` acima de três autores e sem travessões em [6]–[8].
  A auditoria Python conferiu 26 chaves em 35 ocorrências (21 em
  correspondência 1-para-1 com «../refs.bib» e cinco internas), mais um
  controle não numerado. Confirmados [1]–[8] na ordem original, desvio
  em [26] sem URL, ausência de notas de curadoria e de «ser. arXiv» na
  saída, chaves e ambientes balanceados e cálculos com frações exatas.
- TeX Live 2025 (Ubuntu/WSL), pdfLaTeX → BibTeX → pdfLaTeX ×2: **3
  páginas** via pypdf, sem erros nem referências ou citações indefinidas.
  As três páginas foram inspecionadas em PNG temporário: figura e tabela
  legíveis, sem cortes, sobreposições ou extravasamento de colunas.

## Base preservada na transcrição da PR #507

- Fonte de verdade: PDF de três páginas entregue em **27/11/2026**,
  em «H:\Meu Drive\Classroom\Aprendizado Profundo - PPGCC - 2o Sem 2026\artigo-legia-graphrag.pdf».
- SHA-256 conferido:
  **0377F229FCA99C485CC285B959A36C61C848F8DBE80C7279C42C937527C6F88F**.
- Preservados título, subtítulo, identificação como artigo de protocolo,
  resumo, palavras-chave, texto integral das seções I–VII (com título
  expandido na VI), Fig. 1 com legenda original e referências [1]–[8].
  Paginação, quebras de linha, notação e composição seguem IEEEtran.
- A Fig. 1 é o Form XObject «/StudyFigure» da página 2, com BBox
  [0, 0, 496.062992, 556.15748] e recursos clonados por pypdf. O fluxo
  decodificado do objeto extraído é idêntico ao original. O PNG
  temporário foi inspecionado: textos, caixas, setas e rodapé integral,
  sem cortes ou fontes faltando. Somente o PDF vetorial foi versionado.

## Matriz de rastreabilidade da transcrição da PR #507

| Alteração | Vínculo | Evidência |
| --- | --- | --- |
| Transcrição integral para fonte editável em duas colunas e preservação da figura | Critério 1 | Título, subtítulo, seções I–VII, Fig. 1 e comparação textual com o PDF |
| Recuperação textual, embeddings, expansão em grafo, condicionalidade dos ganhos e ruído/incompletude | RQ2; critério 2 | Seção II-A distingue literatura e intervenção medida |
| Recuperação jurídica brasileira, ontologias e conjuntos de avaliação | RQ1 e RQ2; critério 2 | Seção II-B separa relações tipadas, expansão e julgamentos |
| Redes de citações e comunidades | RQ1; critério 2 | Seção II-C distingue redes de precedentes de relações de alteração/revogação |
| Base pré-filtros, universos, cobertura e fonte comum dos extratores | RQ1; critério 2 | Seção VI-A delimita a população e a validade da auditoria regex |
| D5 e falha fechada | RQ1; critério 2 | Seção VI-B reúne as condições de viabilidade e o registro de inconclusão |
| Nulo, granularidade e estatuto do contraste original de H1.2 | RQ1; critério 2 | Seção VI-C reporta apenas as regras e remete ao desvio de 29/11 |
| Paridade, controle nas não expostas, gabarito incompleto e ordenação comum | RQ2; critério 2 | Seção VI-D restringe a interpretação do contraste |
| D4 da coorte primária, parada precoce e dependência por tema | RQ2; critério 2 | Seção VI-E liga critérios de avanço à detectabilidade e à generalização |
| Fórmulas, decomposição e três consultas fictícias | RQ2; critério 3 | Apêndice A e Tabela I, com médias calculadas só nas expostas válidas |
| Preservação da ordem [1]–[8] e auditoria das chaves | Critério 4 | Ordem original na declaração nocite; quatro entradas internas com data/versão originais e derivação 1-para-1 das 21 chaves externas citadas |
| Bibliografia de publicação sem notas de curadoria e com siglas protegidas e DOI/arXiv visíveis | Critérios 2 e 4 | «refs_catalogo_v2.bib», derivado de «../refs.bib» sem modificar o original |
| Citação da revisão que registrou o desvio de 29/11/2026 | RQ1; critério 4 | Seção VI-C cita [26], commit «95f1a96987b00feabea0b4f4935f4f5121cb0dd7» (PR #487), sem alterar [5] |
| Registro da proveniência, das verificações e da compilação | Critérios 4–5 | Este changelog e o README da pasta |
| Declaração explícita de execução pendente | RQ1 e RQ2; limite da #506 | Seção VII mantém a cadeia de dependências, sem liberar tarefas empíricas |

## Conferências da transcrição da PR #507

- A comparação estática preservou o texto corrido da v1, após normalizar
  espaços, notação LaTeX e chamadas bibliográficas. Título, seções I–VII,
  subtítulos originais, Fig. 1, Apêndice A e Tabela I conferidos na fonte.
- Auditoria de 100% das citações e da declaração de ordem: 26 chaves
  distintas em 38 ocorrências; 21 externas correspondem 1-para-1 ao
  catálogo «../refs.bib», e cinco são internas. Zero ausentes ou
  proibidas nas bibliografias de compilação. Chaves e ambientes
  balanceados. As três linhas e as duas médias do apêndice foram
  verificadas com aritmética racional exata.
- Compilação pdfLaTeX/BibTeX no TeX Live 2025: cinco páginas,
  sem erros ou referências indefinidas; ordem [1]–[8] confirmada na
  bibliografia gerada. Inspeção visual do PDF conferiu a Fig. 1,
  o Apêndice A e a Tabela I. A checagem da bibliografia gerada
  confirmou [26] para o desvio, siglas preservadas, DOI/arXiv visíveis
  e nenhuma nota de curadoria.
- O recorte da RQ2 é o desenho da coorte primária apresentado na v1.
  A coorte suplementar B-11 não está transcrita aqui nem é modificada
  por este incremento; seu contrato permanece no pré-registro versionado.

## Limites

- [x] Zero resultados ou tabelas empíricas; nenhuma conclusão sobre a Via B.
- [x] «paper.md» permanece em quarentena (PR #457), intacto e não
  utilizado como base. «paper_metrics.md», «paper_bundle.md»,
  «paper_update_integrity.md» e «refs.bib» também não foram alterados.
- [x] Nem 5.2 (#462), nem 3.1/3.2 (#491) foram executadas ou desbloqueadas.
  A execução continua condicionada ao L1 identificado e assinado, à
  autorização explícita e à aprovação do gate D3.
