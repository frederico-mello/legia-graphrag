"""Módulo de avaliação de retrieval para o Legia GraphRAG.

Implementa o harness experimental para medir e comparar a qualidade
(recall/precision/F1 de citações) e eficiência (latência) dos modos
de retrieval do GraphRAG, com suporte a ablação de parâmetros α/β
sobre um dataset anotado.

Componentes principais:
    cache:    Persistência determinística de execuções (SHA-256)
    metrics:  Parser de citações, normalização, recall/precision/F1
    runner:   Wrapper sobre query_hybrid_graphrag com captura
    harness:  Iteração paralela sobre dataset × configuração × réplica
    report:   Agregação tabular, gráficos e relatórios

Uso:
    from src.evaluation import EvaluationHarness
    harness = EvaluationHarness(
        dataset_path="data/raw/testes-rag.csv",
        results_dir="data/eval/results",
    )
    harness.run(modes=[("vector", 1.0, 0.0), ("hybrid", 0.6, 0.4), ("graph", 0.0, 1.0)])
    harness.report()
"""
