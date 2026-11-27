"""CLI do fluxo normativo (tarefa 4.1). Subcomandos, opções e códigos de saída documentados aqui.

Uso:
  python -m src.normative_cluster comparar-agrupamentos --preparacao DIR --exec-id ID [--raiz DIR] [--agora ISO8601_COM_FUSO] [--json]
    Entrega sintetica sem refit; codigo 0 inclui inconclusivo: consultar estado_principal.
  python -m src.normative_cluster preparar-vetores --retrato DIR --exec-id ID [--raiz DIR] [--agora ISO8601_COM_FUSO] [--json]
    Preparacao sintetica pos-zero/CSRJSON; nao executa agrupamentos ou libera gates.
  python -m src.normative_cluster avaliar-viabilidade --retrato DIR --exec-id ID [--raiz DIR] [--agora ISO8601_COM_FUSO] [--json]
    Diagnostico sintetico anterior a vetorizacao; codigo 0 nao implica limiar atendido ou estudo liberado.
  python -m src.normative_cluster preparar-relacoes --retrato DIR --exec-id ID [--raiz DIR] [--agora ISO8601_COM_FUSO] [--json]
    Preparacao exclusivamente sintetica/local; JSONL integral, CSV de consulta e entradas locais.
  python -m src.normative_cluster versoes [--json]
  python -m src.normative_cluster congelamento [--json]
  python -m src.normative_cluster exportar --fonte real --exec-id ID --raiz DIR (--credencial-ambiente | --credencial-arquivo) [--json]
    Origem protegida por dois gates TTY; arquivo sem caminho em argv.
  python -m src.normative_cluster exportar --fonte sintetica --exec-id ID [--raiz DIR] [--semente N]
                                           [--agora ISO8601_COM_FUSO] [--json] [--auditoria]

- `versoes`: versões efetivas do ambiente (tarefa 0.3). Não lê base.
- `congelamento`: confere a cópia congelada da v1, as stopwords e o léxico (etapas (i) e (ii)). Não lê base.
- `exportar --fonte sintetica`: exporta o retrato sintético, com driver falso, para `<raiz>/normative-cluster-comparison/<ID>/`.
  A raiz vem de `--raiz`, ou de `LEGIAG_ESTUDO_HOME`, ou do padrão fora do repositório. O resultado é sintético, e o
  manifesto declara `ambiente: sintetico`. `--auditoria` acrescenta auditoria.csv e resumo_auditoria.json
  de identidade/texto; nao e auditoria humana nem resultado empirico. `--fonte real` exige modalidade de credencial explícita e dois consentimentos no mesmo TTY; disponibilidade não autoriza uso real.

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
  9  fonte não habilitada em consumidores que continuam restritos ao sintético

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
from src.normative_cluster.leitura_local import LeituraLocalRecusada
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
        _emitir(f"congelamento conferido: regras {bloco['regras']['versao']} {bloco['regras']['sha256']}")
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


class _ParserExportacao(argparse.ArgumentParser):
    """Erros de argumentos podem conter caminhos/valores; nunca ecoar tokens."""

    def error(self, message):
        self.exit(2, "ERRO: exportar: argumentos invalidos; consulte --help\n")


def _exportar(argv: Sequence[str]) -> int:
    parser = _ParserExportacao(prog="python -m src.normative_cluster exportar")
    parser.add_argument("--fonte", required=True, choices=_FONTES, help="fonte sintetica ou origem com confirmacao TTY")
    parser.add_argument("--exec-id", required=True, help="identificador da execução (diretório exclusivo)")
    parser.add_argument("--raiz", default=None, help="raiz de saída; padrão: LEGIAG_ESTUDO_HOME ou o padrão externo")
    parser.add_argument("--semente", type=int, default=SEMENTE_PADRAO, help="semente do retrato sintético")
    parser.add_argument("--agora", default=None, help="instante UTC do manifesto (ISO 8601 com fuso); padrão: agora")
    parser.add_argument("--json", action="store_true", help="saída em JSON")
    parser.add_argument("--auditoria", action="store_true", help="acrescenta auditoria sintetica de identidade/texto")
    parser.add_argument("--credencial-ambiente", action="store_true", help="fonte deliberada ambiente, apos consentimento TTY")
    parser.add_argument("--credencial-arquivo", action="store_true", help="caminho informado apenas em prompt TTY sem eco")
    args = parser.parse_args(list(argv))

    if args.fonte == "real":
        return _exportar_real_protegido(args)
    if args.credencial_ambiente or args.credencial_arquivo:
        _erro("opcoes de credencial exigem fonte real")
        return CODIGO_USO
    try:
        agora = _instante(args.agora)
    except ValueError:
        _erro("exportar: instante invalido; exige ISO 8601 com fuso")
        return CODIGO_USO

    raiz = Path(args.raiz) if args.raiz else Path(raiz_configurada(os.environ))
    grafo = gerar_grafo_sintetico(args.semente)
    acesso = AcessoLeitura(FakeDriver(grafo), "estudo_sintetico", host="sintetico.invalid:7687", ambiente="sintetico")
    try:
        destino = exportar_retrato(acesso, raiz, args.exec_id, agora=agora, **({"auditoria": True} if args.auditoria else {}))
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


def _exportar_real_protegido(args):
    # Nenhuma leitura de ambiente, arquivo ou criacao SDK antes dos gates TTY.
    from src.normative_cluster.autorizacao_tty import exportar_terminal
    from src.normative_cluster.exportacao_operacional import ExportacaoOperacionalRecusada
    if args.credencial_ambiente == args.credencial_arquivo or args.auditoria:
        _erro("origem recusada: selecione uma fonte deliberada sem auditoria opt-in")
        return CODIGO_USO
    try:
        agora = _instante(args.agora)
        raiz = Path(args.raiz) if args.raiz is not None else Path.home() / "legia-graphrag-estudos"
        def fabrica(cfg):
            from src.normative_cluster.acesso import criar_driver_leitura
            return criar_driver_leitura(cfg)
        destino = exportar_terminal(raiz=raiz, exec_id=args.exec_id,
            modalidade='ambiente' if args.credencial_ambiente else 'arquivo',
            fabrica_driver=fabrica, agora=agora)
    except ExportacaoOperacionalRecusada as erro:
        codigo = {'configuracao':8, 'fonte':8, 'fabrica':8, 'congelamento':3,
                  'destino':6, 'colisao':5, 'retrato':4, 'segredo':7}.get(erro.categoria,1)
        _erro(f"origem recusada: {erro.categoria}; entrega_concluida={erro.entrega_concluida}")
        return codigo
    except (KeyboardInterrupt, SystemExit):
        _erro("origem recusada: cancelamento")
        return CODIGO_USO
    except Exception:
        _erro("origem recusada: uso_ou_execucao")
        return CODIGO_USO
    resumo = dict(estado='concluido', fonte='real', ambiente='origem', destino=str(destino))
    _emitir(json.dumps(resumo, ensure_ascii=False, sort_keys=True) if args.json else
            f"retrato de origem concluido em {destino}; nao e resultado empirico")
    return CODIGO_OK


def _preparar_relacoes(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.normative_cluster preparar-relacoes")
    parser.add_argument("--retrato", required=True)
    parser.add_argument("--exec-id", required=True)
    parser.add_argument("--raiz")
    parser.add_argument("--agora")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(list(argv))
    from src.normative_cluster.preparacao_relacoes import PreparacaoInconsistente, preparar_relacoes

    try:
        agora = _instante(args.agora)
    except ValueError:
        _erro("instante invalido: exige ISO8601 com fuso")
        return CODIGO_USO
    raiz = Path(args.raiz) if args.raiz else raiz_configurada(os.environ)
    try:
        resumo = preparar_relacoes(Path(args.retrato), raiz, args.exec_id, agora=agora)
    except ERROS_CONGELAMENTO:
        codigo = CODIGO_CONGELAMENTO
    except LeituraLocalRecusada as erro:
        codigo = {"caminho": 6, "congelamento": 3, "fonte_nao_habilitada": 9}.get(erro.categoria, 4)
    except PreparacaoInconsistente:
        codigo = CODIGO_RETRATO
    except ExecucaoExistente:
        codigo = CODIGO_EXECUCAO_EXISTENTE
    except (CaminhoNaoConfinado, SaidaNaoIgnorada, ErroDiretorioEstudo) as erro:
        codigo = CODIGO_SEGREDO if isinstance(erro, SegredoNaSaida) else CODIGO_SAIDA_RECUSADA
    except Exception as erro:
        _erro(f"falha nao classificada: {type(erro).__name__}")
        return CODIGO_USO
    else:
        _emitir(json.dumps(resumo, ensure_ascii=False, sort_keys=True) if args.json else
                f"preparacao SINTETICA concluida em {resumo['destino']}; nao e resultado empirico")
        return CODIGO_OK
    _erro(f"preparacao recusada (codigo {codigo}); nenhum resultado concluido")
    return codigo


def _avaliar_viabilidade(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.normative_cluster avaliar-viabilidade")
    parser.add_argument("--retrato", required=True, help="retrato-base sintetico aceito pelo leitor A, nao produtos de preparar-relacoes")
    parser.add_argument("--exec-id", required=True)
    parser.add_argument("--raiz")
    parser.add_argument("--agora")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(list(argv))
    from src.normative_cluster.viabilidade_local import ViabilidadeInconsistente, avaliar_retrato

    try:
        agora = _instante(args.agora)
    except ValueError:
        _erro("instante invalido: exige ISO8601 com fuso")
        return CODIGO_USO
    raiz = Path(args.raiz) if args.raiz else raiz_configurada(os.environ)
    try:
        resultado = avaliar_retrato(Path(args.retrato), raiz, args.exec_id, agora=agora)
        resumo = resultado.resumo
    except ERROS_CONGELAMENTO:
        codigo = CODIGO_CONGELAMENTO
    except LeituraLocalRecusada as erro:
        codigo = {"caminho": 6, "congelamento": 3, "fonte_nao_habilitada": 9}.get(erro.categoria, 4)
    except ViabilidadeInconsistente:
        codigo = CODIGO_RETRATO
    except ExecucaoExistente:
        codigo = CODIGO_EXECUCAO_EXISTENTE
    except (CaminhoNaoConfinado, SaidaNaoIgnorada, ErroDiretorioEstudo) as erro:
        codigo = CODIGO_SEGREDO if isinstance(erro, SegredoNaSaida) else CODIGO_SAIDA_RECUSADA
    except PermissionError:
        # A leitura da entrada e IO; permissoes de diretorio de saida sao tratadas no operador.
        codigo = CODIGO_USO
    except Exception as erro:
        _erro(f"falha nao classificada: {type(erro).__name__}")
        return CODIGO_USO
    else:
        if args.json:
            _emitir(json.dumps(resumo, ensure_ascii=False, sort_keys=True))
        else:
            _emitir(f"diagnostico SINTETICO preliminar {resumo['estado_viabilidade']}; estudo nao executado")
            if resultado.motivos:
                _emitir("; ".join(resultado.motivos))
        return CODIGO_OK
    _erro(f"diagnostico recusado (codigo {codigo}); nenhum resultado concluido")
    return codigo


def _preparar_vetores(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.normative_cluster preparar-vetores")
    parser.add_argument("--retrato", required=True, help="retrato-base sintetico aceito pelo leitor A, nao produtos de preparar-relacoes")
    parser.add_argument("--exec-id", required=True)
    parser.add_argument("--raiz")
    parser.add_argument("--agora")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(list(argv))
    from src.normative_cluster.preparacao_vetores import VetoresInconsistentes, preparar_vetores

    try:
        agora = _instante(args.agora)
    except ValueError:
        _erro("instante invalido: exige ISO8601 com fuso")
        return CODIGO_USO
    raiz = Path(args.raiz) if args.raiz else raiz_configurada(os.environ)
    try:
        resultado = preparar_vetores(Path(args.retrato), raiz, args.exec_id, agora=agora)
        resumo = resultado.resumo
    except ERROS_CONGELAMENTO:
        codigo = CODIGO_CONGELAMENTO
    except LeituraLocalRecusada as erro:
        codigo = {"caminho": 6, "congelamento": 3, "fonte_nao_habilitada": 9}.get(erro.categoria, 4)
    except VetoresInconsistentes:
        codigo = CODIGO_RETRATO
    except ExecucaoExistente:
        codigo = CODIGO_EXECUCAO_EXISTENTE
    except (CaminhoNaoConfinado, SaidaNaoIgnorada, ErroDiretorioEstudo) as erro:
        codigo = CODIGO_SEGREDO if isinstance(erro, SegredoNaSaida) else CODIGO_SAIDA_RECUSADA
    except PermissionError:
        # A leitura da entrada e IO; permissoes de diretorio de saida sao tratadas no operador.
        codigo = CODIGO_USO
    except Exception as erro:
        _erro(f"falha nao classificada: {type(erro).__name__}")
        return CODIGO_USO
    else:
        if args.json:
            _emitir(json.dumps(resumo, ensure_ascii=False, sort_keys=True))
        else:
            _emitir(f"preparacao SINTETICA pos-zero {resumo['estado_viabilidade']}; estudo nao executado")
            if resultado.motivos:
                _emitir("; ".join(resultado.motivos))
        return CODIGO_OK
    _erro(f"diagnostico recusado (codigo {codigo}); nenhum resultado concluido")
    return codigo


def _comparar_agrupamentos(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.normative_cluster comparar-agrupamentos")
    parser.add_argument("--preparacao", required=True, help="preparacao sintetica de preparar-vetores, sem refit TF-IDF")
    parser.add_argument("--exec-id", required=True)
    parser.add_argument("--raiz")
    parser.add_argument("--agora")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(list(argv))
    from src.normative_cluster.comparacao_operacional import ComparacaoOperacionalInconsistente, comparar_preparacao

    try:
        agora = _instante(args.agora)
    except ValueError:
        _erro("instante invalido: exige ISO8601 com fuso")
        return CODIGO_USO
    raiz = Path(args.raiz) if args.raiz else raiz_configurada(os.environ)
    try:
        resultado = comparar_preparacao(Path(args.preparacao), raiz, args.exec_id, agora=agora)
        resumo = resultado.resumo
    except ERROS_CONGELAMENTO:
        codigo = CODIGO_CONGELAMENTO
    except LeituraLocalRecusada as erro:
        codigo = {"caminho": 6, "congelamento": 3, "fonte_nao_habilitada": 9}.get(erro.categoria, 4)
    except ComparacaoOperacionalInconsistente:
        codigo = CODIGO_RETRATO
    except ExecucaoExistente:
        codigo = CODIGO_EXECUCAO_EXISTENTE
    except (CaminhoNaoConfinado, SaidaNaoIgnorada, ErroDiretorioEstudo) as erro:
        codigo = CODIGO_SEGREDO if isinstance(erro, SegredoNaSaida) else CODIGO_SAIDA_RECUSADA
    except PermissionError:
        # A leitura da entrada e IO; permissoes de diretorio de saida sao tratadas no operador.
        codigo = CODIGO_USO
    except Exception as erro:
        _erro(f"falha nao classificada: {type(erro).__name__}")
        return CODIGO_USO
    else:
        if args.json:
            _emitir(json.dumps(resumo, ensure_ascii=False, sort_keys=True))
        else:
            _emitir(f"entrega SINTETICA: {resumo['estado_principal']['estado']}; nao e resposta empirica do estudo")
            if resultado.motivos:
                _emitir("; ".join(resultado.motivos))
        return CODIGO_OK
    _erro(f"diagnostico recusado (codigo {codigo}); nenhum resultado concluido")
    return codigo


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        _erro("uso: python -m src.normative_cluster {versoes,congelamento,exportar,preparar-relacoes} [opções] (ver --help)")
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
        if subcomando == "comparar-agrupamentos":
            return _comparar_agrupamentos(resto)
        if subcomando == "preparar-vetores":
            return _preparar_vetores(resto)
        if subcomando == "avaliar-viabilidade":
            return _avaliar_viabilidade(resto)
        if subcomando == "preparar-relacoes":
            return _preparar_relacoes(resto)
        if subcomando == "exportar":
            return _exportar(resto)
    except SystemExit as saida:  # argparse: --help sai com 0; erro de uso sai com 2, mapeado para uso
        return CODIGO_OK if saida.code == 0 else CODIGO_USO
    _erro(f"subcomando desconhecido: {subcomando!r}")
    return CODIGO_USO


if __name__ == "__main__":
    raise SystemExit(main())
