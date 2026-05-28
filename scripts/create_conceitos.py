#!/usr/bin/env python3
r"""
Script para criar nós Conceito a partir das normas jurídicas.

Este script:
1. Extrai conceitos jurídicos/administrativos das normas usando heurísticas
2. Gera embeddings para cada conceito (1024d - BAAI/bge-m3)
3. Cria nós Conceito no Neo4j com índice vetorial

Uso:
    python create_conceitos.py [--batch-size 50] [--dry-run]

Dependências:
    - neo4j>=5.0
    - sentence-transformers (para gerar embeddings)
    - python-dotenv
"""

import argparse
import logging
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from dotenv import load_dotenv
from neo4j import GraphDatabase

from src.constants import require_env

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Carrega variáveis de ambiente
load_dotenv()

# ============================================================================
# Configurações
# ============================================================================

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
EMBEDDING_DIMENSION = int(os.getenv("EMBEDDING_DIMENSION", "1024"))

BATCH_SIZE = int(os.getenv("CONCEITOS_BATCH_SIZE", "50"))


@dataclass
class ConceitoInfo:
    """Informações de um conceito extraído"""

    nome: str
    definicao: str
    categoria: str  # jurídico, administrativo, acadêmico
    contexto: str  # texto de onde foi extraído


@dataclass
class ConceitosStats:
    """Estatísticas da criação de conceitos"""

    conceitos_created: int = 0
    conceitos_skipped: int = 0
    batches_processed: int = 0
    errors: int = 0


# ============================================================================
# Padrões para extração de conceitos
# ============================================================================

# Conceitos jurídicos comuns em legislação brasileira
CONCEITOS_JURIDICOS = {
    "legal": [
        "lei",
        "decreto",
        "resolução",
        "portaria",
        "deliberação",
        "instrução normativa",
        "norma",
        "regulamento",
        "regulamentação",
        "legislação",
        "ato normativo",
        "direito",
        "dever",
        "obrigação",
        "responsabilidade",
        "sanção",
        "penalidade",
        "multa",
        "indenização",
        "ressarcimento",
        "compensação",
        "recurso",
        "apelação",
        "revisão",
        "reconsideração",
        "prazo",
        "termo",
        "vigência",
        "validade",
        "eficácia",
        "publicação",
        "vigência",
        "vacância",
        "revogação",
        "interpretação",
        "aplicação",
        "interpretação",
        "construção",
        "conflito",
        "antinomia",
        "hierarquia",
        "precedente",
        "interesse público",
        "bem comum",
        "utilidade pública",
        "administração pública",
        "gestão pública",
        "serviço público",
        "órgão",
        "entidade",
        "autarquia",
        "fundação",
        "empresa pública",
        "cargo",
        "função",
        "emprego",
        "servidor",
        "funcionário",
        "titular",
        "interino",
        "substituto",
        "temporário",
    ],
    "administrativo": [
        "matrícula",
        "inscrição",
        "registro",
        "cadastro",
        "transferência",
        "movimentação",
        "redistribuição",
        "licença",
        "afastamento",
        "dispensa",
        "exoneração",
        "férias",
        "folga",
        "descanso",
        "intervalo",
        "remuneração",
        "salário",
        "vencimento",
        "proventos",
        "benefício",
        "auxílio",
        "bolsa",
        "estipêndio",
        "avaliação",
        "desempenho",
        "progressão",
        "promoção",
        "capacitação",
        "treinamento",
        "desenvolvimento",
        "convênio",
        "acordo",
        "termo",
        "contrato",
        "licitação",
        "contratação",
        "adjudicação",
        "homologação",
        "gestão",
        "administração",
        "coordenação",
        "supervisão",
        "planejamento",
        "execução",
        "controle",
        "monitoramento",
        "documento",
        "relatório",
        "ata",
        "certidão",
        "declaração",
        "protocolo",
        "processo",
        "expediente",
        "trâmite",
        "autorização",
        "permissão",
        "licença",
        "concessão",
        "vínculo",
        "relação",
        "contrato",
        "convênio",
    ],
    "academico": [
        "graduação",
        "pós-graduação",
        "mestrado",
        "doutorado",
        "disciplina",
        "curso",
        "módulo",
        "unidade",
        "professor",
        "docente",
        "pesquisador",
        "orientador",
        "aluno",
        "estudante",
        "discente",
        "graduando",
        "turma",
        "coorte",
        "grupo",
        "classe",
        "aula",
        "semestre",
        "período",
        "ano letivo",
        "aprovação",
        "reprovação",
        "dependência",
        "recuperação",
        "frequência",
        "presença",
        "ausência",
        "falta",
        "nota",
        "conceito",
        "conceito",
        "score",
        "bolsa",
        "auxílio",
        "estágio",
        "monitoria",
        "pesquisa",
        "extensão",
        "ensino",
        "graduação",
        "tese",
        "dissertação",
        "monografia",
        "artigo",
        "laboratório",
        "laboratório",
        "laboratório",
        "sala",
        "café",
        "cantina",
        "refeitório",
        "moradia",
        "bolsa",
        "auxílio",
        "transporte",
        "moradia",
    ],
}

