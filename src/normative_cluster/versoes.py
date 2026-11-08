"""Versões efetivas do ambiente do estudo (tarefa 0.3, decisão D8 de regras.md §12).

As versões medidas em 08/11/2026 são a referência registrada. A coleta usa somente metadados
de distribuição (`importlib.metadata`) e não importa os pacotes, de modo que o comando não
carrega `src.enrich`, `neo4j` nem `dotenv`. Uma dependência ausente gera erro legível (código 2).
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from importlib import metadata
from typing import Callable, Sequence

PYTHON_MEDIDO = "3.12.3"
SERVIDOR_NEO4J_MEDIDO = "2026.04.0 enterprise"  # informativo: este comando não consulta o servidor

# Nome da distribuição -> versão medida em 08/11/2026 (regras.md §12, D8).
VERSOES_MEDIDAS: dict[str, str] = {
    "neo4j": "6.1.0",
    "scikit-learn": "1.8.0",
    "networkx": "3.6.1",
    "scipy": "1.17.1",
    "pandas": "3.0.2",
    "numpy": "2.4.4",
    "python-dotenv": "1.2.2",
}

CODIGO_OK = 0
CODIGO_DEPENDENCIA_AUSENTE = 2


def coletar_versoes(consulta: Callable[[str], str] | None = None) -> dict:
    """Compara as versões instaladas com as medidas. `consulta` existe para teste."""
    consultar = consulta or metadata.version
    dependencias = []
    ausentes = []
    for nome, medida in VERSOES_MEDIDAS.items():
        try:
            instalada: str | None = consultar(nome)
        except metadata.PackageNotFoundError:
            instalada = None
            ausentes.append(nome)
        if instalada is None:
            status = "ausente"
        elif instalada == medida:
            status = "igual"
        else:
            status = "divergente"
        dependencias.append({"nome": nome, "medida": medida, "instalada": instalada, "status": status})

    python_instalado = platform.python_version()
    return {
        "python": {
            "medido": PYTHON_MEDIDO,
            "instalado": python_instalado,
            "status": "igual" if python_instalado == PYTHON_MEDIDO else "divergente",
        },
        "servidor_neo4j": {"medido": SERVIDOR_NEO4J_MEDIDO, "verificado_por_este_comando": False},
        "dependencias": dependencias,
        "ausentes": ausentes,
    }


def _formatar_tabela(resultado: dict) -> str:
    linhas = [
        "Versões efetivas do estudo normativo (medidas em 08/11/2026, regras.md D8)",
        f"  python            medido={resultado['python']['medido']:<12} instalado={resultado['python']['instalado']:<12} {resultado['python']['status']}",
    ]
    for dep in resultado["dependencias"]:
        instalada = dep["instalada"] or "-"
        linhas.append(
            f"  {dep['nome']:<17} medido={dep['medida']:<12} instalado={instalada:<12} {dep['status']}"
        )
    linhas.append(
        f"  servidor neo4j    medido={SERVIDOR_NEO4J_MEDIDO} (não verificado por este comando)"
    )
    divergentes = [d["nome"] for d in resultado["dependencias"] if d["status"] == "divergente"]
    if divergentes:
        linhas.append(
            "AVISO: versões divergentes da medição de 08/11/2026: "
            + ", ".join(divergentes)
            + ". O manifesto registra as versões efetivas; a divergência não é corrigida em silêncio."
        )
    return "\n".join(linhas)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.normative_cluster versoes")
    parser.add_argument("--json", action="store_true", help="imprime o resultado em JSON")
    args = parser.parse_args(list(argv) if argv is not None else None)

    resultado = coletar_versoes()
    if resultado["ausentes"]:
        for nome in resultado["ausentes"]:
            print(
                f"ERRO: dependência ausente: {nome}. Instale as dependências do requirements.txt "
                f"(pip install -r requirements.txt) e rode novamente.",
                file=sys.stderr,
            )
        return CODIGO_DEPENDENCIA_AUSENTE

    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(_formatar_tabela(resultado))
    return CODIGO_OK
