# Design

## Context

`retrieval-evaluation` em `origin/main` (`ffd3aefd9669be9d88dd198c9b2852a14c161b54`) é a capacidade existente. O delta `study-structural-noise-legal-retrieval` e sua implementação estão somente na worktree `legia-graphrag-108`, como arquivos não rastreados quando inspecionados; seu `HEAD` também é `ffd3aef`, que não contém esses arquivos. O SHA da base auditada não identifica a implementação. Antes de integrar, exige-se autorização explícita de Apply e uma revisão de código identificável e reproduzível, acessível a partir da base escolhida. Não se depende de copiar arquivos da outra worktree nem se seleciona agora a forma de integração.

As fronteiras observadas em `src/evaluation/structural_inputs.py`, `structural_retrieval.py` e `structural_study.py` são, respectivamente, manifesto/coorte e `access_gate`; `QueryInput` e `Prepared` com fontes comuns e `Hit` por invocação; `Study`, replay e relatório. A expansão atual casa o tema por regex Python sobre `GraphFixture`; não é uma captura do casamento no Neo4j. Tanto a construção de `Study` quanto o replay passam pelo gate que recusa entradas reais, mesmo com autorização preenchida. O estudo de comunidades não faz parte deste protocolo.

## Goals / Non-Goals

**Objetivo:** entregar, em futuro Apply, um formato estável e um importador/validador independente que permita verificar se um pacote satisfaz o contrato, com diagnósticos auditáveis e cobertura exercitada somente com fixtures fictícias.

**Fora de escopo:** implementar o produtor, conectar-se à origem, capturar dados, executar piloto ou rodada real, habilitar replay real, mudar o comparador ou a recuperação de produção, ajustar semântica ou parâmetros, provisionar infraestrutura, credenciais ou serviços. Este Propose não implementa nem testa código.

## Decisions

### D1. Contrato do produtor, não um coletor

Um produtor futuro, autorizado separadamente, recebe a identidade do retrato aprovado e do protocolo, e entrega uma única captura lógica consistente, somente leitura, com o grafo, o catálogo e o índice vetorial comprovadamente vinculados ao mesmo retrato imutável. Cursor, páginas ou componentes distintos só são admissíveis no contrato se vinculados à mesma captura e se a conclusão de cada leitura for demonstrável. Carimbos de tempo próximos, nomes iguais ou buscas independentes por braço não são equivalentes. Sem vínculo reproduzível ou sem autorização explícita de leitura para o escopo, não há pacote real apto. O produtor sela a coorte antes de materializar saídas de recuperação e não executa rankings A/B.

`2cb5764:src/normative_cluster/acesso.py` é referência histórica de controles: `extrair_relacoes_tema` parte de `Norma` para nó não `Norma`/`Chunk`; não percorre as duas trilhas indiretas nem materializa candidatos vetoriais por pergunta. #452/#453 são pistas para avaliar o reaproveitamento de controles, não prova de compatibilidade do pacote nem de acesso autorizado. Não se presume avaliador humano, retrato disponível, vetor local, credencial, prazo ou infraestrutura.

### D2. Conteúdo congelado e minimização

Separar um manifesto versionado de seções de dados locais, com esquema explícito e classes incompatíveis de dados sintéticos e reais. O manifesto fixa identificação de esquema, corpus/retrato/captura, versão do conjunto de perguntas, versão do protocolo, revisão reproduzível de código e identidade do extrator/normalização, backend e parâmetros herdados, identidade da origem e versões do índice e modelo vetorial, além dos vínculos de proveniência e identidade das seções. O pacote não contém resultados por braço. Abranger:

| Seção | Conteúdo e unidade de cobertura |
|---|---|
| Coorte pré-ranking | Catálogo de IDs canônicos e referências necessárias à resolução; gabarito canônico, elegibilidade e exclusões justificadas do quadro original versionado. ID por versão e posição lógica original; se houver adjudicação, preservar referência de evidência e justificativa prévias. IDs do piloto são as primeiras até seis temáticas elegíveis, nessa ordem, sem sorteio, reposição, filtros por exposição ou desempenho, ou tuning. |
| Consultas do piloto | Uma entrada por ID selecionado, consulta normalizada e parâmetros indispensáveis, entidades ordenadas, termos e agenda de rotas, versão do extrator; uma seção de resultados por fonte/rota agendada, distinguindo o que não foi agendado. Mesmas entradas para A e B. Cobertura da coorte não promete materializações fora do piloto. |
| Tema pré-limite | Por invocação, parâmetro e chaves dos temas efetivamente casados pelo Neo4j na origem real, inclusive temas sem pares; pares Norma–Tema completos, antes de qualquer `LIMIT 50`, e todas as suas proveniências. Preservar `REGULAMENTA`, `Norma → HAS_ARTIGO → Artigo → DISCUTE_SOBRE → Tema` e `Chunk → HAS_ARTIGO → Artigo → DISCUTE_SOBRE → Tema` com `Chunk → BELONGS_TO → Norma`. Identificar artigo sem colapsar homônimos, chunk ponte quando aplicável e referências cruzadas estáveis dentro do retrato. Não reconstruir casamento nem proveniência real via regex Python ou só a partir de saídas cortadas. |
| Fontes comuns e projeção | Vetor por consulta com ordem original, IDs, scores finitos e janela de candidatos definida no protocolo, inclusive entradas que possam cair no filtro posterior; outras rotas com suas listas materializadas. Vínculos de norma/chunk, tipo e material necessário à projeção e à deduplicação, inclusive evidência de ausência legítima de chunk. O índice e modelo versionados e suas saídas têm vínculo evidenciado com o mesmo retrato usado pelas demais fontes. |

