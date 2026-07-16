"""
Re-run Artigo extraction with composite (id_norma, numero) key.
Drops existing Artigo nodes and HAS_ARTIGO edges, then re-creates them.
"""
import io
import os
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from dotenv import load_dotenv
from neo4j import GraphDatabase

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

load_dotenv()
uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
user = os.getenv("NEO4J_USER", "neo4j")
pwd = os.getenv("NEO4J_PASSWORD", "password")
driver = GraphDatabase.driver(uri, auth=(user, pwd))

print("=== Reconstruindo nos Artigo com chave composta (id_norma, numero) ===")

with driver.session() as s:
    print("\n1. Dropando nos Artigo e arestas HAS_ARTIGO antigas...")
    s.run("MATCH (a:Artigo) DETACH DELETE a")
    print("   OK")

    print("\n2. Listando constraints de Artigo...")
    r = s.run("SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties")
    constraints_listed = []
    for rec in r:
        if "Artigo" in (rec.get("labelsOrTypes") or []):
            constraints_listed.append(rec.get("name"))
    print(f"   Encontradas: {constraints_listed}")

    print("\n3. Removendo constraints antigas de Artigo...")
    for cn in constraints_listed:
        try:
            s.run(f"DROP CONSTRAINT {cn} IF EXISTS")
            print(f"   Droped: {cn}")
        except Exception as e:
            print(f"   Erro ao dropar {cn}: {e}")

    print("\n4. Criando nova constraint (id_norma, numero) IS NODE KEY...")
    try:
        s.run(
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Artigo) "
            "REQUIRE (n.id_norma, n.numero) IS NODE KEY"
        )
        print("   OK")
    except Exception as e:
        print(f"   Aviso: {e}")

print("\n5. Re-rodando extracao de artigos...")
from src.enrich.articles import extract_articles_batch
n = extract_articles_batch(driver)
print(f"\n   {n} artigos unicos criados")

print("\n6. Verificando fan-out pos-reconstrucao...")
with driver.session() as s:
    r = s.run(
        """
        MATCH (a:Artigo)<-[r:HAS_ARTIGO]-()
        WITH a, count(r) AS fanout
        RETURN avg(fanout) AS avg, max(fanout) AS max,
               count(a) AS total,
               sum(CASE WHEN fanout > 1 THEN 1 ELSE 0 END) AS compartilhados
        """
    ).single()
    print(f"   Total Artigos:        {r['total']}")
    print(f"   Fan-out medio:        {r['avg']:.2f}")
    print(f"   Fan-out max:          {r['max']}")
    print(f"   Compartilhados (>1):  {r['compartilhados']}")

    r = s.run("MATCH ()-[r:HAS_ARTIGO]->() RETURN count(r) AS c").single()
    print(f"   Total arestas HAS_ARTIGO: {r['c']}")

driver.close()
print("\n[OK] Reconstrucao concluida")
