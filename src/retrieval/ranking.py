"""
Reranking hibrido: normalizacao, score de grafo e combinacao ponderada.
"""

import hashlib
from types import MappingProxyType
from typing import Any, Dict, List, Mapping

from src.constants import RELATION_WEIGHTS

from .constants import DEFAULT_ALPHA, DEFAULT_BETA, DEFAULT_TOP_K

NORMA_TIPO_BOOST: Mapping[str, float] = MappingProxyType(
    {
        "Lei": 1.3,
        "Lei Complementar": 1.35,
        "Decreto": 1.15,
        "Decreto Lei": 1.15,
        "Portaria": 1.0,
        "Resolução": 1.0,
        "Deliberação": 1.0,
        "Resolução UNESP": 1.0,
        "Portaria UNESP": 1.0,
    }
)


def normalize_min_max(
    scores: Dict[str, float],
    min_ref: float = 0.0,
    max_ref: float = 1.0,
) -> Dict[str, float]:
    """
    Normaliza scores usando Min-Max scaling para [0, 1].

    Usa min_ref e max_ref como referencia absoluta para evitar inflar
    scores quando todos os resultados sao de baixa qualidade.
    Por exemplo, se todos os scores estao entre 0.55 e 0.60,
    usar min=0 e max=1 mantem os scores baixos, em vez de
    espalha-los artificialmente para [0, 1].

    Args:
        scores: Dict de {id: score}
        min_ref: Valor minimo de referencia (default: 0.0)
        max_ref: Valor maximo de referencia (default: 1.0)

    Returns:
        Dict de {id: normalized_score}
    """
    if not scores:
        return {}

    values = list(scores.values())
    data_min, data_max = min(values), max(values)

    effective_min = min(data_min, min_ref)
    effective_max = max(data_max, max_ref)
    range_val = effective_max - effective_min if effective_max != effective_min else 1.0

    normalized = {}
    for key, score in scores.items():
        normalized[key] = (score - effective_min) / range_val

    return normalized


def calculate_graph_score(node_id: str, graph_chunks: List[Dict]) -> float:
    """
    Calcula score combinado para um no baseado em todas as suas aparicoes no grafo.

    Args:
        node_id: ID do no
        graph_chunks: Lista de chunks do grafo

    Returns:
        Score normalizado [0, 1]
    """
    if not graph_chunks:
        return 0.0

    total_score = sum(
        chunk.get("graph_score", 0.0)
        for chunk in graph_chunks
        if chunk.get("id") == node_id
    )

    max_possible = sum(RELATION_WEIGHTS.values())
    return min(total_score / max_possible, 1.0) if max_possible > 0 else 0.0


def _get_norma_tipo_boost(chunk: Dict) -> float:
    """Retorna o multiplicador de autoridade para um chunk.

    Busca o tipo da norma em multiplos locais porque chunks de diferentes
    origens (vetorial, grafo, semantic_fallback) armazenam em campos diferentes:
    - Chunks vetoriais: top-level 'norma_tipo'
    - Chunks do grafo: dentro de 'metadata.norma_tipo' ou 'metadata.tipo'
    """
    tipo = (
        chunk.get("norma_tipo")
        or chunk.get("tipo")
        or chunk.get("metadata", {}).get("norma_tipo")
        or chunk.get("metadata", {}).get("tipo")
        or ""
    )
    return NORMA_TIPO_BOOST.get(tipo, 1.0)


CAMPOS_NORMATIVOS = ("norma_tipo", "norma_numero", "norma_id")

# Fontes cujo ``id`` identifica um chunk (nunca uma norma). Usado para
# gravar o ``chunk_id`` explicito ANTES de o ranking trocar a fonte
# (ex.: fallback semantico em chunks vira ``source="graph"``).
FONTES_COM_IDENTIDADE_DE_CHUNK = frozenset({"vector", "both", "chunk"})

