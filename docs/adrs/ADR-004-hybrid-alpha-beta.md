# ADR-004: Pesos Híbridos α/β (default α=0.6, β=0.4)

- **Status**: Aceito (a ser validado empiricamente)
- **Data**: 2026-06-29
- **Contexto**: A combinação de busca vetorial e estrutural precisa de pesos. O paper do change `graphrag-paper-evaluation` vai medir qual α maximiza F1 sobre 60 perguntas anotadas.

## Decisão

Default `α=0.6, β=0.4` baseado em heurística (60% similaridade semântica, 40% relevância estrutural). **O valor definitivo virá da ablação empírica** (Tasks 4.3 do change).

## Consequências

- **Positivas**: valor ajustável sem mudar código (env HYBRID_ALPHA/HYBRID_BETA); ablation study possível.
- **Negativas**: default é chute; precisa validação empírica para defender no paper.

## Alternativas consideradas

- **α adaptativo por tipo de query** (ex: 0.9 para "o que é X", 0.2 para "quais normas alteram X"): rejeitado por adicionar complexidade sem evidência prévia.
- **α=0.5 (equal weight)**: neutro; possivelmente subótimo se grafo for muito informativo.
