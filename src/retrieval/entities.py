"""
Extracao e identificacao de entidades a partir de consultas textuais.
"""

import logging
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

from .constants import DEFAULT_TOP_K

logger = logging.getLogger(__name__)

# =============================================================================
# Resultado por fonte (spec turn-evidence: par fonte -> ok/vazio/falhou)
# =============================================================================
#
# Contrato dos adapters (spec turn-evidence):
#   - itens na lista  -> RESULTADO_OK (busca concluida com resultados)
#   - []              -> RESULTADO_VAZIO (busca concluida sem resultados)
#   - None            -> RESULTADO_FALHOU (marcador DISTINTO de vazio: a
#                        excecao e capturada e logada no proprio adapter)
# Nenhum adapter converte excecao em lista vazia; o consumidor distingue
# falha de ausencia sem depender de excecao atravessando a fronteira.

RESULTADO_OK = "ok"
RESULTADO_VAZIO = "vazio"
RESULTADO_FALHOU = "falhou"


def classifica_resultado(itens: Optional[List[Dict[str, Any]]]) -> str:
    """Classifica a saida de um adapter de recuperacao.

    Args:
        itens: Lista devolvida pelo adapter, ou ``None`` quando falhou.

    Returns:
        ``ok``, ``vazio`` ou ``falhou``.
    """
    if itens is None:
        return RESULTADO_FALHOU
    return RESULTADO_OK if itens else RESULTADO_VAZIO