# Padrões regex para extrair definições do texto
DEFINICAO_PATTERNS = [
    # "Considera-se X como Y"
    re.compile(
        r"considera[_-]?se\s+(?:como\s+)?(\w+)\s+(?:aquele\s+)?(?:que|qual|quem)\s+(.{10,150}?)(?:\.|;|$)",
        re.IGNORECASE,
    ),
    # "Entende-se por X..."
    re.compile(
        r"entende[_-]?se\s+por\s+(\w+)\s+(?:o\s+)?(.{10,150}?)(?:\.|;|$)", re.IGNORECASE
    ),
    # "Para os efeitos desta lei/portaria/decreto, X significa Y"
    re.compile(
        r"para\s+os\s+efeitos\s+(?:desta|deste)\s+\w+\s*,\s*(\w+)\s+(?:significa|é\s+considerado|equivale)\s+(.{10,150}?)(?:\.|;|$)",
        re.IGNORECASE,
    ),
    # "X: definição" (parágrafo que começa com o termo seguido de dois pontos)
    re.compile(r"^(\w{3,50})\s*[:\-]\s*(.{20,200}?)$", re.MULTILINE | re.IGNORECASE),
    # "Art. X - Définições" seguido de alíneas
    re.compile(
        r"(?:art(?:igo)?\.?\s*\d+)?.*?defini[çc][ãa]o(?:es)?.*?(?:a\)\s*|b\)\s*|i\)\s*|ii\)\s*)?(\w{3,50})\s*[:\-]\s*(.{10,150}?)(?:\.|;|$)",
        re.IGNORECASE,
    ),
]


