#!/usr/bin/env python3
r'''
Script para criar relacionamentos semânticos avançados.

Este script cria:
1. DISCUTE_SOBRE (Artigo → Tema): Artigo menciona/discute um tema
2. MENTIONS (Norma → Conceito): Norma menciona um conceito
3. SIMILAR_TO (Chunk → Chunk): Chunks similares por embedding

Uso:
    python create_semantic_relationships_extended.py [--similarity-threshold 0.8]

Dependências:
    - neo4j>=5.0
    - sentence-transformers ou openrouter_embedder
    - python-dotenv
'''

import os
import re
import logging
import argparse
from typing import List, Dict, Set, Tuple, Optional
from dataclasses import dataclass

from dotenv import load_dotenv
from neo4j import GraphDatabase

from constants import RELATION_WEIGHTS

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Carrega variáveis de ambiente
load_dotenv()

# ============================================================================
# Configurações
# ============================================================================

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', '')

# Configurações para SIMILAR_TO
SIMILARITY_THRESHOLD = float(os.getenv('SIMILARITY_THRESHOLD', '0.8'))
MAX_SIMILAR_PAIRS = int(os.getenv('MAX_SIMILAR_PAIRS', '10000'))
EMBEDDING_BATCH_SIZE = int(os.getenv('EMBEDDING_BATCH_SIZE', '100'))

# Pesos dos relacionamentos (do constants.py)
WEIGHT_DISCUTE_SOBRE = RELATION_WEIGHTS.get('DISCUTE_SOBRE', 0.7)
WEIGHT_MENTIONS = RELATION_WEIGHTS.get('MENTIONS', 0.5)
WEIGHT_SIMILAR_TO = RELATION_WEIGHTS.get('SIMILAR_TO', 0.6)


@dataclass
class SemanticRelationshipsStats:
    '''Estatísticas da criação de relacionamentos semânticos'''
    discute_sobre_created: int = 0
    mentions_created: int = 0
    similar_to_created: int = 0
    errors: int = 0


# ============================================================================
# DISCUTE_SOBRE (Artigo → Tema)
# ============================================================================

def create_discute_sobre_relationships(driver) -> int:
    """
    Cria relacionamentos DISCUTE_SOBRE entre Artigo e Tema.
    
    Um Artigo "discute sobre" um Tema quando o texto do chunk relacionado
    ao artigo menciona o nome do tema.
    
    Returns:
        Número de relacionamentos criados
    """
    print("\n🔗 Criando relacionamentos DISCUTE_SOBRE (Artigo → Tema)...")
    
    total_created = 0
    
    with driver.session() as session:
        # Verifica relacionamentos existentes
        try:
            result = session.run('MATCH ()-[r:DISCUTE_SOBRE]->() RETURN count(r) AS count')
            existing = list(result)
            existing_count = existing[0]['count'] if existing else 0
            print(f"  ℹ️  Relacionamentos DISCUTE_SOBRE existentes: {existing_count}")
        except Exception:
            existing_count = 0
        
        # Busca todos os artigos
        artigos_query = "MATCH (a:Artigo) RETURN a.numero AS artigo_numero"
        result = session.run(artigos_query)
        artigos = [r['artigo_numero'] for r in result]
        print(f"  🔍 Processando {len(artigos)} artigos...")
        
        # Busca todos os temas
        temas_result = session.run('MATCH (t:Tema) RETURN t.nome AS nome')
        temas = [r['nome'] for r in temas_result]
        print(f"  🔍 Encontrados {len(temas)} temas")
        
        for i, artigo_numero in enumerate(artigos):
            # Busca os chunks relacionados a este artigo
            chunks_query = """
            MATCH (c:Chunk)-[:HAS_ARTIGO]->(a:Artigo)
            WHERE a.numero = $artigo_numero
            RETURN collect(c.text) AS texts
            """
            
            try:
                chunks_result = session.run(chunks_query, artigo_numero=artigo_numero)
                chunks_texts = []
                for r in chunks_result:
                    texts = r['texts']
                    if texts:
                        chunks_texts.extend([t for t in texts if t])
                
                # Combina todos os textos
                combined_text = ' '.join([t for t in chunks_texts if t])
                combined_text_lower = combined_text.lower()
                
                # Verifica quais temas aparecem no texto
                temas_encontrados = set()
                for tema in temas:
                    if tema.lower() in combined_text_lower:
                        temas_encontrados.add(tema)
                
                # Cria os relacionamentos DISCUTE_SOBRE
                for tema in temas_encontrados:
                    try:
                        rel_query = """
                        MATCH (a:Artigo {numero: $artigo_numero})
                        MATCH (t:Tema {nome: $tema})
                        MERGE (a)-[r:DISCUTE_SOBRE]->(t)
                        SET r.weight = $weight
                        """
                        session.run(rel_query, artigo_numero=artigo_numero, tema=tema, weight=WEIGHT_DISCUTE_SOBRE)
                        total_created += 1
                    except Exception as e:
                        logger.debug(f"Erro ao criar DISCUTE_SOBRE para artigo {artigo_numero}, tema {tema}: {e}")
                
                if (i + 1) % 50 == 0:
                    print(f"  ⏳ Processados {i + 1}/{len(artigos)} artigos, {total_created} relacionamentos")
                    
            except Exception as e:
                logger.debug(f"Erro ao processar artigo {artigo_numero}: {e}")
    
    print(f"  ✅ {total_created} relacionamentos DISCUTE_SOBRE criados")
    return total_created


