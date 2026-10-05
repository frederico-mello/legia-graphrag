# Estilo da documentação

Regras de escrita para o README, para os arquivos de `docs/` e para qualquer
texto novo produzido para este repositório.

## 1. Travessão está proibido

Pedido de Frederico em 05/10/2026: o uso frequente do travessão
(caractere `—`, Unicode U+2014) virou um vício de escrita nos textos do
projeto, principalmente nos textos gerados por assistentes de IA.

**Regra:** não usar o travessão na prosa. A única exceção é a menção literal do
próprio caractere dentro desta norma, feita entre crases.

**Substituir por**, conforme o sentido da frase:

| Situação | Alternativa |
| --- | --- |
| Introduzir uma explicação ou complemento | vírgula |
| Anunciar uma lista, um resultado ou uma definição | dois pontos |
| Separar duas ideias paralelas na mesma frase | ponto e vírgula |
| Ligação entre palavras | hífen |
| Duas frases independentes | ponto final e nova frase |

Exemplos:

- Ruim: `o pipeline tem três etapas — extração, busca e síntese.`
- Bom: `o pipeline tem três etapas: extração, busca e síntese.`
- Ruim: `resultado maior F1 porém maior latência.`
- Bom: `resultado: F1 maior, porém latência maior.`

## 2. Verificação

Contagem de ocorrências no repositório:

```bash
grep -rlP '\x{2014}' --include='*.md' README.md docs/
grep -oP '\x{2014}' --include='*.md' -r README.md docs/ | wc -l
```

Em 05/10/2026, na véspera da criação deste arquivo, havia 217 ocorrências em
18 arquivos `.md` (as ocorrências dos exemplos proibidos acima não contam). A
correção dos
arquivos já existentes é um trabalho à parte e segue aprovada caso a caso,
porque substituir cada ocorrência exige decidir entre vírgula, dois pontos,
ponto e vírgula ou nova frase, e nunca uma troca cega por um caractere só.

## 3. Demais convenções

- Português do Brasil.
- Jargão explicado no mesmo parágrafo em que aparece.
- Diagramas em Mermaid, com título e explicação de uma ou duas frases antes do
  bloco.
- Rótulos de diagrama curtos, sem acento, entre aspas duplas quando contiverem
  espaço.
