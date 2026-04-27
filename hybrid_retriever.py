"""
Hybrid Retriever - GraphRAG Híbrido para Legia
Combina recuperação vetorial e por grafo (Cypher) para resultados enriquecidos.
"""

import re
import logging
import unicodedata
from typing import List, Dict, Tuple, Any, Optional

logger = logging.getLogger(__name__)

# ============================================================================
# Constantes de Configuração
# ============================================================================

# Pesos para tipos de relação no grafo
RELATION_WEIGHTS = {
    "HAS_ARTIGO": 1.0,
    "REGULAMENTA": 0.8,
    "ALTERA": 0.6,
    "REVOGA": 0.5,
    "APLICA_A": 0.7
}

# Pesos para combinação híbrida (padrão)
DEFAULT_ALPHA = 0.6  # Peso vetorial
DEFAULT_BETA = 0.4   # Peso grafo

# ============================================================================
# Extração de Entidades
# ============================================================================

def extract_entities(query: str) -> List[str]:
    """
    Extrai entidades potenciais da consulta do usuário.
    
    Usa heurísticas baseadas em padrões comuns do domínio legislativo.
    
    Args:
        query: Texto da consulta
        
    Returns:
        Lista de entidades extraídas
    """
    entities = []
    query_lower = query.lower()
    # Normaliza removendo acentos para matching de temas
    query_normalized = unicodedata.normalize('NFKD', query_lower).encode('ASCII', 'ignore').decode('utf-8')
    
    # Padrão para artigos: artigo X, art. X, parágrafo X, par. X, alínea a, inciso I, § X
    # Suporta: artigo 12, art. 12, parágrafo 3, par. 3, alínea a, inciso I, § 3
    # Também suporta plurais: artigos 10, parágrafos 3, etc.
    # Pattern 1: singular/plural com número direto - 'artigo 12', 'artigos 10', 'art. 12'
    article_pattern1 = r'\b(?:artigo|art\.?|par[àa]grafo|par\.?|alínea|alinea|inciso|§)[s]?\s*(\d+|[a-df-z]|[ivxlcdm]+)\b'
    for match in re.finditer(article_pattern1, query_lower):
        if match.group(1):
            entities.append(f"artigo:{match.group(1)}")

    # Padrão para números de normas: Lei X.Y/Z, Lei nº X.Y/Z, Decreto n. X.Y/Z
    # Suporta formatos comuns do direito brasileiro:
    # - Lei X.Y/Z
    # - Lei nº X.Y/Z
    # - Lei n. X.Y/Z
    # - Decreto nº X.Y/Z

    # Pattern principal para Lei nº X.Y/Z e similares
    norm_pattern = r'(?:lei|decreto|portaria|resolu[cç]ao|instru[cç]ao|deliberaca[o])\s+(?:n[\u00ba\u00b0]\.?\s+)?([\d]+\.[\d]+(?:\.[\d]+)?(?:/[\d]+)?)'
    for match in re.finditer(norm_pattern, query_lower):
        if match.group(1):
            # Parse 10.261/1968 or 10.261
            parts = match.group(1).split('/')
            if len(parts) == 2:
                entities.append(f"norma:{parts[0]}/{parts[1]}")
            else:
                entities.append(f"norma:{parts[0]}")

    # Pattern alternativo para Portaria XYZ/2024
    alt_norm_pattern = r'(?:portaria|resolu[cç]ao|instru[cç]ao)\s+([A-Z]{2,4}/[\d]{4})'
    for match in re.finditer(alt_norm_pattern, query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")

    # Pattern para Resolução X (número simples) ou Resolução nº X
    # Inclui 'resolução', 'resolucao', 'resoluçao', 'resolucão'
    resolvi_pattern = r'\b(?:resolu[ção]ao|resolucao|resolução|resolucão)\s+(?:n[\u00ba\u00b0]\.?\s+|número\s+)?(\d+)\b'
    for match in re.finditer(resolvi_pattern, query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")
    
    # Padrão para temas comuns
    common_themes = [
        "pos-graduacao", "graducao", "posgraduacao",
        "extensao", "estagi", "estagio", "pesquisa", "iniciativa",
        "ensino", "docencia", "diretoria", "centro",
        "licenciamento", "credenciamento", "funcionamento",
        "biblioteca", "acesso", "informacao",
        "transparencia", "acessibilidade", "inclusao",
        "sustentabilidade", "meio ambiente", "ambiental",
        "saude", "educacao", "tecnologia", "inovacao"
    ]
    
    for theme in common_themes:
        if theme in query_normalized:
            entities.append(f"tema:{theme}")
    
    # Remove duplicatas mantendo ordem
    seen = set()
    unique_entities = []
    for e in entities:
        if e not in seen:
            seen.add(e)
            unique_entities.append(e)
    
    logger.debug(f"Entidades extraídas: {unique_entities}")
    return unique_entities


def identify_entity_type(driver, entity: str) -> Optional[str]:
    """
    Identifica o tipo de uma entidade no grafo Neo4J.
    
    Args:
        driver: Driver do Neo4J
        entity: Entidade a identificar (formato "tipo:valor" ou apenas "valor")
    
    Returns:
        Tipo da entidade ou None se não encontrada
    """
    # Parse do formato "tipo:valor"
    parts = entity.split(":", 1)
    if len(parts) == 2:
        suggested_type, value = parts
        value = value.strip()
    else:
        value = parts[0].strip()
        suggested_type = None
    
    if not value:
        return None
    
    # Tenta identificar pelo tipo sugerido primeiro
    if suggested_type:
        type_mapping = {
            "artigo": "Artigo",
            "norma": "Norma",
            "tema": "Tema",
            "orgao": "Orgao"
        }
        neo4j_type = type_mapping.get(suggested_type.lower())
        
        if neo4j_type:
            if neo4j_type == "Artigo":
                return verify_entity_type(driver, "Artigo", "numero", value)
            elif neo4j_type == "Norma":
                return verify_entity_type(driver, "Norma", "id_norma", value)
            elif neo4j_type == "Tema":
                return verify_entity_type(driver, "Tema", "nome", value)
            elif neo4j_type == "Orgao":
                return verify_entity_type(driver, "Orgao", "nome", value)
    
    # Tenta todos os tipos
    types_to_try = [
        ("Artigo", "numero"),
        ("Norma", "id_norma"),
        ("Tema", "nome"),
        ("Orgao", "nome")
    ]
    
    for node_type, prop_name in types_to_try:
        result = verify_entity_type(driver, node_type, prop_name, value)
        if result:
            return result
    
    return None


def verify_entity_type(driver, node_type: str, prop_name: str, value: str) -> Optional[str]:
    """Verifica se um nó existe no grafo."""
    try:
        from neo4j import GraphDatabase
        
        with driver.session() as session:
            query = f"""
            MATCH (n:{node_type})
            WHERE n.{prop_name} = $value
            RETURN n LIMIT 1
            """
            result = session.run(query, value=value)
            record = result.single()
            if record:
                logger.debug(f"Entidade '{prop_name}={value}' encontrada como {node_type}")
                return node_type
    except Exception as e:
        logger.debug(f"Erro ao verificar entidade {node_type}: {e}")
    
    return None


# ============================================================================
# Queries Cypher
# ============================================================================

def execute_cypher_queries(driver, query_text: str, entities: List[str]) -> Dict[str, Any]:
    """
    Executa queries Cypher baseadas em entidades extraídas.
    
    Args:
        driver: Driver do Neo4J
        query_text: Texto da consulta original
        entities: Lista de entidades extraídas (normas, artigos, temas, orgaos)
    
    Returns:
        Dict com os resultados de cada query
    """
    results = {
        "article_connections": [],
        "theme_norms": [],
        "related_norms": [],
        "applying_organs": [],
        "full_paths": [],
        "expanded_graph": [],
        "entity_scores": {}
    }
    
    for entity in entities:
        entity_type = identify_entity_type(driver, entity)
        parts = entity.split(":", 1)
        value = parts[-1].strip() if len(parts) > 1 else parts[0].strip()
        
        if not value:
            continue
        
        if entity_type == "Artigo":
            results["article_connections"] = execute_cypher(
                driver,
                "MATCH (a:Artigo {numero: $artigo})-[:HAS_ARTIGO]-(n:Norma) RETURN n, a, size((a)-[*]-()) as degree",
                {"artigo": value}
            )
            results["entity_scores"][entity] = {"type": "Artigo", "score": len(results["article_connections"])}
        
        elif entity_type == "Norma":
            results["related_norms"] = execute_cypher(
                driver,
                "MATCH (n:Norma {id_norma: $norma_id}) OPTIONAL MATCH (n)-[:ALTERA|REVOGA]-(other:Norma) RETURN n, other, count(other) as related_count",
                {"norma_id": value}
            )
            results["applying_organs"] = execute_cypher(
                driver,
                "MATCH (n:Norma {id_norma: $norma_id})-[:APLICA_A]-(o:Orgao) RETURN n, o",
                {"norma_id": value}
            )
            results["entity_scores"][entity] = {"type": "Norma", "score": len(results["related_norms"]) + len(results["applying_organs"])}
        
        elif entity_type == "Tema":
            results["theme_norms"] = execute_cypher(
                driver,
                "MATCH (t:Tema)-[:REGULAMENTA]-(n:Norma) WHERE toLower(t.nome) =~ $tema_pattern RETURN n, t",
                {"tema_pattern": f".*{value}.*"}
            )
            results["entity_scores"][entity] = {"type": "Tema", "score": len(results["theme_norms"])}
        
        elif entity_type == "Orgao":
            results["expanded_graph"] = execute_cypher(
                driver,
                "MATCH (o:Orgao {nome: $orgao})-[:APLICA_A]-(n:Norma)-[*1..2]-(other) RETURN DISTINCT o, n, other",
                {"orgao": value}
            )
            results["entity_scores"][entity] = {"type": "Orgao", "score": len(results["expanded_graph"])}
    
    return results


def execute_cypher(driver, query: str, params: Dict) -> List[Dict]:
    """
    Executa uma query Cypher genérica e retorna resultados como lista de dicts.
    
    Args:
        driver: Driver do Neo4J
        query: Query Cypher
        params: Parâmetros para a query
    
    Returns:
        Lista de dicts com os resultados
    """
    try:
        from neo4j import GraphDatabase
        
        with driver.session() as session:
            result = session.run(query, **params)
            records = []
            for record in result:
                # Converte cada record para dict
                record_dict = dict(record)
                records.append(record_dict)
            return records
            
    except Exception as e:
        logger.error(f"Erro ao executar query Cypher: {e}")
        return []


# ============================================================================
# Extração de Chunks do Grafo
# ============================================================================

def extract_chunks_from_graph(graph_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extrai chunks de texto dos resultados do grafo.
    
    Args:
        graph_results: Resultados das queries Cypher
    
    Returns:
        Lista de dicts com chunk_id, texto, e score do grafo
    """
    chunks = []
    
    # Processa conexões de artigos
    for item in graph_results.get("article_connections", []):
        for key, value in item.items():
            if hasattr(value, 'keys'):
                props = dict(value)
                if 'id_norma' in props:
                    chunks.append({
                        "id": props.get("id_norma", str(hash(str(props)))),
                        "texto": props.get("full_text", props.get("text", "")),
                        "graph_score": RELATION_WEIGHTS.get("HAS_ARTIGO", 1.0),
                        "source": "graph",
                        "metadata": props
                    })
    
    # Processa normas por tema
    for item in graph_results.get("theme_norms", []):
        for key, value in item.items():
            if hasattr(value, 'keys'):
                props = dict(value)
                if 'id_norma' in props:
                    chunks.append({
                        "id": props.get("id_norma", str(hash(str(props)))),
                        "texto": props.get("full_text", props.get("text", "")),
                        "graph_score": RELATION_WEIGHTS.get("REGULAMENTA", 0.8),
                        "source": "graph",
                        "metadata": props
                    })
    
    # Processa normas relacionadas
    for item in graph_results.get("related_norms", []):
        for key, value in item.items():
            if hasattr(value, 'keys'):
                props = dict(value)
                if 'id_norma' in props:
                    chunks.append({
                        "id": props.get("id_norma", str(hash(str(props)))),
                        "texto": props.get("full_text", props.get("text", "")),
                        "graph_score": RELATION_WEIGHTS.get("ALTERA", 0.6),
                        "source": "graph",
                        "metadata": props
                    })
    
    # Processa órgãos aplicadores
    for item in graph_results.get("applying_organs", []):
        for key, value in item.items():
            if hasattr(value, 'keys'):
                props = dict(value)
                if 'id_norma' in props:
                    chunks.append({
                        "id": props.get("id_norma", str(hash(str(props)))),
                        "texto": props.get("full_text", props.get("text", "")),
                        "graph_score": RELATION_WEIGHTS.get("APLICA_A", 0.7),
                        "source": "graph",
                        "metadata": props
                    })
    
    return chunks


# ============================================================================
# Reranking Híbrido
# ============================================================================

def normalize_min_max(scores: Dict[str, float]) -> Dict[str, float]:
    """
    Normaliza scores usando Min-Max scaling para [0, 1].
    
    Args:
        scores: Dict de {id: score}
    
    Returns:
        Dict de {id: normalized_score}
    """
    if not scores:
        return {}
    
    values = list(scores.values())
    min_val, max_val = min(values), max(values)
    range_val = max_val - min_val if max_val != min_val else 1.0
    
    normalized = {}
    for key, score in scores.items():
        normalized[key] = (score - min_val) / range_val
    
    return normalized


def calculate_graph_score(node_id: str, graph_chunks: List[Dict]) -> float:
    """
    Calcula score combinado para um nó baseado em todas as suas aparições no grafo.
    
    Args:
        node_id: ID do nó
        graph_chunks: Lista de chunks do grafo
    
    Returns:
        Score normalizado [0, 1]
    """
    if not graph_chunks:
        return 0.0
    
    # Soma dos scores das relações
    total_score = sum(chunk.get("graph_score", 0.0) for chunk in graph_chunks if chunk.get("id") == node_id)
    
    # Normaliza pelo número máximo de relações possíveis
    max_possible = sum(RELATION_WEIGHTS.values())
    return min(total_score / max_possible, 1.0) if max_possible > 0 else 0.0


def rerank_hybrid(
    vector_chunks: List[Dict],
    graph_chunks: List[Dict],
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    top_k: int = 5
) -> List[Dict]:
    """
    Combina e reranking resultados vetoriais e do grafo.
    
    Args:
        vector_chunks: Lista de dicts com 'id', 'score', 'texto'
        graph_chunks: Lista de dicts com 'id', 'graph_score', 'texto'
        alpha: Peso vetorial (padrão: 0.6)
        beta: Peso grafo (padrão: 0.4)
        top_k: Número final de resultados
    
    Returns:
        Lista de dicts ordenados por score híbrido
    """
    # Constrói dicts de scores
    vector_scores = {chunk["id"]: chunk["score"] for chunk in vector_chunks if "score" in chunk}
    graph_scores = {}
    
    for chunk in graph_chunks:
        chunk_id = chunk.get("id", "")
        if chunk_id:
            if chunk_id not in graph_scores:
                graph_scores[chunk_id] = []
            graph_scores[chunk_id].append(chunk.get("graph_score", 0.0))
    
    # Calcula score médio do grafo por chunk
    graph_avg_scores = {}
    for chunk_id, scores in graph_scores.items():
        graph_avg_scores[chunk_id] = sum(scores) / len(scores)
    
    # Normaliza ambos os sets de scores
    v_normalized = normalize_min_max(vector_scores)
    g_normalized = normalize_min_max(graph_avg_scores)
    
    # Combina e deduplica
    combined = {}
    
    # Processa resultados vetoriais
    for chunk in vector_chunks:
        chunk_id = chunk["id"]
        combined[chunk_id] = {
            "item": chunk,
            "vector_score": v_normalized.get(chunk_id, 0.0),
            "graph_score": g_normalized.get(chunk_id, 0.0),
            "source": "vector"
        }
    
    # Processa resultados do grafo
    for chunk in graph_chunks:
        chunk_id = chunk.get("id", "")
        if chunk_id in combined:
            combined[chunk_id]["graph_score"] = max(
                combined[chunk_id]["graph_score"],
                g_normalized.get(chunk_id, 0.0)
            )
            combined[chunk_id]["source"] = "both"
        else:
            combined[chunk_id] = {
                "item": chunk,
                "vector_score": v_normalized.get(chunk_id, 0.0),
                "graph_score": g_normalized.get(chunk_id, 0.0),
                "source": "graph"
            }
    
    # Calcula score híbrido
    for chunk_id, data in combined.items():
        data["hybrid_score"] = alpha * data["vector_score"] + beta * data["graph_score"]
    
    # Ordena e retorna top_k
    sorted_items = sorted(combined.values(), key=lambda x: x["hybrid_score"], reverse=True)
    
    # Retorna apenas os itens (sem scores)
    result = []
    for item in sorted_items[:top_k]:
        item_data = item["item"].copy()
        item_data["hybrid_score"] = round(item["hybrid_score"], 4)
        item_data["source"] = item["source"]
        result.append(item_data)
    
    return result


# ============================================================================
# Função Principal: Hybrid Retriever
# ============================================================================

def hybrid_retrieve(
    driver,
    vector_index_name: str,
    embedder,
    query_text: str,
    top_k: int = 5,
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA
) -> Tuple[List[Dict], Dict]:
    """
    Realiza recuperação híbrida (vector + graph) para uma consulta.
    
    Args:
        driver: Driver do Neo4J
        vector_index_name: Nome do índice vetorial
        embedder: Embedder para a consulta
        query_text: Texto da consulta
        top_k: Número de resultados finais
        alpha: Peso vetorial
        beta: Peso grafo
    
    Returns:
        Tuple de (chunks_rerankados, graph_results)
    """
    logger.info(f"Hybrid retrieve: query='{query_text[:50]}...', top_k={top_k}, alpha={alpha}, beta={beta}")
    
    # 1. Extração de entidades
    entities = extract_entities(query_text)
    logger.info(f"Entidades extraídas: {entities}")
    
    # 2. Busca por grafo
    graph_results = execute_cypher_queries(driver, query_text, entities)
    graph_chunks = extract_chunks_from_graph(graph_results)
    logger.info(f"Chunks do grafo: {len(graph_chunks)}")
    
    # 3. Se não há chunks do grafo, retorna apenas vetorial
    if not graph_chunks and not entities:
        logger.warning("Nenhuma entidade encontrada, retornando apenas vetorial")
        return [], {}
    
    # 4. Reranking híbrido
    reranked = rerank_hybrid([], graph_chunks, alpha, beta, top_k)
    
    return reranked, graph_results
