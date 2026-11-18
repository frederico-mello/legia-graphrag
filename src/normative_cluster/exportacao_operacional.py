"""Orquestracao interna D6, sem CLI real, ambiente implicito ou driver padrao.

A fabrica obrigatoria e fornecida pelo chamador; fixtures usam somente fakes.
Nao comprova DI nem autoriza acesso real. Falha de fechamento posterior a uma
entrega concluida nao desfaz essa entrega. Excecoes externas nao atravessam esta
fronteira com mensagens, causas ou tracebacks potencialmente sensiveis.
"""
from __future__ import annotations

from pathlib import Path

from src.normative_cluster.acesso import AcessoLeitura, ErroAcesso
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.contrato import RetratoInconsistente
from src.normative_cluster.diretorio import (
    preparar_destino, CaminhoNaoConfinado, SaidaNaoIgnorada,
    ExecucaoExistente, SegredoNaSaida,
)
from src.normative_cluster.exportacao import exportar_retrato, FalhaExportacaoSanitizada
from src.normative_cluster.fontes_leitura import carregar_configuracao


class ExportacaoOperacionalRecusada(ValueError):
    """Resultado categorizado; nao retém excecao ou configuracao de origem."""

    def __init__(self, categoria, *, falha_fechamento=False, entrega_concluida=False):
        self.categoria = categoria
        self.falha_fechamento = falha_fechamento
        self.entrega_concluida = entrega_concluida
        super().__init__('exportacao_operacional:' + categoria)


def _categoria(erro):
    if isinstance(erro, FalhaExportacaoSanitizada):
        return erro.categoria
    if isinstance(erro, SegredoNaSaida):
        return 'segredo'
    if isinstance(erro, ExecucaoExistente):
        return 'colisao'
    if isinstance(erro, (CaminhoNaoConfinado, SaidaNaoIgnorada)):
        return 'destino'
    if isinstance(erro, RetratoInconsistente):
        return 'retrato'
    if isinstance(erro, ErroAcesso):
        return 'fonte'
    return 'exportacao'


class _AcessoSanitizado(AcessoLeitura):
    """Impede que mensagens do driver cheguem ao manifesto de falha."""

    def transacao_unica(self, funcao):
        categoria = None
        cancelamento = None
        try:
            return super().transacao_unica(funcao)
        except (KeyboardInterrupt, SystemExit) as erro:
            cancelamento = type(erro)
        except Exception as erro:
            categoria = type(erro) if isinstance(erro, ErroAcesso) else ErroAcesso
        if cancelamento is not None:
            raise cancelamento('exportacao_operacional:cancelamento') from None
        raise categoria('exportacao_operacional:fonte') from None


def exportar_com_fonte(*, raiz, exec_id, fabrica_driver, usar_ambiente=False,
                       caminho_arquivo=None, ambiente=None, agora=None):
    """Seleciona fonte, constroi acesso e exporta sem habilitar a CLI real.

    A fabrica recebe ConfiguracaoLeitura e transfere a propriedade do driver
    ao retornar. Se falhar antes de retornar, deve limpar seus proprios recursos.
    Guardas locais nao certificam DI ou consentimento para uma execucao real.
    """
    cfg = None
    try:
        cfg = carregar_configuracao(usar_ambiente=usar_ambiente,
            caminho_arquivo=caminho_arquivo, ambiente=ambiente)
    except (KeyboardInterrupt, SystemExit) as erro:
        classe = type(erro)
        raise classe('exportacao_operacional:cancelamento') from None
    except Exception:
        raise ExportacaoOperacionalRecusada('configuracao') from None
    return _exportar_configuracao(cfg, raiz=raiz, exec_id=exec_id,
        fabrica_driver=fabrica_driver, agora=agora)


def _exportar_configuracao(cfg, *, raiz, exec_id, fabrica_driver, agora=None):
    """Executa configuracao ja retida; nao rele fonte e nao aprova consentimento."""
    categoria = None
    cancelamento = None
    driver = None
    entrega = None
    falha_fechamento = False
    fase = 'configuracao'
    try:
        if not callable(fabrica_driver):
            raise ExportacaoOperacionalRecusada('fabrica')
        host = cfg.host
        fase = 'congelamento'
        bloco_congelamento()
        fase = 'destino'
        preparar_destino(Path(raiz), exec_id)
        fase = 'fabrica'
        driver = fabrica_driver(cfg)
        fase = 'exportacao'
        acesso = _AcessoSanitizado(driver, cfg.banco, host=host, ambiente='origem')
        entrega = exportar_retrato(acesso, Path(raiz), exec_id,
            agora=agora, segredos_exatos=(cfg.senha,), _sanitizar_falhas_operacionais=True)
    except (KeyboardInterrupt, SystemExit) as erro:
        cancelamento = type(erro)
    except Exception as erro:
        categoria = erro.categoria if isinstance(erro, ExportacaoOperacionalRecusada) else _categoria(erro) if fase == 'exportacao' else fase
    finally:
        if driver is not None:
            try:
                driver.close()
            except (KeyboardInterrupt, SystemExit) as erro:
                falha_fechamento = True
                if categoria is None and cancelamento is None:
                    cancelamento = type(erro)
            except Exception:
                falha_fechamento = True
            if falha_fechamento and categoria is None and cancelamento is None:
                categoria = 'fechamento'
    # Fora dos handlers: nao reter contexto/cadeia com mensagens sensiveis.
    if cancelamento is not None:
        erro = cancelamento('exportacao_operacional:cancelamento')
        if falha_fechamento:
            erro.add_note('exportacao_operacional:falha_fechamento')
        raise erro from None
    if categoria is not None:
        raise ExportacaoOperacionalRecusada(categoria,
            falha_fechamento=falha_fechamento,
            entrega_concluida=entrega is not None) from None
    return entrega