def registra_resultado_fonte(
    metadata: Dict[str, Any],
    fonte: str,
    itens: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Registra o resultado de uma fonte nos metadados da busca.

    Grava o par ``fonte -> ok|vazio|falhou`` em
    ``metadata["resultado_por_fonte"]``. A contagem em
    ``metadata["sources"]`` continua sendo apenas numero de itens (0 para
    vazio e para falha) e nao e o registro autoritativo de cobertura.

    Args:
        metadata: Metadados carregados pelo chamador (mutado no lugar).
        fonte: Rotulo da fonte (``fulltext``, ``tema``, ``keyword``, ...).
        itens: ``None`` quando o adapter falhou; ``[]`` quando concluiu vazio.

    Returns:
        A lista de itens (sempre uma lista; ``None`` vira ``[]``) para o
        chamador seguir com o restante do fluxo.
    """
    if itens is None:
        metadata.setdefault("resultado_por_fonte", {})[fonte] = RESULTADO_FALHOU
        return []
    metadata.setdefault("sources", {})[fonte] = len(itens)
    metadata.setdefault("resultado_por_fonte", {})[fonte] = (
        RESULTADO_OK if itens else RESULTADO_VAZIO
    )
    return itens


# =============================================================================
# Padroes Regex compilados no nivel do modulo (compilados UMA vez, reusados)
# =============================================================================

# Prefixos de artigos (compartilhado entre regexes para reduzir complexidade)
_ARTICLE_PREFIX = r"(?:artigo|art\.?|par[àa]grafo|par\.?|alínea|alinea|inciso|§)"

# Pattern para artigos com numero: artigo X, art. X, § X, paragrafo 1
_ARTICLE_RE = re.compile(
    rf"\b{_ARTICLE_PREFIX}s?\s*(\d+)\b",
    re.IGNORECASE,
)

# Pattern para artigos com numeral romano ou letra: inciso I, alinea a
_ARTICLE_ROMAN_RE = re.compile(
    rf"\b{_ARTICLE_PREFIX}s?\s*([a-df-z]|[ivxlcdm]+)\b",
    re.IGNORECASE,
)

# Prefixos de tipos de norma (compartilhado para reduzir complexidade)
_NORM_TYPE_PREFIX = r"(?:lei|decreto|portaria|resolu[cç]ao|instru[cç]ao|deliberaca[o])"

# Sufixo opcional "nº" / "n."
_NUMERO_SUFFIX = r"(?:n[\u00ba\u00b0]\.?\s+)?"

# Pattern principal para Lei nº X.Y/Z e similares
_NORM_RE = re.compile(
    rf"{_NORM_TYPE_PREFIX}\s+{_NUMERO_SUFFIX}(\d+\.\d+(?:\.\d+)?(?:/\d+)?)",
    re.IGNORECASE,
)

# Pattern alternativo para Portaria XYZ/2024
_ALT_NORM_RE = re.compile(
    r"(?:portaria|resolu[cç]ao|instru[cç]ao)\s+([A-Z]{2,4}/[\d]{4})",
    re.IGNORECASE,
)

# Pattern para Resolucao X (numero simples) ou Resolucao nº X
_RESOLVI_RE = re.compile(
    r"\b(?:resolu[ção]ao|resolucao|resolução|resolucão)\s+(?:n[\u00ba\u00b0]\.?\s+|número\s+)?(\d+)\b",
    re.IGNORECASE,
)

# Pattern para siglas de orgaos/comites (ex: PROFNIT, EGD, NDSI, CDeP3, CEPE, CADA)
# Requer pelo menos 2 letras, comeca com maiuscula, opcional digito final
_ACRONYM_RE = re.compile(
    r"\b([A-Z][A-Za-z]{1,6}\d?)\b",
)

# Pattern para Portaria/Resolucao Unesp-XXX, de data (ex: Portaria Unesp-469, de 25-7-2012)
_PORTARIA_UNESP_RE = re.compile(
    r"(?:portaria|resolu[cç][aã]o)\s+unesp[- ]?(\d+)\b",
    re.IGNORECASE,
)


# Pattern para anos de 4 digitos (1900-2099). Usado para detectar referencias
# temporais explicitas em queries (ex: "Processo Seletivo 2024", "Lei de 1968")
# e permitir filtragem/ranking temporal no pipeline de retrieval.
_YEAR_TOKEN_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")


def _is_year_token(token: str) -> bool:
    """Retorna True se o token for um ano de 4 digitos (1900-2099).

    Usado por extract_semantic_terms para preservar referencias temporais
    explicitas no conjunto de termos, em vez de descarta-las com
    `not t.isdigit()`.
    """
    return bool(_YEAR_TOKEN_RE.fullmatch(token))


# =============================================================================
# Stopwords em portugues para extracao de termos semanticos.
#
# Fonte base: NLTK Portuguese stopwords (213 palavras)
#   - Lista canonica de stopwords do portugues, amplamente utilizada
#   - Fonte: nltk.corpus.stopwords.words('portuguese')
#
# Complementada com _DOMAIN_STOPWORDS:
#   - Termos interrogativos, quantificadores, verbos de ligacao
#   - Preposicoes e locucoes adicionais comuns em consultas legislativas
#   - Palavras que poluem buscas fulltext sem agregar semantica
# =============================================================================

_NLTK_PT_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "à",
        "ao",
        "aos",
        "aquela",
        "aquelas",
        "aquele",
        "aqueles",
        "aquilo",
        "as",
        "às",
        "até",
        "com",
        "como",
        "da",
        "das",
        "de",
        "dela",
        "delas",
        "dele",
        "deles",
        "depois",
        "do",
        "dos",
        "e",
        "é",
        "ela",
        "elas",
        "ele",
        "eles",
        "em",
        "entre",
        "era",
        "eram",
        "essa",
        "essas",
        "esse",
        "esses",
        "esta",
        "está",
        "estas",
        "estava",
        "estavam",
        "este",
        "esteja",
        "estejam",
        "estejamos",
        "estes",
        "esteve",
        "estive",
        "estivemos",
        "estiver",
        "estivera",
        "estiveram",
        "estiverem",
        "estivermos",
        "estivesse",
        "estivessem",
        "estivéramos",
        "estivéssemos",
        "estou",
        "estávamos",
        "estão",
        "eu",
        "foi",
        "fomos",
        "for",
        "fora",
        "foram",
        "fosse",
        "fossem",
        "fui",
        "fôramos",
        "fôssemos",
        "há",
        "haja",
        "hajam",
        "hajamos",
        "havemos",
        "havia",
        "hei",
        "houve",
        "houvemos",
        "houver",
        "houvera",
        "houveram",
        "houverei",
        "houverem",
        "houveremos",
        "houveria",
        "houveriam",
        "houvermos",
        "houvesse",
        "houvessem",
        "houvéramos",
        "houvéssemos",
        "hão",
        "isso",
        "isto",
        "já",
        "lhe",
        "lhes",
        "lo",
        "mais",
        "mas",
        "me",
        "mesmo",
        "meu",
        "meus",
        "minha",
        "minhas",
        "muito",
        "muitos",
        "na",
        "não",
        "nas",
        "nem",
        "no",
        "nos",
        "nós",
        "nossa",
        "nossas",
        "nosso",
        "nossos",
        "num",
        "numa",
        "o",
        "os",
        "ou",
        "para",
        "pela",
        "pelas",
        "pelo",
        "pelos",
        "por",
        "quais",
        "qual",
        "quando",
        "que",
        "quem",
        "sao",
        "são",
        "se",
        "seja",
        "sejam",
        "sejamos",
        "sem",
        "ser",
        "será",
        "serão",
        "serei",
        "seremos",
        "seria",
        "seriam",
        "seríamos",
        "seu",
        "seus",
        "só",
        "somos",
        "sou",
        "sua",
        "suas",
        "também",
        "te",
        "tem",
        "tém",
        "temos",
        "tenha",
        "tenham",
        "tenhamos",
        "tenho",
        "tendo",
        "ter",
        "terá",
        "terão",
        "terei",
        "teremos",
        "teria",
        "teriam",
        "teríamos",
        "teu",
        "teus",
        "teve",
        "tinha",
        "tinham",
        "tive",
        "tivemos",
        "tiver",
        "tivera",
        "tiveram",
        "tiverem",
        "tivermos",
        "tivesse",
        "tivessem",
        "tivéramos",
        "tivéssemos",
        "tu",
        "tua",
        "tuas",
        "um",
        "uma",
        "umas",
        "uns",
        "vai",
        "vais",
        "vamos",
        "vão",
        "você",
        "vocês",
        "vos",
        "vossa",
        "vossas",
        "vosso",
        "vossos",
    }
)

# Stopwords adicionais especificas do dominio legislativo.
# Palavras que nao sao stopwords no portugues geral, mas poluem
# buscas fulltext em consultas juridicas/legislativas.
_DOMAIN_STOPWORDS: frozenset[str] = frozenset(
    {
        # Interrogativas e existenciais
        "existe",
        "existem",
        "existir",
        "existeu",
        "existia",
        "existiam",
        "ha",
        # Quantificadores e indefinidos
        "algum",
        "alguma",
        "alguns",
        "algumas",
        "qualquer",
        "quaisquer",
        "nenhum",
        "nenhuma",
        "todo",
        "toda",
        "todos",
        "todas",
        "cada",
        "outro",
        "outra",
        "outros",
        "outras",
        "varios",
        "vários",
        "varias",
        "várias",
        "certo",
        "certa",
        "certos",
        "certas",
        "tal",
        "tais",
        "tanto",
        "tanta",
        "tantos",
        "tantas",
        "pouco",
        "pouca",
        "poucos",
        "poucas",
        # Verbos de ligacao/relacao comuns em perguntas
        "relacionado",
        "relacionada",
        "relacionados",
        "relacionadas",
        "referente",
        "referentes",
        "relativo",
        "relativa",
        "relativos",
        "relativas",
        "trata",
        "tratam",
        "tratar",
        "tratando",
        "refere",
        "referem",
        "referir",
        "diz",
        "dizer",
        "dizem",
        "dizia",
        "diziam",
        "disse",
        "disseram",
        "falar",
        "falou",
        "falaram",
        "baseado",
        "baseada",
        "baseados",
        "baseadas",
        "envolve",
        "envolvem",
        "envolver",
        "inclui",
        "incluem",
        "incluir",
        "contem",
        "contém",
        "conter",
        "possui",
        "possuem",
        "possuir",
        "consiste",
        "consistem",
        "saber",
        "sabe",
        "sabem",
        "soube",
        "souberam",
        "conhece",
        "conhecem",
        "conhecer",
        "preciso",
        "precisa",
        "precisam",
        "precisar",
        # Preposicoes e locucoes adicionais
        "sobre",
        "acerca",
        "durante",
        "atraves",
        "através",
        "mediante",
        "conforme",
        "segundo",
        "perante",
        "exceto",
        "salvo",
        "fora",
        "alem",
        "além",
        "antes",
        "apos",
        "após",
        "enfim",
        "portanto",
        "porem",
        "porém",
        "todavia",
        "contudo",
        "entretanto",
        "embora",
        "enquanto",
        "sempre",
        "nunca",
        "jamais",
        "agora",
        "hoje",
        "ontem",
        "amanha",
        "amanhã",
        "aqui",
        "ali",
        "la",
        "lá",
        "acola",
        "acolá",
        "nesse",
        "nessa",
        "nesses",
        "nessas",
        "neste",
        "nesta",
        "nestes",
        "nestas",
        "naquele",
        "naquela",
        "naqueles",
        "naquelas",
        # Extras da NLTK que nao estavam na lista original
        "haviam",
        "ás",
    }
)

# Conjunto final: NLTK canonico + extensoes de dominio
_STOPWORDS: frozenset[str] = _NLTK_PT_STOPWORDS | _DOMAIN_STOPWORDS


def extract_semantic_terms(query: str) -> List[str]:
    """
    Extrai termos semânticos de uma consulta para busca por fallback.

    Quando nenhuma entidade é encontrada no grafo, esta função fornece
    termos semânticos derivados da consulta original para busca vetorial
    por similaridade. Inclui unigramas filtrados e bigramas de termos
    consecutivos. Tokens de 4 dígitos que correspondem a anos (1900-2099)
    são preservados para que referencias temporais explicitas na query
    (ex: "Processo Seletivo 2024") cheguem ao fulltext search e possam
    ser usadas em filtros/ranking temporal downstream.

    Args:
        query: Texto da consulta do usuário.

    Returns:
        Lista de termos e bigramas semânticos para busca por fallback.
    """
    # Normaliza: lowercase e remoção de acentos
    normalized = (
        unicodedata.normalize("NFKD", query.lower())
        .encode("ASCII", "ignore")
        .decode("utf-8")
    )

    # Tokeniza: split em whitespace e pontuação
    tokens = re.split(r"[\s.,;:!?()\[\]{}]+", normalized)
    tokens = [t.strip() for t in tokens if t.strip()]

    # Filtra: remove stopwords e tokens curtos (< 3 chars).
    # Mantém anos de 4 dígitos (1900-2099) para preservar referencias
    # temporais explicitas; demais tokens puramente numericos sao descartados.
    filtered = [
        t
        for t in tokens
        if t not in _STOPWORDS
        and len(t) >= 3
        and (not t.isdigit() or _is_year_token(t))
    ]

    # Cria bigramas de termos consecutivos
    bigrams = []
    for i in range(len(filtered) - 1):
        bigram = f"{filtered[i]} {filtered[i + 1]}"
        bigrams.append(bigram)

    # Combina unigramas + bigramas
    all_terms = filtered + bigrams

    logger.debug(f"Termos semânticos extraídos: {all_terms}")
    return all_terms


def _extract_year_tokens(query: Optional[str]) -> List[str]:
    """Extrai anos de 4 dígitos (1900-2099) de uma query.

    Detecta referencias temporais explicitas que devem ser usadas para
    filtragem/ranking temporal no pipeline de retrieval. Os anos
    extraídos podem ser comparados com a propriedade ``ano`` dos nós
    ``Norma`` no Neo4j para priorizar ou filtrar documentos.

    Args:
        query: Texto da consulta (pode ser None ou vazia).

    Returns:
        Lista de anos encontrados como strings de 4 dígitos, sem
        duplicatas, na ordem em que aparecem na query. Retorna lista
        vazia se nenhum ano for encontrado.

    Examples:
        >>> _extract_year_tokens("Processo Seletivo 2024")
        ['2024']
        >>> _extract_year_tokens("Leis de 1968 e 2024")
        ['1968', '2024']
        >>> _extract_year_tokens("sem ano")
        []
        >>> _extract_year_tokens("123 4567")
        []
    """
    if not query:
        return []
    years: List[str] = []
    seen: set = set()
    for match in _YEAR_TOKEN_RE.finditer(query):
        year = match.group(1)
        if year not in seen:
            years.append(year)
            seen.add(year)
    logger.debug("Anos extraídos da query: %s", years)
    return years


# Temas comuns do dominio legislativo (ATENCAO: so adicione temas
# que existam como nos Tema no Neo4j. Temas sem dados correspondentes
# causam queries Cypher vazias e fallback para vector search com
# resultados irrelevantes.)
_COMMON_THEMES = [
    "pos-graduacao",
    "graducao",
    "posgraduacao",
    "extensao",
    "extensão",
    "estagi",
    "estagio",
    "estágio",
    "pesquisa",
    "iniciativa",
    "ensino",
    "docencia",
    "docência",
    "diretoria",
    "centro",
    "licenciamento",
    "credenciamento",
    "funcionamento",
    "biblioteca",
    "acesso",
    "informacao",
    "transparencia",
    "transparência",
    "acessibilidade",
    "inclusao",
    "sustentabilidade",
    "meio ambiente",
    "ambiental",
    "saude",
    "saúde",
    "educacao",
    "tecnologia",
    "inovacao",
    "inovação",
    "matricula",
    "matrícula",
    "transferencia",
    "transferência",
    "concurso",
    "orçamento",
    "colação",
    "colacao",
    "trancamento",
    "administração",
    "administracao",
    "graduação",
    "graduacao",
    "bolsa",
    "avaliação",
    "avaliacao",
    "licenciatura",
    "atestado",
    "reconhecimento",
    "renovacao",
    "renovação",
    "migracao",
    "adesao",
    "diretrizes",
    "normas",
    "capacicao",
    "documentos",
    "regimento",
    "regulamento",
    # Processos seletivos e vestibulares (inclui Olimpíadas Científicas).
    # Casam queries como "Processo Seletivo Olimpíadas Científicas 2024"
    # ou "vestibular medicina" contra nós Tema do grafo.
    "olimpiada",
    "olimpíada",
    "cientifica",
    "científica",
    "vestibular",
    "selecao",
    "seleção",
    "seletivo",
    "processo seletivo",
    "candidatura",
    "inscricao",
    "inscrição",
]


def _normalize_query_for_themes(query_lower: str) -> str:
    """Normaliza query removendo acentos para matching de temas."""
    return (
        unicodedata.normalize("NFKD", query_lower)
        .encode("ASCII", "ignore")
        .decode("utf-8")
    )


def _extract_article_entities(query_lower: str) -> List[str]:
    """Extrai entidades de artigos (artigo X, art. X, paragrafo X, etc.)."""
    entities = []
    for match in _ARTICLE_RE.finditer(query_lower):
        if match.group(1):
            entities.append(f"artigo:{match.group(1)}")
    for match in _ARTICLE_ROMAN_RE.finditer(query_lower):
        if match.group(1):
            entities.append(f"artigo:{match.group(1)}")
    return entities


def _extract_norm_entities(query_lower: str) -> List[str]:
    """Extrai entidades de normas (Lei X.Y/Z, Decreto n. X.Y/Z, etc.)."""
    entities = []
    for match in _NORM_RE.finditer(query_lower):
        if match.group(1):
            parts = match.group(1).split("/")
            if len(parts) == 2:
                entities.append(f"norma:{parts[0]}/{parts[1]}")
            else:
                entities.append(f"norma:{parts[0]}")
    for match in _ALT_NORM_RE.finditer(query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")
    for match in _RESOLVI_RE.finditer(query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")
    # Portaria Unesp-XXX
    for match in _PORTARIA_UNESP_RE.finditer(query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")
    return entities


def _extract_acronym_entities(query: str) -> List[str]:
    """Extrai siglas de orgaos/comites/programas (ex: PROFNIT, EGD, NDSI).

    Apenas captura sequencias que parecem siglas:
    - Comecam com maiuscula
    - Tem 2-7 caracteres (letras + opcional digito final)
    - Contem pelo menos 2 letras maiusculas (filtra palavras normais)
    - Nao estao na blacklist
    """
    entities = []
    seen = set()

    for match in _ACRONYM_RE.finditer(query):
        acronym = match.group(1)
        # Filtra: precisa ter pelo menos 2 maiusculas (remove palavras comuns)
        if sum(1 for c in acronym if c.isupper()) < 2:
            continue
        upper = acronym.upper()
        if upper not in _IGNORED_ACRONYMS and upper not in seen:
            entities.append(f"orgao:{upper}")
            seen.add(upper)

    return entities


# Siglas comuns que NAO sao entidades do grafo (evita falsos positivos)
_IGNORED_ACRONYMS = {
    "UNESP",
    "ENEM",
    "CLT",
    "RPPS",
    "TEA",
    "PDF",
    "TI",
    "RH",
    "SP",
    "RJ",
    "MG",
}


def _extract_theme_entities(query_normalized: str) -> List[str]:
    """Extrai entidades de temas comuns do dominio legislativo."""
    entities = []
    for theme in _COMMON_THEMES:
        if theme in query_normalized:
            entities.append(f"tema:{theme}")
    return entities


def _deduplicate_entities(entities: List[str]) -> List[str]:
    """Remove duplicatas mantendo a ordem de insercao."""
    seen = set()
    unique = []
    for e in entities:
        if e not in seen:
            seen.add(e)
            unique.append(e)
    return unique


def extract_entities(query: str) -> List[str]:
    """
    Extrai entidades potenciais da consulta do usuario.

    Usa heuristicas baseadas em padroes comuns do dominio legislativo.

    Args:
        query: Texto da consulta

    Returns:
        Lista de entidades extraidas
    """
    query_lower = query.lower()
    query_normalized = _normalize_query_for_themes(query_lower)

    entities = []
    entities.extend(_extract_article_entities(query_lower))
    entities.extend(_extract_norm_entities(query_lower))
    entities.extend(_extract_theme_entities(query_normalized))
    entities.extend(_extract_acronym_entities(query))

    unique_entities = _deduplicate_entities(entities)
    logger.debug(f"Entidades extraidas: {unique_entities}")
    return unique_entities


# Mapeamento de prefixos de entidade para tipos Neo4j
_ENTITY_TYPE_MAPPING = {
    "artigo": "Artigo",
    "norma": "Norma",
    "tema": "Tema",
    "orgao": "Orgao",
}

# Propriedade usada para verificacao de cada tipo de entidade no Neo4j
_ENTITY_TYPE_PROPERTIES = {
    "Artigo": "numero",
    "Norma": "id_norma",
    "Tema": "nome",
    "Orgao": "nome",
}

# Lista de tipos para verificacao por forca bruta (ordem de tentativa)
_ENTITY_BRUTE_FORCE_TYPES = list(_ENTITY_TYPE_PROPERTIES.items())


def _parse_entity_parts(entity: str) -> Tuple[Optional[str], str]:
    """Parse do formato 'tipo:valor' de uma entidade.

    Returns:
        Tupla (suggested_type, value). suggested_type pode ser None.
    """
    parts = entity.split(":", 1)
    if len(parts) == 2:
        return parts[0], parts[1].strip()
    return None, parts[0].strip()


def _try_verify_by_type(driver, neo4j_type: str, value: str) -> Optional[str]:
    """Tenta verificar entidade pelo tipo Neo4j especifico."""
    prop_name = _ENTITY_TYPE_PROPERTIES.get(neo4j_type)
    if prop_name:
        return verify_entity_type(driver, neo4j_type, prop_name, value)
    return None


def _try_verify_all_types(driver, value: str) -> Optional[str]:
    """Tenta verificar entidade contra todos os tipos (forca bruta)."""
    for node_type, prop_name in _ENTITY_BRUTE_FORCE_TYPES:
        result = verify_entity_type(driver, node_type, prop_name, value)
        if result:
            return result
    return None


def identify_entity_type(driver, entity: str) -> Optional[str]:
    """
    Identifica o tipo de uma entidade no grafo Neo4J.

    Args:
        driver: Driver do Neo4J. Se None, usa apenas fallback heurístico
                baseado no prefixo da entidade (ex: "artigo:10" → "Artigo").
        entity: Entidade a identificar (formato "tipo:valor" ou apenas "valor")

    Returns:
        Tipo da entidade ou None se nao encontrada
    """
    suggested_type, value = _parse_entity_parts(entity)

    if not value:
        return None

    # Fallback heurístico: se driver é None, confia apenas no prefixo
    if driver is None:
        if suggested_type:
            return _ENTITY_TYPE_MAPPING.get(suggested_type.lower())
        return None

    # Tenta identificar pelo tipo sugerido primeiro (com verificacao no Neo4j)
    if suggested_type:
        neo4j_type = _ENTITY_TYPE_MAPPING.get(suggested_type.lower())
        if neo4j_type:
            result = _try_verify_by_type(driver, neo4j_type, value)
            if result:
                return result

    # Tenta todos os tipos (forca bruta contra Neo4j)
    return _try_verify_all_types(driver, value)


def verify_entity_type(
    driver, node_type: str, prop_name: str, value: str
) -> Optional[str]:
    """Verifica se um nó existe no grafo."""
    from src.constants import validate_neo4j_label, validate_neo4j_property

    safe_label = validate_neo4j_label(node_type)
    safe_prop = validate_neo4j_property(prop_name)

    try:
        with driver.session() as session:
            # Para Temas, usa CONTAINS (match flexivel) porque os nomes
            # no grafo sao frases completas (ex: "Museus e Colecoes"),
            # enquanto a entidade extraida e uma palavra-chave ("museu").
            if node_type == "Tema":
                query = f"""
                MATCH (n:{safe_label})
                WHERE toLower(n.{safe_prop}) CONTAINS toLower($value)
                RETURN n LIMIT 1
                """
            else:
                query = f"""
                MATCH (n:{safe_label})
                WHERE n.{safe_prop} = $value
                RETURN n LIMIT 1
                """
            result = session.run(query, value=value)
            record = result.single()
            if record:
                logger.debug(
                    f"Entidade '{prop_name}={value}' encontrada como {node_type}"
                )
                return node_type
    except Exception as e:
        logger.debug(f"Erro ao verificar entidade {node_type}: {e}")

    return None


def fulltext_search_normas(
    driver, terms: List[str], limit: int = 10
) -> Optional[List[Dict[str, Any]]]:
    """
    Busca full-text nas normas usando os termos extraídos.

    Contrato (spec turn-evidence): devolve ``None`` quando a execução
    falha (marcador distinto de busca concluída vazia) e loga a exceção;
    devolve ``[]`` apenas quando a busca conclui sem itens.

    Args:
        driver: Driver do Neo4j
        terms: Lista de termos para buscar
        limit: Número máximo de resultados

    Returns:
        Lista de dicts com 'id_norma', 'ementa', 'full_text', 'score',
        ou ``None`` em caso de falha.
    """
    if not terms:
        return []

    # Concatena termos para query full-text
    # Termos com espaco (bigramas) sao envolvidos em aspas para busca como frase
    # Ex: ["licenca premio", "direito"] → "\"licenca premio\" direito"
    query_parts = [f'"{t}"' if " " in t else t for t in terms]
    query_text = " ".join(query_parts)

    try:
        with driver.session() as session:
            result = session.run(
                """
                CALL db.index.fulltext.queryNodes('norma_ementa_fulltext', $q, {limit: $limit})
                YIELD node, score
                RETURN node.id_norma AS id_norma,
                       node.ementa AS ementa,
                       node.full_text AS full_text,
                       node.tipo AS tipo,
                       node.numero AS numero,
                       node.ano AS ano,
                       node.orgao AS orgao,
                       score
                ORDER BY score DESC
                """,
                q=query_text,
                limit=limit,
            )

            records = result.data()
            logger.info(
                f"Fulltext search por '{query_text}': {len(records)} resultados"
            )

            return [
                {
                    "id": r.get("id_norma", ""),
                    "texto": r.get("ementa", "") or r.get("full_text", ""),
                    "ementa": r.get("ementa", ""),
                    "full_text": r.get("full_text", ""),
                    "tipo": r.get("tipo", ""),
                    "numero": r.get("numero", ""),
                    "ano": r.get("ano", ""),
                    "orgao": r.get("orgao", ""),
                    "score": r.get("score", 0.0),
                    "source": "fulltext",
                }
                for r in records
            ]

    except Exception:
        logger.exception("Erro na busca fulltext (fonte 'fulltext' falhou)")
        return None


def fulltext_search_conceitos(
    driver, terms: List[str], limit: int = 5
) -> Optional[List[Dict[str, Any]]]:
    """
    Busca full-text em conceitos usando os termos extraídos.

    Contrato (spec turn-evidence): devolve ``None`` quando a execução
    falha (marcador distinto de busca concluída vazia) e loga a exceção;
    devolve ``[]`` apenas quando a busca conclui sem itens.

    Args:
        driver: Driver do Neo4j
        terms: Lista de termos para buscar
        limit: Número máximo de resultados

    Returns:
        Lista de dicts com 'nome', 'definicao', 'categoria', 'score',
        ou ``None`` em caso de falha.
    """
    if not terms:
        return []

    # Termos com espaco (bigramas) sao envolvidos em aspas para busca como frase
    query_parts = [f'"{t}"' if " " in t else t for t in terms]
    query_text = " ".join(query_parts)

    try:
        with driver.session() as session:
            result = session.run(
                """
                CALL db.index.fulltext.queryNodes('conceito_fulltext', $q, {limit: $limit})
                YIELD node, score
                RETURN node.nome AS nome,
                       node.definicao AS definicao,
                       node.categoria AS categoria,
                       score
                ORDER BY score DESC
                """,
                q=query_text,
                limit=limit,
            )

            records = result.data()
            logger.info(f"Conceitos fulltext: {len(records)} resultados")

            return [
                {
                    "nome": r.get("nome", ""),
                    "definicao": r.get("definicao", ""),
                    "categoria": r.get("categoria", ""),
                    "score": r.get("score", 0.0),
                    "source": "conceito",
                }
                for r in records
            ]

    except Exception:
        logger.exception("Erro na busca de conceitos (fonte 'conceito' falhou)")
        return None


def search_norms_via_themes(
    driver, terms: List[str], limit: int = 15
) -> Optional[List[Dict[str, Any]]]:
    """
    Encontra normas através de busca por Temas relacionados aos termos.

    Usa traversal no grafo: Temas que casam com os termos -> Normas relacionadas.

    Contrato (spec turn-evidence): devolve ``None`` quando a execução
    falha (marcador distinto de busca concluída vazia) e loga a exceção;
    devolve ``[]`` apenas quando a busca conclui sem itens.

    Args:
        driver: Driver do Neo4j
        terms: Lista de termos para buscar
        limit: Número máximo de normas a retornar

    Returns:
        Lista de dicts com 'id_norma', 'ementa', 'tema', 'tema_score',
        ou ``None`` em caso de falha.
    """
    if not terms:
        return []

    termo_pattern = "|".join(terms)

    try:
        with driver.session() as session:
            result = session.run(
                """
                MATCH (t:Tema)
                WHERE t.nome =~ $pattern OR t.descricao =~ $pattern
                WITH t

                // Artigo -> Tema (lado real do fio) e dono do conteudo:
                // Chunk -[:HAS_ARTIGO]-> Artigo
                MATCH (t)<-[:DISCUTE_SOBRE]-(a:Artigo)<-[:HAS_ARTIGO]-(c:Chunk)
                WITH t, c

                // Agrupa por norma para evitar duplicatas
                MATCH (c)-[:BELONGS_TO]-(n:Norma)
                WITH t, n, count(c) AS chunk_count,
                     collect(DISTINCT c.content)[0] AS sample_content

                RETURN n.id_norma AS id_norma,
                       n.ementa AS ementa,
                       n.full_text AS full_text,
                       n.tipo AS tipo,
                       n.numero AS numero,
                       n.ano AS ano,
                       n.orgao AS orgao,
                       t.nome AS tema,
                       sample_content,
                       chunk_count AS relevance
                ORDER BY relevance DESC
                LIMIT $limit
                """,
                pattern=f"(?i)({termo_pattern})",
                limit=limit,
            )

            records = result.data()
            logger.info(f"Tema search: {len(records)} normas encontradas")

            return [
                {
                    "id": r.get("id_norma", ""),
                    "texto": r.get("ementa", "") or r.get("sample_content", ""),
                    "ementa": r.get("ementa", ""),
                    "full_text": r.get("full_text", ""),
                    "tipo": r.get("tipo", ""),
                    "numero": r.get("numero", ""),
                    "ano": r.get("ano", ""),
                    "orgao": r.get("orgao", ""),
                    "tema": r.get("tema", ""),
                    "score": float(r.get("relevance", 0)),
                    "source": "tema",
                }
                for r in records
            ]

    except Exception:
        logger.exception("Erro na busca por temas (fonte 'tema' falhou)")
        return None


def search_by_keywords(
    driver, terms: List[str], limit: int = 10
) -> Optional[List[Dict[str, Any]]]:
    """
    Busca normas através do índice full-text de Keywords.

    Diferente de fulltext_search_normas que busca no índice de normas,
    esta função busca no índice keyword_fulltext para encontrar termos
    relacionados e depois navega para as normas associadas.

    Contrato (spec turn-evidence): devolve ``None`` quando a execução
    falha (marcador distinto de busca concluída vazia) e loga a exceção;
    devolve ``[]`` apenas quando a busca conclui sem itens.

    Args:
        driver: Driver do Neo4j
        terms: Lista de termos para buscar
        limit: Número máximo de resultados

    Returns:
        Lista de dicts com 'id_norma', 'ementa', 'keyword', 'score',
        ou ``None`` em caso de falha.
    """
    if not terms:
        return []

    try:
        with driver.session() as session:
            # 1. Busca keywords relacionadas no índice keyword_fulltext
            # Termos com espaco (bigramas) sao envolvidos em aspas para busca como frase
            query_parts = [f'"{t}"' if " " in t else t for t in terms]
            query_text = " ".join(query_parts)
            kw_result = session.run(
                """
                CALL db.index.fulltext.queryNodes('keyword_fulltext', $q, {limit: $limit})
                YIELD node AS kw, score
                RETURN kw.termo AS keyword, score
                ORDER BY score DESC
                LIMIT $limit
                """,
                q=query_text,
                limit=limit,
            )
            kw_records = kw_result.data()
            found_keywords = [
                r.get("keyword", "") for r in kw_records if r.get("keyword")
            ]

            if not found_keywords:
                return []

            # 2. Usa as keywords encontradas para busca fulltext em normas
            #    (evita CONTAINS que faria scan sequencial em 807K chunks)
            expanded_query = " ".join(terms + found_keywords[:5])
            result = session.run(
                """
                CALL db.index.fulltext.queryNodes('norma_ementa_fulltext', $q, {limit: $limit})
                YIELD node, score
                RETURN node.id_norma AS id_norma,
                       node.ementa AS ementa,
                       node.full_text AS full_text,
                       node.tipo AS tipo,
                       node.numero AS numero,
                       node.ano AS ano,
                       node.orgao AS orgao,
                       score
                ORDER BY score DESC
                """,
                q=expanded_query,
                limit=limit,
            )

            records = result.data()
            logger.info(
                f"Keyword search (via fulltext): {len(records)} resultados, "
                f"keywords encontradas: {found_keywords[:5]}"
            )

            return [
                {
                    "id": r.get("id_norma", ""),
                    "texto": r.get("ementa", "") or r.get("full_text", ""),
                    "ementa": r.get("ementa", ""),
                    "full_text": r.get("full_text", ""),
                    "tipo": r.get("tipo", ""),
                    "numero": r.get("numero", ""),
                    "ano": r.get("ano", ""),
                    "orgao": r.get("orgao", ""),
                    "keywords": found_keywords,
                    "score": float(r.get("score", 0)),
                    "source": "keyword",
                }
                for r in records
            ]

    except Exception:
        logger.exception("Erro na busca por keywords (fonte 'keyword' falhou)")
        return None


# =============================================================================
# COMBINAÇÃO DE RESULTADOS
# =============================================================================


def combine_semantic_results(
    fulltext_results: List[Dict],
    theme_results: List[Dict],
    keyword_results: List[Dict],
    top_k: int = 10,
) -> List[Dict]:
    """
    Combina resultados de múltiplas fontes semânticas.

    Args:
        fulltext_results: Resultados de busca fulltext em normas
        theme_results: Resultados de busca por temas
        keyword_results: Resultados de busca por keywords
        top_k: Número máximo de resultados combinados

    Returns:
        Lista ordenada de resultados únicos combinados por id_norma
    """
    # Deduplica por id_norma, mantendo o de maior score
    seen: Dict[str, Dict] = {}

    for result_list in [fulltext_results, theme_results, keyword_results]:
        for r in result_list:
            norm_id = r.get("id") or r.get("id_norma")
            if not norm_id:
                continue

            if norm_id not in seen or r.get("score", 0) > seen[norm_id].get("score", 0):
                seen[norm_id] = r

    # Ordena por score descendente
    combined = sorted(seen.values(), key=lambda x: x.get("score", 0), reverse=True)

    logger.info(
        f"Combinados {len(seen)} normas únicas de {len(fulltext_results) + len(theme_results) + len(keyword_results)} resultados"
    )

    return combined[:top_k]


# =============================================================================
# FUNÇÃO PRINCIPAL DE FALLBACK
# =============================================================================


def _ensure_chunk_fulltext_index(driver):
    """
    Garante que o índice fulltext em Chunks exista com analyzer português.

    O índice usa analyzer 'portuguese' do Lucene para melhor tokenização
    e stemming da língua portuguesa (ex: licença, licenciamento, etc.).
    """
    try:
        with driver.session() as session:
            # Verifica se o índice já existe e seu analyzer
            result = list(
                session.run("SHOW INDEXES WHERE name = 'chunk_content_fulltext'")
            )
            if result:
                idx = result[0]
                # Se o analyzer não for português (ou não tiver config), recria
                config = idx.get("options", {}) or {}
                analyzer = config.get("fulltext.analyzer", "")
                if analyzer and analyzer != "portuguese":
                    logger.info(
                        f"Índice chunk_content_fulltext existe com analyzer "
                        f"'{analyzer}', recriando para 'portuguese'..."
                    )
                    session.run("DROP INDEX chunk_content_fulltext IF EXISTS")
                    result = []  # Força recriação abaixo

            if not result:
                logger.info(
                    "Criando índice fulltext em Chunks (analyzer: portuguese)..."
                )
                session.run(
                    "CREATE FULLTEXT INDEX chunk_content_fulltext IF NOT EXISTS "
                    "FOR (n:Chunk) ON EACH [n.content] "
                    "OPTIONS {indexConfig: {"
                    "  `fulltext.analyzer`: 'portuguese'"
                    "}}"
                )
                logger.info(
                    "Índice chunk_content_fulltext criado/recriado com analyzer "
                    "'portuguese' (população assíncrona em andamento)"
                )
    except Exception as e:
        logger.warning(
            f"Não foi possível criar/verificar índice fulltext em Chunks: {e}"
        )


def search_chunks_fulltext(
    driver,
    terms: List[str],
    limit: int = 10,
) -> Optional[List[Dict[str, Any]]]:
    """
    Busca chunks pelo índice fulltext.

    Contrato (spec turn-evidence): devolve ``None`` quando a execução
    falha (marcador distinto de busca concluída vazia) e loga a exceção;
    devolve ``[]`` apenas quando a busca conclui sem itens.

    Args:
        driver: Driver do Neo4j
        terms: Lista de termos para buscar
        limit: Número máximo de resultados

    Returns:
        Lista de dicts com 'id', 'texto', 'score', 'norma_id',
        ou ``None`` em caso de falha.
    """
    if not terms:
        return []

    # Termos com espaco (bigramas) sao envolvidos em aspas para busca como frase
    query_parts = [f'"{t}"' if " " in t else t for t in terms]
    query_text = " ".join(query_parts)

    try:
        with driver.session() as session:
            result = session.run(
                """
                CALL db.index.fulltext.queryNodes(
                    'chunk_content_fulltext', $q, {limit: $limit}
                )
                YIELD node, score
                RETURN node.id AS id,
                       node.norma_id AS norma_id,
                       node.content AS content,
                       score
                ORDER BY score DESC
                """,
                q=query_text,
                limit=limit,
            )

            records = result.data()
            logger.info(
                f"Chunk fulltext search por '{query_text}': {len(records)} resultados"
            )

            return [
                {
                    "id": r.get("id", ""),
                    "texto": r.get("content", ""),
                    "norma_id": r.get("norma_id", ""),
                    "score": r.get("score", 0.0),
                    "source": "chunk",
                }
                for r in records
            ]
    except Exception:
        logger.exception("Erro na busca fulltext em chunks (fonte 'chunk' falhou)")
        return None


_FONTES_NORMATIVAS = frozenset({"fulltext", "tema", "keyword"})


def _norma_id_do_resultado(r: Dict[str, Any]) -> str:
    """Identificador normativo de um resultado do ``semantic_fallback``.

    ``fulltext_search_normas``, ``search_norms_via_themes`` e
    ``search_by_keywords`` entregam o ``id_norma`` apenas em ``id``.
    ``id`` so e aceito quando o resultado veio de uma dessas fontes
    normativas; em chunks e reranking ``id`` identifica o chunk, nunca a
    norma, e fica descartado.
    """
    direto = r.get("norma_id") or r.get("id_norma") or ""
    if direto:
        return str(direto)
    if r.get("source") in _FONTES_NORMATIVAS:
        return str(r.get("id") or "")
    return ""


def _semantic_norma_chunk(
    r: Dict[str, Any], matched_terms: List[str]
) -> Dict[str, Any]:
    """Converte resultado normativo do semantic_fallback em chunk de reranking.

    Preserva tipo, número e identificador normativo para que o rótulo do
    painel de contexto identifique a norma sem recorrer ao método de
    recuperação. ``id`` continua sendo o identificador do reranking; o
    identificador normativo vem de ``norma_id``/``id_norma`` ou, nas buscas
    normativas, de ``id``.
    """
    return {
        "id": r.get("id", r.get("id_norma", "")),
        "texto": r.get("texto", r.get("ementa", "")),
        "ementa": r.get("ementa", ""),
        "full_text": r.get("full_text", ""),
        "source": r.get("source", "semantic_fallback"),
        "graph_score": min(r.get("score", 0) / 20.0, 1.0)
        if r.get("score")
        else 0.3,
        "matched_terms": matched_terms,
        "tema": r.get("tema", None),
        "keywords": r.get("keywords", []),
        "norma_tipo": r.get("norma_tipo") or r.get("tipo") or "",
        "norma_numero": r.get("norma_numero") or r.get("numero") or "",
        "norma_id": _norma_id_do_resultado(r),
    }


def _consome_future(
    future, fonte: str, metadata: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Consome o future de um adapter registrando ``ok``/``vazio``/``falhou``.

    Contrato (spec turn-evidence): os adapters já devolvem ``None``
    quando falham (captura e log feitos dentro do próprio adapter). Esta
    captura por future é defesa para exceção não prevista e afeta SOMENTE
    este slot do par fonte -> resultado: uma fonte fora do ar não pode
    derrubar as demais nem a consulta inteira (os futures rodam no mesmo
    ``ThreadPoolExecutor``).

    Args:
        future: Future retornado pelo ``executor.submit``.
        fonte: Rotulo da fonte (``fulltext``, ``tema``, ``keyword``).
        metadata: Metadados do fallback (mutado no lugar).

    Returns:
        Lista de itens da fonte (``[]`` quando a fonte falhou).
    """
    try:
        itens = future.result()
    except Exception:
        logger.exception("semantic_fallback: exceção não prevista na fonte '%s'", fonte)
        itens = None
    return registra_resultado_fonte(metadata, fonte, itens)


def semantic_fallback(
    driver,
    query_text: str,
    semantic_terms: List[str],
    top_k: int = DEFAULT_TOP_K,
    keywords: List[str] | None = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Executa busca semântica fallback quando nenhuma entidade é encontrada.

    Este método é chamado quando extract_entities() retorna lista vazia.

    1. Full-text search nos índices de norma (norma_ementa_fulltext)
    2. Busca por Temas relacionados (DISCUTE_SOBRE)
    3. Busca por Keywords (keyword_fulltext)
    4. Busca em Chunks via fulltext (chunk_content_fulltext)
    5. Combina e retorna resultados ordenados por relevância

    Cada fonte é consumida isoladamente: a falha de uma delas vira
    ``resultado_por_fonte[fonte] = falhou`` e as demais continuam sendo
    usadas (spec turn-evidence).

    Args:
        driver: Driver do Neo4j
        query_text: Texto original da consulta (apenas para logging)
        semantic_terms: Termos extraídos da query
        top_k: Número de resultados a retornar

    Returns:
        Tuple de (lista de resultados, metadados)
    """
    logger.info(
        f"Executando semantic_fallback para query: '{query_text[:50]}...' "
        f"com termos: {semantic_terms}"
    )

    metadata = {
        "fallback": True,
        "query": query_text,
        "terms": semantic_terms,
        "sources": {
            "fulltext": 0,
            "tema": 0,
            "keyword": 0,
            "chunk": 0,
        },
        # Par fonte -> ok|vazio|falhou (registro autoritativo de cobertura;
        # "sources" acima e apenas contagem de itens).
        "resultado_por_fonte": {},
    }

    # Se nao ha termos e nao ha keywords, retorna vazio
    if not semantic_terms and not keywords:
        logger.warning("semantic_fallback: sem termos para buscar")
        return [], metadata

    # Mescla keywords do LLM (quando disponiveis) com termos semanticos.
    # Keywords do LLM sao mais significativas (ex: "comite", "colecoes", "museus"),
    # entao sao priorizadas nos best_terms para fulltext search.
    if keywords:
        logger.info(f"semantic_fallback: usando keywords do LLM: {keywords}")
        # Adiciona keywords ao inicio dos termos para busca (prioridade maxima)
        enriched_terms = list(keywords) + [
            t for t in semantic_terms if t not in keywords
        ]
    else:
        enriched_terms = list(semantic_terms)

    # 1. Full-text search em normas (prioriza bigramas sobre unigramas)
    #    Bigramas sao mais especificos (ex: "licenca premio") e evitam
    #    matches genericos como "direito" (curso de direito) ou "premio" (premio jabuti).
    #    Separa bigramas (com espaco) de unigramas e pega ate 5 termos,
    #    com preferencia para bigramas e keywords do LLM.
    unigrams = [t for t in enriched_terms if " " not in t]
    bigrams = [t for t in enriched_terms if " " in t]
    # Prioridade: bigramas primeiro, completa com unigramas ate 5 termos
    best_terms = (bigrams + unigrams)[:5]
    logger.info(
        f"semantic_fallback: best_terms={best_terms} "
        f"(bigrams={bigrams}, unigrams={unigrams[:5]})"
    )

    # Executa as 3 queries principais em paralelo (fulltext, themes, keywords)
    # A query de chunks (_ensure_chunk_fulltext_index + search) executa após
    # pois depende de verificação de índice.
    with ThreadPoolExecutor(max_workers=3) as executor:
        f1 = executor.submit(fulltext_search_normas, driver, best_terms, top_k * 2)
        f2 = executor.submit(search_norms_via_themes, driver, enriched_terms, top_k * 2)
        f3 = executor.submit(search_by_keywords, driver, enriched_terms, top_k * 2)

        fulltext_results = _consome_future(f1, "fulltext", metadata)
        theme_results = _consome_future(f2, "tema", metadata)
        keyword_results = _consome_future(f3, "keyword", metadata)

    # 4. Garante índice fulltext em chunks e busca chunks (executa após as 3 acima)
    _ensure_chunk_fulltext_index(driver)
    chunk_results = registra_resultado_fonte(
        metadata,
        "chunk",
        search_chunks_fulltext(driver, enriched_terms, limit=top_k * 2),
    )

    # 5. Combina resultados (normas + chunks)
    #    Usa top_k * 4 para garantir que haja competição entre normas e chunks.
    #    Após adicionar chunks (boostados), o sort final Decide os top_k.
    combined = combine_semantic_results(
        fulltext_results, theme_results, keyword_results, top_k=top_k * 4
    )

    # 6. Converte para formato esperado pelo reranking
    chunks = []
    for r in combined:
        chunks.append(_semantic_norma_chunk(r, enriched_terms))

    # 7. Adiciona chunks encontrados diretamente (com score normalizado)
    #    que não estejam já duplicados.
    #    Como os chunks contêm texto completo dos artigos, eles recebem
    #    um boost maior para garantir que apareçam nos resultados.
    seen_ids = {c.get("id", "") for c in chunks if c.get("id", "")}
    for r in chunk_results:
        chunk_id = r.get("id", "")
        if chunk_id not in seen_ids:
            raw_score = r.get("score", 0) or 0
            # Boost maior para chunks: contêm texto completo dos artigos
            boost = 1.5
            normalized = min(raw_score / 20.0 * boost, 1.0) if raw_score else 0.5
            chunks.append(
                {
                    "id": chunk_id,
                    "texto": r.get("texto", ""),
                    "source": "chunk",
                    "graph_score": normalized,
                    "matched_terms": enriched_terms,
                    "norma_id": r.get("norma_id", ""),
                }
            )
            seen_ids.add(chunk_id)

    # 8. Ordena por score descendente e limita a top_k
    chunks.sort(key=lambda x: x.get("graph_score", 0), reverse=True)
    chunks = chunks[:top_k]

    metadata["total_chunks"] = len(chunks)

    logger.info(f"semantic_fallback retornou {len(chunks)} chunks")

    return chunks, metadata
