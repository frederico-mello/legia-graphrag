"""CLI offline do Estágio 1 e verificação de reensaio byte a byte."""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from threadpoolctl import threadpool_info, threadpool_limits

from src.normative_cluster.analises_rivais import LIMIAR_FRAC_ESTRATOS
from src.normative_cluster.backup_rq1 import PERFIL as PERFIL_EXPLORATORIO
from src.normative_cluster.contrato import canonico, serializar_jsonl
from src.normative_cluster.diagnostico_normativo import DECISAO, NULO, analisar_l1
from src.normative_cluster.diretorio import (
    CaminhoNaoConfinado, DiretorioExecucao, ErroDiretorioEstudo, preparar_destino, serializar_json, sha256_bytes,
)
from src.normative_cluster.entrada_exploratoria import ler_exploratorio
from src.normative_cluster.entrada_l1 import EntradaL1, ler_l1
from src.normative_cluster.mascara import referencia_mascara
from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO
from src.normative_cluster.validacao_retrato import _diretorio, _fechar, _inteiro, _json, _ler
from src.normative_cluster.versoes import coletar_versoes

PRODUTOS_V1 = frozenset({
    "auditoria.json", "universos.json", "exclusoes.json", "grafo.json", "relacoes.jsonl",
    "concordancia_extratores.json", "vetores.json", "particoes.json", "metricas.json",
    "nulo_permutacao.json", "caracterizacao.json", "relatorio.md",
})
PRODUTOS_V2 = PRODUTOS_V1 | {"normalizacao_direcao.json"}
# Schema 3 (desvio de 2026-11-29, grupo 8): rivais (d) e (e) de H1.2, evidência bilateral e consistência temporal.
PRODUTOS = PRODUTOS_V2 | {
    "vetorizacao_mascarada.json", "nulo_estratificado.json", "leitura_h12.json",
    "evidencia_bilateral.json", "consistencia_temporal.json",
}
PRODUTOS_POR_SCHEMA = {"1": PRODUTOS_V1, "2": PRODUTOS_V2, "3": PRODUTOS}
SCHEMA_VERSION = "3"
MANIFESTO = "manifest.json"
CHECKSUM = "manifest.sha256"
RECIBO = "recibo.json"
PREFIXO_EXPLORATORIO = "exploratorio-rq1-"


class ReensaioDivergente(ValueError):
    """A integridade dos bundles ou a igualdade de seus bytes falhou."""


def _codigo() -> dict:
    pasta = Path(__file__).resolve().parent
    commit = subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD"], cwd=pasta, capture_output=True, check=True, text=True,
    ).stdout.strip()
    arquivos = {p.name: sha256_bytes(p.read_bytes()) for p in pasta.glob("*.py")}
    return {"git_sha": commit, "fontes_sha256": sha256_bytes(serializar_json(arquivos))}


def _ambiente_numerico() -> dict:
    bibliotecas = [{k: v for k, v in info.items() if k != "filepath"} for info in threadpool_info()]
    return {
        "sistema": platform.system(), "arquitetura": platform.machine(), "threads_limite": 1,
        "bibliotecas": sorted(bibliotecas, key=canonico), "threadpoolctl": version("threadpoolctl"),
    }


def _serializar_produto(nome: str, produto) -> bytes:
    if nome.endswith(".jsonl"):
        return serializar_jsonl(produto)
    if nome.endswith(".md"):
        return produto
    return serializar_json(produto)


def executar(pacote: Path, raiz: Path, exec_id: str, *, chave_publica: Path, fingerprint: str,
             base_sha256: str, perfil: str) -> Path:
    return _executar(pacote, raiz, exec_id, lambda: ler_l1(
        pacote, chave_publica=chave_publica, fingerprint=fingerprint, base_sha256=base_sha256, perfil=perfil,
    ))


def executar_exploratorio(pacote: Path, raiz: Path, exec_id: str, *, envelope_sha256: str) -> Path:
    return _executar(pacote, raiz, PREFIXO_EXPLORATORIO + exec_id,
                     lambda: ler_exploratorio(pacote, envelope_sha256))


def _executar(pacote: Path, raiz: Path, exec_id: str, carregar) -> Path:
    destino = preparar_destino(raiz, exec_id)
    pacote_abs = Path(os.path.abspath(pacote))
    if pacote_abs == destino or pacote_abs in destino.parents or destino in pacote_abs.parents:
        raise CaminhoNaoConfinado("entrada e saída sobrepostas")
    entrada: EntradaL1 = carregar()
    exploratorio = entrada.proveniencia["perfil"] == PERFIL_EXPLORATORIO
    agora = datetime.now(timezone.utc)
    codigo = _codigo()
    with threadpool_limits(limits=1):
        produtos = analisar_l1(entrada)
        ambiente = _ambiente_numerico()
    if produtos.keys() != PRODUTOS:
        raise ValueError("inventário dos produtos não corresponde ao contrato do Estágio 1")
    manifesto = {
        "schema_version": SCHEMA_VERSION, "estado": "concluido", "estagio": 1, "decisao": DECISAO,
        "unidade": "norma", "codigo": codigo, "versoes": coletar_versoes(), "ambiente_numerico": ambiente,
        "proveniencia": entrada.proveniencia, "congelamento": entrada.congelados,
        "parametros": {k: v for k, v in PARAMETROS_DO_ESTUDO.items() if k != "amostragem"},
        "parametros_tfidf_efetivos": produtos["vetores.json"]["parametros"],
        "nulo_permutacao": {**NULO, "versao_gerador": version("numpy")},
        "analises_desvio_2026_11_29": {
            "mascara": referencia_mascara(),
            "nulo_mascarado": {**NULO, "versao_gerador": version("numpy")},
            "nulo_estratificado": {
                **NULO, "versao_gerador": version("numpy"), "estratos": ["tipo", "decada"],
                "decada": "ano // 10", "estratos_unitarios": "fixos", "limiar_frac_estratos_permutaveis": LIMIAR_FRAC_ESTRATOS,
            },
        },
    }
    with DiretorioExecucao(raiz, exec_id, agora=agora) as saida:
        arquivos = {}
        for nome, produto in sorted(produtos.items()):
            dados = _serializar_produto(nome, produto)
            if exploratorio:
                nome = PREFIXO_EXPLORATORIO + nome
            arquivos[nome] = {"bytes": len(dados), "sha256": saida.escrever(nome, dados)}
        manifesto["arquivos"] = arquivos
        saida.escrever(CHECKSUM, _checksum(sha256_bytes(serializar_json(manifesto))))
        saida.escrever(RECIBO, serializar_json({
            "inicio_utc": agora.isoformat(), "exec_id": exec_id, "diretorio": str(destino),
            "pacote": str(pacote_abs), "pid": os.getpid(),
            **({"perfil": PERFIL_EXPLORATORIO} if exploratorio else {}),
        }))
        return saida.concluir(manifesto)


