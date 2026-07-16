"""
Definições das queries Cypher do sistema Legia GraphRAG.

Cada query é uma dataclass isolada com metadados descritivos,
permitindo que o LLM do agente escolha a query apropriada.
"""

from dataclasses import dataclass, field
from typing import Literal

# Constante compartilhada para evitar duplicação de literais (SonarCloud S1192)
LIMIT_DESCRIPTION = "Limite de resultados"


@dataclass
class CypherQuery:
    """Query Cypher parametrizada com metadados para roteamento por LLM."""

    name: str
    query: str
    description: str
    entity_type: Literal["Artigo", "Norma", "Tema", "Orgao", "any"]
    params_schema: dict = field(default_factory=dict)
    result_key: str = ""  # Chave no dicionário de resultados


# =============================================================================
# Queries para Artigo
# =============================================================================

ARTIGO_BY_NUMERO = CypherQuery(
    name="artigo_by_numero",
    query="""
MATCH (a:Artigo {numero: $artigo})-[:HAS_ARTIGO]-(c:Chunk)-[:BELONGS_TO]->(n:Norma)
RETURN n.id_norma AS norma_id,
       n.tipo AS norma_tipo,
       n.ementa AS ementa,
       a.numero AS artigo_numero,
       a.id_norma AS artigo_norma_id,
       count(DISTINCT c) AS chunk_count
""",
    description="Busca normas que contêm um artigo específico pelo número. Como Artigo agora tem identidade composta (id_norma, numero), retorna todas as normas que mencionam esse número de artigo (com contagem de chunks por norma).",
    entity_type="Artigo",
    params_schema={
        "artigo": {
            "type": "string",
            "description": "Número do artigo (ex: '12', '234', '57-A')",
        }
    },
    result_key="article_connections",
)


ARTIGO_IN_NORMA = CypherQuery(
    name="artigo_in_norma",
    query="""
MATCH (a:Artigo {id_norma: $norma_id, numero: $artigo})-[:HAS_ARTIGO]-(c:Chunk)-[:BELONGS_TO]->(n:Norma)
RETURN n.id_norma AS norma_id,
       n.tipo AS norma_tipo,
       a.numero AS artigo_numero,
       a.id_norma AS artigo_norma_id
""",
    description="Busca artigo específico dentro de uma norma específica",
    entity_type="Artigo",
    params_schema={
        "artigo": {"type": "string", "description": "Número do artigo"},
        "norma_id": {
            "type": "string",
            "description": "ID da norma (ex: '10.261/1968')",
        },
    },
    result_key="article_in_norma",
)


# =============================================================================
# Queries para Norma
# =============================================================================

NORMAS_RELACIONADAS = CypherQuery(
    name="normas_relacionadas",
    query="""
MATCH (n:Norma {id_norma: $norma_id})
OPTIONAL MATCH (n)-[:ALTERA|REVOGA|SUPERSEEDS|RELATED_TO]-(other:Norma)
WHERE other.tipo IS NOT NULL
RETURN n.id_norma AS norma_id,
       n.tipo AS tipo,
       n.ementa AS ementa,
       n.data AS data,
       collect(DISTINCT other.id_norma) AS related_ids,
       count(DISTINCT other) AS related_count
""",
    description="Busca normas relacionadas (que alteram, revogam ou são relacionadas) a uma norma específica. Filtra nós Norma sem tipo (phantoms) para evitar ruído.",
    entity_type="Norma",
    params_schema={
        "norma_id": {
            "type": "string",
            "description": "ID da norma (ex: '10.261/1968', '14.276/1965')",
        }
    },
    result_key="related_norms",
)


ORGAOS_APLICADORES = CypherQuery(
    name="orgaos_aplicadores",
    query="""
MATCH (n:Norma {id_norma: $norma_id})-[:APLICA_A]-(o:Orgao)
RETURN n.id_norma AS norma_id,
       o.nome AS orgao_nome,
       o.sigla AS orgao_sigla,
       o.tipo AS orgao_tipo
""",
    description="Busca os órgãos aos quais uma norma se aplica",
    entity_type="Norma",
    params_schema={"norma_id": {"type": "string", "description": "ID da norma"}},
    result_key="applying_organs",
)


NORMAS_POR_TIPO_ANO = CypherQuery(
    name="normas_por_tipo_ano",
    query="""
MATCH (n:Norma)
WHERE n.tipo = $tipo AND n.ano = $ano
RETURN n.id_norma AS id_norma,
       n.tipo AS tipo,
       n.numero AS numero,
       n.ano AS ano,
       n.ementa AS ementa,
       n.data AS data
ORDER BY n.data DESC
LIMIT $limit
""",
    description="Busca normas por tipo (Lei, Decreto, etc) e ano",
    entity_type="Norma",
    params_schema={
        "tipo": {
            "type": "string",
            "description": "Tipo de norma (ex: 'Lei', 'Decreto')",
        },
        "ano": {"type": "integer", "description": "Ano da norma (ex: 1968)"},
        "limit": {"type": "integer", "description": LIMIT_DESCRIPTION},
    },
    result_key="normas_por_tipo_ano",
)


# =============================================================================
# Queries para Tema
# =============================================================================

