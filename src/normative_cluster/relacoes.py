"""Registros derivados de relação (tarefa 2.2; regras.md, seções 3, 5 e 10). Cada relação do grafo de origem gera **um**
registro, com `decisao_de_uso` do conjunto fechado (`entra_no_grafo_induzido`, `elegivel_fora_do_grafo_induzido`,
`nao_elegivel`) e, quando a decisão não é a de entrada, `motivo` de um conjunto fechado de quinze códigos. Os
critérios são avaliados na ordem 1, 2, 5, 3 e 4 (seção 10): a falha do critério 1 ou do critério 2 encerra a
avaliação; 5, 3 e 4 são sempre avaliados. A precedência global de motivos (seção 10) ordena `motivos_observados`, e
`motivo` é o primeiro deles.

Premissas declaradas pelo Maestro para o Apply da 2.2 (achados não bloqueantes da prontidão c25):
- N2: num registro recusado, `linha_tabela` e a janela singular de `evidencia` são as da entrada que produziu o motivo
  escolhido pela precedência do critério 4; desempate por (norma_do_texto, campo, inicio, fim).
- N3: "observada" lê-se "aplicável". Havendo janela que sustenta o par e o tipo, o critério 4 é satisfeito, e as recusas
  das outras janelas não entram em `motivo` nem em `motivos_observados`.
- N4: o trecho anterior de cada ocorrência começa no início da própria janela (ver `tabela.alcance_da_referencia`).
- N5: par, voz, cardinalidade e tipo_sugerido ficam em cada item de `evidencia.janelas`; a recusa de uma janela que não
  sustenta um registro já sustentado fica nas entradas por janela de `tabela.avaliar_campo`, e não no registro.

Decisões de implementação, derivadas do texto e contestáveis pelo Vitruvio:
- rótulo do alvo diferente de `Norma` é falha do critério 2, com `extremo_fora_do_universo`;
- na busca de evidência, janelas de voz ativa contam só no texto da origem e de voz passiva só no texto do destino;
  janelas de voz ambígua, não coberta ou fora da tabela contam nos dois textos, porque o papel delas é "nenhum".
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from src.normative_cluster.auditoria import ResultadoAuditoria
from src.normative_cluster.contrato import FONTE_RELACAO
from src.normative_cluster.identidade import chave_canonica, classificar_id
from src.normative_cluster.janelas import campos_da_norma
from src.normative_cluster.lexico import Lexico
from src.normative_cluster.tabela import (
    ALCANCE_DISPOSITIVO,
    ALCANCE_NAO_DETERMINADO,
    DESFECHO_PAR,
    MOTIVO_AUTORRELACAO,
    MOTIVO_FORA_DA_TABELA,
    MOTIVO_FORMA_PARTIDA,
    MOTIVO_MULTIPLAS_REFERENCIAS,
    MOTIVO_REFERENCIA_NAO_RESOLVIDA,
    MOTIVO_SEM_REFERENCIA,
    MOTIVO_VOZ_AMBIGUA,
    MOTIVO_VOZ_NAO_COBERTA,
    VOZ_ATIVA,
    VOZ_PASSIVA,
    Entrada,
    avaliar_campo,
    linha_da_tabela,
)

TIPOS_ELEGIVEIS = ("ALTERA", "REVOGA")
ALCANCE_PADRAO = ALCANCE_NAO_DETERMINADO
# Identificadores do derivador/tabela; documento ativo esta em congelamento.regras.
VERSAO_REGRAS = "regras-v1"
METODO = "tabela_de_decisao_regras_v1"
REGRA_RESOLUCAO = "cabecalho_chunk0_chave_canonica_indice_unico"
REVISAO_PENDENTE = "nao_revisada"
ROTULO_NORMA = "Norma"

DECISAO_ENTRA = "entra_no_grafo_induzido"
DECISAO_FORA = "elegivel_fora_do_grafo_induzido"
DECISAO_NAO_ELEGIVEL = "nao_elegivel"
DECISOES = (DECISAO_ENTRA, DECISAO_FORA, DECISAO_NAO_ELEGIVEL)

MOTIVO_TIPO = "tipo_nao_elegivel"
MOTIVO_EXTREMO = "extremo_fora_do_universo"
MOTIVO_DESTINO = "destino_nao_resolvido"
MOTIVO_SEM_EVIDENCIA = "sem_evidencia_textual"
MOTIVO_ORIGEM_FORA = "origem_fora_do_universo_corpus"
MOTIVO_DESTINO_FORA = "destino_fora_do_universo_corpus"
MOTIVO_AMBOS_FORA = "ambos_fora_do_universo_corpus"
MOTIVOS_DE_FORA = (MOTIVO_ORIGEM_FORA, MOTIVO_DESTINO_FORA, MOTIVO_AMBOS_FORA)
MOTIVOS = (
    MOTIVO_TIPO, MOTIVO_EXTREMO, MOTIVO_DESTINO, MOTIVO_SEM_EVIDENCIA, MOTIVO_AUTORRELACAO,
    MOTIVO_FORMA_PARTIDA, MOTIVO_SEM_REFERENCIA, MOTIVO_REFERENCIA_NAO_RESOLVIDA, MOTIVO_MULTIPLAS_REFERENCIAS,
    MOTIVO_VOZ_AMBIGUA, MOTIVO_VOZ_NAO_COBERTA, MOTIVO_FORA_DA_TABELA, *MOTIVOS_DE_FORA,
)

# Posições na precedência global de motivos (regras.md, seção 10). `autorrelacao` tem duas posições: 3, pelo critério 5,
# e 9, pelo critério 4 (citação da própria norma pela janela). O motivo do registro é o de menor posição observada.
POSICAO_TIPO = 1
POSICAO_EXTREMO = 2
POSICAO_CRITERIO_5_AUTORRELACAO = 3
POSICAO_DESTINO_NAO_RESOLVIDO = 4
POSICOES_CRITERIO_4 = {
    MOTIVO_FORMA_PARTIDA: 5,
    MOTIVO_VOZ_NAO_COBERTA: 6,
    MOTIVO_VOZ_AMBIGUA: 7,
    MOTIVO_SEM_REFERENCIA: 8,
    MOTIVO_AUTORRELACAO: 9,
    MOTIVO_REFERENCIA_NAO_RESOLVIDA: 10,
    MOTIVO_MULTIPLAS_REFERENCIAS: 11,
    MOTIVO_FORA_DA_TABELA: 12,
}
POSICAO_SEM_EVIDENCIA = 13


@dataclass(frozen=True)
class Contexto:
    normas: Mapping[str, Mapping[str, Any]]
    registros_auditoria: Mapping[str, Mapping[str, Any]]
    indice: Mapping[tuple, tuple[str, ...]]
    u_corpus: frozenset[str]
    lexico: Lexico
    entradas_por_campo: dict[tuple[str, str], tuple[Entrada, ...]] = field(default_factory=dict)  # cache (norma, campo)


@dataclass(frozen=True)
class _Criterio4:
    sustentadoras: tuple[Entrada, ...]
    relevantes: tuple[Entrada, ...]


def _contexto(normas: Iterable[Mapping[str, Any]], auditoria: ResultadoAuditoria, lexico: Lexico) -> Contexto:
    mapa = {str(n["id_norma"]): n for n in normas}
    return Contexto(
        normas=mapa,
        registros_auditoria={r["id_norma"]: r for r in auditoria.registros},
        indice=auditoria.indice,
        u_corpus=frozenset(auditoria.u_corpus),
        lexico=lexico,
    )


def _entradas_do_campo(n_id: str, campo: Any, ctx: Contexto) -> tuple[Entrada, ...]:
    chave = (n_id, campo.nome)
    if chave not in ctx.entradas_por_campo:
        ctx.entradas_por_campo[chave] = avaliar_campo(n_id, campo, ctx.indice, ctx.lexico).entradas
    return ctx.entradas_por_campo[chave]


def _chave_janela(entrada: Entrada) -> tuple[str, str, int, int]:
    return (entrada.norma, entrada.campo, entrada.inicio, entrada.fim)


def _e_candidata_a_norma(id_norma: Any, ctx: Contexto) -> bool:
    return isinstance(id_norma, str) and id_norma in ctx.normas and classificar_id(id_norma) == "numerico"


def _falha_extremo(relacao: Mapping[str, Any], origem: Any, destino: Any, ctx: Contexto) -> bool:
    """Critério 2: origem e destino são nós `Norma` com `id_norma` numérico (rótulo do alvo, quando informado)."""
    rotulo = relacao.get("rotulo_destino")
    if rotulo is not None and rotulo != ROTULO_NORMA:
        return True
    return not (_e_candidata_a_norma(origem, ctx) and _e_candidata_a_norma(destino, ctx))


def _destino_nao_resolvido(destino: str, ctx: Contexto) -> bool:
    """Critério 3, do lado do nó: identidade de cabeçalho ausente, incompleta ou não canônica, ou chave colidida."""
    registro = ctx.registros_auditoria.get(destino, {})
    chave = chave_canonica(registro.get("tipo"), registro.get("numero"), registro.get("ano"))
    if chave is None:
        return True
    return tuple(ctx.indice.get(chave, ())) != (destino,)


def _entradas_da_aresta(origem: str, destino: str, tipo: str, ctx: Contexto) -> list[Entrada]:
    """Entradas do tipo que podem sustentar ou recusar (O, D): voz ativa no texto de O, passiva no de D, e as de voz
    sem papel (ambígua, não coberta ou fora da tabela) nos dois textos. Sem repetir a mesma janela."""
    selecionadas: dict[tuple, Entrada] = {}
    for n_id, papel in ((origem, VOZ_ATIVA), (destino, VOZ_PASSIVA)):
        for campo in campos_da_norma(ctx.normas[n_id]):
            for entrada in _entradas_do_campo(n_id, campo, ctx):
                if entrada.tipo != tipo:
                    continue
                if entrada.voz in (VOZ_ATIVA, VOZ_PASSIVA) and entrada.voz != papel:
                    continue
                selecionadas.setdefault((*_chave_janela(entrada), entrada.tipo), entrada)
    return list(selecionadas.values())


def _criterio_4(origem: str, destino: str, tipo: str, ctx: Contexto) -> _Criterio4:
    relevantes = tuple(_entradas_da_aresta(origem, destino, tipo, ctx))
    sustentadoras = tuple(e for e in relevantes if e.desfecho == DESFECHO_PAR and e.par == (origem, destino))
    return _Criterio4(sustentadoras=sustentadoras, relevantes=relevantes)


def _motivo_de_fora(origem: str, destino: str, ctx: Contexto) -> str | None:
    origem_fora = origem not in ctx.u_corpus
    destino_fora = destino not in ctx.u_corpus
    if origem_fora and destino_fora:
        return MOTIVO_AMBOS_FORA
    if origem_fora:
        return MOTIVO_ORIGEM_FORA
    if destino_fora:
        return MOTIVO_DESTINO_FORA
    return None


def _janela_json(entrada: Entrada) -> dict[str, Any]:
    return {
        "norma_do_texto": entrada.norma,
        "campo": entrada.campo,
        "inicio": entrada.inicio,
        "fim": entrada.fim,
        "trecho": entrada.trecho,
        "par": list(entrada.par) if entrada.par else None,
        "voz": entrada.voz,
        "cardinalidade": len(entrada.itens),
        "tipo_sugerido": entrada.tipo,
    }


def _evidencia(sustentadoras: tuple[Entrada, ...], recusa: Entrada | None) -> dict[str, Any] | None:
    """`evidencia` do contrato (regras.md, seção 10). Com janelas sustentadoras, os campos singulares são os da primeira
    em ordem; numa recusa, são os da janela recusada, com `janelas` vazia e `janelas_que_sustentam` zero."""
    if sustentadoras:
        ordenadas = sorted(sustentadoras, key=_chave_janela)
        primeira = ordenadas[0]
        return {
            "norma_do_texto": primeira.norma,
            "campo": primeira.campo,
            "inicio": primeira.inicio,
            "fim": primeira.fim,
            "trecho": primeira.trecho,
            "janelas": [_janela_json(e) for e in ordenadas],
            "janelas_que_sustentam": len(ordenadas),
        }
    if recusa is None:
        return None
    return {
        "norma_do_texto": recusa.norma,
        "campo": recusa.campo,
        "inicio": recusa.inicio,
        "fim": recusa.fim,
        "trecho": recusa.trecho,
        "janelas": [],
        "janelas_que_sustentam": 0,
    }


def _ordenar_motivos(observados: list[tuple[int, str]]) -> list[str]:
    """Códigos distintos na precedência global, com cada código na sua menor posição (regras.md, seção 10)."""
    menor: dict[str, int] = {}
    for posicao, codigo in observados:
        menor[codigo] = min(posicao, menor.get(codigo, posicao))
    return [codigo for codigo, _ in sorted(menor.items(), key=lambda par: par[1])]


def _registro(relacao: Mapping[str, Any], ctx: Contexto) -> dict[str, Any]:
    origem, destino, tipo = relacao["id_origem"], relacao["id_destino"], relacao["tipo"]
    observados: list[tuple[int, str]] = []
    sustentadoras: tuple[Entrada, ...] = ()
    recusa: Entrada | None = None
    linha = ""

    if tipo not in TIPOS_ELEGIVEIS:
        observados.append((POSICAO_TIPO, MOTIVO_TIPO))
    elif _falha_extremo(relacao, origem, destino, ctx):
        observados.append((POSICAO_EXTREMO, MOTIVO_EXTREMO))
    else:
        if origem == destino:
            observados.append((POSICAO_CRITERIO_5_AUTORRELACAO, MOTIVO_AUTORRELACAO))
        if _destino_nao_resolvido(destino, ctx):
            observados.append((POSICAO_DESTINO_NAO_RESOLVIDO, MOTIVO_DESTINO))
        criterio4 = _criterio_4(origem, destino, tipo, ctx)
        if criterio4.sustentadoras:
            sustentadoras = criterio4.sustentadoras
        else:
            recusas = [e for e in criterio4.relevantes if e.motivo]
            observados.extend((POSICOES_CRITERIO_4[e.motivo], e.motivo) for e in recusas)
            if recusas:
                # N2: a entrada da menor posição de precedência; empate pela janela, em ordem de campo e de posição.
                recusa = min(recusas, key=lambda e: (POSICOES_CRITERIO_4[e.motivo], _chave_janela(e)))
                if recusa.motivo != MOTIVO_FORMA_PARTIDA:
                    linha = linha_da_tabela(recusa.voz, recusa.itens, recusa.norma)
            else:
                observados.append((POSICAO_SEM_EVIDENCIA, MOTIVO_SEM_EVIDENCIA))
                if criterio4.relevantes:
                    recusa = min(criterio4.relevantes, key=_chave_janela)

    codigos = _ordenar_motivos(observados)
    if codigos:
        decisao = DECISAO_NAO_ELEGIVEL
    else:
        fora = _motivo_de_fora(origem, destino, ctx)
        decisao = DECISAO_FORA if fora else DECISAO_ENTRA
        codigos = [fora] if fora else []

    alcance = ALCANCE_NAO_DETERMINADO
    if sustentadoras and all(e.alcance == ALCANCE_DISPOSITIVO for e in sustentadoras):
        alcance = ALCANCE_DISPOSITIVO

    registro: dict[str, Any] = {
        "id_origem": origem,
        "id_destino": destino,
        "tipo": tipo,
        "elegivel": decisao != DECISAO_NAO_ELEGIVEL,
        "decisao_de_uso": decisao,
    }
    if decisao != DECISAO_ENTRA:
        registro["motivo"] = codigos[0]
    registro.update({
        "motivos_observados": codigos,
        "linha_tabela": linha,
        "evidencia": _evidencia(sustentadoras, recusa),
        "alcance": alcance,
        "fonte": FONTE_RELACAO,
        "metodo": METODO,
        "versao": VERSAO_REGRAS,
        "regra_resolucao": REGRA_RESOLUCAO,
        "revisao": REVISAO_PENDENTE,
    })
    return registro


def violacoes_do_contrato(registro: Mapping[str, Any]) -> list[str]:
    """Violações do conjunto fechado e das regras de presença de `motivo` (regras.md, seção 10). Lista vazia =
    conforme."""
    violacoes: list[str] = []
    decisao = registro.get("decisao_de_uso")
    if decisao not in DECISOES:
        violacoes.append(f"decisao_de_uso fora do conjunto: {decisao!r}")
        return violacoes
    if registro.get("elegivel") != (decisao != DECISAO_NAO_ELEGIVEL):
        violacoes.append("elegivel não corresponde a decisao_de_uso")
    tem_motivo = "motivo" in registro
    if decisao == DECISAO_ENTRA and tem_motivo:
        violacoes.append("motivo presente quando decisao_de_uso é entra_no_grafo_induzido")
    if decisao != DECISAO_ENTRA and not tem_motivo:
        violacoes.append("motivo ausente quando decisao_de_uso não é entra_no_grafo_induzido")
    observados = registro.get("motivos_observados")
    if not isinstance(observados, list) or any(m not in MOTIVOS for m in observados):
        violacoes.append(f"motivos_observados fora do conjunto fechado: {observados!r}")
        return violacoes
    if (decisao == DECISAO_ENTRA) != (not observados):
        violacoes.append("motivos_observados deve ser vazio exatamente quando o registro entra")
    if tem_motivo:
        motivo = registro["motivo"]
        if motivo not in MOTIVOS:
            violacoes.append(f"motivo fora do conjunto fechado: {motivo!r}")
        elif observados and motivo != observados[0]:
            violacoes.append("motivo não é o de maior precedência em motivos_observados")
        if decisao == DECISAO_NAO_ELEGIVEL and motivo in MOTIVOS_DE_FORA:
            violacoes.append(f"{motivo} em registro nao_elegivel")
        if decisao == DECISAO_FORA and motivo not in MOTIVOS_DE_FORA:
            violacoes.append(f"motivo {motivo!r} em registro elegivel_fora_do_grafo_induzido")
    return violacoes


class ContratoDerivadoInvalido(ValueError):
    """Recusa conhecida do contrato 2.2; compativel com consumidores de ValueError."""


def normalizar_direcao_relacoes(
    normas: Iterable[Mapping[str, Any]],
    auditoria: ResultadoAuditoria,
    relacoes: Iterable[Mapping[str, Any]],
    lexico: Lexico,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Normaliza a direção crua do grafo para a direção semântica (revogador/alterador -> alvo).

    O enriquecimento cria a aresta a partir da norma cujo texto cita a outra, mas uma anotação passiva
    ("(Revogado pela Resolução X)") está no texto da norma revogada e produz a aresta crua
    revogado -> revogador. Esta camada consulta a mesma tabela de evidência congelada nas duas direções:
    inverte somente quando não há sustentação na direção crua e há na invertida; se houver sustentação
    direta, preserva a direção crua, e se houver sustentação nas duas, registra ambiguidade e preserva
    a direção crua. Não cria, remove ou reclassifica relações e não altera a regra de evidência; a
    decisão de elegibilidade continua em `derivar_registros`, já sobre o par normalizado.

    Devolve as relações na ordem de entrada, com os atributos preservados, e contagens exclusivas:
    `total`, `invertidas`, `mantidas_com_evidencia_direta`, `ambiguas`, `sem_evidencia`,
    `tipo_nao_elegivel` e `extremos_nao_candidatos`.
    """
    ctx = _contexto(normas, auditoria, lexico)
    saida: list[dict[str, Any]] = []
    contagens = {
        "total": 0,
        "invertidas": 0,
        "mantidas_com_evidencia_direta": 0,
        "ambiguas": 0,
        "sem_evidencia": 0,
        "tipo_nao_elegivel": 0,
        "extremos_nao_candidatos": 0,
    }
    for relacao in relacoes:
        contagens["total"] += 1
        normalizada = dict(relacao)
        origem = relacao.get("id_origem")
        destino = relacao.get("id_destino")
        tipo = relacao.get("tipo")
        if tipo not in TIPOS_ELEGIVEIS:
            contagens["tipo_nao_elegivel"] += 1
        elif not (_e_candidata_a_norma(origem, ctx) and _e_candidata_a_norma(destino, ctx)):
            contagens["extremos_nao_candidatos"] += 1
        else:
            direta = bool(_criterio_4(origem, destino, tipo, ctx).sustentadoras)
            inversa = bool(_criterio_4(destino, origem, tipo, ctx).sustentadoras)
            if direta and inversa:
                contagens["ambiguas"] += 1
            elif direta:
                contagens["mantidas_com_evidencia_direta"] += 1
            elif inversa:
                contagens["invertidas"] += 1
                normalizada["id_origem"], normalizada["id_destino"] = destino, origem
            else:
                contagens["sem_evidencia"] += 1
        saida.append(normalizada)
    return saida, contagens


