"""
Script para enriquecer o grafo Neo4J com labels semânticos.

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

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Carrega variáveis de ambiente
load_dotenv()


def create_constraints(driver):
    """Cria constraints para os novos labels."""
    print("\n🔧 Criando constraints de unicidade...")
    
    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR n:Norma ASSERT n.id IS UNIQUE",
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


def enrich_normas(driver):
    """
    Cria nós Norma a partir dos nós Document.
    
    Cada Document é mapeado para um Norma node.
    """
    print("\n⚖️  Criando nós Norma a partir dos Documents...")
    
    with driver.session() as session:
        query = """
        MATCH (d:Document)
        WHERE d.id IS NOT NULL
        MERGE (n:Norma {id: d.id})
        SET n.id_conteudo = d.id_conteudo,
            n.titulo = d.titulo,
            n.data = d.data,
            n.link = d.link
        RETURN count(n) AS created
        """
        
        result = session.run(query)
        records = list(result)
        count = records[0]['created'] if records else 0
        
        print(f"  ✅ {count} normas criadas")
        return count


def extract_articles_cypher(driver):
    """
    Cria nós Artigo a partir do texto dos Chunks.
    
    Usa Python regex para encontrar padrões como "Artigo 29", "Artigo 30".
    Processa em batches pequenos e cria relacionamentos imediatamente.
    """
    print("\n📝 Criando nós Artigo a partir do texto dos Chunks...")
    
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
            # Query para buscar apenas o ID do chunk (sem texto)
            query = """
            MATCH (c:Chunk)
            WHERE c.text IS NOT NULL AND c.text <> ''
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
                
                # Busca o texto deste chunk específico usando parâmetro
                text_query = """
                MATCH (c:Chunk)
                WHERE c.id = $chunk_id
                RETURN c.text AS text
                """
                
                text_result = session.run(text_query, chunk_id=chunk_id)
                text_record = list(text_result)
                
                if text_record:
                    text = text_record[0]['text']
                    if text:
                        # Encontra todas as referências a artigos
                        for match in re.finditer(r'(?:artigo|art\.?)\s*[.,]?\s*(\d+)', text, re.IGNORECASE):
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


def verify_enrichment(driver):
    """Verifica o enriquecimento do grafo."""
    print("\n🔍 Verificando enriquecimento do grafo...")
    
    queries = {
        "Chunks": "MATCH (c:Chunk) RETURN count(c) AS count",
        "Documents": "MATCH (d:Document) RETURN count(d) AS count",
        "Normas": "MATCH (n:Norma) RETURN count(n) AS count",
        "Artigos": "MATCH (a:Artigo) RETURN count(a) AS count",
        "Temas": "MATCH (t:Tema) RETURN count(t) AS count",
        "Órgãos": "MATCH (o:Orgao) RETURN count(o) AS count",
        "HAS_ARTIGO": "MATCH (:Chunk)-[:HAS_ARTIGO]->(:Artigo) RETURN count(*) AS count",
        "REGULAMENTA": "MATCH (:Norma)-[:REGULAMENTA]->(:Tema) RETURN count(*) AS count",
        "APLICA_A": "MATCH (:Norma)-[:APLICA_A]->(:Orgao) RETURN count(*) AS count",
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
        
        # Passo 2: Cria normas
        enrich_normas(driver)
        
        # Passo 3: Cria artigos
        extract_articles_cypher(driver)
        
        # Passo 4: Cria temas
        enrich_themes(driver)
        
        # Passo 5: Cria órgãos
        enrich_orgaos(driver)
        
        # Passo 6: Verifica resultados
        verify_enrichment(driver)
        
        print("\n✅ Enriquecimento concluído!")
        
    except Exception as e:
        logger.error(f"Erro durante o enriquecimento: {e}")
    finally:
        if 'driver' in locals():
            driver.close()


if __name__ == "__main__":
    main()
