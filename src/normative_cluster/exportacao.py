"""Exportação do retrato (tarefa 1.3; regras.md §10; design.md §1 e §2).

Fluxo: reserva o diretório da execução (recusa se existir, antes de qualquer consulta); lê tudo
numa transação de leitura única; monta os registros; roda as checks C1 a C10; grava em
temporário; relê do disco e confere hashes (C3); grava o manifesto e publica. Qualquer falha
grava manifesto com estado `falhou` e não publica retrato aceito.
"""

from __future__ import annotations

from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Sequence

from src.normative_cluster import versoes as _versoes
from src.normative_cluster.auditoria import auditar_normas, serializar_auditoria_sintetica
from src.normative_cluster.acesso import (
    AMBIENTE_COPIA_OFFLINE,
    MODO_LEITURA,
    PERFIL_LEITURA,
    AcessoLeitura,
    LeituraTransacao,
    verificar_perfil,
)
from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.contrato import (
    ARQUIVO_NORMAS,
    ARQUIVO_RELACOES_NORMATIVAS,
    ARQUIVO_RELACOES_TEMA,
    CAMPOS_PENDENTES_IDENTIDADE,
    MOTIVO_CAMPOS_PENDENTES,
    SCHEMA_VERSION,
    BrutoRetrato,
    RetratoInconsistente,
    Verificacao,
    contagens_para_manifesto,
    montar_registros,
    serializar_jsonl,
    verificar_arquivos_gravados,
    verificar_registros,
)
from src.normative_cluster.diretorio import (DiretorioExecucao, sha256_bytes, SegredoNaSaida,
    ExecucaoExistente, CaminhoNaoConfinado, SaidaNaoIgnorada)
from src.normative_cluster.acesso import ErroAcesso
from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO

LIMITACOES_FIXAS = [
    "a conferência de rejeição de escrita contra o servidor é [DI] e não roda nesta exportação",
    "a semântica do modo de leitura no servidor é hipótese (design.md §1); o privilégio de banco é a outra camada",
    "o modo de sessão registrado é o solicitado ao driver; esta exportação não o confirma no servidor",
    "numero e ano ficam pendentes para a auditoria (tarefa 2.1)",
]


class FalhaExportacaoSanitizada(Exception):
    """Categoria segura para persistencia operacional, sem mensagem de origem."""

    def __init__(self, categoria):
        self.categoria = categoria
        super().__init__('exportacao_operacional:' + categoria)


@contextmanager
def _contexto_exportacao(diretorio, sanitizar, congelamento):
    with diretorio as aberto:
        try:
            yield aberto
        except BaseException as erro:
            if not sanitizar:
                raise
            categoria = ('retrato' if isinstance(erro, RetratoInconsistente) else
                'segredo' if isinstance(erro, SegredoNaSaida) else
                'colisao' if isinstance(erro, ExecucaoExistente) else
                'destino' if isinstance(erro, (CaminhoNaoConfinado, SaidaNaoIgnorada)) else
                'fonte' if isinstance(erro, ErroAcesso) else 'exportacao')
            verificacoes = (erro.verificacoes if isinstance(erro, RetratoInconsistente)
                            else aberto.detalhes_falha.get('verificacoes', []))
            seguras = []
            for v in verificacoes:
                ident = v.id if isinstance(v, Verificacao) else v.get('id') if type(v) is dict else None
                resultado = v.resultado if isinstance(v, Verificacao) else v.get('resultado') if type(v) is dict else None
                if ident in {f'C{i}' for i in range(1, 13)} and resultado in ('ok', 'falhou'):
                    seguras.append(dict(id=ident, nome=ident, resultado=resultado,
                        detalhe='diagnostico operacional sem valores de origem'))
            # Whitelist: nem mensagens, nomes livres ou detalhes acumulados cruzam a fronteira.
            aberto.detalhes_falha = dict(verificacoes=seguras,
                ambiente='origem', diagnostico='falha operacional sanitizada',
                congelamento=congelamento)
            if isinstance(erro, (KeyboardInterrupt, SystemExit)):
                raise type(erro)('exportacao_operacional:cancelamento') from None
            raise FalhaExportacaoSanitizada(categoria) from None


def _coletar(tx: LeituraTransacao, metadados=None) -> BrutoRetrato:
    """Mantém as consultas do grafo na mesma transação de leitura."""
    if metadados is None:
        usuario = tx.consultar("usuario_corrente")
        verificar_perfil(usuario)
        metadados = {
            "usuario": usuario,
            "bancos": tx.consultar("bancos"),
            "privilegios": tx.consultar("privilegios_papel_leitor"),
            "versao": tx.consultar("versao_servidor"),
        }
    return BrutoRetrato(
        **metadados,
        constraints=tx.consultar("constraints"),
        rotulos=tx.consultar("contar_nos_por_rotulo"),
        prefixos=tx.consultar("contar_normas_por_prefixo"),
        normas=tx.consultar("extrair_normas"),
        chunks=tx.consultar("extrair_chunks"),
        next_chunk=tx.consultar("extrair_next_chunk"),
        relacoes_normativas=tx.consultar("extrair_relacoes_normativas"),
        relacoes_tema=tx.consultar("extrair_relacoes_tema"),
        inventario=tx.consultar("inventario_relacoes"),
    )


