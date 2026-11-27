"""Varredura e redação de credenciais (regras.md §11, tarefa 1.4).

Dois escopos, pela decisão A do Maestro sobre a revisão (B2):

- saídas do sistema (manifesto, relações, CSV e mensagens de falha): todos os padrões genéricos e
  a URI com credencial abortam a publicação, e também a ocorrência exata do valor da senha configurada;
- campos de texto do corpus (normas.jsonl): a URI com credencial e a ocorrência exata da senha
  abortam, mas padrões genéricos (ex.: 'senha: X') não, porque são texto legítimo da fonte. Esses
  padrões são contados por campo no manifesto, sem o trecho casado e sem o valor da senha.

Nenhuma função devolve o trecho casado nem o valor da senha. O nome do padrão genérico não contém
uma palavra-chave seguida de ':' ou '=', para que o próprio manifesto não case com a varredura.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any, Iterable, Sequence

MARCADOR_REDACAO = "[REDIGIDO]"
NOME_URI = "uri_com_credencial"
NOME_VALOR_EXATO = "valor_exato_do_segredo_configurado"

PADROES_CREDENCIAL: tuple[tuple[str, re.Pattern[str]], ...] = (
    # esquema://usuario:senha@host, incluindo usuário vazio (neo4j://:senha@host)
    (NOME_URI, re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://[^\s/@:]*:[^\s/@]+@")),
    # atribuição de senha ou segredo em texto, JSON ou variável de ambiente.
    # `(?<![^\W_])` não casa palavra-chave dentro de outra palavra (ex.: 'contrassenha: 998877')
    # e aceita variável com prefixo de underscore (ex.: NEO4J_LEITURA_PASSWORD=...).
    (
        "atribuicao_de_credencial",
        re.compile(
            r"(?i)(?<![^\W_])(?:senha|password|passwd|secret|segredo|api[_-]?key|token)[\"']?\s*[:=]\s*[\"']?[^\s\"',}\]]{4,}"
        ),
    ),
    # senha literal em Cypher, como em `SET PLAINTEXT PASSWORD 'valor'`
    ("senha_literal_em_cypher", re.compile(r"(?i)\bPASSWORD\s+['\"][^'\"]+['\"]")),
    ("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}")),
)
PADRAO_POR_NOME: dict[str, re.Pattern[str]] = dict(PADROES_CREDENCIAL)
NOMES_GENERICOS: tuple[str, ...] = tuple(nome for nome, _p in PADROES_CREDENCIAL if nome != NOME_URI)


def _formas_do_valor(valor: str) -> tuple[str, ...]:
    """O valor cru e a forma escapada em JSON, para casar dentro de linhas JSONL."""
    return tuple({valor, json.dumps(valor, ensure_ascii=False)[1:-1]})


def contem_valor_exato(texto: str, valores: Sequence[str]) -> bool:
    return any(forma in texto for valor in valores if valor for forma in _formas_do_valor(valor))


def padroes_encontrados(texto: str) -> list[str]:
    """Nomes de todos os padrões presentes no texto. Nunca devolve o trecho casado."""
    return [nome for nome, padrao in PADROES_CREDENCIAL if padrao.search(texto)]


def achados_saida_sistema(texto: str, valores_exatos: Sequence[str] = ()) -> list[str]:
    """Saída do sistema: todos os padrões e a ocorrência exata do valor configurado."""
    nomes = padroes_encontrados(texto)
    if contem_valor_exato(texto, valores_exatos):
        nomes.append(NOME_VALOR_EXATO)
    return nomes


def analisar_texto_corpus(texto: str, valores_exatos: Sequence[str] = ()) -> tuple[list[str], dict[str, int]]:
    """Texto do corpus: (abortos, contagens genéricas). Abortos são URI com credencial e valor exato."""
    abortos: list[str] = []
    if PADRAO_POR_NOME[NOME_URI].search(texto):
        abortos.append(NOME_URI)
    if contem_valor_exato(texto, valores_exatos):
        abortos.append(NOME_VALOR_EXATO)
    contagens: dict[str, int] = {}
    for nome in NOMES_GENERICOS:
        total = sum(1 for _ in PADRAO_POR_NOME[nome].finditer(texto))
        if total:
            contagens[nome] = total
    return abortos, contagens


def varrer_registros_corpus(registros: Iterable[Any], valores_exatos: Sequence[str] = ()) -> dict[str, Any]:
    """Varre as strings de cada registro por caminho de campo, por exemplo `chunks[].texto`."""
    abortos: dict[str, list[str]] = {}
    contagens: dict[str, Counter] = {}
    campos_varridos = 0

    def caminhar(valor: Any, caminho: str) -> None:
        nonlocal campos_varridos
        if isinstance(valor, str):
            campos_varridos += 1
            ab, cont = analisar_texto_corpus(valor, valores_exatos)
            for nome in ab:
                lista = abortos.setdefault(caminho, [])
                if nome not in lista:
                    lista.append(nome)
            for nome, total in cont.items():
                contagens.setdefault(caminho, Counter())[nome] += total
        elif isinstance(valor, dict):
            for chave, sub in valor.items():
                caminhar(sub, f"{caminho}.{chave}" if caminho else str(chave))
        elif isinstance(valor, list):
            for item in valor:
                caminhar(item, f"{caminho}[]")

    for registro in registros:
        caminhar(registro, "")
    return {
        "campos_varridos": campos_varridos,
        "abortos": abortos,
        "contagens_por_campo": {c: dict(sorted(k.items())) for c, k in sorted(contagens.items())},
    }


def varrer_jsonl_corpus(texto_jsonl: str, valores_exatos: Sequence[str] = ()) -> dict[str, Any]:
    """JSONL do corpus. Linha que não é JSON é varrida como saída do sistema (falha fechada)."""
    registros: list[Any] = []
    invalidas: dict[str, list[str]] = {}
    for numero, linha in enumerate(texto_jsonl.splitlines(), start=1):
        if not linha.strip():
            continue
        try:
            registros.append(json.loads(linha))
        except json.JSONDecodeError:
            achados = achados_saida_sistema(linha, valores_exatos)
            if achados:
                invalidas[f"linha {numero} (não JSON)"] = achados
    resultado = varrer_registros_corpus(registros, valores_exatos)
    resultado["abortos"].update(invalidas)
    return resultado


def redigir(texto: str, valores_exatos: Sequence[str] = ()) -> str:
    """Substitui cada trecho casado por marcador fixo, para mensagens de erro e manifestos de falha."""
    resultado = texto
    for valor in valores_exatos:
        if valor:
            resultado = resultado.replace(valor, MARCADOR_REDACAO)
    for _nome, padrao in PADROES_CREDENCIAL:
        resultado = padrao.sub(MARCADOR_REDACAO, resultado)
    return resultado