# Aliases por campo: primeiro os campos planos, depois os de ``metadata``
# (chunks do grafo carregam id_norma/tipo/numero la dentro).
_ALIASES_NORMATIVOS: Dict[str, tuple] = {
    "norma_tipo": (("norma_tipo", "tipo"), ("norma_tipo", "tipo")),
    "norma_numero": (("norma_numero", "numero"), ("norma_numero", "numero")),
    "norma_id": (("norma_id",), ("id_norma", "norma_id")),
}


def valor_normativo(chunk: Dict, campo: str) -> Any:
    """Resolve um campo normativo no chunk plano ou nos aliases de metadata.

    O ``id`` do chunk nunca e lido aqui: ele e ambiguo (chunk, norma ou id
    de reranking conforme o caminho) e nao pode virar identificacao normativa.

    Args:
        chunk: Dict do resultado (caminho vetorial, grafo ou fallback).
        campo: Um de ``CAMPOS_NORMATIVOS``.

    Returns:
        O valor encontrado ou ``""`` quando ausente.
    """
    planos, metadados = _ALIASES_NORMATIVOS[campo]
    for chave in planos:
        valor = chunk.get(chave)
        if valor:
            return valor
    metadata = chunk.get("metadata")
    if isinstance(metadata, dict):
        for chave in metadados:
            valor = metadata.get(chave)
            if valor:
                return valor
    return ""


def preserva_campos_normativos(vencedor: Dict, perdedor: Dict) -> None:
    """Preenche no vencedor campos normativos vazios com os do perdedor.

    A substituicao por maior score nao muda: o vencedor continua sendo o
    candidato com maior score. Apenas metadados normativos ausentes no
    vencedor sao copiados do perdedor, para nao descartar identificacao
    normativa disponivel. Campos ja preenchidos nunca sao sobrescritos.

    Le tanto os campos planos quanto os aliases de ``metadata`` (chunks do
    grafo real guardam ``id_norma``/``tipo``/``numero`` la dentro) e grava
    sempre no campo plano do vencedor, e e consumido pela fronteira da
    evidencia. Score e escolha do vencedor nao sao alterados.

    Args:
        vencedor: Chunk que permanece na lista final.
        perdedor: Chunk descartado pela deduplicacao.
    """
    for campo in CAMPOS_NORMATIVOS:
        if valor_normativo(vencedor, campo):
            continue
        valor = valor_normativo(perdedor, campo)
        if valor:
            vencedor[campo] = valor


def preserva_chunk_id(item: Dict, fonte_original: Any) -> None:
    """Grava ``chunk_id`` explicito antes de a fonte ser sobrescrita.

    O ranking reclassifica a fonte (o fallback semantico em chunks, por
    exemplo, sai como ``source="chunk"`` e entra como ``source="graph"``).
    Sem esta gravação a fronteira da evidencia perde a identidade de chunk.
    A identidade so e gravada quando a fonte de origem identifica um chunk
    e o item tem ``id``; nada muda para fontes normativas.

    Args:
        item: Dict do resultado (mutado no lugar).
        fonte_original: ``source`` do item antes da troca.
    """
    if item.get("chunk_id") or not item.get("id"):
        return
    if fonte_original in FONTES_COM_IDENTIDADE_DE_CHUNK:
        item["chunk_id"] = str(item["id"])


def _text_key(chunk: Dict) -> str:
    """Extrai chave de texto normalizada para deduplicacao por conteudo.

    Usa 'texto' como campo principal (usado em todos os chunks do sistema),
    com fallback para 'ementa' e 'content'. Remove espacos extras para
    evitar que diferenças triviais de formatacao impeçam a deduplicacao.
    """
    texto = (
        chunk.get("texto")
        or chunk.get("text")
        or chunk.get("ementa")
        or chunk.get("content")
        or ""
    )
    # Normaliza: strip e colapsa whitespace multiplo em espaco unico
    normalized = " ".join(texto.strip().split())
    return hashlib.md5(normalized.encode("utf-8")).hexdigest()


