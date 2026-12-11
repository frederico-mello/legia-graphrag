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

Compilado com pdfLaTeX e BibTeX (TeX Live 2025 no Ubuntu via WSL):
cinco páginas, sem erros ou referências indefinidas. O babel recente
avisa que o nome de opção «brazil» está depreciado; ele foi mantido
conforme a especificação da v2. A fonte e as bibliografias também
foram verificadas estaticamente.
