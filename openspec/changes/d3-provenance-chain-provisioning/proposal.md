# Proposal

## Why

As execuções pré-registradas do programa estão paradas na mesma dependência externa: a cadeia operacional **D3** de `docs/ops/README.md`, §1 — `Dump L0 → Contêiner efêmero RO + fachada C2 → Pacotes L1 assinados GPG`. A tarefa 5.2 de `stage1-normative-degradation` e as tarefas 3.1/3.2 de `stage2-controlled-retrieval-ablation` só podem rodar com pacotes L1 emitidos por essa cadeia, e as duas changes declaram o provisionamento dela fora de escopo.

Hoje a cadeia existe apenas como decisão de três linhas e como **consumidor**: `src/normative_cluster/entrada_l1.py` já verifica assinatura, fingerprint, hashes e proveniência L0/C2 de um L1. Não há especificação de como produzir L0, de como montar o contêiner, do que é a fachada C2, de como empacotar e assinar, nem de quando recusar. O ensaio exploratório de 28/11/2026 testou um caminho local parecido, mas ele não é D3: não tem atestação de captura, emissor GPG nem envelope `l1.json`.

Esta change especifica o lado **produtor** da cadeia. Foi pedida pelo pesquisador em 28/11/2026.

## Exceção ao teto de WIP (D6) — 28/11/2026

- **Regra:** `AGENTS.md` (D6, Teto de WIP) limita a no máximo 2 macro-changes ativas. Em `origin/main` (`7e882af`) as duas ativas são `stage1-normative-degradation` e `stage2-controlled-retrieval-ablation`; `study-normative-text-communities` está em hibernação reversível (`docs/ops/README.md`, §2).
- **Quem aprovou:** o pesquisador.
- **Quando:** 28/11/2026, em decisão explícita transmitida pelo orquestrador do projeto depois que a abertura desta change foi bloqueada pelo teto.
- **Escopo:** exceção **pontual**, válida somente para esta change habilitadora (`d3-provenance-chain-provisioning`), que passa a ser a terceira macro-change ativa.
- **Justificativa:** ela destrava a tarefa 5.2 do Estágio 1 e as tarefas 3.1/3.2 do Estágio 2, que são as tarefas abertas das duas changes ativas; nenhuma das duas fecha sem os pacotes L1 da cadeia D3.
- **O que não muda:** o teto `≤ 2` continua valendo para todo o resto. `AGENTS.md` não é alterado, nenhuma change é arquivada ou hibernada por causa desta exceção, e ela não serve de precedente para outras changes.

## What Changes

- Especificar o elo **L0**: captura controlada do banco `neo4j` da instância de origem em um único artefato, com recibo de captura (instante do retrato, versão e edição do servidor, método, executor, autorização) e SHA-256, sem mutar a origem.
- Especificar o elo **contêiner efêmero RO**: imagem fixada por digest, L0 montado somente leitura, cópia de trabalho descartável, banco declarado somente leitura, rede restrita a loopback, destruição ao final e conferência de que L0 não mudou.
- Definir a **fachada C2**, que hoje não tem definição escrita no repositório: o único cliente da instância efêmera, com leitor de menor privilégio, lista fechada de consultas, transação de leitura única e verificações C1–C12 do contrato de retrato existente.
- Especificar o **empacotamento L1** exatamente no contrato que `entrada_l1.ler_l1` já valida (`l1.json`, `l1.json.sig`, `manifest.json` e os três JSONL), sem redefinir esse contrato, e a **assinatura GPG** binária destacada por emissor de fingerprint fixado fora do pacote.
- Encadear a **proveniência** de ponta a ponta sem acrescentar campos ao envelope: `c2.id` passa a ser derivado do hash do recibo C2, que por sua vez fixa o recibo L0, a imagem, a configuração, a versão do servidor e o `snapshot_id`.
- Fixar **critérios de recusa** (falha fechada) e a **reprodutibilidade**: dois empacotamentos do mesmo L0, com o mesmo código, imagem e configuração, produzem envelope, manifesto, dados e recibo C2 com hashes idênticos.
- Registrar o **modelo de ameaça** e as garantias (origem nunca mutada, sem rede no caminho analítico, menor privilégio) e a gestão da chave do emissor e do fingerprint confiável.
- Listar em seção própria as **Decisões do pesquisador**: perguntas abertas com opções e recomendação, sem resposta assumida (ver `design.md`).

## What Does Not Change

- **Contrato L1 e consumidor:** `entrada_l1.py`, `contrato.py`, `validacao_retrato.py` e o adaptador `stage1` não são redefinidos. A cadeia produz o que eles já aceitam.
- **Changes dos Estágios 1 e 2, pré-registro e congelados:** `stage1-normative-degradation`, `stage2-controlled-retrieval-ablation`, `preregistration.md`, `regras.md` e as cópias em `src/normative_cluster/congelado/` não são editados. As tarefas 5.2 e 3.1/3.2 continuam abertas e continuam exigindo autorização própria.
- **Ensaio exploratório:** o caminho local de 28/11/2026 permanece exploratório. Esta change reaproveita suas lições, mas não o promove a D3.
- **Governança:** `AGENTS.md`, o GitHub Project e as issues não são alterados. RBAC vivo na origem continua descartado, como fixado por D3.
- **Esta entrega é somente proposta:** nenhum código, nenhum provisionamento, nenhum acesso a Neo4j, à origem ou a backups, nenhuma chave GPG gerada ou importada.

## Capabilities

### New Capabilities

- `d3-provenance-chain`: produção verificável de pacotes L1 assinados a partir de um dump L0, por contêiner efêmero somente leitura e fachada C2, com proveniência encadeada, recusas explícitas e empacotamento reprodutível.

### Modified Capabilities

Nenhuma. `normative-structure-diagnosis` (consumo do L1, na change do Estágio 1) e `retrieval-evaluation` não mudam. `graph-ops-safety` trata operações na base viva e não é tocada.

## Impact

- **Implementação futura (fora desta entrega):** um emissor D3 em `src/normative_cluster/`, reutilizando `exportacao.exportar_retrato`, `acesso.py` e `contrato.py`; scripts de captura e de contêiner; runbook em `docs/ops/`. O caminho de exportação para o ambiente `origem` precisará de uma variante determinística (ver `design.md`, decisão 5), sem tocar no consumidor.
- **Dependências externas:** todas as respostas da seção *Decisões do pesquisador* — origem e executor do dump, método e janela de captura, chave GPG e sua guarda, licença e versão do Neo4j no contêiner, elegibilidade do backup de 18/11.
- **Lacuna registrada no Estágio 2:** o harness de `src/evaluation/` só admite a classe `synthetic`, e `access_gate` nega toda leitura real por construção (`offline_build_no_real_reader`). Esta change garante o retrato e as invariantes de cadeia que o Estágio 2 precisará, mas não define o formato real do pacote do piloto; isso depende de decisão listada em `design.md`.
- **Risco principal:** nenhuma etapa que exige host real foi exercitada. Compatibilidade de versão do store, viabilidade da licença e comportamento do contêiner são hipóteses a verificar nas tarefas marcadas `[H]`.
