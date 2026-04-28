"""
Script para enriquecer o grafo Neo4J com labels semânticos.

Este script cria:
- Relacionamentos semânticos (REGULAMENTA, HAS_ARTIGO, APLICA_A)
- Tema nodes a partir de uma lista pré-definida
- Orgao nodes a partir de uma lista pré-definida
- Relacionamentos ALTERA, REVOGA, SUPERSEEDS entre normas

Pré-requisito: migrate_opensearch_to_neo4j.py já deve ter sido executado
para criar os nós Norma, Chunk, Artigo, Tema, Orgao iniciais.
"""

import re
import logging
import os
import gc
import numpy as np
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

# Padrão para identificar tipos de norma (Lei, Decreto, Resolução, etc.)
NORMA_TYPES = r'(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)'

# Padrão para número de norma: X.Y/Z ou X.Y ou X/Y
NORMA_NUMBER = r'(\d+(?:\.\d+)?(?:\/\d+)?)'

# Padrões para ALTERA
ALTERA_PATTERNS = [
    # "altera a Lei 10.261/1968"
    re.compile(r'altera\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "altera o Decreto X.Y/Z"
    re.compile(r'altera\s+(?:o\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "fica alterada a Lei..."
    re.compile(r'fica(?:m)?\s*alterada?\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "são alteradas as disposições da Lei..."
    re.compile(r'são\s*alteradas\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
]

# Padrões para REVOGA
REVOGA_PATTERNS = [
    # "revoga a Lei 10.261/1968"
    re.compile(r'revoga\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "revoga o Decreto X.Y/Z"
    re.compile(r'revoga\s+(?:o\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "revogada pela Lei..."
    re.compile(r'revogad[oa]\s+(?:pela\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "ficam revogadas as disposições..."
    re.compile(r'ficam\s*revogadas?\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "revogam-se as disposições..."
    re.compile(r'revogam[_-]?se\s+(?:as\s+)?(?:disposições\s+)?(?:da\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
]

# Padrões para SUPERSEEDS (substituição tácita)
# Mais complexo - geralmente inferido quando uma norma posterior trata do mesmo assunto
SUPERSEEDS_PATTERNS = [
    # "substitui a Lei..."
    re.compile(r'substitui\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "substituída pela Lei..."
    re.compile(r'substitu[íi]da?\s+(?:pela\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
    # "dispõe sobre..." (pode indicar substituição implícita)
    re.compile(r'dispõe\s+sobre\s+(?:a\s+)?(?:Lei|Decreto|Resolução|Portaria|Deliberação|Instrução Normativa)\s*' + NORMA_NUMBER, re.IGNORECASE),
]


def extract_norma_references(text: str) -> dict:
    """
    Extrai referências a outras normas do texto.
    
    Args:
        text: Texto para analisar
        
    Returns:
        Dict com listas de IDs de normas para cada tipo de relacionamento:
        {
            'altera': ['10.261/1968', '12.345/2020'],
            'revoga': ['9.111/2015'],
            'superseeds': []
        }
    """
    if not text:
        return {'altera': [], 'revoga': [], 'superseeds': []}
    
    text_lower = text.lower()
    references = {
        'altera': set(),
        'revoga': set(),
        'superseeds': set()
    }
    
    # Extrai referências ALTERA
    for pattern in ALTERA_PATTERNS:
        for match in pattern.finditer(text):
            norma_id = match.group(1)
            if norma_id:
                references['altera'].add(norma_id)
    
    # Extrai referências REVOGA
    for pattern in REVOGA_PATTERNS:
        for match in pattern.finditer(text):
            norma_id = match.group(1)
            if norma_id:
                references['revoga'].add(norma_id)
    
    # Extrai referências SUPERSEEDS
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


def create_norma_norma_relationships(driver):
    """
    Cria relacionamentos ALTERA, REVOGA e SUPERSEEDS entre normas.
    
    Percorre todos os nós Norma e extrai referências a outras normas
    do texto/ementa e cria os relacionamentos apropriados.
    """
    print("\n🔗 Criando relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS)...")
    
    stats = {
        'altera': 0,
        'revoga': 0,
        'superseeds': 0,
        'altera_refs_found': 0,
        'revoga_refs_found': 0,
        'superseeds_refs_found': 0,
    }
    
    batch_size = 50
    offset = 0
    
    with driver.session() as session:
        while True:
            # Busca normas com seus textos em batch
            query = """
            MATCH (n:Norma)
            WHERE n.id_norma IS NOT NULL
            RETURN n.id_norma AS norma_id, n.ementa AS ementa, n.full_text AS full_text
            SKIP $offset
            LIMIT $batch_size
            """
            
            result = session.run(query, offset=offset, batch_size=batch_size)
            records = list(result)
            
            if not records:
                break
            
            for record in records:
                norma_id = record['norma_id']
                
                # Busca o texto completo da norma para análise
                text_query = """
                MATCH (n:Norma {id_norma: $norma_id})
                OPTIONAL MATCH (c:Chunk)-[:BELONGS_TO]->(n)
                WITH n, collect(c.content) AS chunks_contents
                RETURN n.id_norma AS norma_id,
                       n.ementa AS ementa,
                       chunks_contents AS contents
                """
                
                text_result = session.run(text_query, norma_id=norma_id)
                text_record = list(text_result)
                
                if not text_record:
                    continue
                
                text_data = text_record[0]
                ementa = text_data.get('ementa', '') or ''
                full_text = text_data.get('full_text', '') or ''
                contents = text_data.get('contents', []) or []
                
                # Combina ementa + full_text + conteúdos dos chunks para análise
                all_text = ementa + ' ' + full_text + ' ' + ' '.join([t for t in contents if t])
                
                # Extrai referências
                refs = extract_norma_references(all_text)
                
                stats['altera_refs_found'] += len(refs['altera'])
                stats['revoga_refs_found'] += len(refs['revoga'])
                stats['superseeds_refs_found'] += len(refs['superseeds'])
                
                # Cria relacionamentos ALTERA
                for ref_id in refs['altera']:
                    try:
                        session.run("""
                            MATCH (n1:Norma {id_norma: $norma_id})
                            MERGE (n2:Norma {id_norma: $ref_id})
                            MERGE (n1)-[r:ALTERA]->(n2)
                            SET r.weight = $weight
                        """, norma_id=norma_id, ref_id=ref_id, weight=RELATION_WEIGHTS['ALTERA'])
                        stats['altera'] += 1
                    except Exception as e:
                        logger.debug(f"Erro ao criar ALTERA: {e}")
                
                # Cria relacionamentos REVOGA
                for ref_id in refs['revoga']:
                    try:
                        session.run("""
                            MATCH (n1:Norma {id_norma: $norma_id})
                            MERGE (n2:Norma {id_norma: $ref_id})
                            MERGE (n1)-[r:REVOGA]->(n2)
                            SET r.weight = $weight
                        """, norma_id=norma_id, ref_id=ref_id, weight=RELATION_WEIGHTS['REVOGA'])
                        stats['revoga'] += 1
                    except Exception as e:
                        logger.debug(f"Erro ao criar REVOGA: {e}")
                
                # Cria relacionamentos SUPERSEEDS
                for ref_id in refs['superseeds']:
                    try:
                        session.run("""
                            MATCH (n1:Norma {id_norma: $norma_id})
                            MERGE (n2:Norma {id_norma: $ref_id})
                            MERGE (n1)-[r:SUPERSEEDS]->(n2)
                            SET r.weight = $weight
                        """, norma_id=norma_id, ref_id=ref_id, weight=RELATION_WEIGHTS['SUPERSEEDS'])
                        stats['superseeds'] += 1
                    except Exception as e:
                        logger.debug(f"Erro ao criar SUPERSEEDS: {e}")
            
            offset += batch_size
            
            if offset % 200 == 0:
                print(f"  ⏳ Processadas {offset} normas...")
    
    print(f"\n  📊 Estatísticas de referências encontradas:")
    print(f"     - ALTERA: {stats['altera_refs_found']} referências")
    print(f"     - REVOGA: {stats['revoga_refs_found']} referências")
    print(f"     - SUPERSEEDS: {stats['superseeds_refs_found']} referências")
    print(f"\n  ✅ Relacionamentos criados:")
    print(f"     - ALTERA: {stats['altera']}")
    print(f"     - REVOGA: {stats['revoga']}")
    print(f"     - SUPERSEEDS: {stats['superseeds']}")
    
    return stats


def create_constraints(driver):
    """Cria constraints para os novos labels."""
    print("\n🔧 Criando constraints de unicidade...")
    
    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR n:Norma ASSERT n.id_norma IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR n:Artigo ASSERT n.numero IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR n:Tema ASSERT n.nome IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR n:Orgao ASSERT n.nome IS UNIQUE",
    ]
    
    with driver.session() as session:
        for constraint in constraints:
            try:
                session.run(constraint)
                print(f"  ✅ Constraint criada: {constraint}")
            except Exception as e:
                logger.debug(f"Erro ao criar constraint: {e}")
    
    print("  ✅ Constraints criadas")


def create_keyword_indexes(driver):
    """Cria índices para o label Keyword."""
    print("\n📇 Criando índices para Keyword...")
    
    indexes = [
        # Índice B-tree para Keyword.termo
        "CREATE INDEX keyword_termo IF NOT EXISTS FOR (k:Keyword) ON (k.termo)",
        # Índice full-text para Keyword.termo
        "CREATE FULLTEXT INDEX keyword_fulltext IF NOT EXISTS FOR (k:Keyword) ON EACH [k.termo]",
    ]
    
    with driver.session() as session:
        for index_query in indexes:
            try:
                session.run(index_query)
                print(f"  ✅ Índice criado: {index_query}")
            except Exception as e:
                logger.debug(f"Erro ao criar índice: {e}")
    
    print("  ✅ Índices para Keyword criados")


def enrich_normas(driver):
    """
    Verifica e relata normas já existentes no grafo.
    
    As normas já foram criadas pelo migrate_opensearch_to_neo4j.py.
    """
    print("\n⚖️  Verificando nós Norma existentes no grafo...")
    
    with driver.session() as session:
        query = """
        MATCH (n:Norma)
        WHERE n.id_norma IS NOT NULL
        RETURN count(n) AS total
        """
        
        result = session.run(query)
        records = list(result)
        count = records[0]['total'] if records else 0
        
        print(f"  ✅ {count} normas encontradas no grafo")
        return count


def extract_articles_cypher(driver):
    """
    Cria nós Artigo a partir do texto dos Chunks.
    
    Usa Python regex para encontrar padrões como "Artigo 29", "Artigo 30".
    Processa em batches pequenos e cria relacionamentos imediatamente.
    """
    print("\n📝 Criando nós Artigo a partir do texto dos Chunks...")
    
    print("  🔍 Verificando se existem chunks no banco...")
    
    # Primeiro verifica se há chunks
    with driver.session() as session:
        check_query = """MATCH (c:Chunk) WHERE c.content IS NOT NULL AND c.content <> '' RETURN count(c) AS count"""
        result = session.run(check_query)
        record = list(result)
        chunk_count = record[0]['count'] if record else 0
        
        if chunk_count == 0:
            print("  ⚠️  Nenhum chunk encontrado no banco. Pulando extração de artigos.")
            print("  💡 Execute migrate_opensearch_to_neo4j.py primeiro para criar os chunks.")
            return 0
        
        print(f"  📊 Encontrados {chunk_count} chunks com conteúdo.")
    
    print("  🔍 Extraindo artigos dos chunks...")
    
    created_articles = 0
    created_rels = 0
    batch_size = 1  # Batch pequeno para não sobrecarregar memória
    
    with driver.session() as session:
        # Processa chunks em batches de 1 para não sobrecarregar memória
        offset = 0
        processed = 0
        
        print("  ⏳ Processando chunks um a um...")
        
        while True:
            # Query para buscar apenas o ID do chunk (sem conteúdo)
            query = """
            MATCH (c:Chunk)
            WHERE c.content IS NOT NULL AND c.content <> ''
            RETURN c.id AS chunk_id
            SKIP $offset
            LIMIT $batch_size
            """
            
            # Usa parâmetros corretamente
            result = session.run(query, offset=offset, batch_size=batch_size)
            
            # Converte para lista apenas os records do batch atual
            records = []
            for record in result:
                records.append(record)
            
            if not records:
                break
            
            # Processa cada chunk do batch
            for record in records:
                chunk_id = record['chunk_id']
                
                # Busca o conteúdo deste chunk específico usando parâmetro
                content_query = """
                MATCH (c:Chunk)
                WHERE c.id = $chunk_id
                RETURN c.content AS content
                """
                
                content_result = session.run(content_query, chunk_id=chunk_id)
                content_record = list(content_result)
                
                if content_record:
                    content = content_record[0]['content']
                    if content:
                        # Encontra todas as referências a artigos
                        for match in re.finditer(r'(?:artigo|art\.?)\s*[.,]?\s*(\d+)', content, re.IGNORECASE):
                            article_num = match.group(1)
                            
                            # Cria o nó Artigo se não existir
                            try:
                                session.run(
                                    'MERGE (a:Artigo {numero: $num})',
                                    num=article_num
                                )
                                created_articles += 1
                            except Exception:
                                pass  # Já existe
                            
                            # Cria o relacionamento HAS_ARTIGO imediatamente
                            try:
                                rel_query = """
                                MATCH (a:Artigo {numero: $num})
                                MATCH (c:Chunk)
                                WHERE c.id = $chunk_id
                                MERGE (c)-[:HAS_ARTIGO]->(a)
                                """
                                session.run(rel_query, num=article_num, chunk_id=chunk_id)
                                created_rels += 1
                            except Exception:
                                pass  # Relacionamento já existe
                
                processed += 1
            
            offset += batch_size
            
            # Reporta progresso (sem total, apenas progresso parcial)
            if processed % 50 == 0:
                print(f"  🔍 Processados {processed} chunks, {created_articles} artigos, {created_rels} relacionamentos")
            
            # Limpa memória a cada batch
            gc.collect()
    
    print(f"  📊 Artigos únicos criados: {created_articles}")
    print(f"  ✅ {created_rels} relacionamentos HAS_ARTIGO criados")
    
    return created_articles


def _create_has_artigo_relationships(driver, chunk_artifact):
    """
    Cria relacionamentos HAS_ARTIGO entre Chunk e Artigo.
    
    Usa os dados já extraídos pelo script anterior.
    """
    print("\n🔗 Criando relacionamentos HAS_ARTIGO...")
    
    with driver.session() as session:
        query = """
        MATCH (c:Chunk)
        MATCH (a:Artigo)
        WHERE a.numero IN c.artigos
        MERGE (c)-[:HAS_ARTIGO]->(a)
        """
        
        result = session.run(query)
        count = result._summary.counters.get('relationships_created', 0)
        
        print(f"  ✅ {count} relacionamentos HAS_ARTIGO criados")
        return count


def enrich_themes(driver):
    """
    Cria nós Tema a partir de uma lista pré-definida.
    
    Lista de temas extraídos da análise do conteúdo.
    """
    print("\n🎯 Criando nós Tema...")
    
    themes = [
        "pos-graduacao",
        "extensao",
        "pesquisa",
        "iniciacao_didactica",
        "estudos_de_posgraduacao",
        "regimento_da_unesp",
        "regulamento_do_grace",
        "regulamento_da_pgs",
        "programa_de_posgraduacao",
        "capacicao",
        "pre_posu",
        "estudos",
        "atualizacao",
        "ensino",
        "bolsa",
        "avaliacao",
        "diretrizes",
        "normas",
        "codestrovertido",
        "licenciatura",
        "documentos",
        "atestado",
        "credenciamento",
        "reconhecimento",
        "renovacao",
        "migracao",
        "adesao",
        "funcionamento",
    ]
    
    created = 0
    with driver.session() as session:
        for theme in themes:
            try:
                session.run(
                    'MERGE (t:Tema {nome: $nome})',
                    nome=theme
                )
                created += 1
            except Exception:
                pass  # Já existe
    
    print(f"  ✅ {created} temas criados")
    return created


def _create_regulamenta_relationships(driver, themes):
    """
    Cria relacionamentos REGULAMENTA entre Norma e Tema.
    
    Usa os dados já extraídos pelo script anterior.
    """
    print("\n🔗 Criando relacionamentos REGULAMENTA...")
    
    with driver.session() as session:
        query = """
        MATCH (n:Norma)
        MATCH (t:Tema)
        WHERE t.nome IN n.temas
        MERGE (n)-[:REGULAMENTA]->(t)
        """
        
        result = session.run(query)
        count = result._summary.counters.get('relationships_created', 0)
        
        print(f"  ✅ {count} relacionamentos REGULAMENTA criados")
        return count


def enrich_orgaos(driver):
    """
    Cria nós Orgao a partir de uma lista pré-definida.
    
    Lista de órgãos organizacionais extraídos da análise do conteúdo.
    """
    print("\n🏛️  Criando nós Orgao...")
    
    orgaos = [
        "unesp",
        "faculdade de odontologia",
        "faculdade de ciências",
        "instituto de artes",
        "instituto de física",
        "instituto de geociências",
        "instituto de matemática, estatística e ciência da computação",
        "instituto de psicologia",
        "instituto de química",
        "faculdade de ciências agrárias",
        "campus de araraquara",
        "campus de marília",
        "campus de guaratinguetá",
    ]
    
    created = 0
    with driver.session() as session:
        for orgao in orgaos:
            try:
                session.run(
                    'MERGE (o:Orgao {nome: $nome})',
                    nome=orgao
                )
                created += 1
            except Exception:
                pass  # Já existe
    
    print(f"  ✅ {created} órgãos criados")
    return created


def _create_aplica_a_relationships(driver, orgaos):
    """
    Cria relacionamentos APLICA_A entre Norma e Orgao.
    
    Usa os dados já extraídos pelo script anterior.
    """
    print("\n🔗 Criando relacionamentos APLICA_A...")
    
    with driver.session() as session:
        query = """
        MATCH (n:Norma)
        MATCH (o:Orgao)
        WHERE o.nome IN n.orgaos
        MERGE (n)-[:APLICA_A]->(o)
        """
        
        result = session.run(query)
        count = result._summary.counters.get('relationships_created', 0)
        
        print(f"  ✅ {count} relacionamentos APLICA_A criados")
        return count


def extract_keywords_tfidf(texts: list, top_n: int = 50, min_freq: float = 0.01) -> list:
    """
    Extrai keywords usando TF-IDF.
    
    Args:
        texts: Lista de textos para análise
        top_n: Número máximo de keywords a retornar
        min_freq: Frequência mínima normalizada (0.0 a 1.0)
        
    Returns:
        Lista de tuples (termo, freq_normalizada)
    """
    if not texts:
        return []
    
    # Filtra textos vazios
    texts = [t for t in texts if t and isinstance(t, str) and len(t.strip()) > 0]
    if not texts:
        return []
    
    try:
        # Configura TF-IDF com stop words em português
        vectorizer = TfidfVectorizer(
            max_features=top_n * 2,  # Pedimos mais para filtrar depois
            stop_words='portuguese',
            ngram_range=(1, 2),  # Unigrams e bigrams
            min_df=2,  # Aparece em pelo menos 2 documentos
            max_df=0.95,  # Ignora termos que aparecem em >95% dos documentos
        )
        
        tfidf_matrix = vectorizer.fit_transform(texts)
        feature_names = vectorizer.get_feature_names_out()
        
        # Calcula a frequência média de cada termo (normalizada)
        # Convertendo para array denso pois sparse matrices não têm método mean()
        term_freq = np.mean(tfidf_matrix.toarray(), axis=0)  # type: ignore
        
        # Cria lista de (termo, frequência)
        keywords = list(zip(feature_names, term_freq))
        
        # Ordena por frequência (maior primeiro)
        keywords.sort(key=lambda x: x[1], reverse=True)
        
        # Filtra por frequência mínima e limita a top_n
        filtered = [
            (term, round(freq, 6))
            for term, freq in keywords
            if freq >= min_freq
        ][:top_n]
        
        return filtered
        
    except Exception as e:
        logger.debug(f"Erro na extração TF-IDF: {e}")
        return []


def enrich_keywords(driver):
    """
    Cria nós Keyword a partir dos textos dos Chunks usando TF-IDF.
    
    Extrai as keywords mais relevantes de todos os chunks e cria
    os nós Keyword com propriedade freq_normalizada.
    """
    print("\n🔑 Criando nós Keyword via TF-IDF...")
    
    with driver.session() as session:
        # Verifica se há chunks primeiro
        print("  📥 Verificando chunks...")
        check_query = """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
        RETURN count(c) AS count
        """
        
        result = session.run(check_query)
        record = list(result)
        chunk_count = record[0]['count'] if record else 0
        
        if chunk_count == 0:
            print("  ⚠️ Nenhum chunk encontrado. Pulando extração de keywords.")
            return 0
        
        print(f"  📊 Encontrados {chunk_count} chunks, buscando conteúdos...")
        
        query = """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
        RETURN c.content AS content
        """
        result = session.run(query)
        contents = [record['content'] for record in result]
        
        if not contents:
            print("  ⚠️ Nenhum conteúdo encontrado nos chunks")
            return 0
        
        print(f"  📊 Processando {len(contents)} chunks...")
        
        # Extrai keywords via TF-IDF
        keywords = extract_keywords_tfidf(contents, top_n=100, min_freq=0.001)
        
        if not keywords:
            print("  ⚠️ Nenhuma keyword extraída")
            return 0
        
        print(f"  🔑 {len(keywords)} keywords extraídas")
        
        # Cria os nós Keyword
        created = 0
        for termo, freq in keywords:
            try:
                session.run("""
                    MERGE (k:Keyword {termo: $termo})
                    SET k.freq_normalizada = $freq
                    """,
                    termo=termo,
                    freq=freq
                )
                created += 1
            except Exception as e:
                logger.debug(f"Erro ao criar Keyword: {e}")
        
        print(f"  ✅ {created} nós Keyword criados")
        return created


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
        "SUPERSEEDS": "MATCH (:Norma)-[:SUPERSEEDS]->(:Norma) RETURN count(*) AS count",
    }
    
    with driver.session() as session:
        for label, query in queries.items():
            result = session.run(query)
            record = list(result)
            count = record[0]['count'] if record else 0
            print(f"  📌 {label}: {count}")


def main():
    """Função principal"""
    
    # Configurações do Neo4J
    NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://localhost:7687')
    NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
    NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD')
    
    if not NEO4J_PASSWORD:
        print("❌ Erro: Variável NEO4J_PASSWORD não configurada no .env")
        return
    
    print(f"\n🚀 Iniciando enriquecimento do grafo Neo4J...")
    print(f"   URI: {NEO4J_URI}")
    
    try:
        # Conecta ao Neo4J
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")
        
        # Passo 1: Cria constraints
        create_constraints(driver)
        
        # Passo 2: Cria índices para Keyword
        create_keyword_indexes(driver)
        
        # Passo 3: Cria normas
        enrich_normas(driver)
        
        # Passo 4: Cria artigos
        extract_articles_cypher(driver)
        
        # Passo 5: Cria temas
        enrich_themes(driver)
        
        # Passo 6: Cria órgãos
        enrich_orgaos(driver)
        
        # Passo 7: Cria keywords via TF-IDF
        enrich_keywords(driver)
        
        # Passo 8: Cria relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS)
        create_norma_norma_relationships(driver)
        
        # Passo 9: Verifica resultados
        verify_enrichment(driver)
        
        print("\n✅ Enriquecimento concluído!")
        
    except Exception as e:
        logger.error(f"Erro durante o enriquecimento: {e}")
    finally:
        if 'driver' in locals():
            driver.close()


if __name__ == "__main__":
    main()
