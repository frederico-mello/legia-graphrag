# theme-retrieval Specification

## Purpose
Garantir que as consultas de expansão de Tema do retrieval casem com a direção real dos relacionamentos do schema documentado, de modo que um Tema retorne normas e discussões verdadeiramente conectados a ele.

## Requirements

### Requirement: Expansão de Tema segue o schema documentado
O sistema SHALL resolver consultas de tema percorrendo os fios na direção real do schema (`DISCUTE_SOBRE` Artigo → Tema, `HAS_ARTIGO` Norma → Artigo / Chunk → Artigo, `BELONGS_TO` Chunk → Norma), e não uma direção que não existe no banco.

#### Scenario: Normas encontradas via REGULAMENTA e DISCUTE_SOBRE
- **WHEN** uma consulta expande uma entidade do tipo Tema
- **THEN** o sistema coleta normas pelos dois caminhos: `REGULAMENTA` (Norma → Tema, direto) e `DISCUTE_SOBRE` (Artigo → Tema, com a Norma dona do Artigo)
- **AND** com ambos os fios presentes no banco, cada caminho contribui com resultados não vazios

#### Scenario: Consulta compatível com fios restaurados
- **GIVEN** um banco com `DISCUTE_SOBRE` no formato Artigo → Tema
- **WHEN** o sistema executa a expansão de um Tema que possui artigos relacionados
- **THEN** a expansão retorna as normas dos artigos conectados
- **AND** nenhuma consulta exige o fio pendurado em Chunk

### Requirement: Fallback semântico de tema usa o caminho via Artigo
O sistema SHALL buscar normas relacionadas a termos de tema no fallback semântico percorrendo `DISCUTE_SOBRE` Artigo → Tema e alcançando a Norma pelo dono do Artigo, preservando o formato de saída (norma, ementa, amostra de conteúdo).

#### Scenario: Fallback retorna normas com amostra de conteúdo
- **WHEN** o fallback semântico é acionado com termos que casam um Tema
- **THEN** as normas conectadas via artigos do Tema são retornadas com `id_norma`, ementa e amostra de conteúdo no mesmo formato atual
- **AND** a amostra de conteúdo vem de um chunk da norma resultante

#### Scenario: Tema sem artigos não quebra o fallback
- **WHEN** um Tema correspondente não possui `DISCUTE_SOBRE` com artigos
- **THEN** o fallback continua com os demais caminhos (full-text de normas, keywords, chunks) sem erro
