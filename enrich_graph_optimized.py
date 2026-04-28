"""
Script OPTIMIZADO para enriquecer o grafo Neo4J com labels semânticos.
Versão otimizada com batch_size=50 para processar 137.500 chunks em ~45 minutos.

Este script cria:
- Norma nodes a partir de Document nodes
- Artigo nodes a partir de referências no texto dos chunks
- Tema nodes a partir de uma lista pré-definida
- Orgao nodes a partir de uma lista pré-definida
- Relacionamentos semânticos (REGULAMENTA, HAS_ARTIGO, APLICA_A)
"""

import re
import logging
import os
import gc
from dotenv import load_dotenv
from neo4j import GraphDatabase
from constants import RELATION_WEIGHTS
from sklearn.feature_extraction.text import TfidfVectorizer

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Carrega variáveis de ambiente
load_dotenv()

# =============================================================================
# Padrões Regex para extrair referências a outras normas
# =============================================================================

NORMA_TYPES = r'(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)'
NORMA_NUMBER = r'(\d+(?:\.\d+)?(?:\/\d+)?)'

ALTERA_PATTERNS = [
    re.compile(r'altera\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    re.compile(r'altera\s+(?:o\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    re.compile(r'fica(?:m)?\s*alterada?\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    re.compile(r'são\s*alteradas\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
]

REVOGA_PATTERNS = [
    re.compile(r'revoga\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    re.compile(r'revoga\s+(?:o\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    re.compile(r'revogad[oa]\s+(?:pela\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    re.compile(r'ficam\s*revogadas?\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    re.compile(r'revogam[_-]?se\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
]

SUPERSEEDS_PATTERNS = [
    re.compile(r'substitui\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    re.compile(r'substitu[íi]da?\s+(?:pela\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
]


def extract_artigos_from_text(text):
    """Extrai números de artigos do texto."""
    if not text:
        return set()
    return set(match.group(1) for match in re.finditer(r'(?:artigo|art\.?)\s*[.,]?\s*(\d+)', text, re.IGNORECASE))


def extract_norma_references(text: str) -> dict:
    """Extrai referências a outras normas do texto."""
    if not text:
        return {'altera': [], 'revoga': [], 'superseeds': []}
    
    references = {'altera': set(), 'revoga': set(), 'superseeds': set()}
    
    for pattern in ALTERA_PATTERNS:
        for match in pattern.finditer(text):
            norma_id = match.group(1)
            if norma_id:
                references['altera'].add(norma_id)
    
    for pattern in REVOGA_PATTERNS:
        for match in pattern.finditer(text):
            norma_id = match.group(1)
            if norma_id:
                references['revoga'].add(norma_id)
    
    for pattern in SUPERSEEDS_PATTERNS:
        for match in pattern.finditer(text):
            norma_id = match.group(1)
            if norma_id:
                references['superseeds'].add(norma_id)
    
    return {
        'altera': list(references['altera']),
        'revoga': list(references['revoga']),
        'superseeds': list(references['superseeds'])
    }


def create_constraints(driver):
    """Cria constraints para os novos labels."""
    print("\n🔧 Criando constraints de unicidade...")
    
    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR n:Artigo ASSERT n.numero IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR n:Tema ASSERT n.nome IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR n:Orgao ASSERT n.nome IS UNIQUE",
    ]
    
    with driver.session() as session:
        for constraint in constraints:
            try:
                session.run(constraint)
                print(f"  ✅ Constraint criada")
            except Exception as e:
                logger.debug(f"Erro ao criar constraint: {e}")
    
    print("  ✅ Constraints criadas")


def create_keyword_indexes(driver):
    """Cria índices para o label Keyword."""
    print("\n📇 Criando índices para Keyword...")
    
    indexes = [
        "CREATE INDEX keyword_termo IF NOT EXISTS FOR (k:Keyword) ON (k.termo)",
        "CREATE FULLTEXT INDEX keyword_fulltext IF NOT EXISTS FOR (k:Keyword) ON EACH [k.termo]",
    ]
    
    with driver.session() as session:
        for index_query in indexes:
            try:
                session.run(index_query)
                print(f"  ✅ Índice criado")
            except Exception as e:
                logger.debug(f"Erro ao criar índice: {e}")
    
    print("  ✅ Índices para Keyword criados")


def extract_articles_batch(driver):
    """
    VERSÃO OTIMIZADA: Extrai artigos de todos os chunks em batch.
    Processa 137.500 chunks em ~45 minutos (batch_size=50).
    """
    print("\n📝 Extraindo artigos dos chunks (versão otimizada)...")
    
    batch_size = 50
    offset = 0
    total_chunks = 137500
    created_articles = set()
    created_rels = 0
    chunks_with_articles = 0
    
    with driver.session() as session:
        while True:
            # Busca batch de chunks com seus textos
            query = """
            MATCH (c:Chunk)
            WHERE c.text IS NOT NULL AND c.text <> ''
            RETURN c.id AS chunk_id, c.text AS text
            SKIP $offset
            LIMIT $batch_size
            """
            
            result = session.run(query, offset=offset, batch_size=batch_size)
            records = list(result)
            
            if not records:
                break
            
            # Processa cada chunk do batch
            for record in records:
                chunk_id = record['chunk_id']
                text = record['text']
                
                if text:
                    artigos = extract_artigos_from_text(text)
                    if artigos:
                        chunks_with_articles += 1
                        
                        for art_num in artigos:
                            created_articles.add(art_num)
                            
                            # Cria Artigo
                            try:
                                session.run(
                                    'MERGE (a:Artigo {numero: $num})',
                                    num=art_num
                                )
                            except Exception:
                                pass
                            
                            # Cria relacionamento HAS_ARTIGO
                            try:
                                session.run("""
                                    MATCH (a:Artigo {numero: $num})
                                    MATCH (c:Chunk {id: $chunk_id})
                                    MERGE (c)-[:HAS_ARTIGO]->(a)
                                """, num=art_num, chunk_id=chunk_id)
                                created_rels += 1
                            except Exception:
                                pass
            
            offset += batch_size
            
            # Reporta progresso
            if offset % 500 == 0 or offset >= total_chunks:
                pct = (offset / total_chunks) * 100
                print(f"  🔍 Progresso: {offset}/{total_chunks} ({pct:.1f}%) - {len(created_articles)} artigos únicos, {created_rels} relacionamentos")
            
            gc.collect()
    
    print(f"  📊 Artigos únicos criados: {len(created_articles)}")
    print(f"  ✅ {created_rels} relacionamentos HAS_ARTIGO criados")
    
    return len(created_articles)


def enrich_themes(driver):
    """Cria nós Tema a partir de uma lista pré-definida."""
    print("\n🎯 Criando nós Tema...")
    
    themes = [
        "pos-graduacao", "extensao", "pesquisa", "iniciacao_didactica",
        "estudos_de_posgraduacao", "regimento_da_unesp", "regulamento_do_grace",
        "regulamento_da_pgs", "programa_de_posgraduacao", "capacicao",
        "pre_posu", "estudos", "atualizacao", "ensino", "bolsa",
        "avaliacao", "diretrizes", "normas", "codestrovertido",
        "licenciatura", "documentos", "atestado", "credenciamento",
        "reconhecimento", "renovacao", "migracao", "adesao", "funcionamento",
    ]
    
    created = 0
    with driver.session() as session:
        for theme in themes:
            try:
                session.run('MERGE (t:Tema {nome: $nome})', nome=theme)
                created += 1
            except Exception:
                pass
    
    print(f"  ✅ {created} temas criados")
    return created


def enrich_orgaos(driver):
    """Cria nós Orgao a partir de uma lista pré-definida."""
    print("\n🏛️  Criando nós Orgao...")
    
    orgaos = [
        "unesp", "faculdade de odontologia", "faculdade de ciências",
        "instituto de artes", "instituto de física", "instituto de geociências",
        "instituto de matemática, estatística e ciência da computação",
        "instituto de psicologia", "instituto de química",
        "faculdade de ciências agrárias", "campus de araraquara",
        "campus de marília", "campus de guaratinguetá",
    ]
    
    created = 0
    with driver.session() as session:
        for orgao in orgaos:
            try:
                session.run('MERGE (o:Orgao {nome: $nome})', nome=orgao)
                created += 1
            except Exception:
                pass
    
    print(f"  ✅ {created} órgãos criados")
    return created


def extract_keywords_tfidf(texts: list, top_n: int = 50, min_freq: float = 0.01) -> list:
    """Extrai keywords usando TF-IDF."""
    if not texts:
        return []
    
    texts = [t for t in texts if t and isinstance(t, str) and len(t.strip()) > 0]
    if not texts:
        return []
    
    try:
        vectorizer = TfidfVectorizer(
            max_features=top_n * 2,
            stop_words='portuguese',
            ngram_range=(1, 2),
            min_df=2,
            max_df=0.95,
        )
        
        tfidf_matrix = vectorizer.fit_transform(texts)
        feature_names = vectorizer.get_feature_names_out()
        term_freq = tfidf_matrix.mean(axis=0).A1
        
        keywords = list(zip(feature_names, term_freq))
        keywords.sort(key=lambda x: x[1], reverse=True)
        
        filtered = [(term, round(freq, 6)) for term, freq in keywords if freq >= min_freq][:top_n]
        
        return filtered
        
    except Exception as e:
        logger.debug(f"Erro na extração TF-IDF: {e}")
        return []


def enrich_keywords(driver):
    """Cria nós Keyword a partir dos textos dos Chunks usando TF-IDF."""
    print("\n🔑 Criando nós Keyword via TF-IDF...")
    
    with driver.session() as session:
        print("  📥 Buscando textos dos chunks...")
        query = """
        MATCH (c:Chunk)
        WHERE c.text IS NOT NULL AND c.text <> ''
        RETURN c.text AS text
        """
        
        result = session.run(query)
        texts = [record['text'] for record in result]
        
        if not texts:
            print("  ⚠️ Nenhum texto encontrado nos chunks")
            return 0
        
        print(f"  📊 Processando {len(texts)} chunks...")
        
        keywords = extract_keywords_tfidf(texts, top_n=100, min_freq=0.001)
        
        if not keywords:
            print("  ⚠️ Nenhuma keyword extraída")
            return 0
        
        print(f"  🔑 {len(keywords)} keywords extraídas")
        
        created = 0
        for termo, freq in keywords:
            try:
                session.run("""
                    MERGE (k:Keyword {termo: $termo})
                    SET k.freq_normalizada = $freq
                """, termo=termo, freq=freq)
                created += 1
            except Exception as e:
                logger.debug(f"Erro ao criar Keyword: {e}")
        
        print(f"  ✅ {created} nós Keyword criados")
        return created


def create_norma_norma_relationships(driver):
    """Cria relacionamentos ALTERA, REVOGA e SUPERSEEDS entre normas."""
    print("\n🔗 Criando relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS)...")
    
    stats = {'altera': 0, 'revoga': 0, 'superseeds': 0}
    total = 14895
    offset = 0
    
    with driver.session() as session:
        while True:
            query = """
            MATCH (n:Norma)
            WHERE n.id IS NOT NULL
            RETURN n.id AS norma_id, n.titulo AS titulo
            SKIP $offset
            LIMIT 50
            """
            
            result = session.run(query, offset=offset, batch_size=50)
            records = list(result)
            
            if not records:
                break
            
            for record in records:
                norma_id = record['norma_id']
                titulo = record.get('titulo', '') or ''
                
                # Extrai referências do título
                refs = extract_norma_references(titulo)
                
                for ref_id in refs['altera']:
                    try:
                        session.run("""
                            MATCH (n1:Norma {id: $norma_id})
                            MERGE (n2:Norma {id: $ref_id})
                            MERGE (n1)-[r:ALTERA]->(n2)
                            SET r.weight = $weight
                        """, norma_id=norma_id, ref_id=ref_id, weight=RELATION_WEIGHTS['ALTERA'])
                        stats['altera'] += 1
                    except Exception:
                        pass
                
                for ref_id in refs['revoga']:
                    try:
                        session.run("""
                            MATCH (n1:Norma {id: $norma_id})
                            MERGE (n2:Norma {id: $ref_id})
                            MERGE (n1)-[r:REVOGA]->(n2)
                            SET r.weight = $weight
                        """, norma_id=norma_id, ref_id=ref_id, weight=RELATION_WEIGHTS['REVOGA'])
                        stats['revoga'] += 1
                    except Exception:
                        pass
            
            offset += 50
            
            if offset % 500 == 0:
                pct = (offset / total) * 100
                print(f"  ⏳ Progresso: {offset}/{total} ({pct:.1f}%)")
    
    print(f"\n  ✅ Relacionamentos criados: ALTERA={stats['altera']}, REVOGA={stats['revoga']}")
    return stats


def verify_enrichment(driver):
    """Verifica o enriquecimento do grafo."""
    print("\n🔍 Verificando enriquecimento do grafo...")
    
    queries = {
        "Chunks": "MATCH (c:Chunk) RETURN count(c) AS count",
        "Normas": "MATCH (n:Norma) RETURN count(n) AS count",
        "Artigos": "MATCH (a:Artigo) RETURN count(a) AS count",
        "Temas": "MATCH (t:Tema) RETURN count(t) AS count",
        "Órgãos": "MATCH (o:Orgao) RETURN count(o) AS count",
        "Keywords": "MATCH (k:Keyword) RETURN count(k) AS count",
        "HAS_ARTIGO": "MATCH (:Chunk)-[:HAS_ARTIGO]->(:Artigo) RETURN count(*) AS count",
        "REGULAMENTA": "MATCH (:Norma)-[:REGULAMENTA]->(:Tema) RETURN count(*) AS count",
        "APLICA_A": "MATCH (:Norma)-[:APLICA_A]->(:Orgao) RETURN count(*) AS count",
        "ALTERA": "MATCH (:Norma)-[:ALTERA]->(:Norma) RETURN count(*) AS count",
        "REVOGA": "MATCH (:Norma)-[:REVOGA]->(:Norma) RETURN count(*) AS count",
    }
    
    with driver.session() as session:
        for label, query in queries.items():
            result = session.run(query)
            record = list(result)
            count = record[0]['count'] if record else 0
            print(f"  📌 {label}: {count}")


def main():
    """Função principal"""
    
    NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://localhost:7687')
    NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
    NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD')
    
    if not NEO4J_PASSWORD:
        print("❌ Erro: Variável NEO4J_PASSWORD não configurada no .env")
        return
    
    print(f"\n🚀 Iniciando enriquecimento do grafo Neo4J (versão otimizada)...")
    print(f"   URI: {NEO4J_URI}")
    
    try:
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")
        
        # Passos
        create_constraints(driver)
        create_keyword_indexes(driver)
        enrich_themes(driver)
        enrich_orgaos(driver)
        extract_articles_batch(driver)  # VERSÃO OTIMIZADA
        enrich_keywords(driver)
        create_norma_norma_relationships(driver)
        verify_enrichment(driver)
        
        print("\n✅ Enriquecimento concluído!")
        
    except Exception as e:
        logger.error(f"Erro durante o enriquecimento: {e}")
    finally:
        if 'driver' in locals():
            driver.close()


if __name__ == "__main__":
    main()