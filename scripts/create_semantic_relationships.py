"""
Script para criar relacionamentos semânticos entre Normas, Temas e Órgãos.

Este script:
1. Cria relacionamentos REGULAMENTA entre Norma e Tema
2. Cria relacionamentos APLICA_A entre Norma e Orgao

Os temas e órgãos são buscados dinamicamente do banco de dados.
"""

import os
import logging
from dotenv import load_dotenv
from neo4j import GraphDatabase

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Carrega variáveis de ambiente
load_dotenv()

from src.constants import require_env

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j+s://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')


def create_regulamenta_relationships(driver):
    """
    Cria relacionamentos REGULAMENTA entre Norma e Tema.
    
    Este script tenta criar relacionamentos entre Normas e Temas
    baseando-se em padrões de correspondência.
    """
    print("\n🔗 Criando relacionamentos REGULAMENTA...")
    
    total_created = 0
    
    with driver.session() as session:
        # Primeiro, verifica se existe algum relacionamento existente
        result = session.run('MATCH ()-[r:REGULAMENTA]->() RETURN count(r) AS count')
        existing = list(result)
        existing_count = existing[0]['count'] if existing else 0
        print(f"  ℹ️  Relacionamentos REGULAMENTA existentes: {existing_count}")
        
        # Busca todas as normas
        query = "MATCH (n:Norma) RETURN n.id_norma AS norma_id, n LIMIT 100"
        
        result = session.run(query)
        normas = list(result)
        
        print(f"  🔍 Processando {len(normas)} normas...")
        
        for i, norma_record in enumerate(normas):
            norma_id = norma_record['norma_id']
            
            # Busca os chunks relacionados a esta norma
            chunks_query = """
            MATCH (c:Chunk)-[:BELONGS_TO]-(n:Norma)
            WHERE n.id_norma = $norma_id
            RETURN collect(c.text) AS texts
            """
            
            try:
                chunks_result = session.run(chunks_query, norma_id=norma_id)
                chunks_texts = []
                for r in chunks_result:
                    texts = r['texts']
                    if texts:
                        chunks_texts.extend([t for t in texts if t])
                
                # Combina todos os textos
                combined_text = ' '.join([t for t in chunks_texts if t])
                combined_text_lower = combined_text.lower()
                
                # Busca todos os temas existentes
                temas_result = session.run('MATCH (t:Tema) RETURN t.nome AS nome')
                temas = [r['nome'] for r in temas_result]
                
                # Verifica quais temas aparecem no texto
                temas_encontrados = set()
                for tema in temas:
                    if tema.lower() in combined_text_lower:
                        temas_encontrados.add(tema)
                
                # Cria os relacionamentos
                for tema in temas_encontrados:
                    try:
                        rel_query = """
                        MATCH (n:Norma {id_norma: $norma_id})
                        MERGE (t:Tema {nome: $tema})
                        MERGE (n)-[:REGULAMENTA]->(t)
                        """
                        session.run(rel_query, norma_id=norma_id, tema=tema)
                        total_created += 1
                    except Exception as e:
                        logger.debug(f"Erro ao criar REGULAMENTA para norma {norma_id}, tema {tema}: {e}")
                
                if (i + 1) % 10 == 0:
                    print(f"  🔗 Processadas {i + 1}/{len(normas)} normas, {total_created} relacionamentos")
                    
            except Exception as e:
                logger.debug(f"Erro ao processar norma {norma_id}: {e}")
    
    print(f"  ✅ {total_created} relacionamentos REGULAMENTA criados")
    return total_created


def create_aplica_a_relationships(driver):
    """
    Cria relacionamentos APLICA_A entre Norma e Orgao.
    
    Cria relacionamento entre todas as Normas e o órgão UNESP.
    """
    print("\n🏛️  Criando relacionamentos APLICA_A...")
    
    total_created = 0
    
    with driver.session() as session:
        # Primeiro, verifica se existe algum relacionamento existente
        try:
            result = session.run('MATCH ()-[r:APLICA_A]->() RETURN count(r) AS count')
            existing = list(result)
            existing_count = existing[0]['count'] if existing else 0
            print(f"  ℹ️  Relacionamentos APLICA_A existentes: {existing_count}")
        except Exception:
            print(f"  ℹ️  Relacionamentos APLICA_A não existem ainda")
            existing_count = 0
        
        # Cria o relacionamento APLICA_A com UNESP para todas as normas
        # que ainda não têm esse relacionamento
        query = """
        MATCH (n:Norma)
        WHERE NOT (n)-[:APLICA_A]->(:Orgao)
        WITH n LIMIT 1000
        MERGE (o:Orgao {nome: "UNESP"})
        FOREACH (_ IN [1] AS dummy |
            CREATE (n)-[:APLICA_A]->(o)
        )
        """
        
        try:
            result = session.run(query)
            total_created = result._summary.counters.get('relationships_created', 0)
            print(f"  ✅ {total_created} relacionamentos APLICA_A criados")
        except Exception as e:
            logger.error(f"Erro ao criar relacionamentos APLICA_A: {e}")
    
    return total_created


def verify_relationships(driver):
    """Verifica os relacionamentos criados."""
    print("\n📊 Verificando relacionamentos...")
    
    with driver.session() as session:
        # REGULAMENTA
        try:
            result = session.run('MATCH ()-[r:REGULAMENTA]->() RETURN count(r) AS count')
            for record in result:
                print(f"  📌 REGULAMENTA: {record['count']}")
        except Exception as e:
            print(f"  📌 REGULAMENTA: ERRO - {e}")
        
        # APLICA_A
        try:
            result = session.run('MATCH ()-[r:APLICA_A]->() RETURN count(r) AS count')
            for record in result:
                print(f"  📌 APLICA_A: {record['count']}")
        except Exception as e:
            print(f"  📌 APLICA_A: ERRO - {e}")
        
        # HAS_ARTIGO
        try:
            result = session.run('MATCH ()-[r:HAS_ARTIGO]->() RETURN count(r) AS count')
            for record in result:
                print(f"  📌 HAS_ARTIGO: {record['count']}")
        except Exception as e:
            print(f"  📌 HAS_ARTIGO: ERRO - {e}")


def main():
    """Função principal"""
    
    print(f"\n🚀 Iniciando criação de relacionamentos semânticos...")
    print(f"   URI: {NEO4J_URI}")
    
    try:
        # Conecta ao Neo4J
        print("\n🔌 Conectando ao Neo4J...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        print("  ✅ Conectado ao Neo4J")
        
        # Cria relacionamentos REGULAMENTA
        create_regulamenta_relationships(driver)
        
        # Cria relacionamentos APLICA_A
        create_aplica_a_relationships(driver)
        
        # Verifica resultados
        verify_relationships(driver)
        
        print("\n✅ Relacionamentos semânticos concluídos!")
        
    except Exception as e:
        logger.error(f"Erro durante a criação de relacionamentos: {e}")
    finally:
        if 'driver' in locals():
            driver.close()


if __name__ == "__main__":
    main()
