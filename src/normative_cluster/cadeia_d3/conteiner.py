"""Contêiner efêmero da cadeia D3 (tarefas 3.1, 3.4 e 3.5; design.md, decisões 2 e 7).

Três partes, nesta ordem:

1. **Definição** (`Definicao`): os argumentos exatos de criação do volume de trabalho e do
   contêiner. Imagem por digest, sem `pull`, sem porta publicada, sem rede (`--network none`,
   de modo que só existe `lo`), L0 montado somente leitura, volume de trabalho próprio da
   tentativa, raiz do sistema de arquivos somente leitura, sem capacidades.
2. **Validação estática** (`validar_comando`): todo comando passa por ela antes de chegar ao
   runtime. Só existe um conjunto fechado de subcomandos; `pull`, `push`, `login`, publicação de
   porta e qualquer rede além de `none` são recusados sem executar nada.
3. **Passos** sobre o contêiner criado: conferência do ambiente, configuração efetiva,
   restauração de L0 na cópia de trabalho, portões do store, início e fim do servidor, destruição.

Nada aqui abre sessão Bolt: o único cliente do servidor é a fachada C2 (`fachada.py`).

O runtime usado é o Docker, que era o disponível no host em que este grupo foi exercitado. Os
comandos ficam concentrados neste módulo para que a troca de runtime, se houver, seja local.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from src.normative_cluster.cadeia_d3.recusa import RecusaD3

REPOSITORIO_IMAGEM = "neo4j"
# Imagem oficial `neo4j:2026.10.1-enterprise` (linux/amd64), obtida uma única vez em 29/11/2026,
# em etapa separada e anterior à cadeia. P6: Enterprise com licença `evaluation`, runtime 2026.10.1.
DIGEST_FIXADO = "sha256:3483f2c9b28f7b9a0114e7942a1df11ed2d40728ed0b4435254dfb8ef029e65b"
LICENCA_ACEITA = "evaluation"  # P6 = (a). O aceite é ato do pesquisador; aqui só se confere que foi declarado.
_VALOR_LICENCA = "eval"  # valor de NEO4J_ACCEPT_LICENSE_AGREEMENT para a licença de avaliação
ROTULO = "legia.d3.cadeia"
BANCO = "neo4j"
BOLT_INTERNO = ("127.0.0.1", 7687)  # só existe dentro do contêiner; nunca é publicado
HOST_INTERNO = "d3-efemero"
USUARIO_INTERNO = "7474:7474"  # usuário `neo4j` da imagem oficial
ALVO_L0 = "/l0/l0.dump"
ALVO_TRABALHO = "/data"
FATOR_ESPACO = 8  # heurística: a cópia de trabalho ocupa várias vezes o dump comprimido
ESPACO_MINIMO = 2 * 1024**3

# Decisão 2: banco somente leitura, só loopback, serviços auxiliares desligados, sem importação por URL.
# As linhas `server.jvm.additional` da própria imagem são preservadas na configuração efetiva.
CONFIGURACAO: tuple[str, ...] = (
    "dbms.security.auth_enabled=true",
    "dbms.security.allow_csv_import_from_file_urls=false",
    f"server.databases.read_only={BANCO}",
    "server.default_listen_address=127.0.0.1",
    "server.default_advertised_address=127.0.0.1",
    f"server.bolt.listen_address={BOLT_INTERNO[0]}:{BOLT_INTERNO[1]}",
    "server.http.enabled=false",
    "server.https.enabled=false",
    "server.backup.enabled=false",
    "server.metrics.enabled=false",
    "db.logs.query.enabled=OFF",
    f"server.directories.data={ALVO_TRABALHO}",
    f"server.directories.logs={ALVO_TRABALHO}/logs",
    f"server.directories.run={ALVO_TRABALHO}/run",
    f"server.directories.import={ALVO_TRABALHO}/import",
    "server.memory.heap.initial_size=512m",
    "server.memory.heap.max_size=2g",
    "server.memory.pagecache.size=512m",
)

_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_TENTATIVA = re.compile(r"[a-z0-9]{8,32}")
_ROTULO = re.compile(r"[a-z0-9][a-z0-9._-]{0,62}=[A-Za-z0-9._-]{1,63}")
_NOME = re.compile(r"d3-(?:efemero|trabalho)-[a-z0-9]{8,32}")
_SHA256 = re.compile(r"[0-9a-f]{64}")

# Conjunto fechado de subcomandos. Não há `pull`, `push`, `login`, `build`, `network`, `cp` nem `prune`.
_SUBCOMANDOS = {
    ("run",), ("exec",), ("rm",), ("inspect",), ("ps",),
    ("volume", "create"), ("volume", "rm"), ("volume", "ls"), ("image", "inspect"),
}
_PROIBIDOS = (
    "-p", "--publish", "-P", "--publish-all", "--expose", "--net", "--link", "--privileged", "--cap-add",
    "--device", "--volumes-from", "--pid", "--ipc", "--uts", "--userns", "--dns", "--network-alias", "--ip",
    "--mac-address", "-v", "--volume",
)


@dataclass(frozen=True)
class Resultado:
    codigo: int
    saida: bytes
    erro: bytes = b""

    @property
    def texto(self) -> str:
        return self.saida.decode("utf-8", errors="replace")


Runtime = Callable[..., Resultado]


def _valor(argumentos: Sequence[str], opcao: str) -> list[str]:
    valores = [argumentos[i + 1] for i, a in enumerate(argumentos[:-1]) if a == opcao]
    return valores + [a.split("=", 1)[1] for a in argumentos if a.startswith(opcao + "=")]


def validar_comando(argumentos: Sequence[str]) -> None:
    """Teste estático da decisão 2: recusa `pull`, porta publicada e rede além de loopback, sem executar."""
    argumentos = list(argumentos)
    if not argumentos or not all(isinstance(a, str) and a and "\n" not in a and "\0" not in a for a in argumentos):
        raise RecusaD3("conteiner", "comando_invalido")
    if tuple(argumentos[:1]) not in _SUBCOMANDOS and tuple(argumentos[:2]) not in _SUBCOMANDOS:
        raise RecusaD3("conteiner", "subcomando_fora_da_lista_fechada")
    _conferir_alvo(argumentos)
    if argumentos[0] != "run":
        return
    # Opções vêm antes da imagem; depois dela, os tokens são o comando interno e não são opções do runtime.
    imagens = [i for i, a in enumerate(argumentos) if a.startswith(REPOSITORIO_IMAGEM + "@")]
    if len(imagens) != 1 or not _DIGEST.fullmatch(argumentos[imagens[0]].split("@", 1)[1]):
        raise RecusaD3("conteiner", "imagem_sem_digest")
    opcoes = argumentos[1:imagens[0]]
    for opcao in opcoes:
        if opcao in _PROIBIDOS or any(opcao.startswith(p + "=") for p in _PROIBIDOS if p.startswith("--")) or (
                opcao.startswith("-p") and not opcao.startswith("--")):
            raise RecusaD3("conteiner", "opcao_proibida")
    if _valor(opcoes, "--pull") != ["never"]:
        raise RecusaD3("conteiner", "pull_nao_desligado")
    if _valor(opcoes, "--network") != ["none"]:
        raise RecusaD3("conteiner", "rede_alem_de_loopback")
    montagens = _valor(opcoes, "--mount")
    l0 = [m for m in montagens if f"target={ALVO_L0}" in m.split(",")]
    if len(l0) != 1 or "readonly" not in l0[0].split(",") or "type=bind" not in l0[0].split(","):
        raise RecusaD3("conteiner", "l0_nao_montado_somente_leitura")
    if any(m.split(",")[0] not in ("type=bind", "type=volume") for m in montagens) or len(montagens) != 2:
        raise RecusaD3("conteiner", "montagem_fora_da_definicao")
    if f"NEO4J_ACCEPT_LICENSE_AGREEMENT={_VALOR_LICENCA}" not in _valor(opcoes, "--env"):
        raise RecusaD3("conteiner", "licenca_nao_aceita")
    if "--read-only" not in opcoes or _valor(opcoes, "--cap-drop") != ["ALL"]:
        raise RecusaD3("conteiner", "endurecimento_ausente")


def _conferir_alvo(argumentos: list[str]) -> None:
    """Todo comando age só sobre recursos com o nome ou o rótulo da própria cadeia, nunca sobre os de terceiros."""
    cabeca = tuple(argumentos[:2]) if tuple(argumentos[:2]) in _SUBCOMANDOS else tuple(argumentos[:1])
    if cabeca == ("exec",):
        alvos = [a for a in argumentos[1:] if not a.startswith("-")][:1]
    elif cabeca == ("run",):
        alvos = _valor(argumentos, "--name")
    elif cabeca in (("rm",), ("inspect",), ("volume", "create"), ("volume", "rm")):
        alvos = argumentos[-1:]
    elif cabeca in (("ps",), ("volume", "ls")):
        if not any(f.startswith(f"label={ROTULO}=") for f in _valor(argumentos, "--filter")):
            raise RecusaD3("conteiner", "alvo_fora_da_cadeia")
        return
    else:  # image inspect
        if not argumentos[-1].startswith(REPOSITORIO_IMAGEM + "@sha256:"):
            raise RecusaD3("conteiner", "alvo_fora_da_cadeia")
        return
    prefixo = "d3-trabalho-" if cabeca[0] == "volume" else "d3-efemero-"
    if len(alvos) != 1 or not _NOME.fullmatch(alvos[0]) or not alvos[0].startswith(prefixo):
        raise RecusaD3("conteiner", "alvo_fora_da_cadeia")
    if cabeca in (("run",), ("volume", "create")):
        # Só o que vem antes da imagem (ou do nome do volume) é opção do runtime.
        fim = next((i for i, a in enumerate(argumentos) if a.startswith(REPOSITORIO_IMAGEM + "@")), len(argumentos) - 1)
        opcoes = argumentos[:fim]
        da_cadeia = [r for r in _valor(opcoes, "--label") + _valor(opcoes, "-l") if r.split("=", 1)[0] == ROTULO]
        if da_cadeia != [f"{ROTULO}={alvos[0].removeprefix(prefixo)}"]:
            raise RecusaD3("conteiner", "rotulo_reservado_a_cadeia")


class Docker:
    """Executa comandos do runtime depois da validação estática. Não tem caminho para comando livre."""

    def __init__(self, binario: str = "docker") -> None:
        self._binario = binario

    def comando(self, argumentos: Sequence[str]) -> list[str]:
        validar_comando(argumentos)
        return [self._binario, *argumentos]

    def __call__(self, argumentos: Sequence[str], *, entrada: bytes | None = None, prazo: float = 600) -> Resultado:
        try:
            feito = subprocess.run(self.comando(argumentos), input=entrada, capture_output=True, timeout=prazo,
                                   check=False, stdin=subprocess.DEVNULL if entrada is None else None)
        except (OSError, subprocess.SubprocessError):
            raise RecusaD3("conteiner", "runtime_indisponivel") from None
        return Resultado(feito.returncode, feito.stdout, feito.stderr)


@dataclass(frozen=True)
class Definicao:
    """Definição do contêiner de uma tentativa. Tudo o que varia entre tentativas é o identificador."""

    imagem_digest: str
    l0: Path
    tentativa: str
    rotulos: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _DIGEST.fullmatch(self.imagem_digest):
            raise RecusaD3("conteiner", "imagem_sem_digest")
        if not _TENTATIVA.fullmatch(self.tentativa):
            raise RecusaD3("conteiner", "definicao_invalida")
        rotulos_validos(self.rotulos)
        caminho = str(self.l0)
        if not Path(caminho).is_absolute() or any(c in caminho for c in ',"\n\\') or ".." in Path(caminho).parts:
            raise RecusaD3("conteiner", "caminho_de_l0_invalido")

    @property
    def nome(self) -> str:
        return f"d3-efemero-{self.tentativa}"

    @property
    def volume(self) -> str:
        return f"d3-trabalho-{self.tentativa}"

    @property
    def imagem(self) -> str:
        return f"{REPOSITORIO_IMAGEM}@{self.imagem_digest}"

    def _rotulos(self) -> list[str]:
        return [x for r in (f"{ROTULO}={self.tentativa}", *self.rotulos) for x in ("--label", r)]

    def criar_volume(self) -> list[str]:
        return ["volume", "create", *self._rotulos(), self.volume]

    def criar_conteiner(self) -> list[str]:
        return [
            "run", "--detach", "--pull", "never", "--network", "none",
            "--hostname", HOST_INTERNO, "--add-host", f"{HOST_INTERNO}:127.0.0.1",
            "--name", self.nome, *self._rotulos(),
            "--user", USUARIO_INTERNO, "--read-only", "--tmpfs", "/tmp:exec", "--tmpfs", "/logs",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--mount", f"type=volume,source={self.volume},target={ALVO_TRABALHO}",
            "--mount", f"type=bind,source={self.l0},target={ALVO_L0},readonly",
            "--env", f"NEO4J_CONF={ALVO_TRABALHO}/conf",
            "--env", f"NEO4J_ACCEPT_LICENSE_AGREEMENT={_VALOR_LICENCA}",
            "--entrypoint", "/usr/bin/tini", self.imagem, "--", "sleep", "infinity",
        ]


def configuracao_bytes() -> bytes:
    return "".join(linha + "\n" for linha in CONFIGURACAO).encode("ascii")


# --- passos sobre o contêiner ---------------------------------------------------------------

_SH_AMBIENTE = "ls -1 /sys/class/net && echo == && grep -F ' " + ALVO_L0 + " ' /proc/mounts"
_SH_CONFIGURACAO = (
    f"set -e; mkdir -p {ALVO_TRABALHO}/conf {ALVO_TRABALHO}/relatorios; "
    "{ grep '^server.jvm.additional=' /var/lib/neo4j/conf/neo4j.conf; cat; } > " + ALVO_TRABALHO + "/conf/neo4j.conf; "
    f"sha256sum < {ALVO_TRABALHO}/conf/neo4j.conf"
)
_SH_ESPACO = f"df -B1 --output=avail {ALVO_TRABALHO} | tail -n 1"
_SH_RESTAURAR = f"neo4j-admin database load {BANCO} --from-stdin < {ALVO_L0} > /dev/null 2>&1"
_SH_BANCOS = f"ls -1 {ALVO_TRABALHO}/databases"
_SH_CHECAR = f"neo4j-admin database check {BANCO} --report-path={ALVO_TRABALHO}/relatorios > /dev/null 2>&1"
_SH_INFO = f"neo4j-admin database info {BANCO} --format=json 2>/dev/null | tail -n 1"
_SH_INICIAR = f"exec neo4j console > {ALVO_TRABALHO}/console.log 2>&1"
_SH_PORTA = f"(exec 3<>/dev/tcp/{BOLT_INTERNO[0]}/{BOLT_INTERNO[1]}) 2>/dev/null"
_SH_ENCERRAR = (
    "pkill -TERM -x java; for i in $(seq 1 240); do pgrep -x java > /dev/null || exit 0; sleep 0.5; done; exit 9"
)
# Linhas do log do banco `neo4j` (e só dele: o `system` da instância descartável é criado na hora).
_SH_LOG = (
    f"L={ALVO_TRABALHO}/logs/debug.log; test -r $L || exit 8; "
    "grep -cE '\\[" + BANCO + "/[0-9a-f]+\\] Started' $L; "
    "grep -E '\\[" + BANCO + "/[0-9a-f]+\\]' $L | grep -ciE 'migrat|upgrad|recover'; true"
)


def _exec(docker: Runtime, nome: str, roteiro: str, *, entrada: bytes | None = None, prazo: float = 3600) -> Resultado:
    opcoes = ["--interactive"] if entrada is not None else []
    return docker(["exec", *opcoes, nome, "bash", "-c", roteiro], entrada=entrada, prazo=prazo)


def conferir_imagem(docker: Runtime, definicao: Definicao, digest_fixado: str = DIGEST_FIXADO) -> str:
    """A imagem em uso é a fixada e já está no host. Nenhum `pull` acontece aqui nem depois."""
    if definicao.imagem_digest != digest_fixado:
        raise RecusaD3("conteiner", "digest_da_imagem_diferente_do_fixado")
    feito = docker(["image", "inspect", "--format", "{{.Id}}|{{json .RepoDigests}}", definicao.imagem])
    if feito.codigo != 0:
        raise RecusaD3("conteiner", "imagem_fixada_ausente_no_host")
    identificador, _, digests = feito.texto.strip().partition("|")
    try:
        conhecidos = json.loads(digests)
    except ValueError:
        conhecidos = None
    if not isinstance(conhecidos, list) or definicao.imagem not in conhecidos:
        raise RecusaD3("conteiner", "digest_da_imagem_diferente_do_fixado")
    return identificador


def criar(docker: Runtime, definicao: Definicao) -> None:
    if docker(definicao.criar_volume()).codigo != 0:
        raise RecusaD3("conteiner", "volume_de_trabalho_nao_criado")
    if docker(definicao.criar_conteiner()).codigo != 0:
        raise RecusaD3("conteiner", "conteiner_nao_criado")


def conferir_ambiente(docker: Runtime, nome: str, *, imagem_id: str, l0: Path | None = None) -> None:
    """Antes de restaurar L0: só `lo`, nenhuma porta, L0 somente leitura, imagem igual à fixada."""
    feito = docker(["inspect", "--format",
                    "{{json .HostConfig.NetworkMode}}|{{json .NetworkSettings.Ports}}|{{json .HostConfig.PortBindings}}"
                    "|{{json .Mounts}}|{{json .Image}}|{{json .HostConfig.Privileged}}", nome])
    if feito.codigo != 0:
        raise RecusaD3("conteiner", "conteiner_nao_inspecionavel")
    try:
        rede, portas, vinculos, montagens, imagem, privilegiado = (json.loads(p) for p in feito.texto.strip().split("|"))
    except ValueError:
        raise RecusaD3("conteiner", "conteiner_nao_inspecionavel") from None
    if imagem != imagem_id:
        raise RecusaD3("conteiner", "digest_da_imagem_diferente_do_fixado")
    if rede != "none" or privilegiado is not False:
        raise RecusaD3("conteiner", "interface_de_rede_alem_de_loopback")
    if portas or vinculos:
        raise RecusaD3("conteiner", "porta_publicada")
    alvo = [m for m in montagens or [] if isinstance(m, dict) and m.get("Destination") == ALVO_L0]
    if len(alvo) != 1 or alvo[0].get("RW") is not False or (l0 is not None and alvo[0].get("Source") != str(l0)):
        raise RecusaD3("conteiner", "l0_nao_montado_somente_leitura")
    dentro = _exec(docker, nome, _SH_AMBIENTE, prazo=60)
    interfaces, _, montagem = dentro.texto.partition("==")
    if dentro.codigo != 0 or interfaces.split() != ["lo"]:
        raise RecusaD3("conteiner", "interface_de_rede_alem_de_loopback")
    opcoes = montagem.split()[3].split(",") if len(montagem.split()) >= 4 else []
    if "ro" not in opcoes:
        raise RecusaD3("conteiner", "l0_nao_montado_somente_leitura")


def gravar_configuracao(docker: Runtime, nome: str) -> str:
    """Grava a configuração efetiva na cópia de trabalho e devolve o SHA-256 lido de volta."""
    feito = _exec(docker, nome, _SH_CONFIGURACAO, entrada=configuracao_bytes(), prazo=60)
    resumo = feito.texto.split()[0] if feito.texto.split() else ""
    if feito.codigo != 0 or not _SHA256.fullmatch(resumo):
        raise RecusaD3("conteiner", "configuracao_nao_gravada")
    return resumo


def conferir_espaco(docker: Runtime, nome: str, necessario: int) -> None:
    feito = _exec(docker, nome, _SH_ESPACO, prazo=60)
    if feito.codigo != 0 or not feito.texto.strip().isdigit():
        raise RecusaD3("l0", "espaco_nao_medido")
    if int(feito.texto.strip()) < necessario:
        raise RecusaD3("l0", "espaco_insuficiente_para_a_copia_de_trabalho")


def espaco_necessario(bytes_l0: int) -> int:
    return max(FATOR_ESPACO * bytes_l0, ESPACO_MINIMO)


def restaurar(docker: Runtime, nome: str) -> None:
    """Restaura L0 na cópia de trabalho. Artefato que não é o dump do banco `neo4j` é recusado como L0."""
    if _exec(docker, nome, _SH_RESTAURAR).codigo != 0:
        raise RecusaD3("l0", "artefato_nao_e_dump_do_banco_neo4j")
    bancos = _exec(docker, nome, _SH_BANCOS, prazo=60)
    presentes = set(bancos.texto.split())
    if bancos.codigo != 0 or BANCO not in presentes or presentes - {BANCO, "store_lock"}:
        raise RecusaD3("l0", "conteudo_alem_do_banco_neo4j")


def checar_store(docker: Runtime, nome: str) -> None:
    if _exec(docker, nome, _SH_CHECAR).codigo != 0:
        raise RecusaD3("store", "database_check_falhou")


@dataclass(frozen=True)
class EstadoStore:
    formato: str
    ultima_transacao: int
    recuperacao_necessaria: bool


def observar_store(docker: Runtime, nome: str) -> EstadoStore:
    """Formato, última transação confirmada e `recoveryRequired`, lidos com o servidor parado."""
    feito = _exec(docker, nome, _SH_INFO, prazo=600)
    try:
        info: Any = json.loads(feito.texto.strip())
        formato, transacao = info["storeFormat"], int(info["lastCommittedTransaction"])
        recuperacao, em_uso = info["recoveryRequired"], info["inUse"]
    except (ValueError, KeyError, TypeError):
        raise RecusaD3("store", "estado_do_store_ilegivel") from None
    if (feito.codigo != 0 or info.get("databaseName") != BANCO or not isinstance(formato, str) or not formato
            or transacao < 0 or recuperacao not in ("true", "false") or em_uso != "false"):
        raise RecusaD3("store", "estado_do_store_ilegivel")
    return EstadoStore(formato, transacao, recuperacao == "true")


def portao_antes(estado: EstadoStore, formato_declarado: str) -> None:
    """Antes da abertura: sem recuperação pendente, e no formato que o recibo L0 declara para a origem."""
    if estado.recuperacao_necessaria:
        raise RecusaD3("store", "recuperacao_necessaria")
    if estado.formato != formato_declarado:
        raise RecusaD3("store", "formato_diferente_do_declarado_no_recibo_l0")


def portao_depois(antes: EstadoStore, depois: EstadoStore) -> None:
    """Depois do fechamento: nada de recuperação, e formato e última transação iguais aos de antes."""
    if depois.recuperacao_necessaria:
        raise RecusaD3("store", "recuperacao_necessaria")
    if depois.formato != antes.formato:
        raise RecusaD3("store", "formato_do_store_divergente")
    if depois.ultima_transacao != antes.ultima_transacao:
        raise RecusaD3("store", "ultima_transacao_divergente")


def iniciar_servidor(docker: Runtime, nome: str, *, espera: float = 300, pausa: Callable[[float], None] | None = None,
                     relogio: Callable[[], float] | None = None) -> None:
    import time

    pausa, relogio = pausa or time.sleep, relogio or time.monotonic
    if docker(["exec", "--detach", nome, "bash", "-c", _SH_INICIAR], prazo=60).codigo != 0:
        raise RecusaD3("servidor", "servidor_nao_iniciou")
    limite = relogio() + espera
    while relogio() < limite:
        if _exec(docker, nome, _SH_PORTA, prazo=30).codigo == 0:
            return
        pausa(1.0)
    raise RecusaD3("servidor", "servidor_nao_iniciou")


def encerrar_servidor(docker: Runtime, nome: str) -> None:
    """Encerramento ordenado (checkpoint de fechamento na cópia de trabalho, admitido por P7)."""
    if _exec(docker, nome, _SH_ENCERRAR, prazo=600).codigo != 0:
        raise RecusaD3("store", "servidor_nao_encerrou")


def conferir_log_do_banco(docker: Runtime, nome: str) -> None:
    """O log do banco `neo4j` existe, registra a abertura e não fala de migração nem de recuperação."""
    feito = _exec(docker, nome, _SH_LOG, prazo=600)
    contagens = feito.texto.split()
    if feito.codigo != 0 or len(contagens) != 2 or not all(c.isdigit() for c in contagens) or int(contagens[0]) < 1:
        raise RecusaD3("store", "log_do_banco_ausente")
    if int(contagens[1]) != 0:
        raise RecusaD3("store", "migracao_ou_recuperacao_do_banco")


def destruir(docker: Runtime, definicao: Definicao) -> None:
    """Remove o contêiner e o volume da tentativa, e só eles (pelo nome próprio da tentativa)."""
    docker(["rm", "--force", "--volumes", definicao.nome], prazo=300)
    docker(["volume", "rm", "--force", definicao.volume], prazo=300)


def remanescentes(docker: Runtime, definicao: Definicao) -> list[str]:
    """Instância ou volume da tentativa que ainda existam. Lista vazia é a única resposta aceita."""
    filtro = f"label={ROTULO}={definicao.tentativa}"
    instancias = docker(["ps", "--all", "--quiet", "--no-trunc", "--filter", filtro])
    volumes = docker(["volume", "ls", "--quiet", "--filter", filtro])
    if instancias.codigo != 0 or volumes.codigo != 0:
        raise RecusaD3("conteiner", "remanescentes_nao_conferidos")
    return [*instancias.texto.split(), *volumes.texto.split()]


def destruir_conferindo(docker: Runtime, definicao: Definicao, *, tentativas: int = 2) -> str | None:
    """Destrói e **confere**. Devolve None quando nada da tentativa permanece, ou o critério da falha.

    `destruir` não olha o código de saída da remoção de propósito: quem decide é a conferência de
    remanescentes, feita depois. Se algo restar, ou se a conferência não puder ser feita (runtime
    indisponível), tenta mais uma vez e então devolve o critério para quem chamou sinalizar.
    """
    criterio = None
    for _ in range(tentativas):
        try:
            destruir(docker, definicao)
            sobras = remanescentes(docker, definicao)
        except RecusaD3 as recusa:
            criterio = recusa.criterio if recusa.criterio == "runtime_indisponivel" else "remanescentes_nao_conferidos"
            continue
        except Exception:  # noqa: BLE001 - falha fechada: sem confirmação, a limpeza não está feita
            criterio = "remanescentes_nao_conferidos"
            continue
        if not sobras:
            return None
        criterio = "instancia_ou_volume_remanescente"
    return criterio


def rotulos_validos(rotulos: Mapping[str, str] | Sequence[str]) -> tuple[str, ...]:
    """Rótulos adicionais de quem chama. A chave do rótulo da tentativa é reservada à cadeia.

    O runtime fica com o último valor quando uma chave se repete: um rótulo de fora com a chave
    reservada trocaria o da tentativa, e a conferência de remanescentes deixaria de ver os recursos.
    """
    if isinstance(rotulos, (str, bytes)):
        raise RecusaD3("conteiner", "definicao_invalida")
    pares = [f"{k}={v}" for k, v in rotulos.items()] if isinstance(rotulos, Mapping) else list(rotulos)
    if not all(isinstance(r, str) and _ROTULO.fullmatch(r) for r in pares):
        raise RecusaD3("conteiner", "definicao_invalida")
    if any(r.split("=", 1)[0] == ROTULO for r in pares):
        raise RecusaD3("conteiner", "rotulo_reservado_a_cadeia")
    return tuple(pares)
