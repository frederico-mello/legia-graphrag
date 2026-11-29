"""Cadeia D3 operacional do lado produtor: L0 -> contêiner efêmero RO + fachada C2 -> L1 assinado.

Change `d3-provenance-chain-provisioning`:

- grupos 1 e 2, verificáveis em fixtures em memória: recibos, verificador de cadeia, emissor,
  comparador de empacotamentos e etapa de assinatura. Não abrem Neo4j e não usam rede;
- grupo 3, exercitado com servidor fictício: definição do contêiner (`conteiner`), fachada C2
  (`fachada`, processo isolado em namespace só com `lo`) e ciclo completo (`ciclo`).

Nenhum módulo daqui tem endereço padrão de servidor nem lê variáveis `NEO4J_*`. O contrato do L1
não é definido aqui: é o que `entrada_l1.ler_l1` valida.
"""
