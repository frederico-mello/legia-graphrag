"""
Enriquecimento: Temas e Orgaos - Criacao de nos a partir de listas pre-definidas.
"""

from neo4j import GraphDatabase


def enrich_themes(driver):
    """
    Cria nos Tema a partir de uma lista pre-definida.

    Lista de temas extraidos da analise do conteudo.
    """
    print("\n🎯 Criando nos Tema...")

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
    """
    Cria nos Orgao a partir de uma lista pre-definida.

    Lista de orgaos organizacionais extraidos da analise do conteudo.
    """
    print("\n🏛️  Criando nos Orgao...")

    orgaos = [
        "unesp", "faculdade de odontologia", "faculdade de ciencias",
        "instituto de artes", "instituto de fisica", "instituto de geociencias",
        "instituto de matematica, estatistica e ciencia da computacao",
        "instituto de psicologia", "instituto de quimica",
        "faculdade de ciencias agrarias", "campus de araraquara",
        "campus de marilia", "campus de guaratingueta",
    ]

    created = 0
    with driver.session() as session:
        for orgao in orgaos:
            try:
                session.run('MERGE (o:Orgao {nome: $nome})', nome=orgao)
                created += 1
            except Exception:
                pass

    print(f"  ✅ {created} orgaos criados")
    return created
