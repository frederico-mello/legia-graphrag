#!/usr/bin/env python3
"""
Script para limpar o banco de dados Neo4j em lotes.
Evita problemas de memória com grandes volumes de dados.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Carregar variáveis de ambiente
load_dotenv()

from neo4j import GraphDatabase

from src.constants import require_env

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j+s://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')

BATCH_SIZE = 5000


def clear_database_in_batches(driver):
    """Limpa todos os nós e relacionamentos do banco em lotes."""
    with driver.session() as session:
        # Contar nós antes
        result = session.run("MATCH (n) RETURN count(n) as total")
        total_nodes = result.single()["total"]
        print(f"Nós existentes: {total_nodes}")
        
        # Contar relacionamentos
        result = session.run("MATCH ()-[r]->() RETURN count(r) as total")
        total_rels = result.single()["total"]
        print(f"Relacionamentos existentes: {total_rels}")
        
        # Deletar em lotes para evitar problemas de memória
        deleted_rels = 0
        deleted_nodes = 0
        
        while True:
            # Deletar relacionamentos em lotes
            result = session.run("""
                MATCH ()-[r]->() 
                WITH r LIMIT $batch
                DELETE r
                RETURN count(r) as deleted
            """, batch=BATCH_SIZE)
            count = result.single()["deleted"]
            if count == 0:
                break
            deleted_rels += count
            print(f"  Relacionamentos removidos: {deleted_rels}", end='\r')
        
        print(f"\nTotal de relacionamentos removidos: {deleted_rels}")
        
        # Deletar nós em lotes
        while True:
            result = session.run("""
                MATCH (n) 
                WITH n LIMIT $batch
                DELETE n
                RETURN count(n) as deleted
            """, batch=BATCH_SIZE)
            count = result.single()["deleted"]
            if count == 0:
                break
            deleted_nodes += count
            print(f"  Nós removidos: {deleted_nodes}", end='\r')
        
        print(f"\nTotal de nós removidos: {deleted_nodes}")
        
        # Verificar se ficou limpo
        result = session.run("MATCH (n) RETURN count(n) as total")
        remaining_nodes = result.single()["total"]
        
        result = session.run("MATCH ()-[r]->() RETURN count(r) as total")
        remaining_rels = result.single()["total"]
        
        print(f"\nResultado após limpeza:")
        print(f"  Nós restantes: {remaining_nodes}")
        print(f"  Relacionamentos restantes: {remaining_rels}")
        
        return remaining_nodes == 0 and remaining_rels == 0


def main():
    print("=" * 60)
    print("LIMPEZA DO BANCO DE DADOS NEO4J (em lotes)")
    print("=" * 60)
    print()
    
    print(f"Conectando ao Neo4j: {NEO4J_URI}")
    print(f"Usuário: {NEO4J_USER}")
    
    try:
        driver = GraphDatabase.driver(
            NEO4J_URI,
            auth=(NEO4J_USER, NEO4J_PASSWORD)
        )
        
        # Testar conexão
        driver.verify_connectivity()
        print("Conexão estabelecida com sucesso!")
        
        # Limpar banco
        success = clear_database_in_batches(driver)
        
        driver.close()
        
        if success:
            print("\n✅ Banco limpo com sucesso!")
            sys.exit(0)
        else:
            print("\n⚠️ AVISO: Ainda existem nós ou relacionamentos!")
            sys.exit(1)
            
    except Exception as e:
        print(f"\n❌ Erro ao conectar ao Neo4j: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
