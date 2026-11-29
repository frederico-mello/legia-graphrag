"""Fixtures do grupo 3 da cadeia D3: runtime simulado (roda no CI) e banco fictício nativo (só com Docker).

Nada aqui é empírico e nada aqui toca instância, volume, rede ou imagem que não tenha sido criado
por estes testes. Tudo o que é criado no runtime leva o rótulo `legia.d3.fixture=1` e é removido
pelo próprio teste. O banco fictício é criado em contêiner novo, sem rede, e nunca há conexão a
servidor do host: não existe endereço padrão, e a única conversa Bolt acontece dentro da ponte da
fachada, em namespace próprio.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from src.normative_cluster.cadeia_d3 import conteiner, emissor, recibos
from src.normative_cluster.cadeia_d3.ciclo import executar_ciclo
from src.normative_cluster.diretorio import sha256_bytes
from tests.cadeia_d3_fixtures import AUTORIZACAO, COMMIT, INSTANTE_RETRATO, OPERACIONAL, DriverInstancia, grafo_d3

ROTULO_FIXTURE = "legia.d3.fixture=1"
DIGEST_ORIGEM = "sha256:18c99b99084b3a21603616ab4e73a884067f87ce3ab6b155f210d716f472ae32"  # neo4j:2026.04.0-enterprise
VERSAO_ORIGEM = "2026.04.0"
FORMATO_BLOCK = "block-block-1.1"
AUTORIZACAO_MANUTENCAO = {"referencia": "autorizacao ficticia de manutencao (fixture)", "data": "2026-11-29"}
IMAGEM_ID = "sha256:" + "1d" * 32
ABERTURA = {
    "estado_acesso": {"status": "online", "acesso": "read-only"},
    "privilegios_leitor": ["ACCESS", "MATCH", "SHOW CONSTRAINT"],
    "sondagem_escrita": {"instrucao": "sondagem_escrita_inocua", "resultado": "recusada"},
}


# --- runtime simulado -----------------------------------------------------------------------


def _info(formato=FORMATO_BLOCK, transacao=22, recuperacao="false", em_uso="false") -> bytes:
    return json.dumps({"databaseName": "neo4j", "inUse": em_uso, "storeFormat": formato,
                       "lastCommittedTransaction": str(transacao), "recoveryRequired": recuperacao}).encode() + b"\n"


class RuntimeSimulado:
    """Responde como o runtime responderia num ciclo íntegro. `mudancas` troca respostas por passo.

    Cada comando passa pela mesma validação estática do runtime real. As chaves de `mudancas` são os
    nomes dos passos abaixo; o valor é um `Resultado`, uma lista deles (uma resposta por chamada) ou uma exceção a lançar.
    """

    def __init__(self, l0: Path, **mudancas) -> None:
        self.l0, self.mudancas, self.comandos, self.passos = str(l0), mudancas, [], []

    def _padrao(self, passo: str) -> conteiner.Resultado:
        ok = conteiner.Resultado
        montagens = json.dumps([{"Destination": conteiner.ALVO_L0, "RW": False, "Source": self.l0}])
        return {
            "imagem": ok(0, f"{IMAGEM_ID}|{json.dumps(['neo4j@' + conteiner.DIGEST_FIXADO])}\n".encode()),
            "inspecao": ok(0, f'"none"|{{}}|{{}}|{montagens}|"{IMAGEM_ID}"|false\n'.encode()),
            "ambiente": ok(0, b"lo\n==\n/dev/x " + conteiner.ALVO_L0.encode() + b" ext4 ro,relatime 0 0\n"),
            "configuracao": ok(0, b"ef" * 32 + b"  -\n"),
            "espaco": ok(0, str(64 * 1024**3).encode() + b"\n"),
            "bancos": ok(0, b"neo4j\n"),
            "info": ok(0, _info()),
            "log": ok(0, b"1\n0\n"),
            "instancias": ok(0, b""),
            "volumes": ok(0, b""),
        }.get(passo, ok(0, b""))

    def _passo(self, argumentos) -> str:
        roteiros = {
            conteiner._SH_AMBIENTE: "ambiente", conteiner._SH_CONFIGURACAO: "configuracao",
            conteiner._SH_ESPACO: "espaco", conteiner._SH_RESTAURAR: "restaurar", conteiner._SH_BANCOS: "bancos",
            conteiner._SH_CHECAR: "checar", conteiner._SH_INFO: "info", conteiner._SH_INICIAR: "iniciar",
            conteiner._SH_PORTA: "porta", conteiner._SH_ENCERRAR: "encerrar", conteiner._SH_LOG: "log",
        }
        if argumentos[0] == "exec":
            return roteiros[argumentos[-1]]
        return {("image", "inspect"): "imagem", ("volume", "create"): "volume", ("volume", "rm"): "remover_volume",
                ("volume", "ls"): "volumes"}.get(tuple(argumentos[:2])) or {
            "run": "criar", "inspect": "inspecao", "rm": "remover", "ps": "instancias"}[argumentos[0]]

    def __call__(self, argumentos, *, entrada=None, prazo=None) -> conteiner.Resultado:
        conteiner.validar_comando(argumentos)
        passo = self._passo(list(argumentos))
        self.comandos.append(list(argumentos))
        self.passos.append(passo)
        resposta = self.mudancas.get(passo)
        if isinstance(resposta, list):
            resposta = resposta.pop(0) if resposta else None
        if isinstance(resposta, BaseException):  # runtime que não responde
            raise resposta
        return resposta if resposta is not None else self._padrao(passo)


def falhou(codigo=1, saida=b"") -> conteiner.Resultado:
    return conteiner.Resultado(codigo, saida)


def respondeu(saida: bytes) -> conteiner.Resultado:
    return conteiner.Resultado(0, saida)


info_store = _info


def fachada_simulada(abertura=None, *, erro=None, driver=None):
    """Faz o papel da fachada com o driver sintético: coleta de verdade, sem servidor."""
    chamadas = []

    def fachada(*, conteiner_nome, perfil, recibo_l0, raiz_coleta, versoes, runtime):
        chamadas.append(conteiner_nome)
        if erro is not None:
            raise erro
        _, recibo = emissor.ler_recibo_l0(recibo_l0)
        consultas = emissor.coletar(perfil=perfil, recibo=recibo, driver=driver or DriverInstancia(),
                                    raiz_coleta=raiz_coleta, versoes=versoes)
        return {**(abertura or ABERTURA), "consultas_executadas": consultas}

    fachada.chamadas = chamadas
    return fachada


def argumentos_do_ciclo(pasta: Path, entrada, nome="pacote", **mudancas) -> dict:
    l0, recibo = entrada
    argumentos = dict(
        perfil="fixture", l0=l0, recibo_l0=recibo, destino=pasta / nome, commit_emissor=COMMIT,
        autorizacao_emissao=AUTORIZACAO, autorizacao_manutencao=AUTORIZACAO_MANUTENCAO,
        aceite_licenca="evaluation", versoes={}, operacional=OPERACIONAL,
    )
    argumentos.update(mudancas)
    return argumentos


def ciclo_simulado(pasta: Path, entrada, *, runtime=None, fachada=None, **mudancas) -> Path:
    runtime = runtime or RuntimeSimulado(entrada[0])
    return executar_ciclo(**argumentos_do_ciclo(pasta, entrada, docker=runtime,
                                                fachada=fachada or fachada_simulada(), **mudancas))


# --- runtime real: só com Docker e com as duas imagens já presentes no host -----------------


def _docker(*argumentos, entrada=None, prazo=600) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *argumentos], input=entrada, capture_output=True, timeout=prazo, check=False,
                          stdin=subprocess.DEVNULL if entrada is None else None)


def motivo_sem_runtime() -> str | None:
    """Motivo explícito para pular os testes [R], ou None quando o ambiente os comporta."""
    if not hasattr(os, "unshare"):
        return "os.unshare indisponível (isolamento de rede da fachada)"
    if shutil.which("docker") is None:
        return "docker não está instalado"
    try:
        for digest in (conteiner.DIGEST_FIXADO, DIGEST_ORIGEM):
            if _docker("image", "inspect", "--format", "{{.Id}}", f"neo4j@{digest}", prazo=30).returncode != 0:
                return f"imagem neo4j@{digest[:19]}… ausente (a cadeia nunca faz pull)"
    except (OSError, subprocess.SubprocessError):
        return "docker não respondeu"
    try:
        import neo4j  # noqa: F401
    except ImportError:
        return "driver neo4j ausente"
    return None


def remanescentes_de_fixture() -> list[str]:
    """Contêineres, volumes e redes com o rótulo de fixture. Tem de estar vazio ao fim de cada teste."""
    filtro = ("--filter", f"label={ROTULO_FIXTURE}")
    return [*_docker("ps", "--all", "--quiet", *filtro).stdout.split(),
            *_docker("volume", "ls", "--quiet", *filtro).stdout.split(),
            *_docker("network", "ls", "--quiet", *filtro).stdout.split()]


_CONF_CRIACAO = (
    "dbms.security.auth_enabled=false",  # contêiner sem rede, descartável; nenhuma credencial é criada
    "server.default_listen_address=127.0.0.1",
    "server.default_advertised_address=127.0.0.1",
    "server.bolt.listen_address=127.0.0.1:7687",
    "server.http.enabled=false",
    "server.https.enabled=false",
    "server.backup.enabled=false",
    "server.metrics.enabled=false",
    "server.directories.data=/data",
    "server.directories.logs=/data/logs",
    "server.directories.run=/data/run",
    "server.directories.import=/data/import",
    "server.memory.heap.initial_size=512m",
    "server.memory.heap.max_size=512m",
    "server.memory.pagecache.size=128m",
)


def _literal(valor) -> str:
    return json.dumps(valor, ensure_ascii=True)  # literal de texto aceito pelo Cypher


def cypher_do_grafo(grafo=None) -> str:
    """Instruções que gravam o grafo sintético no banco fictício, na forma que as consultas fechadas leem."""
    grafo = grafo or grafo_d3()
    linhas = ["CREATE CONSTRAINT constraint_norma_id_ficticia FOR (n:Norma) REQUIRE n.id_norma IS UNIQUE;"]
    for n in grafo.normas:
        linhas.append(
            f"CREATE (:Norma {{id_norma: {_literal(n['id_norma'])}, tipo: {_literal(n['tipo'])}, "
            f"data: localdatetime({_literal(n['data'].isoformat())}), orgao: {_literal(n['orgao'])}, "
            f"ementa: {_literal(n['ementa'])}, full_text: {_literal(n['full_text'])}}});")
    for c in grafo.chunks:
        linhas.append(
            f"MATCH (n:Norma {{id_norma: {_literal(c['id_norma'])}}}) CREATE (:Chunk {{id: {_literal(c['chunk_id'])}, "
            f"split: {int(c['split'])}, content: {_literal(c['texto'])}}})-[:BELONGS_TO]->(n);")
    for origem, destino in grafo.next_chunk:
        linhas.append(f"MATCH (a:Chunk {{id: {_literal(origem)}}}), (b:Chunk {{id: {_literal(destino)}}}) "
                      "CREATE (a)-[:NEXT_CHUNK]->(b);")
    for r in grafo.relacoes_normativas:
        linhas.append(
            f"MATCH (a:Norma {{id_norma: {_literal(r['id_origem'])}}}), (b:Norma {{id_norma: {_literal(r['id_destino'])}}}) "
            f"CREATE (a)-[:{r['tipo']} {{weight: {float(r['propriedades']['weight'])}}}]->(b);")
    for indice, r in enumerate(grafo.relacoes_tema):
        linhas.append(
            f"MATCH (a:Norma {{id_norma: {_literal(r['id_origem'])}}}) "
            f"CREATE (a)-[:{r['tipo']}]->(:Conceito {{nome: {_literal(f'tema ficticio {indice}')}}});")
    return "\n".join(linhas) + "\n"


def criar_dump_nativo(pasta: Path, *, formato: str | None = None) -> Path:
    """Cria um banco fictício na versão da origem (2026.04.0), em contêiner novo sem rede, e devolve o dump."""
    pasta.mkdir(parents=True, exist_ok=True)
    sufixo = os.urandom(6).hex()
    nome, volume = f"d3fx-origem-{sufixo}", f"d3fx-origem-vol-{sufixo}"
    conf = "".join(l + "\n" for l in (*_CONF_CRIACAO, *([f"db.format={formato}"] if formato else []))).encode()
    exec_ = lambda roteiro, **k: _docker("exec", *(["-i"] if "entrada" in k else []), nome, "bash", "-c", roteiro, **k)
    try:
        assert _docker("volume", "create", "--label", ROTULO_FIXTURE, volume).returncode == 0
        criado = _docker(
            "run", "--detach", "--pull", "never", "--network", "none", "--hostname", "d3fx", "--add-host",
            "d3fx:127.0.0.1", "--name", nome, "--label", ROTULO_FIXTURE, "--user", "7474:7474", "--read-only",
            "--tmpfs", "/tmp:exec", "--tmpfs", "/logs", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--mount", f"type=volume,source={volume},target=/data", "--env", "NEO4J_CONF=/data/conf",
            "--env", "NEO4J_ACCEPT_LICENSE_AGREEMENT=eval", "--entrypoint", "/usr/bin/tini",
            f"neo4j@{DIGEST_ORIGEM}", "--", "sleep", "infinity")
        assert criado.returncode == 0, criado.stderr[-300:]
        assert exec_("mkdir -p /data/conf && { grep '^server.jvm.additional=' /var/lib/neo4j/conf/neo4j.conf; cat; }"
                     " > /data/conf/neo4j.conf", entrada=conf).returncode == 0
        assert _docker("exec", "--detach", nome, "bash", "-c",
                       "exec neo4j console > /data/console.log 2>&1").returncode == 0
        pronto = exec_("for i in $(seq 1 180); do (exec 3<>/dev/tcp/127.0.0.1/7687) 2>/dev/null && exit 0; "
                       "sleep 1; done; exit 1")
        assert pronto.returncode == 0, "servidor fictício de origem não iniciou"
        # cypher-shell fala com o loopback do próprio contêiner, que não tem rede; o endereço é explícito.
        gravado = exec_("cypher-shell -a bolt://127.0.0.1:7687 --format plain --fail-fast",
                        entrada=cypher_do_grafo().encode())
        assert gravado.returncode == 0, gravado.stderr[-300:]
        assert exec_("pkill -TERM -x java; for i in $(seq 1 240); do pgrep -x java >/dev/null || exit 0; "
                     "sleep 0.5; done; exit 9").returncode == 0
        dump = _docker("exec", nome, "neo4j-admin", "database", "dump", "neo4j", "--to-stdout")
        assert dump.returncode == 0 and dump.stdout, dump.stderr[-300:]
        info = json.loads(exec_("neo4j-admin database info neo4j --format=json 2>/dev/null | tail -n 1").stdout)
    finally:
        _docker("rm", "--force", "--volumes", nome)
        _docker("volume", "rm", "--force", volume)
    destino = pasta / "l0.dump"
    destino.write_bytes(dump.stdout)
    (pasta / "formato.txt").write_text(info["storeFormat"])
    return destino


def recibo_do_dump(dump: Path, *, formato: str = FORMATO_BLOCK) -> Path:
    """Recibo L0 de fixture para o dump nativo: dado sintético, origem fictícia na versão 2026.04.0."""
    dados = dump.read_bytes()
    recibo = dump.parent / "recibo-l0.json"
    recibo.write_bytes(recibos.serializar_recibo({
        "schema_version": "1",
        "classe_dado": "sintetico",
        "l0": {"id": "l0-20261120-" + sha256_bytes(dados)[:12], "sha256": sha256_bytes(dados), "bytes": len(dados)},
        "instante_retrato_utc": {"valor": INSTANTE_RETRATO, "fonte": "declarado pela fixture"},
        "origem": {"instancia": "instancia-ficticia", "banco": "neo4j", "versao_servidor": VERSAO_ORIGEM,
                   "edicao": "enterprise", "formato_store": formato},
        "metodo": {"procedimento": "dump offline de banco ficticio", "ferramenta": "neo4j-admin database dump",
                   "versao_ferramenta": VERSAO_ORIGEM},
        "executor": "executor ficticio",
        "autorizacao": dict(AUTORIZACAO),
        "estado_origem": "parado",
        "limitacoes": ["fixture nativa sem instancia de origem real"],
    }))
    return recibo
