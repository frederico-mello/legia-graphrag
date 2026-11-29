"""Caminho de emissão D3 do lado produtor, sem assinatura (tarefas 2.2, 2.3 e 2.6; decisões 4, 5 e 7).

`empacotar` recebe L0, seu recibo, um driver já apontado para a instância efêmera e as observações
do contêiner, e publica um pacote **não assinado**: `l1.json`, `manifest.json`, os três JSONL,
`recibo-l0.json`, `recibo-c2.json` e `recibo-operacional.json`. A assinatura é etapa separada
(`assinatura.assinar`), posterior e feita fora do ambiente que abre o banco.

Variante determinística (decisão 5): mesmas consultas do caminho offline, `ambiente` conforme o
perfil, `data_utc` igual ao instante do recibo L0 e host lógico fixo. Nada aqui usa rede.

A emissão tem duas fases, porque parte das observações só existe depois do fechamento do servidor:
`coletar` roda com a instância aberta (pela fachada C2) e `concluir` roda depois da destruição da
instância, com a última transação e o formato do store observados antes e depois. `empacotar` faz
as duas em sequência e serve às fixtures em memória, em que o driver é sintético e as observações
são dadas pelo teste. O ciclo com contêiner está em `ciclo.py`.
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
import socket
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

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


class DriverEfemero:
    """Driver da fachada C2 para a instância efêmera restaurada de L0 (`fachada.py`).

    Só encaminha `session`. A classe do dado dessa fonte é a que o recibo L0 declara; por isso ela
    serve aos dois perfis, sempre depois de `conferir_classe`.
    """

    def __init__(self, driver: Any) -> None:
        self._driver = driver

    def session(self, **opcoes: Any) -> Any:
        return self._driver.session(**opcoes)


def conferir_classe(perfil: str, recibo_l0: Mapping[str, Any]) -> str:
    """Decisão 4: `d3` só de L0 real, `fixture` só de dado sintético. Nunca a combinação cruzada."""
    ambiente = _pacote.ambiente_do_perfil(perfil)
    if recibo_l0["classe_dado"] != ambiente:
        raise RecusaD3("l1", "perfil_incompativel_com_a_classe_do_dado")
    return ambiente


def conferir_fonte(perfil: str, driver: Any) -> None:
    """Fonte sintética em memória só emite `fixture`; fonte desconhecida não emite `fixture`."""
    if isinstance(driver, DriverEfemero):
        return
    if (perfil == "fixture") != isinstance(driver, FakeDriver):
        raise RecusaD3("l1", "perfil_incompativel_com_a_fonte")


def _recibo_operacional(*, operacional: Mapping[str, Any], l0: Path, recibo_l0: Path, destino: Path,
                        autorizacao: Mapping[str, Any], base: tuple[int, str],
                        manutencao: Mapping[str, Any] | None = None) -> bytes:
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
        "autorizacao_manutencao": dict(manutencao) if manutencao is not None else None,
        "base_d11": {"quantidade": base[0], "sha256": base[1]},
    })
    recibos.validar_recibo_operacional(dados)
    return dados


@dataclass(frozen=True)
class Preparo:
    """Entrada conferida e saída reservada de uma tentativa. `trabalho` é privado e descartável."""

    perfil: str
    ambiente: str
    l0: Path
    recibo_l0: Path
    recibo: Mapping[str, Any]
    recibo_bytes: bytes
    destino: Path
    trabalho: Path
    autorizacao_emissao: Mapping[str, Any]

    @property
    def raiz_coleta(self) -> Path:
        return self.trabalho / "coleta"


@contextmanager
def falha_fechada() -> Iterator[None]:
    """Toda falha vira `RecusaD3(elo, critério)`: a mensagem original pode conter valores da entrada."""
    try:
        yield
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
    except Exception as erro:  # noqa: BLE001 - falha fechada
        raise RecusaD3("emissor", f"falha_interna.{type(erro).__name__}") from None


def conferir_autorizacao(autorizacao: Any, criterio: str) -> None:
    if not recibos._AUTORIZACAO(autorizacao):
        raise RecusaD3("autorizacao", criterio)


def ler_recibo_l0(caminho: Path) -> tuple[bytes, dict]:
    return _ler_recibo_l0(Path(caminho))


def reservar(*, perfil: str, l0: Path, recibo_l0: Path, recibo: Mapping[str, Any], recibo_bytes: bytes,
             destino: Path, autorizacao_emissao: Mapping[str, Any]) -> Preparo:
    """Reserva `destino` (que não pode existir) e cria o diretório de trabalho privado ao lado dele."""
    destino = Path(destino)
    if not destino.is_absolute() or ".." in destino.parts or not destino.parent.is_dir():
        raise RecusaD3("conteiner", "diretorio_de_saida_invalido")
    try:
        os.mkdir(destino, MODO_DIRETORIO)  # reserva exclusiva: tentativa nova, diretório novo
    except FileExistsError:
        raise RecusaD3("conteiner", "diretorio_de_saida_existente") from None
    except OSError:
        raise RecusaD3("conteiner", "diretorio_de_saida_invalido") from None
    try:
        trabalho = Path(tempfile.mkdtemp(prefix=".d3-emissao-", dir=destino.parent))
        os.mkdir(trabalho / "coleta", MODO_DIRETORIO)
    except OSError:
        os.rmdir(destino)
        raise RecusaD3("conteiner", "diretorio_de_trabalho") from None
    return Preparo(perfil=perfil, ambiente=_pacote.ambiente_do_perfil(perfil), l0=Path(l0), recibo_l0=Path(recibo_l0),
                   recibo=recibo, recibo_bytes=recibo_bytes, destino=destino, trabalho=trabalho,
                   autorizacao_emissao=autorizacao_emissao)


def descartar(preparo: Preparo | None) -> None:
    """Remove o trabalho privado e a reserva vazia. Um pacote já publicado não é tocado."""
    if preparo is None:
        return
    shutil.rmtree(preparo.trabalho, ignore_errors=True)
    try:
        os.rmdir(preparo.destino)  # só sai se ainda for a reserva vazia
    except OSError:
        pass


_METADADOS_DO_ADMINISTRADOR = ("bancos", "privilegios", "versao")
_CONSULTAS_DO_ADMINISTRADOR = frozenset({"bancos", "privilegios_papel_leitor", "versao_servidor"})


def coletar(*, perfil: str, recibo: Mapping[str, Any], driver: Any, raiz_coleta: Path,
            versoes: dict | None = None, metadados: Mapping[str, Any] | None = None,
            segredos: Sequence[str] = ()) -> list[str]:
    """Fase 1, com a instância aberta: extrai o retrato para `raiz_coleta` e devolve as consultas do leitor.

    Sem `metadados` (fixture em memória), tudo sai de uma única transação de leitura. Com `metadados`
    (servidor real), bancos, privilégios do papel e versão vêm do administrador da instância
    descartável, em sessões separadas (decisão 3): o leitor de três privilégios não pode consultá-los,
    e o servidor não deixa um comando administrativo dividir a transação com a leitura do grafo. O
    leitor então confirma a própria identidade em uma sessão de leitura e extrai os dados em uma
    única transação de leitura, em outra.
    """
    ambiente = conferir_classe(perfil, recibo)
    conferir_fonte(perfil, driver)
    if metadados is not None and set(metadados) != set(_METADADOS_DO_ADMINISTRADOR):
        raise RecusaD3("fachada", "metadados_do_administrador_invalidos")
    instante = datetime.strptime(recibo["instante_retrato_utc"]["valor"], recibos.FORMATO_INSTANTE)
    acesso = AcessoLeitura(driver, recibos.BANCO_L0, host=HOST_LOGICO_D3, ambiente=ambiente,
                           consultas_deterministicas=True)
    exportacao.exportar_retrato(acesso, Path(raiz_coleta), _EXEC_COLETA, agora=instante.replace(tzinfo=timezone.utc),
                                versoes=versoes, segredos_exatos=tuple(segredos),
                                metadados_offline=dict(metadados) if metadados is not None else None)
    executadas = list(acesso.consultas_executadas)
    if metadados is None:
        unica = acesso.transacoes_de_leitura == 1 and acesso.modos_de_sessao == [MODO_LEITURA]
    else:  # identidade em uma sessão; dados em uma única transação de leitura, em outra
        unica = (acesso.transacoes_de_leitura == 2 and acesso.modos_de_sessao == [MODO_LEITURA, MODO_LEITURA]
                 and executadas[:1] == ["usuario_corrente"] and executadas.count("usuario_corrente") == 1
                 and not _CONSULTAS_DO_ADMINISTRADOR & set(executadas))
    if not unica:
        raise RecusaD3("fachada", "coleta_fora_de_transacao_de_leitura_unica")
    return sorted(set(executadas))


def concluir(preparo: Preparo, *, observacoes: ObservacoesC2, consultas_executadas: Sequence[str],
             commit_emissor: str, base_sha256_esperada: str | None = None,
             operacional: Mapping[str, Any] | None = None,
             autorizacao_manutencao: Mapping[str, Any] | None = None) -> Path:
    """Fase 2, sem servidor: confere o que foi coletado, monta recibo C2 e envelope e publica o pacote."""
    recibo, l0, destino = preparo.recibo, preparo.l0, preparo.destino
    recibos.conferir_observacoes(observacoes.como_dict())
    coleta = preparo.raiz_coleta / SUBDIR_ESTUDO / _EXEC_COLETA
    manifesto_bytes = (coleta / MANIFESTO_RETRATO).read_bytes()
    manifesto = json.loads(manifesto_bytes)
    dados = {nome: (coleta / nome).read_bytes() for nome in ARQUIVOS_DADOS}

    esperado = congelamento.bloco_congelamento(lexico_bytes=congelamento.ler_lexico())
    if any(manifesto["congelamento"].get(k) != esperado[k] for k in ("regras", "stopwords_efetivas", "lexico")):
        raise RecusaD3("l1", "congelamento_divergente_das_copias_locais")
    base = base_d11_derivada(dados[ARQUIVO_NORMAS])
    if (preparo.perfil == "d3" and base[0] != BASE_D11) or (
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
        "recibo_l0_sha256": sha256_bytes(preparo.recibo_bytes),
        **{k: v for k, v in observacoes.como_dict().items() if k != "formato_store"},
        "servidor": {"versoes": servidor["versoes"], "edicao": servidor["edicao"],
                     "formato_store": observacoes.formato_store},
        "consultas_executadas": sorted(set(consultas_executadas)),
        "verificacoes": {v["id"]: v["resultado"] for v in manifesto["verificacoes"]},
        "snapshot_id": manifesto["snapshot_id"],
        "manifesto_sha256": sha256_bytes(manifesto_bytes),
        "emissor": {"commit": commit_emissor, "fontes_sha256": hash_fontes()},
    })
    recibos.validar_recibo_c2(recibo_c2)
    envelope = _pacote.montar_envelope(perfil=preparo.perfil, l0=recibo["l0"], recibo_c2=recibo_c2,
                                       snapshot_id=manifesto["snapshot_id"], manifesto=manifesto_bytes)

    montagem = preparo.trabalho / "pacote"
    os.mkdir(montagem, MODO_DIRETORIO)
    for nome, conteudo in {**dados, MANIFESTO_RETRATO: manifesto_bytes, _pacote.ENVELOPE: envelope,
                           _pacote.RECIBO_L0: preparo.recibo_bytes, _pacote.RECIBO_C2: recibo_c2}.items():
        _escrever(montagem, nome, conteudo)
    _pacote.conferir_elos(montagem)  # relê do disco o que será publicado
    _escrever(montagem, _pacote.RECIBO_OPERACIONAL, _recibo_operacional(
        operacional=operacional or {}, l0=l0, recibo_l0=preparo.recibo_l0, destino=destino,
        autorizacao=preparo.autorizacao_emissao, base=base, manutencao=autorizacao_manutencao))
    os.rename(montagem, destino)  # substitui apenas a reserva vazia
    shutil.rmtree(preparo.trabalho, ignore_errors=True)
    return destino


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

    Caminho das fixtures em memória: as observações chegam prontas e as duas fases rodam em sequência.
    Toda falha vira `RecusaD3(elo, critério)`, sem valores da entrada. `base_sha256_esperada` é a
    pré-conferência opcional da base D11: a referência é externa ao pacote e não é fornecida pelo emissor.
    """
    l0, recibo_l0, destino = Path(l0), Path(recibo_l0), Path(destino)
    preparo: Preparo | None = None
    try:
        with falha_fechada():
            conferir_autorizacao(autorizacao_emissao, "emissao_sem_autorizacao_datada")
            recibo_bytes, recibo = _ler_recibo_l0(recibo_l0)
            conferir_classe(perfil, recibo)
            conferir_fonte(perfil, driver)
            # Store e servidor: conferidos antes de qualquer sessão; sondagem aceita interrompe sem coletar.
            recibos.conferir_observacoes(observacoes.como_dict())
            recibos.conferir_l0(l0, recibo)
            preparo = reservar(perfil=perfil, l0=l0, recibo_l0=recibo_l0, recibo=recibo, recibo_bytes=recibo_bytes,
                               destino=destino, autorizacao_emissao=autorizacao_emissao)
            consultas = coletar(perfil=perfil, recibo=recibo, driver=driver, raiz_coleta=preparo.raiz_coleta,
                                versoes=versoes)
            return concluir(preparo, observacoes=observacoes, consultas_executadas=consultas,
                            commit_emissor=commit_emissor, base_sha256_esperada=base_sha256_esperada,
                            operacional=operacional)
    finally:
        descartar(preparo)
