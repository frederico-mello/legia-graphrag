# Proposal

## Why

A decisão da pesquisadora de **27/11/2026** fixa “degradação estrutural” como a **estrutura das normas**, não o desempenho das 54 perguntas de retrieval. O Estágio 1 do Modelo 1 precisa de um contrato próprio, determinístico e $0 LLM, reaproveitando o pipeline normativo já em main sem retomar a revisão humana da Frente B.

## What Changes

- Formalizar um único marco entregável: diagnóstico offline da composição, exclusões, esparsidade e concordância entre agrupamentos textuais e comunidades normativas, com unidade de análise **norma**.
- Fixar a base congelada de 8.764 normas de `id_norma` numérico (D11), excluindo `not-`/`pag-`/`grad-`; aplicar D13 e os filtros de identidade/texto das regras congeladas para obter o `U_corpus` utilizável, sem substituir o universo pelas perguntas.
- Exigir exclusivamente D3 operacional: dump L0 → contêiner efêmero RO + fachada C2 → pacotes L1 assinados GPG; análise offline sem mutar a origem.
- Reutilizar `src/normative_cluster/` para auditoria, grafo induzido, TF-IDF + k-means, Louvain, ARI/NMI e caracterização automática, conservando congelados e léxico.
- Exigir manifesto de proveniência e igualdade de hashes em dois reensaios dos mesmos L1; D5 produz resultado principal inconclusivo, sem ARI/NMI, quando inviável ou degenerado.
- Registrar Open Question 7 como **“não”**: #456, arquivada em `openspec/changes/archive/2026-11-27-study-structural-noise-legal-retrieval/`, é ablação pareada de retrieval por tema, não este estágio. As 54 perguntas `in_scope` pertencem a avaliação de retrieval em estágio ainda não especificado (Open Question 3).

## Capabilities

### New Capabilities

- `normative-structure-diagnosis`: diagnóstico normativo offline do Modelo 1 com universo auditado, entrada D3 autenticada, reensaio por hashes e estados inconclusivos explícitos.

### Modified Capabilities

Nenhuma. `graph-analysis` trata análise topológica geral, com GDS/fallback e saída paper-ready; este contrato é específico do diagnóstico normativo congelado. `retrieval-evaluation` não muda. A spec da change `study-normative-text-communities` permanece referência, sem edição ou duplicação de seus algoritmos.

## Impact

- Implementação futura: integração dos pacotes L1 com os módulos existentes de `src/normative_cluster/`; não reimplementar os algoritmos nem apresentar leitores sintéticos como leitores empíricos prontos.
- Dependências: pacotes D3 disponíveis e verificados, regras v1/v2, stopwords, léxico e ambiente numérico versionado. Nenhuma dependência de `.planning/REQUIREMENTS.md` ou `ROADMAP.md`.
- Fora de escopo: sorteio (2.7), julgamentos humanos (2.8/2.9), D10, provisionamento de Neo4j descartável, alteração dos bytes congelados, retrieval das 54 perguntas e publicação do artigo em quarentena.
- Esta entrega contém **somente artifacts OpenSpec**, com publicação documental autorizada após #467: não implementa, não executa o estudo, não acessa o grafo e não altera código/testes/CI/.planning/Project 35/issues. A sessão publica branch e PR contra main, aguarda `tests.yml` e não faz merge.