# ============================================================================
# MENTIONS (Norma → Conceito)
# ============================================================================

def create_mentions_relationships(driver) -> int:
    """
    Cria relacionamentos MENTIONS entre Norma e Conceito.
    
    Uma Norma "mentions" um Conceito quando o texto da norma menciona
    o nome ou definição do conceito.
    
    Returns:
        Número de relacionamentos criados
    """
    print("\n📝 Criando relacionamentos MENTIONS (Norma → Conceito)...")
    
    total_created = 0
    
    with driver.session() as session:
        # Verifica relacionamentos existentes
        try:
            result = session.run('MATCH ()-[r:MENTIONS]->() RETURN count(r) AS count')
            existing = list(result)
            existing_count = existing[0]['count'] if existing else 0
            print(f"  ℹ️  Relacionamentos MENTIONS existentes: {existing_count}")
        except Exception:
            existing_count = 0
        
        # Busca todos os conceitos
        conceitos_query = "MATCH (c:Conceito) RETURN c.nome AS nome"
        result = session.run(conceitos_query)
        conceitos = [r['nome'] for r in result]
        print(f"  🔍 Encontrados {len(conceitos)} conceitos")
        
        if not conceitos:
            print("  ⚠️ Nenhum conceito encontrado. Execute create_conceitos.py primeiro.")
            return 0
        
        # Busca todas as normas
        normas_query = "MATCH (n:Norma) RETURN n.id AS norma_id, n.titulo AS titulo"
        result = session.run(normas_query)
        normas = [(r['norma_id'], r['titulo']) for r in result]
        print(f"  🔍 Processando {len(normas)} normas...")
        
        for i, (norma_id, titulo) in enumerate(normas):
            # Busca os chunks relacionados a esta norma
            chunks_query = """
            MATCH (n:Norma {id: $norma_id})
            OPTIONAL MATCH (n)-[:GENERATES]->(c:Chunk)
            WITH n, collect(c.text) AS texts
            RETURN texts
            """
            
            try:
                chunks_result = session.run(chunks_query, norma_id=norma_id)
                chunks_texts = []
                for r in chunks_result:
                    texts = r['texts']
                    if texts:
                        chunks_texts.extend([t for t in texts if t])
                
                # Combina título + textos
                combined_text = (titulo or '') + ' ' + ' '.join([t for t in chunks_texts if t])
                combined_text_lower = combined_text.lower()
                
                # Verifica quais conceitos aparecem no texto
                conceitos_encontrados = set()
                for conceito in conceitos:
                    if conceito.lower() in combined_text_lower:
                        conceitos_encontrados.add(conceito)
                
                # Cria os relacionamentos MENTIONS
                for conceito in conceitos_encontrados:
                    try:
                        rel_query = """
                        MATCH (n:Norma {id: $norma_id})
                        MATCH (c:Conceito {nome: $conceito})
                        MERGE (n)-[r:MENTIONS]->(c)
                        SET r.weight = $weight
                        """
                        session.run(rel_query, norma_id=norma_id, conceito=conceito, weight=WEIGHT_MENTIONS)
                        total_created += 1
                    except Exception as e:
                        logger.debug(f"Erro ao criar MENTIONS para norma {norma_id}, conceito {conceito}: {e}")
                
                if (i + 1) % 50 == 0:
                    print(f"  ⏳ Processadas {i + 1}/{len(normas)} normas, {total_created} relacionamentos")
                    
            except Exception as e:
                logger.debug(f"Erro ao processar norma {norma_id}: {e}")
    
    print(f"  ✅ {total_created} relacionamentos MENTIONS criados")
    return total_created