NORMS_POR_TEMA = CypherQuery(
    name="norms_por_tema",
    query="""
MATCH (t:Tema)-[:REGULAMENTA]-(n:Norma)
WHERE toLower(t.nome) CONTAINS toLower($tema)
   OR toLower(t.descricao) CONTAINS toLower($tema)
RETURN n.id_norma AS norma_id,
       n.tipo AS tipo,
       n.ementa AS ementa,
       t.nome AS tema_nome,
       t.categoria AS tema_categoria
ORDER BY n.data DESC
LIMIT $limit
""",
    description="Busca normas que regulamentam um tema específico (ex: 'pós-graduação', 'matrícula')",
    entity_type="Tema",
    params_schema={
        "tema": {
            "type": "string",
            "description": "Nome ou descrição do tema (ex: 'pós-graduação')",
        },
        "limit": {"type": "integer", "description": LIMIT_DESCRIPTION},
    },
    result_key="theme_norms",
)


# =============================================================================
# Queries para Órgão
# =============================================================================

EXPANDED_ORGAO_GRAPH = CypherQuery(
    name="expanded_orgao_graph",
    query="""
MATCH (o:Orgao {nome: $orgao})-[:APLICA_A]-(n:Norma)-[*1..2]-(other)
WHERE other:Norma OR other:Artigo OR other:Tema
RETURN DISTINCT o.nome AS orgao,
       o.sigla AS sigla,
       n.id_norma AS norma_relacionada,
       labels(other)[0] AS tipo_outro,
       other.id_norma OR other.numero AS outro_id,
       other.ementa OR other.texto AS outro_conteudo
LIMIT $limit
""",
    description="Expande o contexto a partir de um órgão, mostrando normas e suas relações (2 hops)",
    entity_type="Orgao",
    params_schema={
        "orgao": {"type": "string", "description": "Nome do órgão"},
        "limit": {"type": "integer", "description": LIMIT_DESCRIPTION},
    },
    result_key="expanded_graph",
)


# =============================================================================
# Queries Genéricas / Fulltext
# =============================================================================

ORGAO_BY_SIGLA = CypherQuery(
    name="orgao_by_sigla",
    query="""
MATCH (o:Orgao)
WHERE toUpper(o.sigla) = toUpper($sigla)
   OR toUpper(o.nome) CONTAINS toUpper($sigla)
OPTIONAL MATCH (o)-[:APLICA_A]-(n:Norma)
RETURN o.nome AS orgao_nome,
       o.sigla AS orgao_sigla,
       o.tipo AS orgao_tipo,
       collect(DISTINCT n.id_norma)[0..5] AS normas_relacionadas
""",
    description="Busca um orgao/comite/programa pela sigla (ex: 'PROFNIT', 'EGD', 'NDSI')",
    entity_type="Orgao",
    params_schema={
        "sigla": {"type": "string", "description": "Sigla do orgao (ex: 'PROFNIT')"},
    },
    result_key="orgao_by_sigla",
)

FULLTEXT_NORMA = CypherQuery(
    name="fulltext_norma",
    query="""
CALL db.index.fulltext.queryNodes('norma_ementa_fulltext', $query, {limit: $limit})
YIELD node, score
RETURN node.id_norma AS id_norma,
       node.tipo AS tipo,
       node.numero AS numero,
       node.ano AS ano,
       node.ementa AS ementa,
       score AS text_score
ORDER BY text_score DESC
""",
    description="Busca por palavras-chave em normas usando fulltext index",
    entity_type="any",
    params_schema={
        "query": {"type": "string", "description": "Query de busca em texto livre"},
        "limit": {"type": "integer", "description": LIMIT_DESCRIPTION},
    },
    result_key="fulltext_norms",
)


CONCEITOS_RELACIONADOS = CypherQuery(
    name="conceitos_relacionados",
    query="""
MATCH (c:Conceito)
WHERE toLower(c.nome) CONTAINS toLower($conceito)
   OR toLower(c.definicao) CONTAINS toLower($conceito)
RETURN c.nome AS conceito_nome,
       c.definicao AS definicao,
       c.categoria AS categoria
LIMIT $limit
""",
    description="Busca conceitos relacionados a um termo no grafo de conhecimento",
    entity_type="any",
    params_schema={
        "conceito": {"type": "string", "description": "Termo de busca do conceito"},
        "limit": {"type": "integer", "description": LIMIT_DESCRIPTION},
    },
    result_key="conceitos",
)


# =============================================================================
# Registry
# =============================================================================

# Todas as queries registradas para roteamento do agente
ALL_QUERIES = [
    # Artigo
    ARTIGO_BY_NUMERO,
    ARTIGO_IN_NORMA,
    # Norma
    NORMAS_RELACIONADAS,
    ORGAOS_APLICADORES,
    NORMAS_POR_TIPO_ANO,
    # Tema
    NORMS_POR_TEMA,
    # Orgao
    EXPANDED_ORGAO_GRAPH,
    ORGAO_BY_SIGLA,
    # Genericas
    FULLTEXT_NORMA,
    CONCEITOS_RELACIONADOS,
]

# Mapa para acesso rápido por nome
QUERIES_BY_NAME = {q.name: q for q in ALL_QUERIES}

# Mapa para acesso por tipo de entidade
QUERIES_BY_ENTITY_TYPE = {}
for q in ALL_QUERIES:
    if q.entity_type not in QUERIES_BY_ENTITY_TYPE:
        QUERIES_BY_ENTITY_TYPE[q.entity_type] = []
    QUERIES_BY_ENTITY_TYPE[q.entity_type].append(q)
