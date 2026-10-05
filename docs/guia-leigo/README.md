# Legia GraphRAG — guia para quem está chegando

**Em uma frase:** o Legia GraphRAG é um "bibliotecário jurídico digital" que responde
perguntas em português sobre a legislação da UNESP consultando um mapa de leis
interligadas (um **grafo**), em vez de apenas procurar palavras parecidas nos textos.

Este guia explica o repositório `legia-graphrag` para quem não é de TI: o que o
sistema faz, como as peças se conectam, o que acontece quando alguém faz uma pergunta
e como os dados estão organizados. Todo termo técnico aparece explicado no mesmo
parágrafo, e o `glossario.md` traduz todos eles em um lugar só.

**Comece pela [visão geral](01-visao-geral.md).** Os caminhos de código citados ao longo
do guia partem da raiz do repositório; os links desta pasta levam aos documentos vizinhos.

## Índice

| Arquivo | O que você encontra |
|---|---|
| [`01-visao-geral.md`](01-visao-geral.md) | O problema que o sistema resolve, para quem existe, e uma analogia do dia a dia |
| [`02-arquitetura.md`](02-arquitetura.md) | As peças do sistema e como se conectam (diagrama de arquitetura) |
| [`03-fluxo-principal.md`](03-fluxo-principal.md) | O passo a passo de uma pergunta até a resposta, e como o banco é montado (diagramas de sequência e fluxo) |
| [`04-dados.md`](04-dados.md) | As entidades do banco de dados e os fios que ligam umas às outras (diagrama de relacionamentos) |
| [`05-componentes.md`](05-componentes.md) | Os módulos do código e o papel de cada um (diagramas de componentes) |
| [`06-pesquisa-design.md`](06-pesquisa-design.md) | O que a pesquisa na web confirmou (ou mudou) nas decisões de design, com fontes |
| [`glossario.md`](glossario.md) | Todos os termos técnicos traduzidos para o dia a dia |

## Origem e limites desta explicação

- **Origem:** adaptação do pacote independente `explicacao-legia-graphrag`, escrito
  sobre o código do commit `d6f4489` e integrado aqui após revisão contra `009e227`.
- **Base:** [README do projeto](../../README.md), [schema do grafo](../graph-schema.md)
  e módulos `main.py`, `src/` e `scripts/`. Contagens do banco e tempos de avaliação
  são fotografias registradas nos documentos, **não medições feitas nesta revisão**.
- **Pesquisa histórica:** as fontes foram consultadas para o pacote original em
  02/10/2026. A pesquisa **não foi refeita** nesta transposição; detalhes e URLs estão
  em [`06-pesquisa-design.md`](06-pesquisa-design.md).
- **Diagramas:** os blocos Mermaid foram validados por renderização nesta adaptação.

## O que este pacote NÃO é

- Não é documentação de instalação nem manual de operação (use o
  [README do projeto](../../README.md) para isso).
- Não executamos consultas reais durante esta adaptação: o conteúdo descreve o código
  e a documentação, não certifica o estado de um banco ou serviço em produção.
- Inferências (leituras minhas sobre intenção, que não estão escritas no código)
  aparecem marcadas com **(inferência)** no próprio trecho.
