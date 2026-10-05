# Estilo da documentação

Regras de escrita para todo Markdown versionado no repositório, incluindo README,
`docs/`, relatórios, especificações e materiais gerados.

## 1. Travessão está proibido

O uso frequente do travessão (Unicode U+2014) prejudica a clareza dos textos
do projeto. Esta convenção vale para documentação e textos novos.

**Regra:** não usar o travessão na prosa, títulos, tabelas ou exemplos desta norma.

**Substituir por**, conforme o sentido da frase:

| Situação | Alternativa |
| --- | --- |
| Introduzir uma explicação ou complemento | vírgula |
| Anunciar uma lista, um resultado ou uma definição | dois pontos |
| Separar duas ideias paralelas na mesma frase | ponto e vírgula |
| Ligação entre palavras | hífen |
| Duas frases independentes | ponto final e nova frase |

Exemplos:

- Ruim: separar a lista de etapas por um travessão em vez de introduzi-la.
- Bom: `o pipeline tem três etapas: extração, busca e síntese.`
- Ruim: `resultado maior F1 porém maior latência.`
- Bom: `resultado: F1 maior, porém latência maior.`

## 2. Verificação

Contagem de ocorrências em todos os arquivos Markdown versionados:

```bash
git grep -nP '\x{2014}' -- '*.md'
git grep -oP '\x{2014}' -- '*.md' | wc -l
```

A revisão dos arquivos existentes escolhe a pontuação adequada em cada frase.
Não substitua automaticamente todas as ocorrências pelo mesmo sinal.
Relatórios gerados também devem ser conferidos novamente após cada geração,
pois a fonte original pode reintroduzir a pontuação antiga.

## 3. Demais convenções

- Português do Brasil.
- Jargão explicado no mesmo parágrafo em que aparece.
- Diagramas em Mermaid, com título e explicação de uma ou duas frases antes do
  bloco.
- Rótulos de diagrama curtos, sem acento, entre aspas duplas quando contiverem
  espaço.