# ============================================================================
# SIMILAR_TO (Chunk → Chunk)
# ============================================================================

def create_similar_to_relationships(driver, embedder=None, threshold: float = 0.8) -> int:
    """
    Cria relacionamentos SIMILAR_TO entre chunks similares via embedding.
    
    Usa o embedder fornecido para calcular similaridade de cosseno entre
    os textos dos chunks. Apenas relacionamentos com similaridade >= threshold
    são criados.
    
    Args:
        driver: Driver do Neo4j
        embedder: Instância de embedder (OpenRouter ou SentenceTransformer)
        threshold: Limiar mínimo de similaridade (0.0 a 1.0)
        
    Returns:
        Número de relacionamentos criados
    """
    print(f"\n🔄 Criando relacionamentos SIMILAR_TO (Chunk → Chunk)...")
    print(f"  📊 Threshold de similaridade: {threshold}")
    
    total_created = 0
    
    # Se não há embedder, tenta usar sentence_transformers
    if embedder is None:
        try:
            from sentence_transformers_embedder import SentenceTransformerEmbedder  # type: ignore[import]
            SENTENCE_TRANSFORMERS_AVAILABLE = True
        except ImportError:
            SENTENCE_TRANSFORMERS_AVAILABLE = False
        
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            print("  ⚠️ sentence-transformers não disponível")
            print("  ⚠️ Para criar SIMILAR_TO, instale: pip install sentence-transformers")
            print("  ⚠️ Ou passe um embedder customizado")
            return 0
        
        try:
            print("  🧠 Carregando modelo sentence-transformers...")
            embedder = SentenceTransformerEmbedder('paraphrase-multilingual-MiniLM-L12-v2')
            print("  ✅ Modelo sentence-transformers carregado")
        except Exception as e:
            logger.error(f"Erro ao carregar modelo sentence-transformers: {e}")
            return 0
    
    with driver.session() as session:
        # Verifica relacionamentos existentes
        try:
            result = session.run('MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS count')
            existing = list(result)
            existing_count = existing[0]['count'] if existing else 0
            print(f"  ℹ️  Relacionamentos SIMILAR_TO existentes: {existing_count}")
        except Exception:
            existing_count = 0
        
        # Busca todos os chunks com seus textos
        print("  📥 Buscando chunks...")
        chunks_query = """
        MATCH (c:Chunk)
        WHERE c.text IS NOT NULL AND c.text <> ''
        RETURN c.id AS chunk_id, c.text AS text
        """
        result = session.run(chunks_query)
        chunks = [(r['chunk_id'], r['text']) for r in result]
        total_chunks = len(chunks)
        print(f"  🔍 Encontrados {total_chunks} chunks")
        
        if total_chunks < 2:
            print("  ⚠️ Necessário pelo menos 2 chunks para criar relacionamentos SIMILAR_TO")
            return 0
        
        # Processa em batches para não sobrecarregar memória
        batch_size = EMBEDDING_BATCH_SIZE
        processed = 0
        
        # Armazena embeddings dos chunks processados para comparação
        all_embeddings: Dict[int, List[float]] = {}
        
        # Flag para controlar saída do loop externo
        exceeded_limit = False
        
        while processed < total_chunks and not exceeded_limit:
            batch_end = min(processed + batch_size, total_chunks)
            batch = chunks[processed:batch_end]
            
            # Gera embeddings para o batch atual
            texts = [chunk[1] for chunk in batch]
            try:
                embeddings = embedder.embed(texts)
            except Exception as e:
                logger.error(f"Erro ao gerar embeddings: {e}")
                break
            
            # Calcula similaridades dentro do batch atual
            for i in range(len(batch)):
                chunk_id_i = batch[i][0]
                embedding_i = embeddings[i]
                
                # Compara com chunks anteriores (já processados)
                for j_idx, embedding_j in all_embeddings.items():
                    chunk_id_j = chunks[j_idx][0]
                    
                    try:
                        sim = cosine_similarity(embedding_i, embedding_j)
                        
                        if sim >= threshold:
                            session.run("""
                                MATCH (c1:Chunk {id: $id1})
                                MATCH (c2:Chunk {id: $id2})
                                MERGE (c1)-[r:SIMILAR_TO]->(c2)
                                SET r.weight = $weight
                                SET r.similarity = $sim
                                """,
                                id1=chunk_id_i, id2=chunk_id_j,
                                weight=WEIGHT_SIMILAR_TO, sim=sim
                            )
                            total_created += 1
                    except Exception as e:
                        logger.debug(f"Erro ao criar SIMILAR_TO: {e}")
                    
                    # Verifica limite após cada criação
                    if total_created >= MAX_SIMILAR_PAIRS:
                        exceeded_limit = True
                        break
                
                if exceeded_limit:
                    break
                
                # Compara com outros chunks no mesmo batch (após i)
                for j in range(i + 1, len(batch)):
                    chunk_id_j = batch[j][0]
                    embedding_j = embeddings[j]
                    
                    try:
                        sim = cosine_similarity(embedding_i, embedding_j)
                        
                        if sim >= threshold:
                            session.run("""
                                MATCH (c1:Chunk {id: $id1})
                                MATCH (c2:Chunk {id: $id2})
                                MERGE (c1)-[r:SIMILAR_TO]->(c2)
                                SET r.weight = $weight
                                SET r.similarity = $sim
                                """,
                                id1=chunk_id_i, id2=chunk_id_j,
                                weight=WEIGHT_SIMILAR_TO, sim=sim
                            )
                            total_created += 1
                    except Exception as e:
                        logger.debug(f"Erro ao criar SIMILAR_TO: {e}")
                    
                    # Verifica limite após cada criação
                    if total_created >= MAX_SIMILAR_PAIRS:
                        exceeded_limit = True
                        break
                
                if exceeded_limit:
                    break
            
            # Só armazena embeddings se não atingiu o limite
            if not exceeded_limit:
                # Armazena embeddings do batch atual para futuras comparações
                for i, (chunk_id, _) in enumerate(batch):
                    all_embeddings[processed + i] = embeddings[i]
                
                processed += batch_size
                
                if processed % 500 == 0 or processed >= total_chunks:
                    print(f"  ⏳ Processados {processed}/{total_chunks} chunks, {total_created} relacionamentos")
            else:
                print(f"  ⚠️ Limite de {MAX_SIMILAR_PAIRS} relacionamentos atingido")
        
        if exceeded_limit:
            print(f"  ⚠️ Limite de {MAX_SIMILAR_PAIRS} relacionamentos atingido")
    
    print(f"  ✅ {total_created} relacionamentos SIMILAR_TO criados")
    return total_created


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """
    Calcula similaridade de cosseno entre dois vetores.
    
    Args:
        a: Vetor embedding
        b: Vetor embedding
        
    Returns:
        Similaridade de cosseno (0.0 a 1.0)
    """
    if not a or not b or len(a) != len(b):
        return 0.0
    
    dot_product = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    
    if norm_a == 0 or norm_b == 0:
        return 0.0
    
    return dot_product / (norm_a * norm_b)


