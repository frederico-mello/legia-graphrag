# Ensaio offline do piloto estrutural

Este ensaio usa exclusivamente dados fictícios. A fixture fornece respostas
com campos nomeados no formato esperado de registros Neo4j, além de resultados
de uma fonte vetorial fictícia. Nenhum serviço, driver conectado, credencial,
retrato real ou avaliador é necessário.

## Reprodução

Na raiz do repositório, em Linux com `unshare` disponível:

```bash
export DO_NOT_TRACK=1 OPENSPEC_TELEMETRY=0 PYTHONDONTWRITEBYTECODE=1
unshare -Urn -- python3 -m tests.fixtures.structural_pilot_rehearsal.scenarios
```

O comando emite um objeto JSON por cenário. Acrescente `--report` para
obter também o relatório pareado canônico completo dos cenários admitidos.
O pacote e o registro de recibos são documentos v2 separados, gravados apenas
em um diretório temporário durante a admissão. Uma recusa não emite relatório
de piloto. Os IDs abaixo têm o prefixo `fixture:sky-rules-v1:`.

| Cenário | Admissão | Piloto | IDs qualificantes |
| --- | --- | --- | --- |
| `refused` | `refused`: `page_coverage` em `regulamenta` | `not_run`, sem rankings ou métricas | não aplicável |
| `below` | `accepted` | `below_threshold` | nenhum |
| `meets` | `accepted` | `threshold_met` | `2`, `8` |

Nos cenários admitidos, o piloto executa os IDs `2`, `8`, `11`, `17`, `21`
e `29`, nessa ordem. São as primeiras seis temáticas elegíveis do quadro
fictício. O ID `5` é excluído por referência não resolvida; os elegíveis `1`,
`35` e `40` estão fora da cobertura. No cenário `below`, o ID `11` tem
contribuição indireta exclusiva sem alteração no top 5 e o ID `17` tem
alteração no top 5 sem contribuição exclusiva. Os sinais não se somam entre
consultas. No cenário `meets`, os IDs `2` e `8` exibem ambos os sinais cada.
O limiar indica viabilidade operacional fictícia, não melhora de recuperação
ou significância. Mesmo quando o limiar é atingido, não há rodada completa.

## Fronteiras que o ensaio verifica

1. Antes de ler páginas, o preflight exige escopo de autorização simulado
   e prova de leitura simulada para a mesma captura. Nenhum dos dois tem
   autoridade real. Grafo e vetor compartilham a identidade da captura,
   incluindo o vínculo entre retrato, índice e modelo fictícios.
2. A expectativa de cobertura por operação e página é obtida da fixture
   integral, antes de construir a entrega a ser testada. A falta da última
   página é detectável mesmo sem confiar na contagem entregue. A operação
   maior leva todos os 53 pares ao pacote; só o comparador aplica o corte
   temático. Vazio atestado, falha e omissão são estados distintos.
3. Os pins dos recibos esperados são fixos na configuração da fixture, fora
   do pacote, e não são derivados dos recibos recebidos para aprová-los.
   O produtor retém apenas descritores de chunks com usabilidade e
   fingerprint v2; o pacote não leva texto de chunk.
4. A execução passa por `freeze_bundle` e `Study.from_materialized` antes de
   `run_pilot` e `describe`. Só o comparador público calcula ranking, escores
   e o limiar. A recusa de perfil real continua ativa.

Hashes, contagens e pins verificam concordância com a evidência conhecida da
fixture; não demonstram que dados arbitrários são fictícios, nem que uma
origem externa entregou tudo que existia. Uma futura conexão, seus privilégios,
a semântica e a compatibilidade do Neo4j e a consistência e identidade do
retrato com índice e modelo exigem verificação e autorização separadas.
