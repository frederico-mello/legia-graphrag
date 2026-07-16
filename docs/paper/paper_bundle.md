# Paper Output Bundle (consolidated)

Auto-gerado por `scripts/build_paper_bundle.py`.

## Conteúdo

- `paper_update_integrity.md` — seções novas para integrar em `paper.md`
- `paper_metrics.md` — tabelas de F1 por modo/alpha
- `graph_integrity.md` — análise de integridade (original)
- `results_e2e.csv` / `.md` — resultados consolidados
- `graph_metadata_stats.csv` — stats de graph_metadata
- `figures/f1_vs_alpha_dual.png` — curva dual

## Resumo dos achados

- **99,5% das arestas Norma-Norma removidas** (MERGE fantasma)
- **HAS_ARTIGO fan-out reduzido de 197× para 1,24×** (identidade composta)
- **Curva F1-vs-α monotônica** (retrieval e end-to-end)
- **Ponto de virada em α=0.6** — abaixo disso, o grafo degrada o F1
- **Modo graph puro: F1=0.000** (n=15) consistente com grafo estruturalmente corrompido

