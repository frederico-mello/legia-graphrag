"""
Enriquecimento: Keywords via TF-IDF.
"""

import logging

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .progress import ProgressBar

logger = logging.getLogger(__name__)

# Stop words em português — lista explícita necessária porque
# scikit-learn >= 1.2 removeu as listas built-in de stop words
# (apenas 'english' permanece). Ver:
# https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html
PORTUGUESE_STOP_WORDS = [
    "a",
    "às",
    "ao",
    "aos",
    "aquela",
    "aquelas",
    "aquele",
    "aqueles",
    "aquilo",
    "as",
    "até",
    "com",
    "como",
    "da",
    "das",
    "de",
    "dela",
    "delas",
    "dele",
    "deles",
    "depois",
    "do",
    "dos",
    "e",
    "é",
    "ela",
    "elas",
    "ele",
    "eles",
    "em",
    "entre",
    "era",
    "essa",
    "essas",
    "esse",
    "esses",
    "esta",
    "estamos",
    "estas",
    "estava",
    "estavam",
    "este",
    "esteja",
    "estejam",
    "estejamos",
    "estes",
    "esteve",
    "estive",
    "estivemos",
    "estiver",
    "estivera",
    "estiveram",
    "estiverem",
    "estivermos",
    "estivesse",
    "estivessem",
    "estivéssemos",
    "estivéramos",
    "estou",
    "está",
    "estávamos",
    "estão",
    "eu",
    "foi",
    "fomos",
    "for",
    "fora",
    "foram",
    "forem",
    "formos",
    "fosse",
    "fossem",
    "fôssemos",
    "fôramos",
    "fui",
    "há",
    "haja",
    "hajam",
    "hajamos",
    "havemos",
    "haver",
    "havia",
    "haviam",
    "houve",
    "houvemos",
    "houver",
    "houvera",
    "houveram",
    "houverem",
    "houvermos",
    "houvesse",
    "houvessem",
    "houvéssemos",
    "houvéramos",
    "isso",
    "isto",
    "já",
    "lhe",
    "lhes",
    "mais",
    "mas",
    "me",
    "mesmo",
    "meu",
    "meus",
    "minha",
    "minhas",
    "muito",
    "na",
    "nas",
    "nem",
    "no",
    "nos",
    "nossa",
    "nossas",
    "nosso",
    "nossos",
    "num",
    "numa",
    "não",
    "nós",
    "o",
    "os",
    "ou",
    "para",
    "pela",
    "pelas",
    "pelo",
    "pelos",
    "por",
    "qual",
    "quando",
    "que",
    "quem",
    "são",
    "se",
    "seja",
    "sejam",
    "sejamos",
    "sem",
    "sendo",
    "ser",
    "seria",
    "seriam",
    "seu",
    "seus",
    "sob",
    "sobre",
    "sua",
    "suas",
    "tal",
    "também",
    "te",
    "tem",
    "temos",
    "tenha",
    "tenham",
    "tenhamos",
    "tenho",
    "ter",
    "teria",
    "teriam",
    "teu",
    "teus",
    "teve",
    "tinha",
    "tinham",
    "tive",
    "tivemos",
    "tiver",
    "tivera",
    "tiveram",
    "tiverem",
    "tivermos",
    "tivesse",
    "tivessem",
    "tivéssemos",
    "tivéramos",
    "tu",
    "tua",
    "tuas",
    "tém",
    "tínhamos",
    "um",
    "uma",
    "você",
    "vocês",
    "vos",
    "à",
    "às",
]


def extract_keywords_tfidf(
    texts: list, top_n: int = 50, min_freq: float = 0.01
) -> list:
    """
    Extrai keywords usando TF-IDF (versao otimizada com sparse matrix .A1).

    Args:
        texts: Lista de textos para analise.
        top_n: Numero maximo de keywords a retornar.
        min_freq: Frequencia minima normalizada (0.0 a 1.0).

    Returns:
        Lista de tuples (termo, freq_normalizada).
    """
    if not texts:
        return []

    texts = [t for t in texts if t and isinstance(t, str) and len(t.strip()) > 0]
    if not texts:
        return []

    try:
        vectorizer = TfidfVectorizer(
            max_features=top_n * 2,
            stop_words=PORTUGUESE_STOP_WORDS,
            ngram_range=(1, 2),
            min_df=2,
            max_df=0.95,
        )

        tfidf_matrix = vectorizer.fit_transform(texts)
        feature_names = vectorizer.get_feature_names_out()

        # Usa mean() em sparse matrix para eficiencia (evita toarray())
        # csr_matrix tem .mean() em runtime; a classe base spmatrix nao o declara
        term_freq = np.asarray(tfidf_matrix.mean(axis=0)).ravel()  # type: ignore[attr-defined]

        keywords = list(zip(feature_names, term_freq))
        keywords.sort(key=lambda x: x[1], reverse=True)

        filtered = [
            (term, round(freq, 6)) for term, freq in keywords if freq >= min_freq
        ][:top_n]

        return filtered

    except Exception as e:
        logger.debug("Erro na extracao TF-IDF: %s", e)
        return []


def enrich_keywords(driver):
    """
    Cria nos Keyword a partir dos textos dos Chunks usando TF-IDF.

    Extrai as keywords mais relevantes de todos os chunks e cria
    os nos Keyword com propriedade freq_normalizada.
    """
    print("\n🔑 Criando nos Keyword via TF-IDF...")

    with driver.session() as session:
        # Verifica se ha chunks primeiro
        print("  📥 Verificando chunks...")
        check_query = """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
        RETURN count(c) AS count
        """

        result = session.run(check_query)
        record = list(result)
        chunk_count = record[0]["count"] if record else 0

        if chunk_count == 0:
            print("  ⚠️ Nenhum chunk encontrado. Pulando extracao de keywords.")
            return 0

        print(f"  📊 Encontrados {chunk_count} chunks, buscando conteudos...")

        query = """
        MATCH (c:Chunk)
        WHERE c.content IS NOT NULL AND c.content <> ''
        RETURN c.content AS content
        """
        result = session.run(query)
        contents = [record["content"] for record in result]

        if not contents:
            print("  ⚠️ Nenhum conteudo encontrado nos chunks")
            return 0

        print(f"  📊 Processando {len(contents)} chunks...")

        keywords = extract_keywords_tfidf(contents, top_n=100, min_freq=0.001)

        if not keywords:
            print("  ⚠️ Nenhuma keyword extraida")
            return 0

        print(f"  🔑 {len(keywords)} keywords extraidas")

        pbar = ProgressBar(
            total=1,  # Apenas 1 batch query
            description="Criando nos Keyword (UNWIND)",
            unit="batch",
        )

        # Otimizacao: UNWIND batch insert em vez de N queries individuais
        created = 0
        try:
            result = session.run(
                """
                UNWIND $keywords AS kw
                MERGE (k:Keyword {termo: kw.termo})
                SET k.freq_normalizada = kw.freq
                RETURN count(k) AS created
            """,
                keywords=[{"termo": termo, "freq": freq} for termo, freq in keywords],
            )
            record = result.single()
            created = record["created"] if record else len(keywords)
        except Exception as e:
            logger.error("Erro no UNWIND batch de Keywords: %s", e)

        pbar.update(1)
        pbar.close()
        return created
