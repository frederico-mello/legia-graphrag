# Protocolo pré-registrado — v2 editável

A [fonte LaTeX](protocolo_preregistrado_v2.tex) é uma revisão editorial e
metodológica, sem resultados empíricos. Acompanham a fonte a
[figura vetorial](fig1_protocolo.pdf), as
[referências internas](refs_protocolo.bib) e as
[referências externas para publicação](refs_catalogo_v2.bib). Esta última
é uma derivação 1-para-1 das 21 chaves externas citadas, verificadas no
[catálogo do repositório](../refs.bib), sem suas notas de curadoria.
O [changelog](CHANGELOG_V2.md)
documenta a proveniência e a rastreabilidade da issue #506.

## TeX Live

Com IEEEtran e os pacotes declarados na fonte, execute a partir da raiz do repositório:

~~~sh
cd docs/paper/v2
pdflatex -interaction=nonstopmode -halt-on-error protocolo_preregistrado_v2.tex
bibtex protocolo_preregistrado_v2
pdflatex -interaction=nonstopmode -halt-on-error protocolo_preregistrado_v2.tex
pdflatex -interaction=nonstopmode -halt-on-error protocolo_preregistrado_v2.tex
~~~

Não versione o PDF compilado nem os arquivos auxiliares. O único PDF
versionado nesta pasta é o da figura.

## Overleaf

Carregue na raiz do projeto a fonte LaTeX, a figura,
«refs_protocolo.bib» e «refs_catalogo_v2.bib». Não é preciso copiar
«../refs.bib» nem editar caminhos. Selecione
«protocolo_preregistrado_v2.tex» como documento principal e pdfLaTeX
como compilador (com BibTeX, não Biber).

## Validação desta entrega

Compilado com TeX Live 2025 (Ubuntu via WSL) na sequência
`pdflatex → bibtex → pdflatex → pdflatex`: **exatamente 3 páginas**
(confirmadas com pypdf), sem erros nem referências ou citações indefinidas.
Foi mantido o `IEEEtran` em modo conferência, com margens e corpo padrão.
O babel ainda avisa que a opção «brazil» está depreciada.

A auditoria Python conferiu 26 chaves bibliográficas em 35 ocorrências:
21 externas, correspondentes 1-para-1 a «../refs.bib», e cinco internas.
O controle `IEEEtranBSTCTL` não é uma referência numerada. A bibliografia
gerada preserva [1]–[8] e mantém o desvio de 29/11/2026 em [26], sem URL,
sem notas de curadoria e sem travessões de autoria repetida.

As três páginas foram renderizadas em PNG temporário fora do repositório
e inspecionadas. A Fig. 1 (0,68 da largura do texto, PDF vetorial intacto)
está legível até o rodapé. A Tabela I cabe em uma coluna; a aritmética
racional das três linhas e das médias das expostas foi conferida.
