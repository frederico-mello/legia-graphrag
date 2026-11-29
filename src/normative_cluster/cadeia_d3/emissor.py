"""Caminho de emissão D3 do lado produtor, sem assinatura (tarefas 2.2, 2.3 e 2.6; decisões 4, 5 e 7).

`empacotar` recebe L0, seu recibo, um driver já apontado para a instância efêmera e as observações
do contêiner, e publica um pacote **não assinado**: `l1.json`, `manifest.json`, os três JSONL,
`recibo-l0.json`, `recibo-c2.json` e `recibo-operacional.json`. A assinatura é etapa separada
(`assinatura.assinar`), posterior e feita fora do ambiente que abre o banco.

Variante determinística (decisão 5): mesmas consultas do caminho offline, `ambiente` conforme o
perfil, `data_utc` igual ao instante do recibo L0 e host lógico fixo. Nada aqui usa rede.

Em fixture, o contêiner não existe: o driver é sintético e as observações são dadas pelo teste.
Quem sobe o contêiner e produz as observações reais é o grupo 3 da change.
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
import socket
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from src.normative_cluster import congelamento, exportacao
from src.normative_cluster.acesso import MODO_LEITURA, AcessoLeitura, ConsultaNaoPermitida, ErroAcesso
from src.normative_cluster.cadeia_d3 import pacote as _pacote
from src.normative_cluster.cadeia_d3 import recibos
from src.normative_cluster.cadeia_d3.recusa import RecusaD3
from src.normative_cluster.contrato import ARQUIVO_NORMAS, ARQUIVOS_DADOS, RetratoInconsistente
from src.normative_cluster.diretorio import (
    MODO_ARQUIVO, MODO_DIRETORIO, SUBDIR_ESTUDO, ErroDiretorioEstudo, SegredoNaSaida, serializar_json, sha256_bytes,
)
from src.normative_cluster.driver_sintetico import FakeDriver
from src.normative_cluster.entrada_l1 import BASE_D11, MANIFESTO_RETRATO
from src.normative_cluster.identidade import CLASSE_NUMERICO, classificar_id
from src.normative_cluster.validacao_retrato import LeituraLocalRecusada

# Decisão 5 (d): identificador lógico fixo do endpoint de loopback da fachada, nunca o host da origem.
HOST_LOGICO_D3 = "fachada-c2.loopback.invalid"
_EXEC_COLETA = "coleta"
_RAIZ_FONTES = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class ObservacoesC2:
    """O que só o contêiner e a fachada conseguem observar. Vai ao recibo C2, sem relógio nem caminhos."""

    imagem_digest: str
    configuracao_sha256: str
    formato_store: str
    ultima_transacao_antes: int
    ultima_transacao_depois: int
    recovery_required: bool
    status_banco: str
    acesso_banco: str
    privilegios_leitor: tuple[str, ...]
    sondagem_instrucao: str
    sondagem_resultado: str

    def como_dict(self) -> dict:
        return {
            "imagem_digest": self.imagem_digest,
            "configuracao_sha256": self.configuracao_sha256,
            "formato_store": self.formato_store,
            "ultima_transacao": {"antes": self.ultima_transacao_antes, "depois": self.ultima_transacao_depois},
            "recovery_required": self.recovery_required,
            "estado_acesso": {"status": self.status_banco, "acesso": self.acesso_banco},
            "privilegios_leitor": list(self.privilegios_leitor),
            "sondagem_escrita": {"instrucao": self.sondagem_instrucao, "resultado": self.sondagem_resultado},
        }


def hash_fontes() -> str:
    """SHA-256 dos fontes do pacote `normative_cluster` (nome relativo -> hash), para o recibo C2."""
    arquivos = {
        caminho.relative_to(_RAIZ_FONTES).as_posix(): sha256_bytes(caminho.read_bytes())
        for caminho in sorted(_RAIZ_FONTES.rglob("*"))
        if caminho.is_file() and "__pycache__" not in caminho.parts and caminho.suffix != ".pyc"
    }
    return sha256_bytes(serializar_json(arquivos))


def base_d11_derivada(normas_jsonl: bytes) -> tuple[int, str]:
    """Quantidade e SHA-256 da base numérica, calculados como o consumidor calcula em `ler_l1`."""
    ids = sorted(
        registro["id_norma"] for registro in map(json.loads, normas_jsonl.splitlines())
        if classificar_id(registro["id_norma"]) == CLASSE_NUMERICO
    )
    return len(ids), sha256_bytes(serializar_json(ids))


def _escrever(pasta: Path, nome: str, dados: bytes) -> None:
    fd = os.open(pasta / nome, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, MODO_ARQUIVO)
    with os.fdopen(fd, "wb") as arquivo:
        arquivo.write(dados)


def _ler_recibo_l0(caminho: Path) -> tuple[bytes, dict]:
    try:
        fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        raise RecusaD3("l0", "recibo_ausente") from None
    with os.fdopen(fd, "rb") as arquivo:
        dados = arquivo.read(recibos.LIMITE_RECIBO + 1)
    return dados, recibos.validar_recibo_l0(dados)


def _conferir_classe(perfil: str, recibo_l0: Mapping[str, Any], driver: Any) -> str:
    """Decisão 4: `d3` só de L0 real, `fixture` só de dado sintético. Nunca a combinação cruzada."""
    ambiente = _pacote.ambiente_do_perfil(perfil)
    if recibo_l0["classe_dado"] != ambiente:
        raise RecusaD3("l1", "perfil_incompativel_com_a_classe_do_dado")
    if (perfil == "fixture") != isinstance(driver, FakeDriver):
        raise RecusaD3("l1", "perfil_incompativel_com_a_fonte")
    return ambiente


def _recibo_operacional(*, operacional: Mapping[str, Any], l0: Path, recibo_l0: Path, destino: Path,
                        autorizacao: Mapping[str, Any], base: tuple[int, str]) -> bytes:
    relogio = operacional.get("relogio") or datetime.now(timezone.utc)
    dados = recibos.serializar_recibo({
        "schema_version": recibos.SCHEMA_RECIBO,
        "relogio_utc": relogio.astimezone(timezone.utc).strftime(recibos.FORMATO_INSTANTE),
        "host": operacional.get("host") or socket.gethostname() or "nao_determinado",
        "operador": operacional.get("operador") or getpass.getuser(),
        "identificadores": {"exec_id": destino.name, "processo": os.getpid(),
                            "conteiner": operacional.get("conteiner")},
        "caminhos": {"l0": str(l0), "recibo_l0": str(recibo_l0), "pacote": str(destino)},
        "autorizacao_emissao": dict(autorizacao),
        "base_d11": {"quantidade": base[0], "sha256": base[1]},
    })
    recibos.validar_recibo_operacional(dados)
    return dados


def empacotar(
    *,
    perfil: str,
    l0: Path,
    recibo_l0: Path,
    driver: Any,
    observacoes: ObservacoesC2,
    destino: Path,
    commit_emissor: str,
    autorizacao_emissao: Mapping[str, Any] | None,
    base_sha256_esperada: str | None = None,
    versoes: dict | None = None,
    operacional: Mapping[str, Any] | None = None,
) -> Path:
    """Publica em `destino` (que não pode existir) um pacote L1 não assinado, ou recusa sem saída parcial.

    Toda falha vira `RecusaD3(elo, critério)`, sem valores da entrada. `base_sha256_esperada` é a
    pré-conferência opcional da base D11: a referência é externa ao pacote e não é fornecida pelo emissor.
    """
    l0, recibo_l0, destino = Path(l0), Path(recibo_l0), Path(destino)
    trabalho: Path | None = None
    reservado = False
    try:
        if not recibos._AUTORIZACAO(autorizacao_emissao):
            raise RecusaD3("autorizacao", "emissao_sem_autorizacao_datada")
        recibo_bytes, recibo = _ler_recibo_l0(recibo_l0)
        ambiente = _conferir_classe(perfil, recibo, driver)
        # Store e servidor: conferidos antes de qualquer sessão; sondagem aceita interrompe sem coletar.
        recibos.conferir_observacoes(observacoes.como_dict())
        recibos.conferir_l0(l0, recibo)

        if not destino.is_absolute() or ".." in destino.parts or not destino.parent.is_dir():
            raise RecusaD3("conteiner", "diretorio_de_saida_invalido")
        try:
            os.mkdir(destino, MODO_DIRETORIO)  # reserva exclusiva: tentativa nova, diretório novo
        except FileExistsError:
            raise RecusaD3("conteiner", "diretorio_de_saida_existente") from None
        reservado = True
        trabalho = Path(tempfile.mkdtemp(prefix=".d3-emissao-", dir=destino.parent))
        raiz_coleta, montagem = trabalho / "coleta", trabalho / "pacote"
        os.mkdir(raiz_coleta, MODO_DIRETORIO)
        os.mkdir(montagem, MODO_DIRETORIO)

        instante = datetime.strptime(recibo["instante_retrato_utc"]["valor"], recibos.FORMATO_INSTANTE)
        acesso = AcessoLeitura(driver, recibos.BANCO_L0, host=HOST_LOGICO_D3, ambiente=ambiente,
                               consultas_deterministicas=True)
        exportacao.exportar_retrato(acesso, raiz_coleta, _EXEC_COLETA,
                                    agora=instante.replace(tzinfo=timezone.utc), versoes=versoes)
        if acesso.transacoes_de_leitura != 1 or acesso.modos_de_sessao != [MODO_LEITURA]:
            raise RecusaD3("fachada", "coleta_fora_de_transacao_de_leitura_unica")
        coleta = raiz_coleta / SUBDIR_ESTUDO / _EXEC_COLETA
        manifesto_bytes = (coleta / MANIFESTO_RETRATO).read_bytes()
        manifesto = json.loads(manifesto_bytes)
        dados = {nome: (coleta / nome).read_bytes() for nome in ARQUIVOS_DADOS}

        esperado = congelamento.bloco_congelamento(lexico_bytes=congelamento.ler_lexico())
        if any(manifesto["congelamento"].get(k) != esperado[k] for k in ("regras", "stopwords_efetivas", "lexico")):
            raise RecusaD3("l1", "congelamento_divergente_das_copias_locais")
        base = base_d11_derivada(dados[ARQUIVO_NORMAS])
        if (perfil == "d3" and base[0] != BASE_D11) or (
                base_sha256_esperada is not None and base[1] != base_sha256_esperada):
            raise RecusaD3("l1", "base_d11_divergente_da_esperada")
        try:
            recibos.conferir_l0(l0, recibo)  # L0 não pode ter mudado durante a coleta
        except RecusaD3 as recusa:
            raise RecusaD3("pos_coleta", f"l0_{recusa.criterio}") from None

        servidor = manifesto["origem"]["versao_servidor"]
        recibo_c2 = recibos.serializar_recibo({
            "schema_version": recibos.SCHEMA_RECIBO,
            "l0": {"id": recibo["l0"]["id"], "sha256": recibo["l0"]["sha256"]},
            "recibo_l0_sha256": sha256_bytes(recibo_bytes),
            **{k: v for k, v in observacoes.como_dict().items() if k != "formato_store"},
            "servidor": {"versoes": servidor["versoes"], "edicao": servidor["edicao"],
                         "formato_store": observacoes.formato_store},
            "consultas_executadas": sorted(set(acesso.consultas_executadas)),
            "verificacoes": {v["id"]: v["resultado"] for v in manifesto["verificacoes"]},
            "snapshot_id": manifesto["snapshot_id"],
            "manifesto_sha256": sha256_bytes(manifesto_bytes),
            "emissor": {"commit": commit_emissor, "fontes_sha256": hash_fontes()},
        })
        recibos.validar_recibo_c2(recibo_c2)
        envelope = _pacote.montar_envelope(perfil=perfil, l0=recibo["l0"], recibo_c2=recibo_c2,
                                           snapshot_id=manifesto["snapshot_id"], manifesto=manifesto_bytes)

        for nome, conteudo in {**dados, MANIFESTO_RETRATO: manifesto_bytes, _pacote.ENVELOPE: envelope,
                               _pacote.RECIBO_L0: recibo_bytes, _pacote.RECIBO_C2: recibo_c2}.items():
            _escrever(montagem, nome, conteudo)
        _pacote.conferir_elos(montagem)  # relê do disco o que será publicado
        _escrever(montagem, _pacote.RECIBO_OPERACIONAL, _recibo_operacional(
            operacional=operacional or {}, l0=l0, recibo_l0=recibo_l0, destino=destino,
            autorizacao=autorizacao_emissao, base=base))
        os.rename(montagem, destino)  # substitui apenas a reserva vazia
        reservado = False
        return destino
    except RecusaD3:
        raise
    except LeituraLocalRecusada as recusa:
        raise RecusaD3("pacote", recusa.verificacao) from None
    except RetratoInconsistente:
        raise RecusaD3("fachada", "verificacao_c1_c12") from None
    except SegredoNaSaida:
        raise RecusaD3("fachada", "credencial_nas_saidas") from None
    except congelamento.CongelamentoDivergente:
        raise RecusaD3("l1", "congelamento_divergente_das_copias_locais") from None
    except ConsultaNaoPermitida:
        raise RecusaD3("fachada", "consulta_fora_da_lista_fechada") from None
    except ErroAcesso:
        raise RecusaD3("fachada", "erro_de_acesso") from None
    except ErroDiretorioEstudo:
        raise RecusaD3("conteiner", "diretorio_de_trabalho") from None
    except Exception as erro:  # noqa: BLE001 - falha fechada: a mensagem original pode conter valores
        raise RecusaD3("emissor", f"falha_interna.{type(erro).__name__}") from None
    finally:
        if trabalho is not None:
            shutil.rmtree(trabalho, ignore_errors=True)
        if reservado:
            try:
                os.rmdir(destino)
            except OSError:
                pass