def _montar_manifesto(
    *,
    acesso: AcessoLeitura,
    bruto: BrutoRetrato,
    registros,
    agora: datetime,
    versoes: dict[str, Any],
    arquivos: dict[str, dict[str, Any]],
    verificacoes: list[Verificacao],
    varredura: dict[str, Any],
    congelamento: dict[str, Any],
) -> dict[str, Any]:
    perfil = verificar_perfil(bruto.usuario)
    versao = registros.versao_servidor or {}
    return {
        "schema_version": SCHEMA_VERSION,
        "snapshot_id": registros.snapshot_id,
        "estado": "concluido",
        **({"data_utc": agora.strftime("%Y-%m-%dT%H:%M:%SZ")} if acesso.ambiente != AMBIENTE_COPIA_OFFLINE else {}),
        "ambiente": acesso.ambiente,
        "origem": {
            "host": acesso.host,
            "database": acesso.banco,
            "usuario_leitura": PERFIL_LEITURA,
            "papeis": perfil["papeis"],
            "bancos_existentes": registros.bancos,
            "versao_servidor": {
                "nome": versao.get("name"),
                "versoes": versao.get("versions"),
                "edicao": versao.get("edition"),
                "verificada_por_consulta": bool(registros.versao_servidor),
            },
        },
        "acesso": {
            "modo_solicitado_ao_driver": MODO_LEITURA,
            "confirmado_pelo_servidor": False,  # o modo é o pedido ao driver; o servidor não o confirma aqui (review M2)
            "sessoes": len(acesso.modos_de_sessao),
            "transacoes_de_leitura": acesso.transacoes_de_leitura,
            "consultas_executadas": sorted(set(acesso.consultas_executadas)),
            "privilegios_do_papel_reader": registros.privilegios,
        },
        "versoes": versoes,
        "congelamento": congelamento,
        "parametros": PARAMETROS_DO_ESTUDO,
        "contagens": contagens_para_manifesto(registros),
        "arquivos": arquivos,
        "campos_pendentes": {"normas": list(CAMPOS_PENDENTES_IDENTIDADE), "motivo": MOTIVO_CAMPOS_PENDENTES},
        "ordem_chunks": {
            "criterio": "split inteiro; empate pelo índice do id {norma_id}-chunk-{idx:04d}; sem esse formato, pelo id",
            "divergencias_next_chunk": registros.divergencias_next_chunk,
        },
        "ids_nao_canonicos": registros.ids_nao_canonicos,
        "verificacoes": [v.como_dict() for v in verificacoes],
        "varredura_credenciais": {
            **varredura,
            "escopo_final": "o manifesto é varrido em concluir, antes da publicação; só publica se estiver limpo",
        },
        "limitacoes": list(LIMITACOES_FIXAS),
    }


