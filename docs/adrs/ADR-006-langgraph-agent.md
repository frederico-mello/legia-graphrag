# ADR-006: Agente LangGraph como Camada Opcional

- **Status**: Aceito (fora do escopo da avaliação quantitativa)
- **Data**: 2026-06-29
- **Contexto**: LangGraph agent faz classificação de query + retrieval iterativo + validação. Útil para queries ambíguas, mas latência ~30s e variância alta impedem ablação limpa.

## Decisão

Manter o agente LangGraph (`query_with_agent`) como camada opcional, fora da avaliação quantitativa do paper. Reportar apenas como caso qualitativo.

## Consequências

- **Positivas**: ablação limpa (3 modos canônicos + 6 alphas); sem ruído de raciocínio multi-step.
- **Negativas**: feature poderosa fica subutilizada; precisa de capítulo próprio no paper.

## Alternativas consideradas

- **Incluir agente na ablação**: rejeitado por variância alta (~30s latência, respostas divergentes).
- **Remover agente do código**: rejeitado por quebrar UI Gradio que oferece o modo "agent".