def deduplicate_by_content(
    chunks: List[Dict],
    top_k: int = DEFAULT_TOP_K,
) -> List[Dict]:
    """
    Remove chunks com conteudo textual duplicado, mantendo o de maior score.

    Chunks com o mesmo texto (hash MD5) sao considerados duplicados.
    O item com maior hybrid_score (ou graph_score como fallback) é mantido.
    Campos normativos vazios do vencedor sao preenchidos com os valores do
    perdedor (`preserva_campos_normativos`), sem trocar o vencedor.

    Esta deduplicacao complementa a deduplicacao por ID feita em rerank_hybrid,
    cobrindo casos onde normas/chunks diferentes possuem texto identico
    (ex: mesma ementa replicada, chunks com mesmo conteudo em normas diferentes).

    Args:
        chunks: Lista de chunks ja ranqueados (ordenados por score)
        top_k: Numero maximo de resultados apos deduplicacao

    Returns:
        Lista de chunks unicos por conteudo, ate top_k itens
    """
    if not chunks:
        return []

    seen_hashes: Dict[str, Dict] = {}
    unique: List[Dict] = []

    for chunk in chunks:
        content_hash = _text_key(chunk)
        if not content_hash:
            # Sem conteudo textual, mantem o chunk (nao da pra deduplicar)
            unique.append(chunk)
            continue

        existing = seen_hashes.get(content_hash)
        if existing is None:
            seen_hashes[content_hash] = chunk
            unique.append(chunk)
        else:
            # Mantem o de maior score
            curr_score = chunk.get("hybrid_score", chunk.get("graph_score", 0.0))
            exist_score = existing.get("hybrid_score", existing.get("graph_score", 0.0))
            if curr_score > exist_score:
                # Substitui no seen_hashes e em unique
                preserva_campos_normativos(chunk, existing)
                seen_hashes[content_hash] = chunk
                try:
                    idx = unique.index(existing)
                    unique[idx] = chunk
                except ValueError:
                    unique.append(chunk)
            else:
                preserva_campos_normativos(existing, chunk)

    return unique[:top_k]


def _compute_effective_weights(
    vector_scores: Dict[str, float],
    graph_avg_scores: Dict[str, float],
    alpha: float,
    beta: float,
) -> tuple[float, float]:
    """Ajusta pesos alpha/beta quando apenas uma fonte tem resultados.

    Sem este ajuste, resultados so do grafo tem o score multiplicado
    por beta=0.4, caindo abaixo do limiar de relevancia mesmo quando
    sao altamente relevantes (ex: 0.85 * 0.4 = 0.34).
    """
    has_vector = len(vector_scores) > 0
    has_graph = len(graph_avg_scores) > 0
    effective_alpha = alpha if has_vector else 0.0
    effective_beta = beta if has_graph else 0.0

    if has_vector and not has_graph:
        effective_alpha = 1.0
    elif has_graph and not has_vector:
        effective_beta = 1.0

    return effective_alpha, effective_beta


def _merge_chunks(
    vector_chunks: List[Dict],
    graph_chunks: List[Dict],
    v_normalized: Dict[str, float],
    g_normalized: Dict[str, float],
) -> Dict[str, Dict]:
    """Combina chunks vetoriais e do grafo em um dict unico, deduplicando por ID.

    Chunks sem a chave 'id' sao ignorados em silencio, refletindo a politica
    ja aplicada ao construir `vector_scores` e `graph_scores` no caller.
    """
    combined: Dict[str, Dict] = {}

    for chunk in vector_chunks:
        chunk_id = chunk.get("id", "")
        if not chunk_id:
            continue
        combined[chunk_id] = {
            "item": chunk,
            "vector_score": v_normalized.get(chunk_id, 0.0),
            "graph_score": g_normalized.get(chunk_id, 0.0),
            "source": "vector",
        }

    for chunk in graph_chunks:
        chunk_id = chunk.get("id", "")
        if not chunk_id:
            continue
        if chunk_id in combined:
            combined[chunk_id]["graph_score"] = max(
                combined[chunk_id]["graph_score"], g_normalized.get(chunk_id, 0.0)
            )
            combined[chunk_id]["source"] = "both"
        else:
            combined[chunk_id] = {
                "item": chunk,
                "vector_score": v_normalized.get(chunk_id, 0.0),
                "graph_score": g_normalized.get(chunk_id, 0.0),
                "source": "graph",
            }

    return combined


