"""Cadeia D3 operacional do lado produtor: L0 -> contêiner efêmero RO + fachada C2 -> L1 assinado.

Este subpacote cobre o que é verificável em fixtures (grupos 1 e 2 da change
`d3-provenance-chain-provisioning`): recibos, verificador de cadeia, emissor, comparador de
empacotamentos e etapa de assinatura. Não abre Neo4j, não sobe contêiner e não usa rede.

O contrato do L1 não é definido aqui: é o que `entrada_l1.ler_l1` valida.
"""
