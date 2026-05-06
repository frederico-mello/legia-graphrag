"""
Enriquecimento: Temas e Orgaos - Criacao de nos a partir de listas pre-definidas.

Usa UNWIND para batch insert em vez de queries individuais por no.
"""

import logging

logger = logging.getLogger(__name__)


def enrich_themes(driver):
    """
    Cria nos Tema a partir de uma lista pre-definida.

    Lista de temas extraidos da analise do conteudo.
    Usa UNWIND para criar todos os temas em uma unica query.
    """
    print("\n🎯 Criando nos Tema...")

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

    with driver.session() as session:
        try:
            result = session.run(
                """
                UNWIND $nomes AS nome
                MERGE (t:Tema {nome: nome})
                RETURN count(t) AS created
            """,
                nomes=themes,
            )
            record = list(result)
            created = record[0]["created"] if record else 0
        except Exception as e:
            logger.debug("Erro no batch UNWIND de temas: %s", e)
            created = 0

    print(f"  ✅ {created} temas criados")
    return created


def enrich_orgaos(driver):
    """
    Cria nos Orgao a partir de uma lista pre-definida.

    Lista de orgaos organizacionais extraidos da analise do conteudo.
    Usa UNWIND para criar todos os orgaos em uma unica query.
    """
    print("\n🏛️  Criando nos Orgao...")

    orgaos = [
        "unesp",
        "faculdade de odontologia",
        "faculdade de ciencias",
        "instituto de artes",
        "instituto de fisica",
        "instituto de geociencias",
        "instituto de matematica, estatistica e ciencia da computacao",
        "instituto de psicologia",
        "instituto de quimica",
        "faculdade de ciencias agrarias",
        "campus de araraquara",
        "campus de marilia",
        "campus de guaratingueta",
    ]

    with driver.session() as session:
        try:
            result = session.run(
                """
                UNWIND $nomes AS nome
                MERGE (o:Orgao {nome: nome})
                RETURN count(o) AS created
            """,
                nomes=orgaos,
            )
            record = list(result)
            created = record[0]["created"] if record else 0
        except Exception as e:
            logger.debug("Erro no batch UNWIND de orgaos: %s", e)
            created = 0

    print(f"  ✅ {created} orgaos criados")
    return created
