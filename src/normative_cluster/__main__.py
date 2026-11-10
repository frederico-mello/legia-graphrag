"""CLI do fluxo normativo (tarefa 4.1). Subcomandos, opções e códigos de saída documentados aqui.

Uso:
  python -m src.normative_cluster versoes [--json]
  python -m src.normative_cluster congelamento [--json]
  python -m src.normative_cluster exportar --fonte sintetica --exec-id ID [--raiz DIR] [--semente N]
                                           [--agora ISO8601_COM_FUSO] [--json]

- `versoes`: versões efetivas do ambiente (tarefa 0.3). Não lê base.
- `congelamento`: confere a cópia congelada da v1, as stopwords e o léxico (etapas (i) e (ii)). Não lê base.
- `exportar --fonte sintetica`: exporta o retrato sintético, com driver falso, para `<raiz>/normative-cluster-comparison/<ID>/`.
  A raiz vem de `--raiz`, ou de `LEGIAG_ESTUDO_HOME`, ou do padrão fora do repositório. O resultado é sintético, e o
  manifesto declara `ambiente: sintetico`. `--fonte real` não é habilitado neste lote (depende de D6 e de DI).

Códigos de saída (um por execução; falha nunca produz saída de sucesso parcial):
  0  sucesso
  1  uso inválido, ou falha não classificada (só o tipo da exceção é exibido)
  2  dependência ausente (`versoes`)
  3  congelamento divergente: cópia da v1, stopwords ou léxico não batem com o congelado, ou arquivo ausente
  4  retrato inconsistente: verificação de contrato falhou (o diretório recebe manifesto `falhou`)
  5  execução já existente: não há sobrescrita
  6  saída recusada: fora da raiz, symlink, ou dentro do repositório sem cobertura de ignore
  7  segredo detectado na saída: nada publicado
  8  fonte de leitura indisponível ou sem privilégio
  9  fonte real não habilitada neste lote; nenhuma conexão é tentada

Saídas em texto vão para stdout; diagnósticos vão para stderr, sem valores de segredo.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from src.normative_cluster import congelamento as cg
from src.normative_cluster import versoes
from src.normative_cluster.acesso import (
    AcessoLeitura,
    ConfiguracaoLeituraInvalida,
    ConsultaNaoPermitida,
    CredencialLeituraAusente,
    ErroAcesso,
    ErroDeLeitura,
    FonteIndisponivel,
    PermissaoNegadaNaLeitura,
    PrivilegioInsuficiente,
    TransacaoUnicaInviavel,
)
from src.normative_cluster.contrato import RetratoInconsistente
from src.normative_cluster.diretorio import (
    CaminhoNaoConfinado,
    ErroDiretorioEstudo,
    ExecucaoExistente,
    SaidaNaoIgnorada,
    SegredoNaSaida,
    raiz_configurada,
)
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.exportacao import exportar_retrato
from src.normative_cluster.lexico_verificacao import LexicoDivergente, TabelaSecao9Invalida
from src.normative_cluster.retrato_sintetico import SEMENTE_PADRAO, gerar_grafo_sintetico

CODIGO_OK = 0
CODIGO_USO = 1
CODIGO_DEPENDENCIA = 2
CODIGO_CONGELAMENTO = 3
CODIGO_RETRATO = 4
CODIGO_EXECUCAO_EXISTENTE = 5
CODIGO_SAIDA_RECUSADA = 6
CODIGO_SEGREDO = 7
CODIGO_FONTE = 8
CODIGO_FONTE_NAO_HABILITADA = 9

_FONTES = ("sintetica", "real")
# Recusas de congelamento: código 3, antes de qualquer reserva. Usadas por `congelamento` e por `exportar`.
ERROS_CONGELAMENTO = (cg.CongelamentoDivergente, LexicoDivergente, TabelaSecao9Invalida)


def _emitir(texto: str) -> None:
    print(texto, flush=True)


def _erro(mensagem: str) -> None:
    print(f"ERRO: {mensagem}", file=sys.stderr, flush=True)


def _congelamento(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.normative_cluster congelamento")
    parser.add_argument("--json", action="store_true", help="saída em JSON")
    args = parser.parse_args(list(argv))
    try:
        bloco = cg.bloco_congelamento()
    except ERROS_CONGELAMENTO as erro:
        _erro(f"congelamento não confere: {erro}")
        return CODIGO_CONGELAMENTO
    if args.json:
        _emitir(json.dumps(bloco, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        _emitir(f"congelamento conferido: regras v1 {bloco['regras']['sha256']}")
        _emitir(f"stopwords efetivas {bloco['stopwords_efetivas']['sha256']} ({bloco['stopwords_efetivas']['quantidade']})")
        _emitir(f"léxico {bloco['lexico']['sha256']} ({bloco['lexico']['lemas']} lemas)")
    return CODIGO_OK


def _instante(texto: str | None) -> datetime:
    if texto is None:
        return datetime.now(timezone.utc)
    instante = datetime.fromisoformat(texto)
    if instante.tzinfo is None:
        raise ValueError("--agora exige fuso, por exemplo 2026-11-10T12:00:00+00:00")
    return instante


def _exportar(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.normative_cluster exportar")
    parser.add_argument("--fonte", required=True, choices=_FONTES, help="fonte do retrato; só 'sintetica' neste lote")
    parser.add_argument("--exec-id", required=True, help="identificador da execução (diretório exclusivo)")
    parser.add_argument("--raiz", default=None, help="raiz de saída; padrão: LEGIAG_ESTUDO_HOME ou o padrão externo")
    parser.add_argument("--semente", type=int, default=SEMENTE_PADRAO, help="semente do retrato sintético")
    parser.add_argument("--agora", default=None, help="instante UTC do manifesto (ISO 8601 com fuso); padrão: agora")
    parser.add_argument("--json", action="store_true", help="saída em JSON")
    args = parser.parse_args(list(argv))

    if args.fonte == "real":
        _erro("fonte real não habilitada neste lote: depende de D6 (credencial de leitura) e de instância descartável (DI)")
        return CODIGO_FONTE_NAO_HABILITADA
    try:
        agora = _instante(args.agora)
    except ValueError as erro:
        _erro(str(erro))
        return CODIGO_USO

    raiz = Path(args.raiz) if args.raiz else Path(raiz_configurada(os.environ))
    grafo = gerar_grafo_sintetico(args.semente)
    acesso = AcessoLeitura(FakeDriver(grafo), "estudo_sintetico", host="sintetico.invalid:7687", ambiente="sintetico")
    try:
        destino = exportar_retrato(acesso, raiz, args.exec_id, agora=agora)
    except ERROS_CONGELAMENTO as erro:
        _erro(f"congelamento recusou a execução antes de reservar a saída: {erro}")
        return CODIGO_CONGELAMENTO
    except RetratoInconsistente as erro:
        _erro(f"retrato inconsistente; manifesto de falha gravado: {erro}")
        return CODIGO_RETRATO
    except ExecucaoExistente as erro:
        _erro(f"execução já existe, sem sobrescrita: {erro}")
        return CODIGO_EXECUCAO_EXISTENTE
    except (CaminhoNaoConfinado, SaidaNaoIgnorada) as erro:
        _erro(f"saída recusada: {erro}")
        return CODIGO_SAIDA_RECUSADA
    except SegredoNaSaida:
        _erro("segredo detectado na saída; nada foi publicado")
        return CODIGO_SEGREDO
    except (ErroDiretorioEstudo,) as erro:
        _erro(f"saída recusada: {type(erro).__name__}")
        return CODIGO_SAIDA_RECUSADA
    except (FonteIndisponivel, PrivilegioInsuficiente, TransacaoUnicaInviavel, PermissaoNegadaNaLeitura,
            ErroDeLeitura, CredencialLeituraAusente, ConfiguracaoLeituraInvalida, ConsultaNaoPermitida, ErroAcesso) as erro:
        _erro(f"fonte de leitura indisponível ou sem privilégio: {type(erro).__name__}")
        return CODIGO_FONTE
    except Exception as erro:  # falha não classificada: só o tipo é exibido, para não vazar conteúdo
        _erro(f"falha não classificada: {type(erro).__name__}")
        return CODIGO_USO

    resumo = {"estado": "concluido", "fonte": "sintetica", "ambiente": "sintetico", "destino": str(destino)}
    if args.json:
        _emitir(json.dumps(resumo, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        _emitir(f"retrato sintético concluído em {destino}")
        _emitir("resultado SINTÉTICO, não empírico (ambiente: sintetico)")
    return CODIGO_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        _erro("uso: python -m src.normative_cluster {versoes,congelamento,exportar} [opções] (ver --help)")
        return CODIGO_USO
    if args[0] in {"-h", "--help"}:
        _emitir(__doc__ or "")
        return CODIGO_OK
    subcomando, resto = args[0], args[1:]
    try:
        if subcomando == "versoes":
            return versoes.main(resto)
        if subcomando == "congelamento":
            return _congelamento(resto)
        if subcomando == "exportar":
            return _exportar(resto)
    except SystemExit as saida:  # argparse: --help sai com 0; erro de uso sai com 2, mapeado para uso
        return CODIGO_OK if saida.code == 0 else CODIGO_USO
    _erro(f"subcomando desconhecido: {subcomando!r}")
    return CODIGO_USO


if __name__ == "__main__":
    raise SystemExit(main())