Usar IDs, metadados e, quando rigorosamente equivalentes ao protocolo, fingerprints do conteúdo normalizado, com versão da normalização e indicação de conteúdo utilizável. Não trocar a equivalência de deduplicação ou o critério de projeção para caber no pacote; na falta de representação fiel, considerar a entrada inviável. Não exportar credenciais, strings de conexão, texto integral, ementas ou conteúdo de chunks que não sejam indispensáveis. Limitar diagnósticos a códigos, IDs e localização estrutural da falha.

### D3. Verificação offline em duas camadas

1. **Integridade e identidade.** Formato local declarativo, sem resolver referências remotas, com serialização canônica e SHA-256 com domínio definido (seções canônicas e manifesto sem seu próprio digest; preservar a ordem onde ela é significativa). Validar versão, esquema e chaves, unicidade no domínio de cada seção, campos e tipos, valores finitos, ordem/ranks, identidade de corpus/retrato/captura e código/protocolo frente às versões suportadas, e referências cruzadas de gabarito, agenda, temas, normas, artigos e chunks. Preservar proveniências distintas do mesmo par e sobreposições válidas entre fontes; rejeitar registros duplicados na mesma identidade lógica, colisões ou referências órfãs. Não deduzir que um commit com sintaxe válida identifica o comparador integrado.
2. **Cobertura positiva.** Derivar as unidades obrigatórias da coorte, da agenda de rotas e das três vias por invocação temática, incluindo a saída do casamento. Para cada unidade exigir recibo verificável de origem, vinculado à captura, operação/consulta versionada, parâmetros e janela esperada, com contagem emitida e evidência de conclusão/ausência de truncamento (ou conclusão dentro do limite vetorial previsto pelo protocolo). Reconciliar recibos, manifesto e registros, incluindo contagens e chaves de invocação; ausência de linhas não dispensa recibo. Estados: `completo` (zero ou mais resultados), `falha`, `não previsto` (somente se a agenda excluir a unidade); evidência ausente ou parcial não é nenhum desses retornos completos. Um total declarado pelo próprio exportador a partir das linhas já recebidas não é evidência de origem. Recibos de teste são simulados e marcados como fictícios; um formato real futuro depende de evidência verificável segundo critério de confiança aprovado para a origem, não de alegações autocertificadas. Hashes verificam integridade relativa aos valores de referência, não completude, veracidade ou autorização.

Rejeitar entradas inválidas, incompletas ou truncadas para comparação mesmo que seus hashes sejam recalculados corretamente. Não preencher vazios por inferência, consultar a origem para corrigir o resultado, misturar retratos ou alterar a seleção para recuperar a cobertura.

### D4. Fronteira de integração e decisões do relatório

O importador não executa o comparador. Se necessário, um mapeamento puro para o contrato comparável pode ser verificado em fixture fictícia, alinhando entradas comuns aos slots de `QueryInput` e materializações por invocação ao perfil equivalente a `Prepared`, sem refazer casamento ou rotas e sem tratar um pacote real como `GraphFixture`. Não adaptar o gate para admitir entradas reais, nem converter classes de dados. Manter a ordenação estável comum e a remoção das duas vias indiretas somente no ramo tratado de B, antes do corte; não alterar α/β, projeção, fusão, desempate, exclusividade ou top-5 do comparador. Um leitor de origem no comparador ou um modo de replay real exigiria outra autorização; nenhuma saída do validador constitui autorização.

Um relatório futuro separa **aptidão do pacote** (evidências e motivos de inviabilidade) de **resultado do piloto autorizado** (não executado/inválido, válido abaixo do limiar ou válido no limiar/acima). Para passar, pelo menos duas consultas distintas e válidas precisam, cada uma, apresentar no braço A contribuição indireta exclusiva após o corte temático, sem via direta no insumo nem obtenção por outra fonte híbrida, **e** mudança entre as listas ordenadas de normas únicas dos até cinco chunks finais de A e B. Reportar os IDs, composição e/ou ordem e os motivos; sinais em consultas distintas não se somam. O resultado só informa viabilidade, não melhora ou significância. Rodada completa depende de limiar atingido, autorização separada e mesmo retrato; pacote só do piloto não basta para a rodada completa.

## Risks / Trade-offs

- Conteúdo internamente íntegro, mas incompleto ou de origem não verificável → exigir evidência positiva e rejeitar, ainda que não haja como resolver o problema offline.
- Dependência de base local não integrada → registrar a dependência sem incorporar código e impedir integração até haver revisão reproduzível e Apply explícito.
- Emprego indevido de uma fixture ou do selo de validação → manter classe, proveniência e gate independentes; a demonstração fictícia não fornece evidência empírica.

## Migration Plan

Sem migração, rollout ou alteração de dados e defaults. O futuro importador fica separado e opt-in; nenhuma rota de produto o chama.