def _checksum(digest: str) -> bytes:
    return f"{digest}  {MANIFESTO}\n".encode("ascii")


def _hashes_bundle(caminho: Path) -> dict[str, str]:
    fd = _diretorio(caminho)
    try:
        dados = _ler(fd, MANIFESTO)
        digest = sha256_bytes(dados)
        if _ler(fd, CHECKSUM, len(_checksum(digest))) != _checksum(digest):
            raise ReensaioDivergente(f"checksum divergente em {MANIFESTO}")
        manifesto = _json(dados)
        if (not isinstance(manifesto, dict) or manifesto.get("schema_version") not in PRODUTOS_POR_SCHEMA
                or manifesto.get("estagio") != 1 or manifesto.get("estado") != "concluido"
                or not isinstance(manifesto.get("arquivos"), dict) or not isinstance(manifesto.get("proveniencia"), dict)):
            raise ReensaioDivergente("manifesto de reensaio inválido")
        exploratorio = manifesto["proveniencia"].get("perfil") == PERFIL_EXPLORATORIO
        inventario = PRODUTOS_POR_SCHEMA[manifesto["schema_version"]]
        esperados = {PREFIXO_EXPLORATORIO + nome for nome in inventario} if exploratorio else inventario
        if set(os.listdir(fd)) != esperados | {MANIFESTO, CHECKSUM, RECIBO} or manifesto["arquivos"].keys() != esperados:
            raise ReensaioDivergente("inventário do bundle divergente")
        hashes = {MANIFESTO: digest}
        for nome, meta in sorted(manifesto["arquivos"].items()):
            if not isinstance(meta, dict) or not _inteiro(meta.get("bytes")):
                raise ReensaioDivergente(f"metadados inválidos em {nome}")
            conteudo = _ler(fd, nome, meta["bytes"])
            digest = sha256_bytes(conteudo)
            if len(conteudo) != meta["bytes"] or digest != meta.get("sha256"):
                raise ReensaioDivergente(f"integridade divergente em {nome}")
            hashes[nome] = digest
        return hashes
    finally:
        _fechar(fd)


def comparar_reensaios(primeiro: Path, segundo: Path) -> dict[str, str]:
    if primeiro.samefile(segundo):
        raise ReensaioDivergente("o reensaio exige dois diretórios distintos")
    a, b = _hashes_bundle(primeiro), _hashes_bundle(segundo)
    divergentes = [nome for nome in sorted(a.keys() | b.keys()) if a.get(nome) != b.get(nome)]
    if divergentes:
        raise ReensaioDivergente("SHA-256 divergente: " + ", ".join(divergentes))
    return a


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)
    rodar = sub.add_parser("executar", help="verificar e analisar um pacote local")
    rodar.add_argument("pacote", type=Path)
    rodar.add_argument("raiz", type=Path)
    rodar.add_argument("exec_id")
    rodar.add_argument("--chave-publica", required=True, type=Path)
    rodar.add_argument("--fingerprint", required=True)
    rodar.add_argument("--base-sha256", required=True)
    rodar.add_argument("--perfil", choices=("fixture", "d3"), required=True)
    explorar = sub.add_parser("executar-exploratorio", help="analisar o retrato local de conveniência do RQ1")
    explorar.add_argument("pacote", type=Path)
    explorar.add_argument("raiz", type=Path)
    explorar.add_argument("exec_id")
    explorar.add_argument("--envelope-sha256", required=True)
    comparar = sub.add_parser("comparar", help="conferir dois bundles completos")
    comparar.add_argument("primeiro", type=Path)
    comparar.add_argument("segundo", type=Path)
    args = parser.parse_args()
    try:
        if args.comando == "executar":
            print(executar(
                args.pacote, args.raiz, args.exec_id, chave_publica=args.chave_publica,
                fingerprint=args.fingerprint, base_sha256=args.base_sha256, perfil=args.perfil,
            ))
        elif args.comando == "executar-exploratorio":
            print(executar_exploratorio(args.pacote, args.raiz, args.exec_id, envelope_sha256=args.envelope_sha256))
        else:
            for nome, digest in sorted(comparar_reensaios(args.primeiro, args.segundo).items()):
                print(f"{digest}  {nome}")
    except (ValueError, OSError, ErroDiretorioEstudo, subprocess.SubprocessError) as erro:
        parser.exit(1, f"Estágio 1 recusado: {erro}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