def _apply_hybrid_scores(
    combined: Dict[str, Dict],
    effective_alpha: float,
    effective_beta: float,
) -> None:
    """Calcula score hibrido e aplica boost de autoridade da norma em cada chunk.

    Mutates `combined` in place, adicionando a chave 'hybrid_score' em cada entry.
    """
    for data in combined.values():
        base_score = (
            effective_alpha * data["vector_score"]
            + effective_beta * data["graph_score"]
        )
        authority_boost = _get_norma_tipo_boost(data["item"])
        data["hybrid_score"] = base_score * authority_boost


def rerank_hybrid(
    vector_chunks: List[Dict],
    graph_chunks: List[Dict],
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    top_k: int = DEFAULT_TOP_K,
) -> List[Dict]:
    """
    Combina e reranking resultados vetoriais e do grafo.

    Args:
        vector_chunks: Lista de dicts com 'id', 'score', 'texto'
        graph_chunks: Lista de dicts com 'id', 'graph_score', 'texto'
        alpha: Peso vetorial (padrao: 0.6)
        beta: Peso grafo (padrao: 0.4)
        top_k: Numero final de resultados

    Returns:
        Lista de dicts ordenados por score hibrido, deduplicados por conteudo
    """
    # Constroi dicts de scores. Chunks sem 'id' ou sem 'score' sao ignorados
    # em silencio (politica consistente com a do grafo abaixo).
    vector_scores = {
        chunk["id"]: chunk["score"]
        for chunk in vector_chunks
        if chunk.get("id") and "score" in chunk
    }
    graph_scores = {}

    for chunk in graph_chunks:
        chunk_id = chunk.get("id", "")
        if chunk_id:
            if chunk_id not in graph_scores:
                graph_scores[chunk_id] = []
            graph_scores[chunk_id].append(chunk.get("graph_score", 0.0))

    # Calcula score medio do grafo por chunk
    graph_avg_scores = {}
    for chunk_id, scores in graph_scores.items():
        graph_avg_scores[chunk_id] = sum(scores) / len(scores)

    # Normaliza ambos os sets de scores
    # Usa referencias absolutas para nao inflar scores baixos:
    # - Vetor: min_ref=0.5 (abaixo disso e considerado irrelevante)
    # - Grafo: min_ref=0.0, max_ref=1.0
    v_normalized = normalize_min_max(vector_scores, min_ref=0.5, max_ref=1.0)
    g_normalized = normalize_min_max(graph_avg_scores, min_ref=0.0, max_ref=1.0)

    effective_alpha, effective_beta = _compute_effective_weights(
        vector_scores, graph_avg_scores, alpha, beta
    )

    combined = _merge_chunks(vector_chunks, graph_chunks, v_normalized, g_normalized)

    _apply_hybrid_scores(combined, effective_alpha, effective_beta)

    # Ordena por score hibrido
    sorted_items = sorted(
        combined.values(), key=lambda x: x["hybrid_score"], reverse=True
    )

    # Converte para lista de dicts (formato esperado pelo pipeline)
    result = []
    for item in sorted_items:
        item_data = item["item"].copy()
        item_data["hybrid_score"] = round(item["hybrid_score"], 4)
        item_data["vector_score"] = round(item["vector_score"], 4)
        item_data["graph_score"] = round(item["graph_score"], 4)
        # A fonte combinada ("vector"/"graph"/"both") substitui a de origem;
        # a identidade de chunk da fonte original e gravada antes da troca,
        # senao a fronteira da evidencia perde o chunk_id (spec turn-evidence).
        preserva_chunk_id(item_data, item["item"].get("source"))
        item_data["source"] = item["source"]
        result.append(item_data)

    # Deduplica por conteudo textual (complementa a dedup por ID)
    # Remove chunks com texto identico que possuem IDs diferentes
    return deduplicate_by_content(result, top_k)
