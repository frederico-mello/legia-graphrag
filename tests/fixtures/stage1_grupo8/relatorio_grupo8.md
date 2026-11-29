## Evidência bilateral dos pares ausentes (H1.1)
- unidade: par não ordenado de normas do U_corpus; os pares ausentes não são acrescentados ao grafo
- derivado e ausente (ii) = 6: bilateral = 1; só ativa = 2; só passiva = 1; resíduo não bilateral = 2
- frac_bilateral = 0.1667
- regra registrada `bilateral_ausente >= (i) + (iii)`: 1 contra 17 → não satisfeita
- leitura: (a)×(b) indeterminado, como no texto original de H1.1
- ameaça remanescente: Os dois textos passam pela mesma família de regex. A evidência bilateral reduz, mas não elimina, a fonte comum dos extratores.

## Consistência temporal (descritiva)
- violação quando ano(alteradora/revogadora) < ano(alterada/revogada); anos iguais não contam; descritivo, sem limiar nem papel de decisão
- arestas do grafo: relações dirigidas = 15; violações = 1 (em 1 par(es)); ordem correta = 2; anos iguais = 12; sem ano = 0
- pares bilaterais: relações dirigidas = 1; violações = 1 (em 1 par(es)); ordem correta = 0; anos iguais = 0; sem ano = 0

## H1.2 — leitura por rival (desvio de 2026-11-29)
- As previsões dos rivais (d) e (e) são as únicas confirmatórias de H1.2 na execução D3; o critério original é reexecução de resultado já visto.
- Percentis e contagens são descritivos; nenhum teste de significância é calculado.

### Critério original — já observado (O6)
- rótulo: já observado na rodada exploratória pós-correção (O6): reexecução de resultado já visto, sem valor confirmatório
- ARI_obs = 0.0642; P97,5 do nulo simples = 0.0267; ARI_obs > P97,5: sim

### Rival (d): circularidade — vetorização mascarada
- máscara mascara-v1 (sha256 e1c37d5463e91c39f4afbbd70e946854081dde708a39adc5bfb47102cc3fe5c8)
- documentos com remoção = 26; janelas removidas = 27; âncoras associadas removidas = 1; mesmo U_cmp e mesma partição de comunidades da análise sem máscara
- ARI_masc = 0.0632; nulo mascarado (ARI): P2,5 = -0.0381; P50 = 0.0024; P97,5 = 0.0331
- NMI_masc = 0.4105; nulo mascarado (NMI): P2,5 = 0.1482; P50 = 0.2531; P97,5 = 0.3324
- enquadramento: (a) estrutura temática

### Rival (e): proximidade editorial — nulo estratificado por tipo × década
- estratos = 3; frac_estratos_permutaveis = 0.9667 (indeterminado abaixo de 0.5000)
- ARI_obs = 0.0642; nulo estratificado (ARI): P2,5 = 0.0642; P50 = 0.0642; P97,5 = 0.0642
- NMI_obs = 0.3804; nulo estratificado (NMI): P2,5 = 0.3804; P50 = 0.3804; P97,5 = 0.3804
- enquadramento: (e) proximidade editorial

### Conjunção para o rival (a)
- (a) só é sustentado se ARI_masc > P97,5(nulo_masc) e ARI_obs > P97,5(nulo_estratificado)
- resultado: (a) não sustentado
- os enquadramentos em (d) e em (e) não se excluem e são reportados os dois