class ConceitoExtractor:
    """Extrator de conceitos jurídicos/administrativos das normas"""

    def __init__(self):
        # Prepara padrões de категориза
        self._all_concepts: Set[str] = set()
        for category, terms in CONCEITOS_JURIDICOS.items():
            self._all_concepts.update(terms)

    def extract_conceitos_from_text(self, text: str) -> List[ConceitoInfo]:
        """
        Extrai conceitos do texto de uma norma.

        Args:
            text: Texto completo ou ementa da norma

        Returns:
            Lista de ConceitoInfo extraídos
        """
        conceitos = []
        text_lower = text.lower()

        # Extrai conceitos por categoria
        for categoria, termos in CONCEITOS_JURIDICOS.items():
            for termo in termos:
                # Verifica se o termo aparece no texto
                if termo in text_lower:
                    # Tenta encontrar uma definição no contexto
                    definicao = self._extract_definicao(text, termo)

                    conceito = ConceitoInfo(
                        nome=termo.capitalize(),
                        definicao=definicao
                        or f"Conceito relacionado a {termo} conforme legislação educacional",
                        categoria=categoria,
                        contexto=text[:200],  # Primeiros 200 chars como contexto
                    )
                    conceitos.append(conceito)

        # Remove duplicatas baseado no nome
        seen = set()
        unique_conceitos = []
        for c in conceitos:
            if c.nome.lower() not in seen:
                seen.add(c.nome.lower())
                unique_conceitos.append(c)

        return unique_conceitos

    def _extract_definicao(self, text: str, termo: str) -> str:
        """Tenta extrair uma definição para o termo no texto"""
        # Encontra o termo no texto e captura contexto ao redor
        pattern = re.compile(rf".{{0,50}}{re.escape(termo)}.{{0,100}}", re.IGNORECASE)
        match = pattern.search(text)

        if match:
            contexto = match.group(0)
            # Limpa o contexto
            contexto = re.sub(r"\s+", " ", contexto).strip()
            # Se o contexto é muito longo, resume
            if len(contexto) > 150:
                contexto = contexto[:147] + "..."
            return contexto

        return ""


class EmbeddingGenerator:
    """Gerador de embeddings para conceitos"""

    def __init__(self, model_name: str = EMBEDDING_MODEL):
        from sentence_transformers import SentenceTransformer

        logger.info(f"Carregando modelo de embedding: {model_name}")
        self.model = SentenceTransformer(model_name)
        self.dimension = EMBEDDING_DIMENSION

    def generate_embedding(self, text: str) -> List[float]:
        """Gera embedding para um texto"""
        embedding = self.model.encode(text, normalize_embeddings=True)
        return embedding.tolist()

    def generate_conceito_embedding(self, conceito: ConceitoInfo) -> List[float]:
        """Gera embedding para um conceito (nome + definição)"""
        combined_text = f"{conceito.nome}: {conceito.definicao}"
        return self.generate_embedding(combined_text)


class ConceitoWriter:
    """Writer para criar nós Conceito no Neo4j"""

    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        logger.info(f"Conectado ao Neo4j: {uri}")

    def close(self):
        """Fecha a conexão"""
        self.driver.close()

    def create_conceito(
        self, conceito: ConceitoInfo, embedding: List[float], dry_run: bool = False
    ) -> bool:
        """
        Cria um nó Conceito no Neo4j.

        Args:
            conceito: Informações do conceito
            embedding: Vetor de embedding (1024d)
            dry_run: Se True, não persiste no banco

        Returns:
            True se criado com sucesso
        """
        if dry_run:
            logger.info(f"  [DRY-RUN] Criaria Conceito: {conceito.nome}")
            return True

        with self.driver.session() as session:
            try:
                session.run(
                    """
                    MERGE (c:Conceito {nome: $nome})
                    SET c.definicao = $definicao,
                        c.categoria = $categoria,
                        c.contexto = $contexto,
                        c.embedding = $embedding,
                        c.created_at = datetime()
                """,
                    {
                        "nome": conceito.nome,
                        "definicao": conceito.definicao,
                        "categoria": conceito.categoria,
                        "contexto": conceito.contexto,
                        "embedding": embedding,
                    },
                )
                return True
            except Exception:
                logger.exception(f"  ❌ Erro ao criar conceito {conceito.nome}")
                return False

    def count_existing_conceitos(self) -> int:
        """Conta conceitos existentes no banco"""
        with self.driver.session() as session:
            result = session.run("MATCH (c:Conceito) RETURN count(c) AS count")
            record = list(result)
            return record[0]["count"] if record else 0

    def get_normas_for_conceito_extraction(
        self, batch_size: int = 50, offset: int = 0
    ) -> List[Dict]:
        """Busca normas para extração de conceitos"""
        with self.driver.session() as session:
            result = session.run(
                """
                MATCH (n:Norma)
                WHERE n.ementa IS NOT NULL OR n.full_text IS NOT NULL
                RETURN n.id_norma AS id_norma, n.ementa AS ementa, n.full_text AS full_text
                SKIP $offset
                LIMIT $batch_size
            """,
                offset=offset,
                batch_size=batch_size,
            )
            return [record.data() for record in result]


