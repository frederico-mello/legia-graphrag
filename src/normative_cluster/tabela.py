"""Voz, cardinalidade e tabela de decisão de regras.md, seção 3 (tarefa 2.2), e contagem K (item K da 2.2).

Ordem de aplicação, fixa (regras.md, seção 3):
1. recusa `forma_partida` (B1), antes da tabela, para toda entrada `(janela, tipo)` de janela marcada;
2. voz, pela precedência: reflexiva (não coberta) > ativa e passiva (ambígua) > passiva > ativa > particípio (não
   coberta). Só formas do tipo examinado contam;
3. cardinalidade: referências distintas da janela, resolvidas ou não, mais menções dos detectores (F7(A)) e o
   detector residual (n) da F1, deduplicadas pela chave bruta. O papel fixado pela voz diz qual norma é o `N` do texto;
4. o motivo é o da primeira linha da tabela que casa; a linha padrão `fora_da_tabela` cobre o que sobrar.

Nenhuma escolha usa ordem de retorno, proximidade, primeira ocorrência, identidade do documento ou destino da aresta.
Os oráculos de cada linha estão nos testes (`tests/test_normative_cluster_tabela.py`).

Posições: as entradas carregam os índices originais da janela (`janelas.py`). Índices da cópia normalizada
pertencem ao léxico e aos detectores e não são exportados como evidência (N11).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping

from src.normative_cluster.detectores import mencoes_no_campo
from src.normative_cluster.extrator import (
    Extracao,
    Referencia,
    _normalizar_por_linha,  # mesmas coordenadas de Referencia.posicao; evita duplicar a normalização
    extrair,
    formas_longas_sem_ano_da_janela,
)
from src.normative_cluster.janelas import Campo, Janela, janelas_do_campo, texto_com_delimitadores_trocados
from src.normative_cluster.lexico import Lexico, Ocorrencia, buscar_formas
from src.normative_cluster.texto import normalizar_texto

TIPOS_OPERACAO = ("REVOGA", "ALTERA")

VOZ_ATIVA = "ativa"
VOZ_PASSIVA = "passiva"
VOZ_AMBIGUA = "ambigua"
VOZ_NAO_COBERTA = "nao_coberta"

# Auxiliares da lista fechada do padrão passivo (regras.md, seção 9). `e` cobre `é` normalizado.
AUXILIARES_PASSIVA = ("fica", "foi", "e", "sera", "seram", "seria", "seriam")

DESFECHO_PAR = "par"
DESFECHO_ABSTENCAO = "abstencao"
DESFECHO_RECUSA = "recusa"

MOTIVO_FORMA_PARTIDA = "forma_partida"
MOTIVO_SEM_REFERENCIA = "sem_referencia"
MOTIVO_AUTORRELACAO = "autorrelacao"
MOTIVO_REFERENCIA_NAO_RESOLVIDA = "referencia_nao_resolvida"
MOTIVO_MULTIPLAS_REFERENCIAS = "multiplas_referencias"
MOTIVO_VOZ_AMBIGUA = "voz_ambigua"
MOTIVO_VOZ_NAO_COBERTA = "voz_nao_coberta"
MOTIVO_FORA_DA_TABELA = "fora_da_tabela"

# Alcance da operação (regras.md, seção 5). `integral` e `parcial` existem no conjunto fechado, mas não são
# atribuídos automaticamente: `integral` exige regra de revogação do instrumento inteiro, que não está declarada, e
# `parcial` não tem regra de uso (decisão do coordenador, lote 5). Ver `alcance_da_referencia`.
ALCANCE_INTEGRAL = "integral"
ALCANCE_PARCIAL = "parcial"
ALCANCE_DISPOSITIVO = "dispositivo_especifico"
ALCANCE_NAO_DETERMINADO = "nao_determinado"
ALCANCES = (ALCANCE_INTEGRAL, ALCANCE_PARCIAL, ALCANCE_DISPOSITIVO, ALCANCE_NAO_DETERMINADO)

# Lista fechada de termos de dispositivo (premissa do coordenador, lote 5): menção a artigo, parágrafo, inciso,
# alínea, item, dispositivo ou o símbolo §, no singular e no plural, em texto normalizado.
TERMOS_DISPOSITIVO = (
    "artigo", "artigos", "art", "paragrafo", "paragrafos", "inciso", "incisos",
    "alinea", "alineas", "item", "itens", "dispositivo", "dispositivos",
)
_TERMO_DISPOSITIVO = re.compile(r"\b(?:" + "|".join(TERMOS_DISPOSITIVO) + r")\b|§")
# Autorreferência ao texto da própria norma (`desta`, `deste`, `dessa`, `desse`) entre o termo de dispositivo e a
# referência. Na voz ativa, a norma do texto é a origem: o termo nomeia dispositivo dela, não da alvo, e não conta
# (por exemplo, "artigo 3 desta Lei e a Lei 2/2000"). Na voz passiva, a norma do texto é a alvo, e conta (M1, lote 5).
_AUTORREFERENCIA = re.compile(r"\b(?:desta|deste|dessa|desse)\b")

RESOLUCAO_RESOLVIDA = "resolvida"
RESOLUCAO_SEM_ANO = "sem_ano"
RESOLUCAO_FORA_DO_CORPUS = "fora_do_corpus"
RESOLUCAO_COLISAO = "colisao"
RESOLUCAO_MENCAO = "mencao_nao_resolvida"


@dataclass(frozen=True)
class Item:
    """Item da cardinalidade da janela: uma referência distinta, resolvida ou não, ou uma menção de detector."""

    origem: str  # "referencia" ou "mencao" (F7(A))
    chave: tuple
    forma: str
    resolucao: str
    id_destino: str | None

    @property
    def resolvida(self) -> bool:
        return self.resolucao == RESOLUCAO_RESOLVIDA


def alcance_da_referencia(texto: str, chave: tuple, voz: str) -> str:
    """Alcance da referência única da janela (regras.md, seções 3 e 5; premissa N4 do Apply da 2.2).

    Cada ocorrência da referência de `chave` na janela é avaliada, e o alcance agregado é `dispositivo_especifico` só
    quando todas concordam. Uma ocorrência é dispositivo quando um termo de `TERMOS_DISPOSITIVO` a precede, com o trecho
    anterior começando no início da própria janela. Na voz ativa, a autorreferência (`desta`, `deste`, `dessa`, `desse`)
    entre o termo e a ocorrência impede o alcance; na voz passiva a norma do texto é a alvo, e a autorreferência não
    impede. `integral` e `parcial` nunca são devolvidos aqui.
    """
    normalizado = _normalizar_por_linha(texto)
    posicoes = [r.posicao for r in extrair(texto).referencias if ("referencia", r.tipo, r.numero, r.ano) == chave]
    if not posicoes:
        return ALCANCE_NAO_DETERMINADO
    if all(_ocorrencia_e_dispositivo(normalizado, posicao, voz) for posicao in posicoes):
        return ALCANCE_DISPOSITIVO
    return ALCANCE_NAO_DETERMINADO


def _ocorrencia_e_dispositivo(normalizado: str, posicao: int, voz: str) -> bool:
    ultimo = None
    for termo in _TERMO_DISPOSITIVO.finditer(normalizado[:posicao]):
        ultimo = termo
    if ultimo is None:
        return False
    return voz == VOZ_PASSIVA or _AUTORREFERENCIA.search(normalizado[ultimo.end():posicao]) is None


@dataclass(frozen=True)
class Entrada:
    """Avaliação de uma entrada `(janela, tipo)` com forma candidata. `par` é direcionado: (origem, destino)."""

    campo: str
    janela: int
    inicio: int
    fim: int
    trecho: str
    tipo: str
    formas: tuple[str, ...]
    voz: str
    itens: tuple[Item, ...]
    desfecho: str
    motivo: str | None
    par: tuple[str, str] | None
    alcance: str = ALCANCE_NAO_DETERMINADO
    norma: str = ""  # norma cujo texto contém a janela (`norma_do_texto` da evidência)


@dataclass(frozen=True)
class ResultadoCampo:
    campo: str
    janelas: tuple[Janela, ...]
    entradas: tuple[Entrada, ...]
    forma_partida: dict[str, int]
    perdida_por_delimitador: dict[str, int]


def resolver_referencia(referencia: Referencia, indice: Mapping[tuple, tuple[str, ...]]) -> tuple[str, str | None]:
    """Resolve a chave canônica contra o índice de identidade. Só um nó único resolve (regras.md, seção 3, critério 3)."""
    chave = referencia.chave()
    if chave is None:
        return RESOLUCAO_SEM_ANO, None
    ids = indice.get(chave, ())
    if not ids:
        return RESOLUCAO_FORA_DO_CORPUS, None
    if len(ids) > 1:
        return RESOLUCAO_COLISAO, None
    return RESOLUCAO_RESOLVIDA, ids[0]


def chaves_da_janela(texto: str) -> set[tuple]:
    """Chaves brutas das referências, menções e formas longas sem ano (n), sem resolução. Base de K e da cardinalidade."""
    extracao = extrair(texto)
    chaves = {("referencia", r.tipo, r.numero, r.ano) for r in extracao.referencias}
    chaves |= {("mencao", m.contador, m.forma) for m in mencoes_no_campo(texto)}
    chaves |= {("referencia", f.tipo, f.numero, None) for f in formas_longas_sem_ano_da_janela(texto, extracao)}
    return chaves


def itens_da_janela(
    texto: str, indice: Mapping[tuple, tuple[str, ...]], extracao: Extracao | None = None
) -> tuple[Item, ...]:
    """Cardinalidade da janela (F7(A) e F1): referências distintas, menções de detector e formas longas sem ano.

    Uma forma longa sem ano (n) entra como `(tipo, número, null)`, não resolvida, com a mesma chave bruta de uma
    referência sem ano, e repetir a chave não aumenta a cardinalidade. `extracao` só é passada em testes, para injetar
    reconhecimentos; sem ela, a janela é extraída aqui.
    """
    if extracao is None:
        extracao = extrair(texto)
    itens: dict[tuple, Item] = {}
    for referencia in sorted(extracao.referencias, key=lambda r: r.posicao):
        resolucao, id_destino = resolver_referencia(referencia, indice)
        chave = ("referencia", referencia.tipo, referencia.numero, referencia.ano)
        itens.setdefault(
            chave,
            Item("referencia", chave, referencia.forma, resolucao, id_destino),
        )
    for mencao in mencoes_no_campo(texto):
        chave = ("mencao", mencao.contador, mencao.forma)
        itens.setdefault(chave, Item("mencao", chave, mencao.forma, RESOLUCAO_MENCAO, None))
    for forma in formas_longas_sem_ano_da_janela(texto, extracao):
        chave = ("referencia", forma.tipo, forma.numero, None)
        itens.setdefault(chave, Item("mencao", chave, forma.forma, RESOLUCAO_MENCAO, None))
    return tuple(itens.values())


@lru_cache(maxsize=None)
def _vozes_do_tipo(lexico: Lexico, tipo: str) -> tuple[frozenset[str], frozenset[str], frozenset[str], re.Pattern]:
    """Listas de voz do tipo, e o padrão passivo sobre os particípios dele (regras.md, seção 9)."""
    ativas: set[str] = set()
    participios: set[str] = set()
    reflexivas: set[str] = set()
    for verbo in lexico.verbos:
        if verbo.tipo_sugerido == tipo:
            ativas |= set(verbo.ativas)
            participios |= set(verbo.participios)
            reflexivas |= set(verbo.reflexivas)
    alternativas = "|".join(re.escape(p) for p in sorted(participios, key=len, reverse=True))
    padrao = re.compile(
        r"(?:(?:" + "|".join(AUXILIARES_PASSIVA) + r")\s+)?\b(?:" + alternativas + r")\s+(?:por|pela|pelo)\b"
    )
    return frozenset(ativas), frozenset(participios), frozenset(reflexivas), padrao


def classificar_voz(texto: str, formas_do_tipo: list[Ocorrencia], tipo: str, lexico: Lexico) -> str | None:
    """Voz da janela para o tipo examinado, pela precedência fixa de regras.md, seção 3. None sem forma candidata."""
    if not formas_do_tipo:
        return None
    ativas, participios, reflexivas, padrao_passivo = _vozes_do_tipo(lexico, tipo)
    formas = {ocorrencia.forma for ocorrencia in formas_do_tipo}
    tem_reflexiva = bool(formas & reflexivas)
    tem_ativa = bool(formas & ativas)
    tem_participio = bool(formas & participios)
    tem_passiva = padrao_passivo.search(normalizar_texto(texto)) is not None
    if tem_reflexiva:
        return VOZ_NAO_COBERTA
    if tem_ativa and tem_passiva:
        return VOZ_AMBIGUA
    if tem_passiva:
        return VOZ_PASSIVA
    if tem_ativa:
        return VOZ_ATIVA
    if tem_participio:
        return VOZ_NAO_COBERTA
    return None


def decidir_tabela(voz: str, itens: tuple[Item, ...], n_id: str) -> tuple[str, str | None, tuple[str, str] | None]:
    """Linha da tabela de decisão (regras.md, seção 3) para a voz e a cardinalidade. Devolve (desfecho, motivo, par).

    `n_id` é a norma do texto da janela. Em voz ativa o par é (N, C); em voz passiva, (C, N).
    """
    if voz == VOZ_AMBIGUA:
        return DESFECHO_ABSTENCAO, MOTIVO_VOZ_AMBIGUA, None
    if voz == VOZ_NAO_COBERTA:
        return DESFECHO_ABSTENCAO, MOTIVO_VOZ_NAO_COBERTA, None
    if voz not in (VOZ_ATIVA, VOZ_PASSIVA):
        return DESFECHO_ABSTENCAO, MOTIVO_FORA_DA_TABELA, None
    if not itens:
        return DESFECHO_ABSTENCAO, MOTIVO_SEM_REFERENCIA, None
    if len(itens) >= 2:
        return DESFECHO_ABSTENCAO, MOTIVO_MULTIPLAS_REFERENCIAS, None
    item = itens[0]
    if not item.resolvida:
        return DESFECHO_ABSTENCAO, MOTIVO_REFERENCIA_NAO_RESOLVIDA, None
    if item.id_destino == n_id:
        return DESFECHO_ABSTENCAO, MOTIVO_AUTORRELACAO, None
    par = (n_id, item.id_destino) if voz == VOZ_ATIVA else (item.id_destino, n_id)
    return DESFECHO_PAR, None, par


ROTULO_VOZ = {VOZ_ATIVA: "ativa", VOZ_PASSIVA: "passiva", VOZ_AMBIGUA: "ambígua", VOZ_NAO_COBERTA: "não coberta"}
ROTULO_PAPEL = {VOZ_ATIVA: "origem (O)", VOZ_PASSIVA: "destino (D)", VOZ_AMBIGUA: "nenhum", VOZ_NAO_COBERTA: "nenhum"}
LINHA_PADRAO = "qualquer | qualquer | qualquer"


def rotulo_cardinalidade(itens: tuple[Item, ...], n_id: str) -> str:
    """Coluna de cardinalidade da tabela de decisão, como texto (regras.md, seção 3)."""
    if not itens:
        return "0"
    if len(itens) >= 2:
        return "2 ou mais, distintas"
    item = itens[0]
    if not item.resolvida:
        return "1, não resolvida"
    return "1, resolvida, igual à norma do texto" if item.id_destino == n_id else "1, resolvida, distinta"


def linha_da_tabela(voz: str, itens: tuple[Item, ...], n_id: str) -> str:
    """Linha `voz | cardinalidade | papel` que casa a entrada. Voz fora da tabela cai na linha padrão."""
    if voz not in ROTULO_VOZ:
        return LINHA_PADRAO
    return f"{ROTULO_VOZ[voz]} | {rotulo_cardinalidade(itens, n_id)} | {ROTULO_PAPEL[voz]}"


def avaliar_campo(
    n_id: str, campo: Campo, indice: Mapping[tuple, tuple[str, ...]], lexico: Lexico
) -> ResultadoCampo:
    """Avalia um campo original: janelas, entradas `(janela, tipo)` com forma candidata, e as contagens do campo."""
    janelas = janelas_do_campo(campo)
    entradas: list[Entrada] = []
    for janela in janelas:
        ocorrencias = buscar_formas({campo.nome: janela.texto}, lexico)
        if not ocorrencias:
            continue
        itens_da_janela_cache = None
        for tipo in TIPOS_OPERACAO:
            formas_do_tipo = [o for o in ocorrencias if o.tipo_sugerido == tipo]
            if not formas_do_tipo:
                continue
            voz = classificar_voz(janela.texto, formas_do_tipo, tipo, lexico)
            if itens_da_janela_cache is None:
                itens_da_janela_cache = itens_da_janela(janela.texto, indice)
            itens = itens_da_janela_cache
            if janela.forma_partida:
                desfecho, motivo, par = DESFECHO_RECUSA, MOTIVO_FORMA_PARTIDA, None
            else:
                desfecho, motivo, par = decidir_tabela(voz, itens, n_id)
            alcance = ALCANCE_NAO_DETERMINADO
            if par is not None:
                # Só a referência única de uma janela que produz par pode dar alcance (regras.md, seção 5).
                alcance = alcance_da_referencia(janela.texto, itens[0].chave, voz or "")
            entradas.append(
                Entrada(
                    campo=campo.nome,
                    janela=janela.indice,
                    inicio=janela.inicio,
                    fim=janela.fim,
                    trecho=janela.texto,
                    tipo=tipo,
                    formas=tuple(sorted({o.forma for o in formas_do_tipo})),
                    voz=voz or "",
                    itens=itens,
                    desfecho=desfecho,
                    motivo=motivo,
                    par=par,
                    alcance=alcance,
                    norma=n_id,
                )
            )
    forma_partida = {tipo: 0 for tipo in TIPOS_OPERACAO}
    for entrada in entradas:
        if entrada.motivo == MOTIVO_FORMA_PARTIDA:
            forma_partida[entrada.tipo] += 1
    perdida = {tipo: perdida_por_delimitador(campo, janelas, tipo, lexico) for tipo in TIPOS_OPERACAO}
    return ResultadoCampo(
        campo=campo.nome,
        janelas=janelas,
        entradas=tuple(entradas),
        forma_partida=forma_partida,
        perdida_por_delimitador=perdida,
    )


def perdida_por_delimitador(campo: Campo, janelas: tuple[Janela, ...], tipo: str, lexico: Lexico) -> int:
    """Contador K (regras.md, seção 3): referências perdidas por delimitador, por campo e por tipo.

    (i) troca os delimitadores por espaço; (ii) trata o campo como janela única, se ele tem forma do tipo;
    (iii) subtrai as referências das janelas originais com forma do mesmo tipo; (iv) conta o restante. Calculado antes
    da recusa `forma_partida` e da tabela, e nunca usado como critério de aceitação.
    """
    trocado = texto_com_delimitadores_trocados(campo.texto)
    if not any(o.tipo_sugerido == tipo for o in buscar_formas({campo.nome: trocado}, lexico)):
        return 0
    subtraidas: set[tuple] = set()
    for janela in janelas:
        if any(o.tipo_sugerido == tipo for o in buscar_formas({campo.nome: janela.texto}, lexico)):
            subtraidas |= chaves_da_janela(janela.texto)
    return len(chaves_da_janela(trocado) - subtraidas)