def derivar_registros(
    normas: Iterable[Mapping[str, Any]],
    auditoria: ResultadoAuditoria,
    relacoes: Iterable[Mapping[str, Any]],
    lexico: Lexico,
) -> list[dict[str, Any]]:
    """Um registro por relação, ordenado por (id_origem, id_destino, tipo); empates preservam a ordem de entrada.

    Fail-closed: um registro fora do contrato interrompe a derivação, com o diagnóstico da violação.
    """
    ctx = _contexto(normas, auditoria, lexico)
    registros = [_registro(relacao, ctx) for relacao in relacoes]
    for indice, registro in enumerate(registros):
        violacoes = violacoes_do_contrato(registro)
        if violacoes:
            raise ContratoDerivadoInvalido(
                f"registro {indice} ({registro['id_origem']}->{registro['id_destino']}): "
                + "; ".join(violacoes)
            )
    return sorted(registros, key=lambda r: (str(r["id_origem"]), str(r["id_destino"]), str(r["tipo"])))


def fila_por_motivo(registros: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Fila rastreável (regras.md, seção 10): registros que não entram no grafo induzido, contados por `motivo`."""
    return dict(sorted(Counter(r["motivo"] for r in registros if r["decisao_de_uso"] != DECISAO_ENTRA).items()))


def contagens_da_2_2(registros: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Contagens do arquivo de registros derivados da 2.2: por decisão e a fila rastreável por motivo."""
    registros = list(registros)
    por_decisao = Counter(r["decisao_de_uso"] for r in registros)
    fila = fila_por_motivo(registros)
    return {
        "registros": len(registros),
        DECISAO_ENTRA: por_decisao[DECISAO_ENTRA],
        DECISAO_FORA: por_decisao[DECISAO_FORA],
        DECISAO_NAO_ELEGIVEL: por_decisao[DECISAO_NAO_ELEGIVEL],
        "fila_rastreavel": sum(fila.values()),
        "fila_por_motivo": fila,
    }