def process_conceitos(dry_run: bool = False, batch_size: int = BATCH_SIZE):
    """
    Processa todas as normas e cria conceitos.

    Args:
        dry_run: Se True, não persiste nada no banco
        batch_size: Tamanho do batch de normas a processar
    """
    logger.info(f"Iniciando criação de conceitos (dry_run={dry_run})")

    # Conecta ao Neo4j
    writer = ConceitoWriter(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)

    # Inicializa extrator (embedder é criado sob demanda)
    extractor = ConceitoExtractor()
    embedder: Optional[EmbeddingGenerator] = None

    stats = ConceitosStats()
    offset = 0

    # Contador inicial
    existing = writer.count_existing_conceitos()
    logger.info(f" Conceitos existentes no banco: {existing}")

    if dry_run:
        logger.info("  Modo DRY-RUN ativo - nada será persistido")

    while True:
        # Busca batch de normas
        normas = writer.get_normas_for_conceito_extraction(batch_size, offset)

        if not normas:
            logger.info("  Fim do processamento - não há mais normas")
            break

        logger.info(f" Processando batch {offset} a {offset + len(normas)}...")

        for norma_record in normas:
            ementa = norma_record.get("ementa") or ""
            full_text = norma_record.get("full_text") or ""

            # Combina ementa + início do texto completo
            text = f"{ementa} {full_text[:2000]}".strip()

            # Extrai conceitos
            conceitos = extractor.extract_conceitos_from_text(text)

            for conceito in conceitos:
                if dry_run:
                    logger.info(
                        f"  Conceito encontrado: {conceito.nome} ({conceito.categoria})"
                    )
                    stats.conceitos_skipped += 1
                else:
                    # Lazy-init do embedder na primeira vez que é usado
                    if embedder is None:
                        embedder = EmbeddingGenerator()

                    # Gera embedding
                    embedding = embedder.generate_conceito_embedding(conceito)

                    # Cria nó no banco
                    if writer.create_conceito(conceito, embedding):
                        stats.conceitos_created += 1
                        logger.debug(f"  ✅ Conceito criado: {conceito.nome}")
                    else:
                        stats.errors += 1

        stats.batches_processed += 1
        offset += batch_size

        # Log de progresso
        if stats.batches_processed % 5 == 0:
            logger.info(
                f"  Progresso: {stats.batches_processed} batches, "
                f"{stats.conceitos_created} conceitos criados, "
                f"{stats.conceitos_skipped} conceitos (dry-run)"
            )

    writer.close()

    logger.info("\n✅ Processamento concluído!")
    logger.info(f"   Conceitos criados: {stats.conceitos_created}")
    logger.info(f"   Conceitos (dry-run): {stats.conceitos_skipped}")
    logger.info(f"   Erros: {stats.errors}")
    logger.info(f"   Batches processados: {stats.batches_processed}")

    return stats


def main():
    """Função principal"""
    parser = argparse.ArgumentParser(
        description="Cria nós Conceito a partir das normas"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help=f"Tamanho do batch de normas (default: {BATCH_SIZE})",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Executa sem persistir no banco"
    )

    args = parser.parse_args()

    print("\n🚀 Iniciando criação de conceitos...")
    print(f"   Batch size: {args.batch_size}")
    print(f"   Dry-run: {args.dry_run}")
    print(f"   Neo4j: {NEO4J_URI}")

    try:
        process_conceitos(dry_run=args.dry_run, batch_size=args.batch_size)
    except Exception:
        logger.exception("Erro durante o processamento")
        raise


if __name__ == "__main__":
    main()
