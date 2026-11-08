"""Driver falso para os testes do fluxo normativo. Não abre rede nem conecta a nenhuma base.

Registra o modo de cada sessão, cada transação e cada consulta. Recusa sessão fora do modo de
leitura, escrita e Cypher fora da lista fechada `CONSULTAS`. As respostas saem de um
`GrafoSintetico` (dados fictícios), com falhas injetáveis para os cenários de erro.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from typing import Any

from src.normative_cluster.acesso import CONSULTAS, MODO_LEITURA
from src.normative_cluster.retrato_sintetico import GrafoSintetico

_NOME_POR_TEXTO = {texto: nome for nome, texto in CONSULTAS.items()}


class ServiceUnavailable(Exception):
    """Mesmo nome da exceção do pacote neo4j; o mapeamento de erro é por nome de classe."""


class TransactionError(Exception):
    """Simula falha de transação de leitura única."""


class FakeResult:
    def __init__(self, linhas: list[dict]) -> None:
        self._linhas = linhas

    def data(self) -> list[dict]:
        return [dict(linha) for linha in self._linhas]


class FakeTx:
    def __init__(self, driver: "FakeDriver") -> None:
        self._driver = driver

    def run(self, query: str, parameters: Any = None, **kwargs: Any) -> FakeResult:
        nome = _NOME_POR_TEXTO.get(query)
        if nome is None:
            raise AssertionError(f"consulta fora da lista fechada no teste: {query[:80]!r}")
        self._driver.consultas.append(nome)
        if nome in self._driver.falha_consulta:
            raise self._driver.falha_consulta[nome]
        return FakeResult(self._driver._responder(nome))


class FakeSession:
    def __init__(self, driver: "FakeDriver") -> None:
        self._driver = driver
        self.fechada = False

    def execute_read(self, work, *args, **kwargs):
        if self._driver.falha_execute_read is not None:
            raise self._driver.falha_execute_read
        self._driver.transacoes += 1
        return work(FakeTx(self._driver), *args, **kwargs)

    def execute_write(self, *args, **kwargs):
        raise AssertionError("escrita proibida: execute_write chamado no teste de leitura")

    def run(self, *args, **kwargs):
        raise AssertionError("run direto na sessão é proibido no pacote")

    def close(self) -> None:
        self.fechada = True


class FakeDriver:
    def __init__(
        self,
        grafo: GrafoSintetico,
        *,
        omitir_normas: tuple[str, ...] = (),
        prefixo_extra: int = 0,
        falha_sessao: BaseException | None = None,
        falha_execute_read: BaseException | None = None,
        falha_consulta: dict[str, BaseException] | None = None,
        inventario_extra: dict[tuple[str, str, str], int] | None = None,
        usuario_linhas: list[dict] | None = None,
    ) -> None:
        self.grafo = grafo
        self.omitir_normas = set(omitir_normas)
        self.prefixo_extra = prefixo_extra
        self.falha_sessao = falha_sessao
        self.falha_execute_read = falha_execute_read
        self.falha_consulta = falha_consulta or {}
        self.inventario_extra = inventario_extra or {}
        self.usuario_linhas = usuario_linhas
        self.sessoes: list[dict[str, Any]] = []
        self.transacoes = 0
        self.consultas: list[str] = []

    def session(self, database: str | None = None, default_access_mode: str | None = None, **_kw: Any) -> FakeSession:
        if default_access_mode != MODO_LEITURA:
            raise AssertionError(f"sessão aberta fora do modo de leitura: {default_access_mode!r}")
        self.sessoes.append({"database": database, "default_access_mode": default_access_mode})
        if self.falha_sessao is not None:
            raise self.falha_sessao
        return FakeSession(self)

    def close(self) -> None:
        pass

    # --- respostas das consultas, a partir do grafo sintético ---

    def _normas_visiveis(self) -> list[dict]:
        return [n for n in self.grafo.normas if n["id_norma"] not in self.omitir_normas]

    def _prefixo(self, id_norma: str | None) -> str:
        if id_norma is None:  # id nulo só existe em cenários de teste; o prefixo é desconhecido
            return "outro"
        if re.fullmatch(r"[0-9]+", id_norma):
            return "numerico"
        for prefixo in ("not", "pag", "grad"):
            if id_norma.startswith(prefixo + "-"):
                return prefixo
        return "outro"

    def _responder(self, nome: str) -> list[dict]:
        g = self.grafo
        if nome == "usuario_corrente":
            if self.usuario_linhas is not None:
                return list(self.usuario_linhas)
            return [{"user": g.usuario, "roles": list(g.papeis)}]
        if nome == "bancos":
            return [{"name": b, "type": "standard", "currentStatus": "online"} for b in g.bancos]
        if nome == "privilegios_papel_leitor":
            return [{"command": c} for c in g.privilegios]
        if nome == "constraints":
            return [dict(c) for c in g.constraints]
        if nome == "versao_servidor":
            return [dict(g.versao_servidor)]
        if nome == "contar_nos_por_rotulo":
            return [
                {"rotulo": "Norma", "total": len(g.normas)},
                {"rotulo": "Chunk", "total": len(g.chunks)},
            ]
        if nome == "contar_normas_por_prefixo":
            contagem = Counter(self._prefixo(n["id_norma"]) for n in g.normas)
            if self.prefixo_extra:
                contagem["numerico"] += self.prefixo_extra
            return [{"prefixo": p, "total": t} for p, t in sorted(contagem.items())]
        if nome == "extrair_normas":
            return [
                {
                    "id_norma": n["id_norma"],
                    "rotulos": ["Norma"],
                    "tipo": n["tipo"],
                    "data": n["data"],
                    "orgao": n["orgao"],
                    "ementa": n["ementa"],
                    "full_text": n["full_text"],
                }
                for n in self._normas_visiveis()
            ]
        if nome == "extrair_chunks":
            return [
                {"id_norma": c["id_norma"], "chunk_id": c["chunk_id"], "split": c["split"], "texto": c["texto"]}
                for c in g.chunks
            ]
        if nome == "extrair_next_chunk":
            return [{"origem": a, "destino": b} for a, b in g.next_chunk]
        if nome == "extrair_relacoes_normativas":
            return [
                {
                    "id_origem": r["id_origem"],
                    "id_destino": r["id_destino"],
                    "tipo": r["tipo"],
                    "rotulos_origem": ["Norma"],
                    "rotulos_destino": ["Norma"],
                    "propriedades": dict(r["propriedades"]),
                }
                for r in g.relacoes_normativas
            ]
        if nome == "extrair_relacoes_tema":
            return [
                {
                    "id_origem": r["id_origem"],
                    "tipo": r["tipo"],
                    "id_destino_no": r["id_destino_no"],
                    "rotulos_destino": list(r["rotulos_destino"]),
                    "propriedades": dict(r["propriedades"]),
                }
                for r in g.relacoes_tema
            ]
        if nome == "inventario_relacoes":
            inventario: Counter = Counter()
            for _c in g.chunks:
                inventario[("BELONGS_TO", "Chunk", "Norma")] += 1
            for _a, _b in g.next_chunk:
                inventario[("NEXT_CHUNK", "Chunk", "Chunk")] += 1
            for r in g.relacoes_normativas:
                inventario[(r["tipo"], "Norma", "Norma")] += 1
            for r in g.relacoes_tema:
                inventario[(r["tipo"], "Norma", "outro")] += 1
            for chave, total in self.inventario_extra.items():
                inventario[chave] += total
            return [
                {"tipo": t, "origem": o, "destino": d, "total": total}
                for (t, o, d), total in sorted(inventario.items())
            ]
        raise AssertionError(f"consulta sem resposta no fake: {nome}")


def grafo_com(grafo: GrafoSintetico, **campos: Any) -> GrafoSintetico:
    """Cópia do grafo sintético com campos alterados, para cenários de teste."""
    return replace(grafo, **campos)


def ambiente_leitura_de_teste() -> dict[str, str]:
    """Variáveis de leitura falsas, só para testes. A senha é sintética e não é credencial real."""
    return {
        "LEGIAG_LEITURA_URI": "neo4j://sintetico.invalid:7687",
        "LEGIAG_LEITURA_BANCO": "estudo_sintetico",
        "LEGIAG_LEITURA_USUARIO": "legia_leitura",
        "LEGIAG_LEITURA_SENHA": "senha-sintetica-de-teste-123",
    }