# ============================================================================
# Verificação
# ============================================================================

def verify_relationships(driver):
    """Verifica os relacionamentos criados."""
    print("\n📊 Verificando relacionamentos semânticos...")
    
    queries = {
        "DISCUTE_SOBRE": "MATCH ()-[r:DISCUTE_SOBRE]->() RETURN count(r) AS count",
        "MENTIONS": "MATCH ()-[r:MENTIONS]->() RETURN count(r) AS count",
        "SIMILAR_TO": "MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS count",
    }
    
    with driver.session() as session:
        for label, query in queries.items():
            try:
                result = session.run(query)
                for record in result:
                    print(f"  📌 {label}: {record['count']}")
            except Exception as e:
                print(f"  📌 {label}: ERRO - {e}")


# ============================================================================
# Main
# ============================================================================

def main():
    """Função principal"""
    
    parser = argparse.ArgumentParser(description='Cria relacionamentos semânticos avançados')
    parser.add_argument('--similarity-threshold', type=float, default=SIMILARITY_THRESHOLD,
                        help=f'Threshold de similaridade para SIMILAR_TO (default: {SIMILARITY_THRESHOLD})')
    parser.add_argument('--skip-discute-sobre', action='store_true',
                        help='Pular criação de DISCUTE_SOBRE')
    parser.add_argument('--skip-mentions', action='store_true',
                        help='Pular criação de MENTIONS')
    parser.add_argument('--skip-similar-to', action='store_true',
                        help='Pular criação de SIMILAR_TO')
    
    args = parser.parse_args()
    
    print(f"\n🚀 Iniciando criação de relacionamentos semânticos avançados...")
    print(f"   URI: {NEO4J_URI}")
    print(f"   Threshold SIMILAR_TO: {args.similarity_threshold}")
    
    # Tenta importar embedder
    embedder = None
    try:
        from openrouter_embedder import OpenRouterEmbedder
        api_key = os.getenv('OPENROUTER_API_KEY', '')
        if api_key:
            print("  🧠 Usando OpenRouterEmbedder para SIMILAR_TO...")
            embedder = OpenRouterEmbedder(api_key=api_key)
    except ImportError:
        pass
    except Exception as e:
        logger.debug(f"OpenRouterEmbedder não disponível: {e}")
    
    try:
        # Conecta ao Neo4J
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")
        
        stats = SemanticRelationshipsStats()
        
        # Cria DISCUTE_SOBRE
        if not args.skip_discute_sobre:
            stats.discute_sobre_created = create_discute_sobre_relationships(driver)
        
        # Cria MENTIONS
        if not args.skip_mentions:
            stats.mentions_created = create_mentions_relationships(driver)
        
        # Cria SIMILAR_TO
        if not args.skip_similar_to:
            stats.similar_to_created = create_similar_to_relationships(
                driver, embedder=embedder, threshold=args.similarity_threshold
            )
        
        # Verifica resultados
        verify_relationships(driver)
        
        print("\n✅ Relacionamentos semânticos avançados concluídos!")
        print(f"   📊 DISCUTE_SOBRE: {stats.discute_sobre_created}")
        print(f"   📊 MENTIONS: {stats.mentions_created}")
        print(f"   📊 SIMILAR_TO: {stats.similar_to_created}")
        
    except Exception as e:
        logger.error(f"Erro durante a criação de relacionamentos: {e}")
    finally:
        if 'driver' in locals():
            driver.close()


if __name__ == "__main__":
    main()