def exportar_retrato(
    acesso: AcessoLeitura,
    raiz: Path,
    exec_id: str,
    *,
    agora: datetime | None = None,
    versoes: dict[str, Any] | None = None,
    segredos_exatos: Sequence[str] = (),
    regras_bytes: bytes | None = None,
    auditoria: bool = False,
    _sanitizar_falhas_operacionais: bool = False,
    metadados_offline: dict | None = None,
) -> Path:
    """Exporta o retrato para `<raiz>/normative-cluster-comparison/<exec_id>/` e devolve o diretório publicado.

    Lança CongelamentoDivergente antes de qualquer reserva (cópia congelada da v1 ou stopwords fora da v1, tarefa 0.2),
    RetratoInconsistente, FonteIndisponivel, TransacaoUnicaInviavel, PrivilegioInsuficiente,
    ExecucaoExistente ou SegredoNaSaida. Em todos os casos após a reserva, o diretório recebe
    manifesto `falhou` (quando publicável) e nenhum retrato aceito é publicado.
    `regras_bytes` existe para teste; sem ele, lê-se a cópia congelada da v1 (`congelado/regras_v1.md`).
    `auditoria=True` acrescenta CSV/resumo de identidade e texto somente no ambiente sintetico,
    sem nova consulta, julgamento humano ou decisao de viabilidade.
    """
    if type(_sanitizar_falhas_operacionais) is not bool:
        raise ValueError("modo de falha operacional invalido")
    if auditoria and acesso.ambiente != "sintetico":
        raise ValueError("auditoria opcional habilitada somente para ambiente sintetico")
    agora = agora or datetime.now(timezone.utc)
    versoes_efetivas = versoes if versoes is not None else _versoes.coletar_versoes()
    congelamento = bloco_congelamento(regras_bytes)  # antes da reserva: divergência não grava nada
    verificacoes_parciais: list[Verificacao] = []

    with _contexto_exportacao(DiretorioExecucao(
        Path(raiz),
        exec_id,
        agora=agora,
        arquivos_corpus=(ARQUIVO_NORMAS,),  # texto da fonte: escopo corpus (decisão A, B2)
        segredos_exatos=tuple(segredos_exatos),  # valor configurado pelo chamador; não é lido aqui
    ), _sanitizar_falhas_operacionais, congelamento) as dirx:
        # o bloco já calculado vai ao manifesto `falhou` em `detalhes` (como o do concluído), regras.md §1 elo (i)
        dirx.detalhes_falha["congelamento"] = congelamento
        try:
            if metadados_offline is None:
                bruto = acesso.transacao_unica(_coletar)
            else:
                # Instância offline do ensaio ou caminho de emissão D3 (cadeia_d3.emissor): em ambos o
                # administrador da instância descartável coleta os metadados em sessões separadas.
                if acesso.ambiente != AMBIENTE_COPIA_OFFLINE and not acesso.consultas_deterministicas:
                    raise ValueError("metadados separados reservados à instância offline")
                usuario = acesso.transacao_unica(lambda tx: tx.consultar("usuario_corrente"))
                verificar_perfil(usuario)
                bruto = acesso.transacao_unica(lambda tx: _coletar(tx, {**metadados_offline, "usuario": usuario}))
            registros = montar_registros(bruto)
            verificacoes = verificar_registros(
                registros,
                usuario=bruto.usuario,
                modos_de_sessao=acesso.modos_de_sessao,
                consultas_executadas=acesso.consultas_executadas,
                modo_leitura=MODO_LEITURA,
            )
            verificacoes_parciais = list(verificacoes)
            if any(not v.ok for v in verificacoes):
                raise RetratoInconsistente(verificacoes)

            conteudos = {
                ARQUIVO_NORMAS: serializar_jsonl(registros.normas),
                ARQUIVO_RELACOES_NORMATIVAS: serializar_jsonl(registros.relacoes_normativas),
                ARQUIVO_RELACOES_TEMA: serializar_jsonl(registros.relacoes_tema),
            }
            contagem_registros = {
                ARQUIVO_NORMAS: len(registros.normas),
                ARQUIVO_RELACOES_NORMATIVAS: len(registros.relacoes_normativas),
                ARQUIVO_RELACOES_TEMA: len(registros.relacoes_tema),
            }
            if auditoria:
                try:
                    resultado_auditoria = auditar_normas(registros.normas)
                    adicionais = serializar_auditoria_sintetica(resultado_auditoria, len(registros.normas))
                except ValueError:
                    verificacoes_parciais.append(
                        Verificacao("A1", "fechamento_auditoria", "falhou", "argumentos ou fechamento invalidos")
                    )
                    raise RetratoInconsistente(verificacoes_parciais) from None
                conteudos.update(adicionais)
                contagem_registros.update({"auditoria.csv": len(registros.normas), "resumo_auditoria.json": 1})
            arquivos = {}
            for nome in conteudos:
                dirx.escrever(nome, conteudos[nome])
                arquivos[nome] = {
                    "sha256": sha256_bytes(conteudos[nome]),
                    "bytes": len(conteudos[nome]),
                    "registros": contagem_registros[nome],
                }
            verificacao_arquivos = verificar_arquivos_gravados(
                {nome: dirx.ler(nome) for nome in conteudos}, arquivos
            )
            verificacoes = verificacoes + verificacao_arquivos
            verificacoes_parciais = list(verificacoes)
            if any(not v.ok for v in verificacao_arquivos):
                raise RetratoInconsistente(verificacoes)

            # Varredura dos arquivos de dados, registrada no manifesto (spec: 'executada e registrada').
            varredura = dirx.relatorio_varredura()  # arquivos de dados; o manifesto ainda não existe
            dirx.detalhes_falha["varredura_credenciais"] = varredura
            manifesto = _montar_manifesto(
                acesso=acesso,
                bruto=bruto,
                registros=registros,
                agora=agora,
                versoes=versoes_efetivas,
                arquivos=arquivos,
                verificacoes=verificacoes,
                varredura=varredura,
                congelamento=congelamento,
            )
            if auditoria:
                manifesto["auditoria"] = {"schema_version": "1", "escopo": "identidade_texto", "sintetico": True}
            dirx.concluir(manifesto)
        except BaseException:
            # update, e não atribuição: a varredura registrada antes de concluir não pode ser perdida (F4)
            dirx.detalhes_falha.update(
                {
                    "verificacoes": [v.como_dict() for v in verificacoes_parciais],
                    "consultas_executadas": sorted(set(acesso.consultas_executadas)),
                    "ambiente": acesso.ambiente,
                }
            )
            raise
    return dirx.destino
