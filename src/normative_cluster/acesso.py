"""Módulo único de acesso à origem, somente leitura (tarefa 1.2, design.md §1).

Garantias desta camada (são uma das camadas; o privilégio de banco do perfil `legia_leitura`
é a outra, e nenhuma delas é suficiente sozinha):

- toda sessão é aberta com `default_access_mode` de leitura, no nível da sessão. No driver
  6.1.0 a mesma opção no nível do driver é rejeitada com ConfigurationError (tarefa 0.5);
- toda consulta sai de `CONSULTAS`, uma lista fechada por nome. Não há caminho para Cypher livre;
- toda leitura roda dentro de `Session.execute_read`, com uma única transação por extração;
- a credencial vem de variáveis `NEO4J_LEITURA_*` (URI, USER, PASSWORD, DATABASE) passadas explicitamente. Este módulo não
  lê `.env`, não lê `os.environ` por conta própria e não usa a credencial da aplicação.

Os testes usam driver falso. O teste de rejeição de escrita contra o servidor é [DI] e não
roda aqui.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Mapping, TypeVar
from urllib.parse import urlsplit

from src.normative_cluster.segredos import redigir

T = TypeVar("T")

PERFIL_LEITURA = "legia_leitura"  # D6 (regras.md §12)
PAPEIS_PERMITIDOS = frozenset({"reader", "PUBLIC"})  # estado verificado em 08/11/2026
MODO_LEITURA = "READ"  # igual a neo4j.READ_ACCESS; a igualdade é testada com o pacote real
AMBIENTE_COPIA_OFFLINE = "copia_offline"
HOST_COPIA_OFFLINE = "127.0.0.1:17687"

VARIAVEIS_LEITURA = {
    "uri": "NEO4J_LEITURA_URI",
    "banco": "NEO4J_LEITURA_DATABASE",
    "usuario": "NEO4J_LEITURA_USER",
    "senha": "NEO4J_LEITURA_PASSWORD",
}

# Lista fechada de consultas (design.md §1, com as adições declaradas abaixo).
# Adições em relação à enumeração de design.md §1, todas somente leitura e exigidas por tarefas posteriores:
# - `constraints`: constraint UNIQUE confirmada por leitura, para a verificação C1 de regras.md §10 (tarefa 1.3);
# - `versao_servidor`: campo versao_servidor do manifesto (design.md §1 pede a versão, sem consulta nomeada);
# - `extrair_relacoes_tema`: relações Norma para não Norma, gravadas em relacoes_tema.jsonl pela exportação (1.3).
# A enumeração de design.md §1 cobre as demais; `tests/test_normative_cluster_acesso.py` confere as duas listas.
_CONSULTAS_BRUTAS: dict[str, str] = {
    "usuario_corrente": "SHOW CURRENT USER YIELD user, roles RETURN user, roles",
    "bancos": "SHOW DATABASES YIELD name, type, currentStatus RETURN name, type, currentStatus",
    "privilegios_papel_leitor": "SHOW ROLE reader PRIVILEGES AS COMMANDS",
    "constraints": (
        "SHOW CONSTRAINTS YIELD name, type, entityType, labelsOrTypes, properties "
        "RETURN name, type, entityType, labelsOrTypes, properties"
    ),
    "versao_servidor": "CALL dbms.components() YIELD name, versions, edition RETURN name, versions, edition",
    "contar_nos_por_rotulo": "MATCH (n) UNWIND labels(n) AS rotulo RETURN rotulo, count(*) AS total",
    "contar_normas_por_prefixo": (
        "MATCH (n:Norma) WHERE NOT n:Chunk "
        "RETURN CASE "
        "WHEN toString(n.id_norma) =~ '^[0-9]+$' THEN 'numerico' "
        "WHEN toString(n.id_norma) STARTS WITH 'not-' THEN 'not' "
        "WHEN toString(n.id_norma) STARTS WITH 'pag-' THEN 'pag' "
        "WHEN toString(n.id_norma) STARTS WITH 'grad-' THEN 'grad' "
        "ELSE 'outro' END AS prefixo, count(*) AS total"
    ),
    "extrair_normas": (
        "MATCH (n:Norma) WHERE NOT n:Chunk "
        "RETURN toString(n.id_norma) AS id_norma, labels(n) AS rotulos, n.tipo AS tipo, n.data AS data, "
        "n.orgao AS orgao, n.ementa AS ementa, n.full_text AS full_text "
        "ORDER BY id_norma"
    ),
    "extrair_chunks": (
        "MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma) "
        "RETURN toString(n.id_norma) AS id_norma, c.id AS chunk_id, c.split AS split, c.content AS texto"
    ),
    "extrair_next_chunk": "MATCH (a:Chunk)-[:NEXT_CHUNK]->(b:Chunk) RETURN a.id AS origem, b.id AS destino",
    "extrair_relacoes_normativas": (
        "MATCH (a:Norma)-[r]->(b:Norma) WHERE NOT a:Chunk AND NOT b:Chunk "
        "RETURN toString(a.id_norma) AS id_origem, toString(b.id_norma) AS id_destino, type(r) AS tipo, "
        "labels(a) AS rotulos_origem, labels(b) AS rotulos_destino, properties(r) AS propriedades"
    ),
    "extrair_relacoes_tema": (
        "MATCH (a:Norma)-[r]->(b) WHERE NOT a:Chunk AND NOT b:Norma AND NOT b:Chunk "
        "RETURN toString(a.id_norma) AS id_origem, type(r) AS tipo, elementId(b) AS id_destino_no, "
        "labels(b) AS rotulos_destino, properties(r) AS propriedades"
    ),
    "inventario_relacoes": (
        "MATCH (a)-[r]->(b) RETURN type(r) AS tipo, "
        "CASE WHEN a:Chunk THEN 'Chunk' WHEN a:Norma THEN 'Norma' ELSE 'outro' END AS origem, "
        "CASE WHEN b:Chunk THEN 'Chunk' WHEN b:Norma THEN 'Norma' ELSE 'outro' END AS destino, "
        "count(*) AS total"
    ),
}

CONSULTAS: Mapping[str, str] = MappingProxyType(_CONSULTAS_BRUTAS)  # imutável (review L7)


CONSULTAS_OFFLINE: Mapping[str, str] = MappingProxyType({
    "constraints": "CYPHER 5 " + CONSULTAS["constraints"],
    "extrair_relacoes_tema": "CYPHER 5 " + CONSULTAS["extrair_relacoes_tema"].replace(
        "elementId(b)", "toString(id(b))",
    ),
})


class ErroAcesso(Exception):
    """Base dos erros de acesso à origem. Mensagens não contêm URI nem senha."""


class CredencialLeituraAusente(ErroAcesso):
    """Variáveis de leitura não configuradas. Lista só os nomes, nunca os valores."""


class ConfiguracaoLeituraInvalida(ErroAcesso):
    """Configuração de leitura recusada (usuário diferente do perfil de D6, URI com credencial, etc.)."""


class ConsultaNaoPermitida(ErroAcesso):
    """Nome fora da lista fechada `CONSULTAS`."""


class PrivilegioInsuficiente(ErroAcesso):
    """O perfil não tem exatamente os papéis verificados para leitura somente leitura."""


class FonteIndisponivel(ErroAcesso):
    """Servidor inacessível ou sessão perdida."""


class TransacaoUnicaInviavel(ErroAcesso):
    """A extração não pôde ser feita em transação de leitura única (regras.md §10)."""


class PermissaoNegadaNaLeitura(ErroAcesso):
    """O servidor negou autenticação ou autorização."""


class ErroDeLeitura(ErroAcesso):
    """Erro não classificado durante a leitura."""


@dataclass(frozen=True)
class ConfiguracaoLeitura:
    uri: str
    banco: str
    usuario: str
    senha: str = field(repr=False)

    @property
    def host(self) -> str:
        """Host e porta, sem esquema, usuário ou senha. É o único endereço que vai ao manifesto."""
        partes = urlsplit(self.uri)
        if partes.hostname is None:
            return "nao_determinado"
        porta = f":{partes.port}" if partes.port else ""
        return f"{partes.hostname}{porta}"


def configuracao_a_partir_do_ambiente(ambiente: Mapping[str, str]) -> ConfiguracaoLeitura:
    """Monta a configuração a partir de um mapeamento explícito (ex.: os.environ, passado pelo chamador)."""
    ausentes = [nome for nome in VARIAVEIS_LEITURA.values() if not ambiente.get(nome)]
    if ausentes:
        raise CredencialLeituraAusente(
            "credencial de leitura não configurada; defina: " + ", ".join(ausentes)
            + " (perfil de leitura legia_leitura, decisão D6). A execução foi recusada."
        )

    uri = ambiente[VARIAVEIS_LEITURA["uri"]]
    if urlsplit(uri).username or urlsplit(uri).password or "@" in uri:
        raise ConfiguracaoLeituraInvalida(
            f"{VARIAVEIS_LEITURA['uri']} não pode conter credencial; a senha vai em "
            f"{VARIAVEIS_LEITURA['senha']}."
        )

    usuario = ambiente[VARIAVEIS_LEITURA["usuario"]]
    if usuario != PERFIL_LEITURA:
        raise ConfiguracaoLeituraInvalida(
            f"{VARIAVEIS_LEITURA['usuario']} deve ser {PERFIL_LEITURA!r} (decisão D6); "
            "credenciais da aplicação não são aceitas para leitura do estudo."
        )

    return ConfiguracaoLeitura(
        uri=uri,
        banco=ambiente[VARIAVEIS_LEITURA["banco"]],
        usuario=usuario,
        senha=ambiente[VARIAVEIS_LEITURA["senha"]],
    )


def criar_driver_leitura(configuracao: ConfiguracaoLeitura) -> Any:
    """Cria o driver real. Não abre conexão, e o modo de acesso nunca é passado aqui (tarefa 0.5)."""
    from neo4j import GraphDatabase  # import tardio: os testes não precisam do pacote

    return GraphDatabase.driver(configuracao.uri, auth=(configuracao.usuario, configuracao.senha))


def verificar_perfil(linhas_usuario_corrente: list[dict]) -> dict:
    """Confere o resultado de `SHOW CURRENT USER`: um único usuário legia_leitura, sem papel extra."""
    if len(linhas_usuario_corrente) != 1:
        raise PrivilegioInsuficiente("SHOW CURRENT USER devolveu mais de uma linha; sessão ambígua")
    linha = linhas_usuario_corrente[0]
    if linha.get("user") != PERFIL_LEITURA:
        raise PrivilegioInsuficiente(f"sessão aberta com usuário {linha.get('user')!r}, esperado {PERFIL_LEITURA!r}")
    papeis = sorted(linha.get("roles") or [])
    if "reader" not in papeis:
        raise PrivilegioInsuficiente("o perfil de leitura não tem o papel reader")
    extras = sorted(set(papeis) - PAPEIS_PERMITIDOS)
    if extras:
        raise PrivilegioInsuficiente("papéis além de reader e PUBLIC: " + ", ".join(extras))
    return {"usuario": PERFIL_LEITURA, "papeis": papeis}


def _mapear_erro(exc: BaseException) -> ErroAcesso:
    nomes = {cls.__name__ for cls in type(exc).__mro__}
    mensagem = redigir(str(exc))[:200]
    if isinstance(exc, ErroAcesso):
        return exc
    if nomes & {"ServiceUnavailable", "SessionExpired", "ConnectionError"} or isinstance(exc, OSError):
        return FonteIndisponivel(f"origem indisponível ({type(exc).__name__}) {mensagem}".strip())
    if any("Transaction" in nome for nome in nomes):
        return TransacaoUnicaInviavel(f"transação de leitura única não viável ({type(exc).__name__}) {mensagem}".strip())
    if nomes & {"AuthError", "Forbidden", "AuthenticationError", "AuthorizationError"}:
        return PermissaoNegadaNaLeitura(f"leitura negada pelo servidor ({type(exc).__name__})")
    return ErroDeLeitura(f"erro de leitura ({type(exc).__name__}) {mensagem}".strip())


class LeituraTransacao:
    """Visão de uma transação de leitura: só aceita nomes da lista fechada."""

    def __init__(self, tx: Any, acesso: "AcessoLeitura") -> None:
        self._tx = tx
        self._acesso = acesso

    def consultar(self, nome: str, parametros: Mapping[str, Any] | None = None) -> list[dict]:
        if nome not in CONSULTAS:
            raise ConsultaNaoPermitida(f"consulta {nome!r} fora da lista fechada")
        self._acesso._registrar_consulta(nome)
        consulta = CONSULTAS[nome]
        if self._acesso.ambiente == AMBIENTE_COPIA_OFFLINE or self._acesso.consultas_deterministicas:
            consulta = CONSULTAS_OFFLINE.get(nome, consulta)
        resultado = self._tx.run(consulta, dict(parametros or {}))
        return list(resultado.data())


class AcessoLeitura:
    """Ponto único de acesso à origem. `ambiente` diz se é 'origem' (real) ou 'sintetico'."""

    def __init__(self, driver: Any, banco: str, *, host: str, ambiente: str,
                 consultas_deterministicas: bool = False) -> None:
        """`consultas_deterministicas` é do caminho de emissão D3 (cadeia_d3.emissor): usa as variantes
        de `CONSULTAS_OFFLINE`, que não gravam identificador dependente da instância, sem mudar o
        `ambiente` declarado. O padrão preserva o comportamento de todos os caminhos anteriores."""
        if type(consultas_deterministicas) is not bool:
            raise ValueError("consultas_deterministicas deve ser booleano")
        if (ambiente not in {"origem", "sintetico", AMBIENTE_COPIA_OFFLINE}
                or ambiente == AMBIENTE_COPIA_OFFLINE and host != HOST_COPIA_OFFLINE):
            raise ValueError("ambiente deve ser 'origem' ou 'sintetico'")
        self._driver = driver
        self._banco = banco
        self._host = host
        self._ambiente = ambiente
        self._consultas_deterministicas = consultas_deterministicas
        self.modos_de_sessao: list[str] = []
        self.consultas_executadas: list[str] = []
        self.transacoes_de_leitura = 0

    @property
    def banco(self) -> str:
        return self._banco

    @property
    def host(self) -> str:
        return self._host

    @property
    def ambiente(self) -> str:
        return self._ambiente

    @property
    def consultas_deterministicas(self) -> bool:
        return self._consultas_deterministicas

    def _registrar_consulta(self, nome: str) -> None:
        self.consultas_executadas.append(nome)

    def transacao_unica(self, funcao: Callable[[LeituraTransacao], T]) -> T:
        """Executa `funcao` numa única transação de leitura. Todas as consultas usam essa transação."""
        try:
            sessao = self._driver.session(database=self._banco, default_access_mode=MODO_LEITURA)
        except Exception as exc:  # noqa: BLE001 - mapeado abaixo para erro do domínio
            raise _mapear_erro(exc) from exc
        self.modos_de_sessao.append(MODO_LEITURA)
        try:
            self.transacoes_de_leitura += 1
            return sessao.execute_read(lambda tx: funcao(LeituraTransacao(tx, self)))
        except ErroAcesso:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _mapear_erro(exc) from exc
        finally:
            try:
                sessao.close()
            except Exception:  # noqa: BLE001 - fechar sessão não pode mascarar o resultado
                pass
