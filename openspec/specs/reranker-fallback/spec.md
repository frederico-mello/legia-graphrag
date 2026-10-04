# reranker-fallback Specification

## Purpose
Definir resiliência e observabilidade para o reranking: repetir falhas transitórias do provedor primário, tentar um provedor independente em cascata e reportar fielmente se e por qual backend os chunks foram reordenados.

## Requirements

### Requirement: Retry limitado do reranker primário
O sistema SHALL repetir falhas transitórias do ZeroEntropy Zerank-2 com backoff limitado e configurável antes de seguir para o backend secundário, sem repetir indefinidamente nem atrasar a consulta além do limite configurado.

#### Scenario: Resposta transitória do primário
- **GIVEN** o primário está configurado e falha com HTTP 429/5xx, timeout ou erro de conexão
- **WHEN** ainda existem tentativas configuradas
- **THEN** o sistema repete a chamada ao ZeroEntropy após backoff crescente limitado
- **AND** cada tentativa respeita o timeout configurado

#### Scenario: Primário recupera durante retry
- **WHEN** uma tentativa posterior do ZeroEntropy retorna resposta válida
- **THEN** o sistema usa a ordenação do ZeroEntropy
- **AND** não envia os documentos à Cohere

#### Scenario: Erro não transitório ou tentativas esgotadas
- **WHEN** ocorre erro HTTP não transitório ou todas as tentativas do primário falham
- **THEN** o sistema encerra as tentativas do primário e prossegue para a cascata secundária se habilitada

### Requirement: Fallback Cohere em cascata
O sistema SHALL manter ZeroEntropy Zerank-2 como primário e SHALL chamar Cohere Rerank API v2 apenas depois de o primário estar indisponível ou esgotar retries, usando `rerank-v4.0-fast` por padrão e o endpoint `POST https://api.cohere.com/v2/rerank`.

#### Scenario: Falha final do primário com secundário habilitado
- **GIVEN** o fallback está habilitado e a credencial Cohere está disponível
- **WHEN** o primário está indisponível ou esgota as tentativas permitidas
- **THEN** o sistema envia a mesma consulta e os textos dos documentos candidatos à Cohere
- **AND** solicita no máximo `top_k` resultados e no máximo o total de documentos enviados

#### Scenario: Primário não configurado e secundário habilitado
- **GIVEN** o primário não pode ser chamado e o fallback está habilitado com credencial disponível
- **WHEN** o sistema tenta reranquear candidatos
- **THEN** o sistema pode seguir diretamente para a Cohere sem chamada ao ZeroEntropy

#### Scenario: Fallback desabilitado ou sem credencial
- **WHEN** o primário está indisponível e o fallback está desabilitado ou sem credencial
- **THEN** o sistema devolve os chunks originais sem interromper a consulta

### Requirement: Ordenação secundária sem mistura de scores
O sistema SHALL associar resultados Cohere aos chunks de entrada pelos índices devolvidos e SHALL usar a ordenação do backend secundário, sem comparar nem fundir scores crus dos provedores.

#### Scenario: Resultados secundários válidos
- **WHEN** a Cohere retorna índices válidos em sua ordem de relevância
- **THEN** os chunks correspondentes são retornados nessa ordem, limitados a `top_k`
- **AND** cada chunk mantém seus campos originais e recebe metadados de ranking compatíveis com o contrato atual

#### Scenario: Índice ausente ou inválido
- **WHEN** a resposta Cohere omite ou fornece índice inválido
- **THEN** nenhum score de outro documento é associado ao chunk
- **AND** a ordenação secundária preserva a associação correta índice-documento-chunk

#### Scenario: Falha da Cohere
- **WHEN** a chamada secundária falha ou sua resposta é inválida
- **THEN** o sistema devolve os chunks originais sem interromper a consulta
- **AND** o estado reportado indica que o reranking foi pulado

### Requirement: Relato fiel do resultado do reranking
O sistema SHALL reportar se o reranking foi aplicado pelo ZeroEntropy, aplicado pela Cohere ou pulado, e SHALL evitar registrar sucesso quando nenhuma resposta válida de backend foi aplicada.

#### Scenario: Reranking concluído no primário
- **WHEN** uma resposta válida do ZeroEntropy é aplicada
- **THEN** os logs dos consumidores indicam que o backend `zeroentropy` aplicou o reranking

#### Scenario: Reranking concluído no secundário
- **WHEN** uma resposta válida da Cohere é aplicada
- **THEN** os logs dos consumidores indicam que o backend `cohere` aplicou o reranking
- **AND** não afirmam que ZeroEntropy aplicou o ranking

#### Scenario: Reranking pulado
- **WHEN** nenhum backend consegue aplicar uma ordenação válida ou o reranking não está configurado
- **THEN** os logs indicam que o reranking foi pulado e identificam a razão sem alegar sucesso

### Requirement: Gate operacional de dados Cohere
O uso do backend secundário SHALL respeitar a aprovação para envio de documentos jurídicos ao SaaS e o gate operacional de revisão de DPA, retenção e região antes da habilitação em produção.

#### Scenario: Habilitação em produção
- **WHEN** o fallback Cohere é habilitado em ambiente de produção
- **THEN** o gate operacional de revisão de DPA, retenção e região deve estar concluído
- **AND** a chamada envia somente consulta e textos candidatos necessários ao reranking
