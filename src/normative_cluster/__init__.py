"""Fluxo normativo separado da análise existente (change study-normative-text-communities).

Este pacote não importa `src.enrich`, `src.graph_analysis.communities` nem `src.legia_graphrag`,
porque esses módulos acoplam a base e alteram contratos (regras.md §4 e §14). Não lê `.env`
nem credenciais: a configuração de leitura vem apenas de variáveis de ambiente passadas explicitamente.
"""
