# L1 adicional do Estágio 2

O formato `structural-stage2-l1/v1` guarda os insumos materializados do piloto primário. Ele reaproveita as unidades e os recibos v2 do [pacote do piloto](../../../docs/evaluation/structural-pilot-bundle.md). O pacote-base L1 e o adicional são diretórios separados. A geração autorizada segue D3, a partir do L0, em contêiner efêmero somente leitura com fachada C2. O leitor usa arquivos locais e valida a entrega com GPG fora do contêiner.

| Arquivo | Conteúdo |
| --- | --- |
| `l1-stage2.json` | Envelope JSON UTF-8 assinado. |
| `l1-stage2.json.sig` | Uma assinatura GPG binária e destacada sobre os bytes do envelope. |
| `bundle.json` | `structural-pilot-bundle/v2`, com manifesto, catálogo, coorte, consultas, resultados comuns materializados, projeções e inventários. |
| `origin.json` | `structural-pilot-origin-receipts/v2`, com recibos da captura pré-ranking. |

O envelope tem chaves obrigatórias e fechadas.

| Chave | Valor |
| --- | --- |
| `schema` | `structural-stage2-l1/v1`. |
| `perfil` | `d3` ou `fixture`, conforme configuração explícita do leitor e do L1-base. |
| `l0` | Objeto `{id, sha256}` idêntico ao do L1-base verificado. |
| `c2_id`, `snapshot_id` | Identificadores idênticos aos conferidos na cadeia do L1-base. |
| `base_l1_sha256` | SHA-256 dos bytes de `l1.json` do L1-base. |
| `preregistration_sha256` | SHA-256 cujo valor coincide com o pré-registro congelado e com a cópia local. |
| `arquivos` | Exatamente `bundle.json` e `origin.json`, com `{bytes, sha256}` para os bytes de cada arquivo. |

Os hashes são hexadecimais minúsculos. O limite de leitura é 64 KiB por envelope ou assinatura e 64 MiB por JSON de dados. Arquivos de entrada são abertos em somente leitura e sem seguir links simbólicos. A verificação GPG usa um chaveiro temporário e a mesma chave primária confiável do L1-base, obtida por duas fontes. Ela valida a assinatura antes de interpretar a proveniência e os hashes dos dados. No pacote adicional, a assinatura do emissor autentica também os bytes do registro de recibos. O reuso dos validadores v2 confere os digests internos, recibos, janelas, cobertura e integridade referencial das unidades.

No perfil `d3`, manifesto e recibos têm a mesma identidade, com `kind: real` e `snapshot` igual ao `snapshot_id` assinado. Os demais identificadores de captura, catálogo, código, extrator, normalização, índice e modelo são identificadores versionados atestados pelo emissor. Os parâmetros fixos e as unidades seguem o contrato v2. No perfil `fixture`, o pacote interno mantém a identidade v2 sintética e usa `snapshot: fixture:<snapshot_id>`.

Chame `src.evaluation.structural_stage2_l1.load_stage2_l1` com o diretório adicional, o diretório L1-base, a chave pública, as duas fontes do fingerprint e o perfil esperado. O retorno contém os dados validados e a proveniência para registro. A assinatura demonstra o que o emissor atestou. A origem e a completude das operações precisam ser conferidas na emissão.

## Limites da entrega offline

A admissão é estrutural e não autoriza o piloto. Os portões 3.1 e 3.2 seguem separados. Antes de usá-la, é preciso provisionar a cadeia D3, aprovar e ligar ao mesmo retrato o extrator, o índice, o modelo e a captura das fontes materializadas, verificar a coorte congelada e registrar autorização de execução. O leitor não produz embeddings, não consulta serviços e não calcula rankings. A coorte suplementar B-11 e a cobertura de uma rodada completa exigem um contrato de materialização alinhado a seus próprios critérios pré-registrados.
