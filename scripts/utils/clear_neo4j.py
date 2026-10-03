#!/usr/bin/env python3
"""
Script para limpar o banco de dados Neo4j em lotes.
Evita problemas de memória com grandes volumes de dados.

Execução protegida (spec graph-ops-safety): a limpeza roda dentro de
`src.graph_ops_safety.destructive_guard`, que registra contagens por tipo de
relacionamento antes e depois e FALHA listando todo tipo reduzido com o
comando de restauração — apagar o banco nunca é sucesso silencioso.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Carregar variáveis de ambiente
load_dotenv()

from neo4j import GraphDatabase

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.constants import require_env
from src.graph_ops_safety import RelationshipLossError, destructive_guard

NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://127.0.0.1:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')

BATCH_SIZE = 5000


def clear_database_in_batches(driver):
    """Limpa todos os nós e relacionamentos do banco em lotes."""
    with destructive_guard(driver, "Limpeza total (scripts/utils/clear_neo4j.py)"):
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

    driver = None
    success = False
    try:
        # Setup de conexão isolado: só falhas aqui são "erro de conexão".
        try:
            driver = GraphDatabase.driver(
                NEO4J_URI,
                auth=(NEO4J_USER, NEO4J_PASSWORD)
            )

            # Testar conexão
            driver.verify_connectivity()
        except Exception as e:
            print(f"\n❌ Erro ao conectar ao Neo4j: {type(e).__name__}: {e}")
            sys.exit(1)

        print("Conexão estabelecida com sucesso!")

        # Limpar banco
        success = clear_database_in_batches(driver)

    except RelationshipLossError as e:
        # O relatório por tipo já foi impresso pelo guard; a limpeza é uma
        # operação destrutiva e a perda não pode terminar como sucesso.
        print(f"\n❌ FALHA: {e}")
        sys.exit(1)
    except Exception as e:
        # Falha durante a limpeza (guard, contagens ou DELETEs): reporta com a
        # mensagem correta em vez de atribuir tudo à conexão.
        print(f"\n❌ Erro durante a limpeza do banco: {type(e).__name__}: {e}")
        sys.exit(1)
    finally:
        if driver is not None:
            driver.close()

    if success:
        print("\n✅ Banco limpo com sucesso!")
        sys.exit(0)
    else:
        print("\n⚠️ AVISO: Ainda existem nós ou relacionamentos!")
        sys.exit(1)


if __name__ == '__main__':
    main()
