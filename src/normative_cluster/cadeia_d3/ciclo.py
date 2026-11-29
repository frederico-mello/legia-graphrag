"""Ciclo completo de uma tentativa da cadeia D3, sem assinatura (tarefas 3.2 a 3.6; decisões 2, 3 e 7).

    autorizações e licença -> L0 conferido -> saída reservada -> imagem fixada presente
    -> contêiner sem rede, L0 `ro` -> ambiente conferido -> configuração -> espaço
    -> restauração na cópia de trabalho -> `database check` -> estado do store (antes)
    -> servidor aberto -> fachada C2 (processo isolado) -> servidor fechado
    -> estado do store (depois) e log do banco -> destruição -> nada remanescente
    -> L0 conferido de novo -> recibo C2, envelope e pacote não assinado

Toda recusa encerra a tentativa sem pacote e sem assinatura. A instância e o volume de trabalho
são destruídos com sucesso ou falha, e a destruição é conferida nos dois casos. Se ela não puder
ser confirmada, a tentativa termina em `RecusaLimpezaD3`, com os nomes dos recursos a remover e a
recusa original preservada. A assinatura é etapa posterior
e separada (`assinatura.assinar`), fora daqui e fora do contêiner.

Este módulo não abre sessão Bolt, não lê variável `NEO4J_*` e não tem endereço padrão de servidor:
o único cliente da instância é a fachada, que recebe o nome do contêiner desta tentativa.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from src.normative_cluster.cadeia_d3 import conteiner, emissor, recibos
from src.normative_cluster.cadeia_d3.recusa import RecusaD3, RecusaLimpezaD3

_RAIZ_REPOSITORIO = Path(__file__).resolve().parents[3]
_PRAZO_FACHADA = 6 * 3600
_CODIGO = recibos.re.compile(r"[A-Za-z0-9_.-]{1,80}")

Fachada = Callable[..., dict]


def _ambiente_da_fachada() -> dict[str, str]:
    """Ambiente mínimo e explícito: nenhuma variável `NEO4J_*` nem credencial chega à fachada."""
    permitidas = ("PATH", "HOME", "LANG", "DOCKER_HOST", "DOCKER_CONFIG", "DOCKER_CONTEXT", "XDG_RUNTIME_DIR")
    ambiente = {nome: os.environ[nome] for nome in permitidas if nome in os.environ}
    ambiente.setdefault("PATH", "/usr/bin:/bin")
    ambiente.setdefault("LANG", "C.UTF-8")
    return ambiente


def fachada_em_processo_isolado(*, conteiner_nome: str, perfil: str, recibo_l0: Path, raiz_coleta: Path,
                                versoes: dict | None, runtime: str) -> dict:
    """Inicia a fachada C2 em processo próprio, que se isola em namespace só com `lo` antes de tudo."""
    pedido = json.dumps({"conteiner": conteiner_nome, "perfil": perfil, "recibo_l0": str(recibo_l0),
                         "raiz_coleta": str(raiz_coleta), "versoes": versoes, "runtime": runtime})
    try:
        feito = subprocess.run([sys.executable, "-m", "src.normative_cluster.cadeia_d3.fachada"],
                               input=pedido.encode(), capture_output=True, cwd=_RAIZ_REPOSITORIO,
                               env=_ambiente_da_fachada(), timeout=_PRAZO_FACHADA, check=False)
    except (OSError, subprocess.SubprocessError):
        raise RecusaD3("fachada", "processo_da_fachada_falhou") from None
    try:
        resposta: Any = json.loads(feito.stdout.decode("utf-8").strip().splitlines()[-1])
    except (ValueError, IndexError, UnicodeDecodeError):
        raise RecusaD3("fachada", "processo_da_fachada_falhou") from None
    if not isinstance(resposta, dict):
        raise RecusaD3("fachada", "processo_da_fachada_falhou")
    if resposta.get("ok") is not True:
        elo, criterio = str(resposta.get("elo")), str(resposta.get("criterio"))
        if not (_CODIGO.fullmatch(elo) and _CODIGO.fullmatch(criterio)):
            raise RecusaD3("fachada", "processo_da_fachada_falhou")
        raise RecusaD3(elo, criterio)
    if feito.returncode != 0 or not isinstance(resposta.get("abertura"), dict):
        raise RecusaD3("fachada", "processo_da_fachada_falhou")
    return resposta["abertura"]


def _observacoes(abertura: Mapping[str, Any], *, imagem_digest: str, configuracao: str,
                 antes: conteiner.EstadoStore, depois: conteiner.EstadoStore) -> tuple[emissor.ObservacoesC2, list]:
    """Junta o que o contêiner observou (antes e depois) ao que a fachada observou com o servidor aberto."""
    try:
        estado, sondagem = abertura["estado_acesso"], abertura["sondagem_escrita"]
        observacoes = emissor.ObservacoesC2(
            imagem_digest=imagem_digest, configuracao_sha256=configuracao, formato_store=antes.formato,
            ultima_transacao_antes=antes.ultima_transacao, ultima_transacao_depois=depois.ultima_transacao,
            recovery_required=antes.recuperacao_necessaria or depois.recuperacao_necessaria,
            status_banco=estado["status"], acesso_banco=estado["acesso"],
            privilegios_leitor=tuple(abertura["privilegios_leitor"]),
            sondagem_instrucao=sondagem["instrucao"], sondagem_resultado=sondagem["resultado"])
        consultas = list(abertura["consultas_executadas"])
    except (KeyError, TypeError):
        raise RecusaD3("fachada", "observacoes_da_fachada_invalidas") from None
    return observacoes, consultas


def executar_ciclo(
    *,
    perfil: str,
    l0: Path,
    recibo_l0: Path,
    destino: Path,
    commit_emissor: str,
    autorizacao_emissao: Mapping[str, Any] | None,
    autorizacao_manutencao: Mapping[str, Any] | None,
    aceite_licenca: str | None,
    imagem_digest: str = conteiner.DIGEST_FIXADO,
    base_sha256_esperada: str | None = None,
    versoes: dict | None = None,
    operacional: Mapping[str, Any] | None = None,
    rotulos: Sequence[str] = (),
    runtime: str = "docker",
    docker: conteiner.Runtime | None = None,
    fachada: Fachada | None = None,
    apos_restauracao: Callable[[conteiner.Runtime, str], None] | None = None,
) -> Path:
    """Publica em `destino` um pacote L1 **não assinado** produzido pelo ciclo completo, ou recusa.

    `autorizacao_manutencao` é a referência datada à autorização do pesquisador para as escritas de
    manutenção do Neo4j na cópia de trabalho descartável (P7); sem ela a cópia não é aberta.
    `aceite_licenca` tem de ser exatamente `evaluation` (P6): o aceite é ato de quem executa.
    `docker`, `fachada` e `apos_restauracao` existem para teste (runtime simulado e fixture adulterada).
    """
    l0, recibo_l0, destino = Path(l0), Path(recibo_l0), Path(destino)
    docker = docker or conteiner.Docker(runtime)
    fachada = fachada or fachada_em_processo_isolado
    preparo: emissor.Preparo | None = None
    definicao: conteiner.Definicao | None = None
    criado = False
    try:
        with emissor.falha_fechada():
            emissor.conferir_autorizacao(autorizacao_emissao, "emissao_sem_autorizacao_datada")
            emissor.conferir_autorizacao(autorizacao_manutencao, "escritas_de_manutencao_sem_autorizacao_datada")
            if aceite_licenca != conteiner.LICENCA_ACEITA:
                raise RecusaD3("conteiner", "licenca_nao_aceita")
            recibo_bytes, recibo = emissor.ler_recibo_l0(recibo_l0)
            emissor.conferir_classe(perfil, recibo)
            l0 = l0.absolute()
            recibos.conferir_l0(l0, recibo)  # SHA-256 de L0 antes da restauração
            definicao = conteiner.Definicao(imagem_digest=imagem_digest, l0=l0, tentativa=secrets.token_hex(8),
                                            rotulos=conteiner.rotulos_validos(rotulos))
            imagem_id = conteiner.conferir_imagem(docker, definicao)
            preparo = emissor.reservar(perfil=perfil, l0=l0, recibo_l0=recibo_l0, recibo=recibo,
                                       recibo_bytes=recibo_bytes, destino=destino,
                                       autorizacao_emissao=autorizacao_emissao)
            nome = definicao.nome
            criado = True
            conteiner.criar(docker, definicao)
            conteiner.conferir_ambiente(docker, nome, imagem_id=imagem_id, l0=l0)  # antes de restaurar L0
            configuracao = conteiner.gravar_configuracao(docker, nome)
            conteiner.conferir_espaco(docker, nome, conteiner.espaco_necessario(recibo["l0"]["bytes"]))
            conteiner.restaurar(docker, nome)
            if apos_restauracao is not None:
                apos_restauracao(docker, nome)
            conteiner.checar_store(docker, nome)
            antes = conteiner.observar_store(docker, nome)
            conteiner.portao_antes(antes, recibo["origem"]["formato_store"])

            conteiner.iniciar_servidor(docker, nome)
            try:
                abertura = fachada(conteiner_nome=nome, perfil=perfil, recibo_l0=recibo_l0,
                                   raiz_coleta=preparo.raiz_coleta, versoes=versoes, runtime=runtime)
            except BaseException:
                try:  # a recusa da fachada prevalece; o servidor é parado e a instância destruída de todo modo
                    conteiner.encerrar_servidor(docker, nome)
                except RecusaD3:
                    pass
                raise
            conteiner.encerrar_servidor(docker, nome)
            depois = conteiner.observar_store(docker, nome)
            conteiner.portao_depois(antes, depois)
            conteiner.conferir_log_do_banco(docker, nome)

            falha_de_limpeza = conteiner.destruir_conferindo(docker, definicao)
            criado = False
            if falha_de_limpeza is not None:
                raise RecusaLimpezaD3(falha_de_limpeza, recursos=(definicao.nome, definicao.volume))

            observacoes, consultas = _observacoes(abertura, imagem_digest=imagem_digest, configuracao=configuracao,
                                                  antes=antes, depois=depois)
            # `concluir` reconfere o SHA-256 de L0 depois da destruição da instância (elo pós-coleta).
            return emissor.concluir(
                preparo, observacoes=observacoes, consultas_executadas=consultas, commit_emissor=commit_emissor,
                base_sha256_esperada=base_sha256_esperada, autorizacao_manutencao=autorizacao_manutencao,
                operacional={**(operacional or {}), "conteiner": (operacional or {}).get("conteiner") or nome})
    except BaseException as erro:
        # Recusa ou interrupção com a instância criada: destrói e confere. Se a destruição não puder ser
        # confirmada, isso é sinalizado, com os nomes a remover e a recusa original preservada.
        if criado and definicao is not None:
            falha_de_limpeza = conteiner.destruir_conferindo(docker, definicao)
            if falha_de_limpeza is not None:
                raise RecusaLimpezaD3(falha_de_limpeza, recursos=(definicao.nome, definicao.volume),
                                      original=erro if isinstance(erro, RecusaD3) else None) from None
        raise
    finally:
        emissor.descartar(preparo)
