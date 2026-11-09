"""Registros derivados de relação (tarefa 2.2; regras.md, seções 3, 5 e 10; registro do grafo da 2.2).

Cada relação do grafo de origem gera **um** registro, com `elegivel` e, quando falso, `motivo`. Os seis critérios
de elegibilidade (regras.md, seção 3) são avaliados nesta ordem, e o motivo é o do primeiro que falha:
1. tipo `ALTERA` ou `REVOGA` (D2); os demais tipos, como `REGULAMENTA`, `SUPERSEEDS`, `RELATED_TO` e `APLICA_A`, não entram;
2. origem e destino são nós `Norma` com `id_norma` numérico, e o alvo tem rótulo `Norma` quando informado;
5. autorrelação é auditada e excluída (vem antes do destino para o motivo ser o da regra, não o da resolução);
3. o destino resolve de modo único no índice de identidade (colisão, identidade incompleta e não indexado falham);
4. evidência textual recuperável: a janela que a tabela indica, na voz correta, produz exatamente o par (origem, destino)
   com o tipo da aresta. Em voz ativa a janela é buscada no texto da origem; em voz passiva, no texto do destino;
6. alcance registrado (seção 5): `dispositivo_especifico` quando a janela de evidência nomeia dispositivo da norma alvo
   (`tabela.alcance_da_janela`); `nao_determinado` nos demais casos. `integral` e `parcial` não são atribuídos.

Destino resolvido fora de `U_corpus` é **elegível pelos critérios**, mas fica fora do grafo induzido e da contagem do
limiar. O registro guarda isso em `situacao_origem`, `situacao_destino` e `motivo_fora_do_grafo`, e não como motivo de
exclusão, para que a distinção seja auditável.

Premissas do coordenador (lote 5, decisão sobre regras.md, seção 5): menção a dispositivo recebe
`dispositivo_especifico`; `parcial` não tem uso automático; `integral` nunca é automático; os demais casos são
`nao_determinado`. A lista de termos de dispositivo está em `tabela.TERMOS_DISPOSITIVO`, com teste por termo.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from src.normative_cluster.auditoria import ResultadoAuditoria
from src.normative_cluster.contrato import FONTE_RELACAO
from src.normative_cluster.identidade import PREFIXOS_NAO_NORMA, chave_canonica, classificar_id
from src.normative_cluster.janelas import campos_da_norma
from src.normative_cluster.lexico import Lexico
from src.normative_cluster.tabela import (
    ALCANCE_NAO_DETERMINADO,
    DESFECHO_PAR,
    MOTIVO_REFERENCIA_NAO_RESOLVIDA,
    avaliar_campo,
)

TIPOS_ELEGIVEIS = ("ALTERA", "REVOGA")
ALCANCE_PADRAO = ALCANCE_NAO_DETERMINADO
VERSAO_REGRAS = "regras-v1"
METODO = "tabela_de_decisao_regras_v1"
REGRA_RESOLUCAO = "cabecalho_chunk0_chave_canonica_indice_unico"
REVISAO_PENDENTE = "nao_revisada"
ROTULO_NORMA = "Norma"

USO_GRAFO = "grafo_induzido"
USO_FORA_DO_GRAFO = "elegivel_fora_do_grafo_induzido"
USO_EXCLUIDA = "excluida"

SITUACAO_NO_CORPUS = "no_u_corpus"
SITUACAO_FORA_DO_CORPUS = "fora_de_u_corpus"
SITUACAO_NAO_NORMA = "nao_norma"


@dataclass(frozen=True)
class Contexto:
    normas: Mapping[str, Mapping[str, Any]]
    registros_auditoria: Mapping[str, Mapping[str, Any]]
    indice: Mapping[tuple, tuple[str, ...]]
    u_corpus: frozenset[str]
    lexico: Lexico


def _contexto(normas: Iterable[Mapping[str, Any]], auditoria: ResultadoAuditoria, lexico: Lexico) -> Contexto:
    mapa = {str(n["id_norma"]): n for n in normas}
    return Contexto(
        normas=mapa,
        registros_auditoria={r["id_norma"]: r for r in auditoria.registros},
        indice=auditoria.indice,
        u_corpus=frozenset(auditoria.u_corpus),
        lexico=lexico,
    )


def situacao_no_corpus(id_norma: str, ctx: Contexto) -> str:
    if id_norma not in ctx.normas:
        return SITUACAO_NAO_NORMA
    return SITUACAO_NO_CORPUS if id_norma in ctx.u_corpus else SITUACAO_FORA_DO_CORPUS


def _motivo_extremo(id_norma: Any, ctx: Contexto) -> str | None:
    """Critério 2: o extremo é nó `Norma` com `id_norma` numérico. Devolve o motivo quando não é."""
    if not isinstance(id_norma, str) or id_norma not in ctx.normas:
        return f"extremo não é Norma do retrato: {id_norma!r}"
    classe = classificar_id(id_norma)
    if classe in PREFIXOS_NAO_NORMA:
        return f"extremo com prefixo {classe} não é norma"
    if classe != "numerico":
        return f"identificador não canônico: {id_norma}"
    return None


def _motivo_destino_unico(destino: str, ctx: Contexto) -> str | None:
    """Critério 3 (pré-condição): o destino tem identidade completa e única no índice (regras.md, seções 3 e 4)."""
    registro = ctx.registros_auditoria.get(destino, {})
    chave = chave_canonica(registro.get("tipo"), registro.get("numero"), registro.get("ano"))
    if chave is None:
        return "destino não resolvido de modo único: identidade incompleta (ano ausente ou cabeçalho não reconhecível)"
    ids = tuple(ctx.indice.get(chave, ()))
    if len(ids) > 1:
        return "destino não resolvido de modo único: colisão de chave"
    if ids != (destino,):
        return "destino não resolvido de modo único: identidade fora do índice"
    return None


def _buscar_evidencia(
    origem: str, destino: str, tipo: str, ctx: Contexto
) -> tuple[dict[str, Any] | None, str]:
    """Critério 4. Procura, no texto da origem (voz ativa) e no do destino (voz passiva), a janela que produz (O, D).

    Devolve (evidência, motivo). A evidência é a primeira janela que sustenta o par, em ordem de campo e de janela.
    """
    motivos: set[str] = set()
    sustentacoes: list[tuple[str, Any]] = []
    for n_id in (origem, destino):
        norma = ctx.normas[n_id]
        for campo in campos_da_norma(norma):
            resultado = avaliar_campo(n_id, campo, ctx.indice, ctx.lexico)
            for entrada in resultado.entradas:
                if entrada.tipo != tipo:
                    continue
                if entrada.desfecho == DESFECHO_PAR and entrada.par == (origem, destino):
                    sustentacoes.append((n_id, entrada))
                elif entrada.motivo:
                    motivos.add(entrada.motivo)
                    if entrada.motivo == MOTIVO_REFERENCIA_NAO_RESOLVIDA:
                        # Diz o porquê da não resolução: fora do corpus, sem ano, colisão ou menção de detector.
                        motivos |= {f"referência {item.resolucao}" for item in entrada.itens if not item.resolvida}
    if sustentacoes:
        n_id, entrada = sustentacoes[0]
        evidencia = {
            "norma_do_texto": n_id,
            "alcance": entrada.alcance,
            "campo": entrada.campo,
            "inicio": entrada.inicio,
            "fim": entrada.fim,
            "trecho": entrada.trecho,
            "voz": entrada.voz,
            "cardinalidade": len(entrada.itens),
            "tipo_sugerido": entrada.tipo,
            "formas": list(entrada.formas),
            "par": list(entrada.par),
            "janelas_que_sustentam": len(sustentacoes),
        }
        return evidencia, ""
    if not campos_da_norma(ctx.normas[origem]) and not campos_da_norma(ctx.normas[destino]):
        return None, "evidência textual não recuperável: nenhuma norma envolvida tem texto utilizável"
    if motivos:
        return None, "evidência textual não recuperável para (origem, destino): " + ", ".join(sorted(motivos))
    return None, "evidência textual não recuperável: nenhuma janela produz o par (origem, destino) com o tipo da aresta"


def derivar_registros(
    normas: Iterable[Mapping[str, Any]],
    auditoria: ResultadoAuditoria,
    relacoes: Iterable[Mapping[str, Any]],
    lexico: Lexico,
) -> list[dict[str, Any]]:
    """Um registro derivado por relação do grafo de origem, na ordem recebida (regras.md, seção 10)."""
    ctx = _contexto(normas, auditoria, lexico)
    registros: list[dict[str, Any]] = []
    for relacao in relacoes:
        origem, destino, tipo = relacao["id_origem"], relacao["id_destino"], relacao["tipo"]
        registro: dict[str, Any] = {
            "id_origem": origem,
            "id_destino": destino,
            "tipo": tipo,
            "elegivel": False,
            "motivo": None,
            "evidencia": None,
            "alcance": ALCANCE_PADRAO,
            "fonte": FONTE_RELACAO,
            "metodo": METODO,
            "versao": VERSAO_REGRAS,
            "regra_resolucao": REGRA_RESOLUCAO,
            "revisao": REVISAO_PENDENTE,
            "situacao_origem": situacao_no_corpus(origem, ctx) if isinstance(origem, str) else None,
            "situacao_destino": situacao_no_corpus(destino, ctx) if isinstance(destino, str) else None,
            "motivo_fora_do_grafo": None,
            "decisao_de_uso": USO_EXCLUIDA,
        }
        motivo = _motivo_criterios(relacao, origem, destino, tipo, ctx)
        if motivo is None:
            evidencia, motivo_evidencia = _buscar_evidencia(origem, destino, tipo, ctx)
            if evidencia is None:
                motivo = motivo_evidencia
            else:
                registro["evidencia"] = evidencia
                registro["alcance"] = evidencia["alcance"]
                registro["elegivel"] = True
                if origem not in ctx.u_corpus or destino not in ctx.u_corpus:
                    registro["motivo_fora_do_grafo"] = (
                        f"extremo fora de U_corpus (origem: {registro['situacao_origem']}, "
                        f"destino: {registro['situacao_destino']}): elegível, fora do grafo induzido"
                    )
                    registro["decisao_de_uso"] = USO_FORA_DO_GRAFO
                else:
                    registro["decisao_de_uso"] = USO_GRAFO
        if motivo is not None:
            registro["motivo"] = motivo
        registros.append(registro)
    return registros


def _motivo_criterios(relacao: Mapping[str, Any], origem: Any, destino: Any, tipo: Any, ctx: Contexto) -> str | None:
    """Critérios 1, 2, 5 e 3 (pré-condição), na ordem. None quando passam; a evidência é avaliada depois."""
    if tipo not in TIPOS_ELEGIVEIS:
        return f"tipo fora do marco (D2): {tipo}"
    rotulo = relacao.get("rotulo_destino")
    if rotulo is not None and rotulo != ROTULO_NORMA:
        return f"alvo com rótulo {rotulo}, não {ROTULO_NORMA}"
    motivo = _motivo_extremo(origem, ctx) or _motivo_extremo(destino, ctx)
    if motivo is not None:
        return motivo
    if origem == destino:
        return "autorrelação: não relaciona duas normas distintas (auditada e excluída)"
    return _motivo_destino_unico(destino, ctx)
