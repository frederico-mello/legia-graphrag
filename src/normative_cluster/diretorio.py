"""Diretório de execução seguro (tarefa 1.4; regras.md §11; design.md §7).

Garantias:
- diretório padrão fora da árvore versionada: `${LEGIAG_ESTUDO_HOME:-~/legia-graphrag-estudos}/
  normative-cluster-comparison/<exec-id>/`. Se a raiz estiver dentro de um repositório git, a
  saída precisa ser ignorada por `git check-ignore`, senão é recusada;
- criação exclusiva: o diretório final é reservado com mkdir antes de qualquer leitura; se já
  existe, a execução é recusada sem tocar em nada;
- escrita num temporário irmão e renomeação atômica ao final. A renomeação substitui apenas a
  reserva vazia, e nunca um diretório com conteúdo;
- permissões 0700 em diretórios novos e 0600 em arquivos; raiz e subdiretório existentes
  devem pertencer ao usuário efetivo e ter modo 0700;
- confinamento: componentes existentes do caminho absoluto sem symlink, exec-id sem separador
  nem `..`; ancestrais externos são infraestrutura confiável do operador;
- varredura de credenciais antes de publicar: se algo for encontrado, nada é publicado;
- escape de CSV contra injeção de fórmula.

Não reutiliza `src/utils/sanitize.resolve_safe_path`, que é para entrada não confiável.
Falha interrompida após a reserva grava manifesto com estado `falhou` (sem limpeza automática).
"""

from __future__ import annotations

import csv
import errno
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from src.normative_cluster.segredos import (
    PADROES_CREDENCIAL,
    achados_saida_sistema,
    contem_valor_exato,
    redigir,
    varrer_jsonl_corpus,
)

SUBDIR_ESTUDO = "normative-cluster-comparison"
VAR_RAIZ = "LEGIAG_ESTUDO_HOME"
RAIZ_PADRAO = "~/legia-graphrag-estudos"
MODO_DIRETORIO = 0o700
MODO_ARQUIVO = 0o600
NOME_MANIFESTO = "manifest.json"
REGEX_EXEC_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
REGEX_NOME_ARQUIVO = re.compile(r"[a-z0-9][a-z0-9._-]{0,80}")
PREFIXOS_FORMULA = ("=", "+", "-", "@", "\t", "\r")


class ErroDiretorioEstudo(Exception):
    """Base dos erros do diretório de execução."""


class ExecucaoExistente(ErroDiretorioEstudo):
    """O diretório da execução já existe. Nada é sobrescrito."""


class CaminhoNaoConfinado(ErroDiretorioEstudo):
    """Raiz relativa, exec-id inválido, symlink no caminho ou caminho fora da raiz."""


class SaidaNaoIgnorada(ErroDiretorioEstudo):
    """Raiz dentro de repositório git sem cobertura por `git check-ignore`."""


class SegredoNaSaida(ErroDiretorioEstudo):
    """A varredura encontrou credencial. A saída não é publicada; o temporário fica para inspeção."""


class _SegredoNoNome(SegredoNaSaida):
    """Recusa especifica de nome; permite sanear somente esta substituta no exit."""


def escapar_celula(valor: Any) -> str:
    """Prefixa com apóstrofo célula que começa com caractere de fórmula (literal: também números negativos)."""
    if valor is None:
        return ""
    texto = valor if isinstance(valor, str) else str(valor)
    if texto.startswith(PREFIXOS_FORMULA):
        return "'" + texto
    return texto


def escrever_csv_bytes(cabecalho: Sequence[str], linhas: Sequence[Sequence[Any]]) -> bytes:
    buffer = io.StringIO()
    escritor = csv.writer(buffer, lineterminator="\n")
    escritor.writerow([escapar_celula(c) for c in cabecalho])
    for linha in linhas:
        escritor.writerow([escapar_celula(c) for c in linha])
    return buffer.getvalue().encode("utf-8")


