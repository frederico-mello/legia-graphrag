"""Varredura e redação de credenciais em textos de saída e de erro (regras.md §11, tarefa 1.4).

Os padrões são propositalmente específicos para não acusar hashes sha256 nem nomes de campos
(ex.: `"sha256": "..."`). A varredura é uma barreira final e não substitui a regra de não
escrever segredo em nenhum lugar.
"""

from __future__ import annotations

import re

MARCADOR_REDACAO = "[REDIGIDO]"

PADROES_CREDENCIAL: tuple[tuple[str, re.Pattern[str]], ...] = (
    # esquema://usuario:senha@host, incluindo usuário vazio (neo4j://:senha@host)
    ("uri_com_credencial", re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://[^\s/@:]*:[^\s/@]+@")),
    # atribuição de senha ou segredo, em texto, JSON ou variável de ambiente
    (
        "atribuicao_de_senha_ou_segredo",
        re.compile(
            # sem letra ou dígito antes da palavra-chave: pega LEGIAG_LEITURA_SENHA=..., mas não contrassenha: ...
            r"(?i)(?<![^\W_])(?:senha|password|passwd|secret|segredo|api[_-]?key|token)[\"']?\s*[:=]\s*[\"']?[^\s\"',}\]]{4,}"
        ),
    ),
    # senha literal em Cypher, como em `SET PLAINTEXT PASSWORD 'valor'`
    ("senha_literal_em_cypher", re.compile(r"(?i)\bPASSWORD\s+['\"][^'\"]+['\"]")),
    ("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}")),
)


def padroes_encontrados(texto: str) -> list[str]:
    """Nomes dos padrões de credencial presentes no texto. Nunca devolve o trecho casado."""
    return [nome for nome, padrao in PADROES_CREDENCIAL if padrao.search(texto)]


def redigir(texto: str) -> str:
    """Substitui qualquer trecho casado por marcador fixo, para mensagens de erro e manifestos."""
    resultado = texto
    for _nome, padrao in PADROES_CREDENCIAL:
        resultado = padrao.sub(MARCADOR_REDACAO, resultado)
    return resultado
