# Protocolo pré-registrado — v2 editável

A [fonte LaTeX](protocolo_preregistrado_v2.tex) é uma revisão editorial e
metodológica, sem resultados empíricos. Acompanham a fonte a
[figura vetorial](fig1_protocolo.pdf) e as
[referências internas](refs_protocolo.bib). O [changelog](CHANGELOG_V2.md)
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

Carregue todos os quatro insumos na raiz de um projeto: a fonte LaTeX,
a figura, as referências internas e [refs.bib](../refs.bib).
Na cópia do Overleaf, troque apenas o caminho de bibliografia
«../refs» por «refs». Selecione protocolo_preregistrado_v2.tex como
documento principal e pdfLaTeX como compilador (com BibTeX, não Biber).

## Validação desta entrega

Compilado com pdfLaTeX e BibTeX (TeX Live 2025 no Ubuntu via WSL):
cinco páginas, sem erros ou referências indefinidas. O babel recente
avisa que o nome de opção «brazil» está depreciado; ele foi mantido
conforme a especificação da v2. A fonte e as bibliografias também
foram verificadas estaticamente.
