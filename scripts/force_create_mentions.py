"""Cria MENTIONS (Norma -> Conceito) baseado em matches de texto."""
import sys
sys.path.insert(0, r"C:\Users\Frederico\workspace\legia-graphrag")
from src.legia_graphrag import get_neo4j_driver

d = get_neo4j_driver()
s = d.session()

print("Conectado. Contando Conceitos...")
r = s.run("MATCH (c:Conceito) RETURN c.nome AS nome").data()
print(f"  {len(r)} Conceitos:")
for row in r[:10]:
    print(f"   - {row['nome']}")
print()

# Para cada Conceito, encontra Normas cujo ementa menciona o nome do conceito
# e cria MENTIONS (ou reutiliza o existente)
created = 0
for row in r:
    nome = row['nome']
    # Match case-insensitive
    query = """
    MATCH (n:Norma)
    WHERE n.ementa IS NOT NULL
      AND toLower(n.ementa) CONTAINS toLower($nome)
    MATCH (c:Conceito {nome: $nome})
    MERGE (n)-[:MENTIONS]->(c)
    RETURN count(n) AS n_match
    """
    result = s.run(query, nome=nome)
    n_match = result.single()['n_match']
    if n_match > 0:
        created += n_match
        print(f"  {nome!r}: {n_match} normas")

print(f"\nTotal MENTIONS criados/atualizados: {created}")
s.close()
d.close()