def serializar_json(objeto: Any) -> bytes:
    return (json.dumps(objeto, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def sha256_bytes(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def raiz_configurada(ambiente: Mapping[str, str]) -> Path:
    """Raiz a partir de LEGIAG_ESTUDO_HOME, ou o padrão. Recebe o mapeamento, não lê o ambiente sozinha."""
    valor = ambiente.get(VAR_RAIZ)
    caminho = Path(valor) if valor else Path(os.path.expanduser(RAIZ_PADRAO))
    return caminho


def _repositorio_envolvente(caminho: Path) -> Path | None:
    for pai in [caminho, *caminho.parents]:
        if (pai / ".git").exists():
            return pai
    return None


def _checar_cobertura_git(destino: Path) -> None:
    """Se o destino estiver dentro de um repositório, exige que `git check-ignore` o cubra."""
    base = Path(os.path.realpath(destino.parent))
    repositorio = _repositorio_envolvente(base)
    if repositorio is None:
        return
    relativo = Path(os.path.realpath(destino)).relative_to(Path(os.path.realpath(repositorio)))
    resultado = subprocess.run(
        ["git", "-C", str(repositorio), "check-ignore", "-q", "--", str(relativo)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if resultado.returncode != 0:
        raise SaidaNaoIgnorada(
            f"a saída {relativo} está dentro do repositório {repositorio} e não é coberta por git check-ignore; "
            "use a raiz padrão fora do repositório ou inclua a raiz no .gitignore"
        )


def _verificar_componentes(destino: Path, raiz: Path, *, exigir_existente: bool = False) -> None:
    componentes = list(reversed((destino, *destino.parents)))
    for trecho in componentes:
        try:
            info = os.lstat(trecho)
        except FileNotFoundError as exc:
            if exigir_existente:
                raise CaminhoNaoConfinado(f"componente ausente: {trecho}") from exc
            break
        if stat.S_ISLNK(info.st_mode):
            raise CaminhoNaoConfinado(f"symlink recusado no caminho da execução: {trecho}")
        if trecho != destino and not stat.S_ISDIR(info.st_mode):
            raise CaminhoNaoConfinado(f"componente não é diretório: {trecho}")
        if trecho in (raiz, raiz / SUBDIR_ESTUDO) or (exigir_existente and trecho == destino):
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != MODO_DIRETORIO:
                raise CaminhoNaoConfinado(f"diretório deve pertencer ao usuário efetivo e ter modo 0700: {trecho}")


def preparar_destino(raiz: Path, exec_id: str) -> Path:
    """Valida raiz e exec-id e devolve o destino, sem criar nada."""
    if not os.path.isabs(str(raiz)):
        raise CaminhoNaoConfinado("a raiz configurada deve ser um caminho absoluto")
    if ".." in raiz.parts:
        raise CaminhoNaoConfinado("a raiz configurada não pode conter '..'")
    if not REGEX_EXEC_ID.fullmatch(exec_id) or ".." in exec_id:
        raise CaminhoNaoConfinado(f"exec-id inválido: {exec_id!r}")
    destino = raiz / SUBDIR_ESTUDO / exec_id
    _verificar_componentes(destino, raiz)
    return destino


def _garantir_cadeia(caminho: Path) -> None:
    """Cria, com 0700, os diretórios faltantes até `caminho`. Diretórios existentes não são alterados."""
    faltantes: list[Path] = []
    atual = caminho
    while not os.path.lexists(atual):
        faltantes.append(atual)
        atual = atual.parent
    if not atual.is_dir():
        raise CaminhoNaoConfinado(f"{atual} existe e não é diretório")
    for diretorio in reversed(faltantes):
        os.mkdir(diretorio, MODO_DIRETORIO)
        os.chmod(diretorio, MODO_DIRETORIO)


class DiretorioExecucao:
    """Context manager: reserva o destino, escreve num temporário e publica por renomeação atômica."""

    def __init__(
        self,
        raiz: Path,
        exec_id: str,
        *,
        agora: datetime | None = None,
        arquivos_corpus: Sequence[str] = (),
        segredos_exatos: Sequence[str] = (),
    ) -> None:
        """`arquivos_corpus`: arquivos cujo texto é dado da fonte (escopo corpus, ver segredos.py).
        `segredos_exatos`: valores sensíveis conhecidos pelo chamador; nunca são impressos nem gravados."""
        self.raiz = Path(raiz)
        self.exec_id = exec_id
        self.destino = preparar_destino(self.raiz, exec_id)
        self.arquivos_corpus = tuple(arquivos_corpus)
        self.segredos_exatos = tuple(v for v in segredos_exatos if v)
        self._agora = agora or datetime.now(timezone.utc)
        self._tmp: Path | None = None
        self._publicado = False
        self._reprovado = False  # credencial achada em concluir: nada publica (vale também no __exit__)
        self.detalhes_falha: dict[str, Any] = {}

    @property
    def publicado(self) -> bool:
        return self._publicado

    @property
    def temporario(self) -> Path | None:
        return self._tmp

    def __enter__(self) -> "DiretorioExecucao":
        # revalida: symlink criado entre __init__ e __enter__ precisa ser recusado (review M7)
        self.destino = preparar_destino(self.raiz, self.exec_id)
        _checar_cobertura_git(self.destino)
        _garantir_cadeia(self.destino.parent)
        self.destino = preparar_destino(self.raiz, self.exec_id)
        if os.path.lexists(self.destino):
            raise ExecucaoExistente(f"o diretório da execução já existe: {self.destino}. Nada foi sobrescrito.")
        os.mkdir(self.destino, MODO_DIRETORIO)  # reserva exclusiva
        os.chmod(self.destino, MODO_DIRETORIO)
        self._tmp = self.destino.parent / f".tmp-{self.exec_id}-{uuid.uuid4().hex[:12]}"
        os.mkdir(self._tmp, MODO_DIRETORIO)
        os.chmod(self._tmp, MODO_DIRETORIO)
        return self

    def escrever(self, nome: str, dados: bytes, *, substituir: bool = False) -> str:
        """Grava arquivo com 0600 no temporário e devolve o sha256. `substituir` só vale para o manifesto."""
        self._exigir_aberto()
        if not REGEX_NOME_ARQUIVO.fullmatch(nome) or ".." in nome:
            raise CaminhoNaoConfinado(f"nome de arquivo inválido: {nome!r}")
        if substituir and nome != NOME_MANIFESTO:
            raise CaminhoNaoConfinado("substituição permitida somente para o manifesto")
        _verificar_componentes(self._tmp, self.raiz, exigir_existente=True)
        caminho = self._tmp / nome
        if os.path.lexists(caminho):
            if not stat.S_ISREG(os.lstat(caminho).st_mode):
                raise CaminhoNaoConfinado("arquivo não regular recusado na escrita")
            if substituir:
                caminho.unlink()  # manifesto regular do próprio temporário
        descritor = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, MODO_ARQUIVO)
        with os.fdopen(descritor, "wb") as arquivo:
            os.fchmod(arquivo.fileno(), MODO_ARQUIVO)
            arquivo.write(dados)
        return sha256_bytes(dados)

    def ler(self, nome: str) -> bytes:
        self._exigir_aberto()
        if not REGEX_NOME_ARQUIVO.fullmatch(nome) or ".." in nome:
            raise CaminhoNaoConfinado(f"nome de arquivo inválido: {nome!r}")
        _verificar_componentes(self._tmp, self.raiz, exigir_existente=True)
        caminho = self._tmp / nome
        try:
            descritor = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENXIO):
                raise CaminhoNaoConfinado(f"arquivo não regular recusado: {caminho}") from exc
            raise
        try:
            if not stat.S_ISREG(os.fstat(descritor).st_mode):
                raise CaminhoNaoConfinado(f"arquivo não regular recusado: {caminho}")
            blocos = []
            while bloco := os.read(descritor, 1024 * 1024):
                blocos.append(bloco)
            dados = b"".join(blocos)
        except BaseException:
            try:
                os.close(descritor)
            except BaseException:
                pass
            raise
        os.close(descritor)
        return dados

    def nomes(self) -> list[str]:
        self._exigir_aberto()
        _verificar_componentes(self._tmp, self.raiz, exigir_existente=True)
        nomes = []
        for caminho in self._tmp.iterdir():
            nome = caminho.name
            if not REGEX_NOME_ARQUIVO.fullmatch(nome) or ".." in nome:
                raise CaminhoNaoConfinado("nome de arquivo inválido na enumeração")
            if not stat.S_ISREG(os.lstat(caminho).st_mode):
                raise CaminhoNaoConfinado("arquivo não regular recusado na enumeração")
            if contem_valor_exato(nome, self.segredos_exatos):
                raise _SegredoNoNome("segredo detectado em nome de arquivo; nada foi publicado")
            nomes.append(nome)
        return sorted(nomes)

    def relatorio_varredura(self) -> dict[str, Any]:
        """Registro da varredura por arquivo: escopo, padrões, achados e contagens por campo.

        Nunca inclui o trecho casado nem o valor sensível. Um arquivo de corpus traz abortos por campo
        e contagens genéricas por campo; um arquivo de sistema traz achados por nome.
        """
        self._exigir_aberto()
        arquivos: dict[str, Any] = {}
        for nome in self.nomes():
            texto = self.ler(nome).decode("utf-8", errors="replace")
            if nome in self.arquivos_corpus:
                varredura = varrer_jsonl_corpus(texto, self.segredos_exatos)
                arquivos[nome] = {
                    "escopo": "corpus",
                    "campos_varridos": varredura["campos_varridos"],
                    "abortos": varredura["abortos"],
                    "contagens_por_campo": varredura["contagens_por_campo"],
                }
            else:
                arquivos[nome] = {"escopo": "sistema", "achados": achados_saida_sistema(texto, self.segredos_exatos)}
        return {
            "executada": True,
            "padroes_verificados": [nome for nome, _padrao in PADROES_CREDENCIAL],
            "verificacao_exata": (
                "executada" if self.segredos_exatos
                else "nao_executada, valor de NEO4J_LEITURA_PASSWORD nao informado"
            ),
            "arquivos": arquivos,
        }

    @staticmethod
    def reprovados(relatorio: Mapping[str, Any]) -> dict[str, list[str]]:
        """Arquivo -> motivos que reprovam a publicação. Sistema: nomes. Corpus: campo:nome."""
        resultado: dict[str, list[str]] = {}
        for nome, entrada in relatorio["arquivos"].items():
            if entrada["escopo"] == "sistema":
                motivos = list(entrada["achados"])
            else:
                motivos = [f"{campo}:{n}" for campo, nomes in entrada["abortos"].items() for n in nomes]
            if motivos:
                resultado[nome] = motivos
        return resultado

    def varrer_credenciais(self) -> dict[str, list[str]]:
        """Motivos que reprovam a publicação, por arquivo. Vazio quando a saída pode ser publicada."""
        return self.reprovados(self.relatorio_varredura())

    def concluir(self, manifesto: Mapping[str, Any]) -> Path:
        """Grava o manifesto de conclusão, varre de novo e publica somente se nada reprovar."""
        self._exigir_aberto()
        self.escrever(NOME_MANIFESTO, serializar_json(dict(manifesto)), substituir=True)
        reprovados = self.varrer_credenciais()
        if reprovados:
            self._reprovado = True
            detalhe = "; ".join(f"{n}: {', '.join(m)}" for n, m in sorted(reprovados.items()))
            raise SegredoNaSaida(
                f"credencial encontrada nas saídas ({detalhe}); nada foi publicado. "
                f"Inspecione o temporário {self._tmp} e remova a origem do segredo."
            )
        return self._publicar()

    def _publicar(self) -> Path:
        try:
            os.rename(self._tmp, self.destino)  # substitui apenas a reserva vazia
        except OSError as exc:
            raise ExecucaoExistente(f"não foi possível publicar a execução em {self.destino}: {exc}") from exc
        self._publicado = True
        self._tmp = None
        return self.destino

    def _exigir_aberto(self) -> None:
        if self._tmp is None:
            raise ErroDiretorioEstudo("o diretório da execução não está aberto para escrita")

    def __exit__(self, tipo, valor, tb) -> bool:
        if self._publicado or self._tmp is None:
            return False
        if valor is None:
            # saiu sem concluir: registra como falha, sem fingir sucesso
            motivo, mensagem = "saida_nao_concluida", "o bloco terminou sem concluir a execução"
        else:
            motivo, mensagem = type(valor).__name__, redigir(str(valor), self.segredos_exatos)[:300]
        try:
            arquivos_parciais = self.nomes()
        except _SegredoNoNome as substituta:
            # O erro do chamador permanece intacto; somente a cadeia entregue e cortada.
            substituta.__context__ = None
            substituta.__cause__ = None
            raise
        manifesto = {
            "schema_version": "1",
            "estado": "falhou",
            "data_utc": self._agora.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "motivo": motivo,
            "mensagem": mensagem,
            "detalhes": self.detalhes_falha,
            "arquivos_parciais": arquivos_parciais,
        }
        self.escrever(NOME_MANIFESTO, serializar_json(manifesto), substituir=True)
        # Não publica quando a varredura reprovou (inclusive em concluir, cujo manifesto já foi substituído
        # pelo de falha, sem valor): a mensagem de SegredoNaSaida diz 'nada foi publicado' e precisa ser verdade.
        if self._reprovado or self.varrer_credenciais():
            return False
        self._publicar()
        return False
