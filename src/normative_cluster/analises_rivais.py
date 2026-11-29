"""Análises do desvio de 2026-11-29 (tarefas 8.2 a 8.5): funções puras, sem leitura de dados nem sorteio.

Fonte normativa: pré-registro (`openspec/changes/stage2-controlled-retrieval-ablation/preregistration.md`), seção 3,
"Refinamentos de 2026-11-29". Aqui ficam os estratos tipo × década do rival (e), a classificação de evidência dos
pares "derivado e ausente" (H1.1), a consistência temporal descritiva, a leitura por rival de H1.2 e as seções do
relatório. A composição com vetorização, k-means e os nulos está em `diagnostico_normativo.py`.

Nada aqui detecta menção, resolve identidade ou decide evidência: as entradas vêm de `pares.consolidar_pares`
(tabela congelada), do grafo induzido e da identidade do cabeçalho auditada. Tudo é descritivo; nenhum teste de
significância é calculado.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping, Sequence

from src.normative_cluster.tabela import VOZ_ATIVA, VOZ_PASSIVA

LIMIAR_FRAC_ESTRATOS = 0.5
ESTADO_OK = "ok"
ESTADO_INDETERMINADO = "indeterminado"

CLASSE_BILATERAL = "bilateral"
CLASSE_SO_ATIVA = "so_ativa"
CLASSE_SO_PASSIVA = "so_passiva"
CLASSE_RESIDUO = "residuo_nao_bilateral"
CLASSES_EVIDENCIA = (CLASSE_BILATERAL, CLASSE_SO_ATIVA, CLASSE_SO_PASSIVA, CLASSE_RESIDUO)
RESIDUO_MESMO_DOCUMENTO = "mesmo_documento_direcoes_opostas"
RESIDUO_TIPOS = "tipos_diferentes"

AMEACA_BILATERAL = (
    "Os dois textos passam pela mesma família de regex. "
    "A evidência bilateral reduz, mas não elimina, a fonte comum dos extratores."
)
ROTULO_O6 = (
    "já observado na rodada exploratória pós-correção (O6): reexecução de resultado já visto, "
    "sem valor confirmatório"
)
REGRA_CONJUNCAO = "ARI_masc > P97,5(nulo_masc) e ARI_obs > P97,5(nulo_estratificado)"
REGRA_BILATERAL = "bilateral_ausente >= (i) + (iii)"
NOTA_DESCRITIVA = "Percentis e contagens são descritivos; nenhum teste de significância é calculado."


def decada(ano: int) -> int:
    """Década do pré-registro: o ano com o último dígito truncado (1998 → 199; 2003 → 200)."""
    return int(ano) // 10


def estratos_tipo_decada(registros_auditoria: Iterable[Mapping[str, Any]], ids: Iterable[str]) -> dict[str, tuple[str, int]]:
    """Estrato `(tipo, década)` de cada norma, pela identidade do cabeçalho auditada. Identidade incompleta é erro."""
    por_id = {r["id_norma"]: r for r in registros_auditoria}
    estratos: dict[str, tuple[str, int]] = {}
    for ident in ids:
        registro = por_id.get(ident)
        if registro is None or registro.get("tipo") is None or registro.get("ano") is None:
            raise ValueError(f"norma {ident} sem tipo e ano de cabeçalho auditados: estrato indefinido")
        estratos[ident] = (str(registro["tipo"]), decada(registro["ano"]))
    return estratos


def resumo_dos_estratos(estratos: Mapping[str, tuple[str, int]]) -> dict[str, Any]:
    """Tamanhos dos estratos e a fração de normas em estratos de tamanho ≥ 2 (`frac_estratos_permutaveis`)."""
    membros: dict[tuple[str, int], list[str]] = {}
    for ident, chave in estratos.items():
        membros.setdefault(chave, []).append(ident)
    permutaveis = sum(len(ids) for ids in membros.values() if len(ids) >= 2)
    return {
        "chave": ["tipo", "decada"],
        "decada": "ano do cabeçalho auditado com o último dígito truncado (ano // 10)",
        "estratos": [
            {"tipo": tipo, "decada": dec, "n": len(ids), "ids": sorted(ids)}
            for (tipo, dec), ids in sorted(membros.items())
        ],
        "normas": len(estratos),
        "normas_em_estratos_permutaveis": permutaveis,
        "frac_estratos_permutaveis": permutaveis / len(estratos) if estratos else None,
        "limiar_frac": LIMIAR_FRAC_ESTRATOS,
    }


def _direcoes(janelas: Iterable[Mapping[str, Any]], par: Sequence[str]) -> tuple[set[tuple], set[tuple]]:
    """Triplas `(origem, destino, tipo)` sustentadas em voz ativa e em voz passiva, com o documento conferido."""
    ativas: set[tuple] = set()
    passivas: set[tuple] = set()
    for janela in janelas:
        origem, destino = janela["par"]
        if origem == destino or {origem, destino} != set(par):
            raise ValueError(f"janela não sustenta o par {list(par)}: {janela['par']}")
        tripla = (origem, destino, janela["tipo"])
        # Pela tabela congelada, o par é (N, C) em voz ativa e (C, N) em voz passiva, com N a norma do texto.
        if janela["voz"] == VOZ_ATIVA and janela["norma"] == origem:
            ativas.add(tripla)
        elif janela["voz"] == VOZ_PASSIVA and janela["norma"] == destino:
            passivas.add(tripla)
        else:
            raise ValueError(f"janela com voz ou documento fora da tabela de pares: {janela['voz']!r}")
    return ativas, passivas


def classificar_evidencia(linhas_ausentes: Iterable[Mapping[str, Any]], arestas_existentes: int) -> dict[str, Any]:
    """Classifica cada par "derivado e ausente" (ii) em bilateral, só ativa, só passiva ou resíduo (H1.1).

    `linhas_ausentes` são linhas de `pares.consolidar_pares` (par não ordenado, com as janelas de desfecho `par`).
    Bilateral: existe a mesma tripla `(origem, destino, tipo)` em voz ativa, no texto da origem, e em voz passiva, no
    texto do destino; os documentos são distintos porque origem e destino são distintos. Um par com as duas vozes
    que não satisfaz isso (mesmo documento, que implica direções opostas, ou tipos diferentes) é resíduo.
    `arestas_existentes` é (i) + (iii).
    """
    pares: list[dict[str, Any]] = []
    for linha in sorted(linhas_ausentes, key=lambda l: list(l["par"])):
        ativas, passivas = _direcoes(linha["janelas"], linha["par"])
        bilaterais = sorted(ativas & passivas)
        motivos: list[str] = []
        if bilaterais:
            classe = CLASSE_BILATERAL
        elif ativas and not passivas:
            classe = CLASSE_SO_ATIVA
        elif passivas and not ativas:
            classe = CLASSE_SO_PASSIVA
        else:
            classe = CLASSE_RESIDUO
            if any(a[:2] != p[:2] for a in ativas for p in passivas):
                motivos.append(RESIDUO_MESMO_DOCUMENTO)
            if any(a[:2] == p[:2] and a[2] != p[2] for a in ativas for p in passivas):
                motivos.append(RESIDUO_TIPOS)
        pares.append({
            "par": list(linha["par"]),
            "classe": classe,
            "bilaterais": [list(t) for t in bilaterais],
            "ativas": [list(t) for t in sorted(ativas)],
            "passivas": [list(t) for t in sorted(passivas)],
            "motivos_residuo": motivos,
        })
    contagem = Counter(p["classe"] for p in pares)
    total = len(pares)
    bilateral = contagem[CLASSE_BILATERAL]
    satisfeita = bilateral >= arestas_existentes
    return {
        "unidade": "par não ordenado de normas do U_corpus",
        "derivado_e_ausente": total,
        **{classe: contagem[classe] for classe in CLASSES_EVIDENCIA},
        "frac_bilateral": bilateral / total if total else None,
        "bilateral_ausente": bilateral,
        "arestas_existentes": arestas_existentes,
        "regra": REGRA_BILATERAL,
        "regra_satisfeita": satisfeita,
        "leitura": (
            {"rival_a_esparsidade_real": "incompatível", "rival_b_artefato_de_extracao": "compatível"}
            if satisfeita else {"a_x_b": ESTADO_INDETERMINADO}
        ),
        "pares_ausentes_fora_do_grafo": True,
        "ameaca_remanescente": AMEACA_BILATERAL,
        "pares": pares,
    }


def _ordem_temporal(triplas: Iterable[Sequence[str]], anos: Mapping[str, int | None]) -> dict[str, Any]:
    violacoes: list[dict[str, Any]] = []
    contagem = Counter()
    for origem, destino, tipo in sorted({tuple(t) for t in triplas}):
        ano_origem, ano_destino = anos.get(origem), anos.get(destino)
        if ano_origem is None or ano_destino is None:
            contagem["sem_ano"] += 1
        elif ano_origem < ano_destino:
            contagem["violacoes"] += 1
            violacoes.append({"origem": origem, "destino": destino, "tipo": tipo,
                              "ano_origem": ano_origem, "ano_destino": ano_destino})
        elif ano_origem == ano_destino:
            contagem["anos_iguais"] += 1
        else:
            contagem["ordem_correta"] += 1
    return {
        "relacoes_dirigidas": sum(contagem.values()),
        "violacoes": contagem["violacoes"],
        "ordem_correta": contagem["ordem_correta"],
        "anos_iguais": contagem["anos_iguais"],
        "sem_ano": contagem["sem_ano"],
        "pares_com_violacao": len({tuple(sorted((v["origem"], v["destino"]))) for v in violacoes}),
        "casos": violacoes,
    }


def consistencia_temporal(
    registros_grafo: Iterable[Mapping[str, Any]],
    evidencia: Mapping[str, Any],
    anos: Mapping[str, int | None],
) -> dict[str, Any]:
    """Conta os casos em que a alteradora/revogadora é anterior à alterada/revogada, pelo ano do cabeçalho auditado.

    Unidade: relação dirigida distinta `(origem, destino, tipo)`. Nas arestas, são os registros que sustentam uma
    aresta do grafo induzido (incluídos e consolidados), na direção já normalizada; nos pares bilaterais, as triplas
    bilaterais de `classificar_evidencia`. Anos iguais não contam como violação. Sem limiar nem papel de decisão.
    """
    arestas = [(r["id_origem"], r["id_destino"], r["tipo"]) for r in registros_grafo if r.get("aresta")]
    bilaterais = [t for par in evidencia["pares"] for t in par["bilaterais"]]
    return {
        "criterio": "violação quando ano(alteradora/revogadora) < ano(alterada/revogada); anos iguais não contam",
        "fonte_do_ano": "ano do cabeçalho auditado (identidade.py/auditoria.py)",
        "unidade": "relação dirigida distinta (origem, destino, tipo)",
        "papel": "descritivo, sem limiar nem papel de decisão",
        "arestas_do_grafo": _ordem_temporal(arestas, anos),
        "pares_bilaterais": _ordem_temporal(bilaterais, anos),
    }


def _controle(produto: Mapping[str, Any]) -> tuple[bool, str | None]:
    if produto.get("estado") == ESTADO_OK:
        return True, None
    return False, produto.get("motivo") or produto.get("estado")


def leitura_h12(nulo_simples: Mapping[str, Any], mascarada: Mapping[str, Any], estratificado: Mapping[str, Any]) -> dict[str, Any]:
    """Enquadramento por rival de H1.2, pelas regras literais do pré-registro (refinamentos de 2026-11-29).

    - critério original: `ARI_obs > P97,5` do nulo simples, rotulado como já observado (O6);
    - rival (d): (a) quando `ARI_masc > P97,5(nulo_masc)`; (d) quando o critério original vale e `ARI_masc` está em
      `[P2,5; P97,5]` do nulo mascarado; os demais casos são indeterminados;
    - rival (e): (a) quando `ARI_obs > P97,5(nulo_estratificado)`; (e) quando o critério original vale e
      `ARI_obs ≤ P97,5` do estratificado; sem nenhum dos dois, o resultado é incompatível com (a) e com (e);
    - conjunção: (a) só é sustentado com os dois controles em (a); com algum controle indeterminado, H1.2 fica
      indeterminada quanto a (a).
    """
    original: dict[str, Any] = {"rotulo": ROTULO_O6, "criterio": "ARI_obs > P97,5(ARI_nulo) no nulo simples, sem máscara"}
    acima_simples = None
    ari_obs = None
    if nulo_simples.get("estado") == ESTADO_OK:
        resumo = nulo_simples["resumo"]["ari"]
        ari_obs = resumo["observado"]
        acima_simples = ari_obs > resumo["P97,5"]
        original.update(estado=ESTADO_OK, ari_obs=ari_obs, p97_5=resumo["P97,5"], ari_obs_acima_de_p97_5=acima_simples)
    else:
        original.update(estado=nulo_simples.get("estado"), motivo=nulo_simples.get("motivo"))

    ok_d, motivo_d = _controle(mascarada)
    rival_d: dict[str, Any] = {"controle": "vetorização mascarada", "regra_a": "ARI_masc > P97,5(nulo_masc)",
                               "regra_d": "ARI_obs > P97,5(ARI_nulo) sem máscara e ARI_masc em [P2,5; P97,5] do nulo_masc"}
    if ok_d and acima_simples is not None:
        resumo = mascarada["nulo"]["resumo"]["ari"]
        ari_masc, inferior, superior = resumo["observado"], resumo["P2,5"], resumo["P97,5"]
        dentro = inferior <= ari_masc <= superior
        enquadramento = "a" if ari_masc > superior else "d" if dentro and acima_simples else ESTADO_INDETERMINADO
        rival_d.update(
            ari_masc=ari_masc, p2_5=inferior, p97_5=superior, enquadramento=enquadramento,
            incompativel_com_a=ari_masc <= superior, incompativel_com_d=not dentro or not acima_simples,
        )
    else:
        rival_d.update(enquadramento=ESTADO_INDETERMINADO, motivo=motivo_d or original.get("motivo"))

    ok_e, motivo_e = _controle(estratificado)
    rival_e: dict[str, Any] = {"controle": "nulo estratificado por tipo × década",
                               "regra_a": "ARI_obs > P97,5(nulo_estratificado)",
                               "regra_e": "ARI_obs > P97,5 do nulo simples e ARI_obs <= P97,5 do nulo estratificado",
                               "frac_estratos_permutaveis": estratificado.get("frac_estratos_permutaveis")}
    if ok_e and acima_simples is not None:
        superior = estratificado["resumo"]["ari"]["P97,5"]
        acima = ari_obs > superior
        enquadramento = "a" if acima else "e" if acima_simples else "nenhum"
        rival_e.update(
            ari_obs=ari_obs, p97_5=superior, enquadramento=enquadramento,
            incompativel_com_a=not acima, incompativel_com_e=acima or not acima_simples,
        )
    else:
        rival_e.update(enquadramento=ESTADO_INDETERMINADO, motivo=motivo_e or original.get("motivo"))

    enquadramentos = (rival_d["enquadramento"], rival_e["enquadramento"])
    if enquadramentos == ("a", "a"):
        conjuncao = "sustentado"
    elif ESTADO_INDETERMINADO in enquadramentos:
        conjuncao = ESTADO_INDETERMINADO
    else:
        conjuncao = "nao_sustentado"
    return {
        "estatuto": (
            "As previsões dos rivais (d) e (e) são as únicas confirmatórias de H1.2 na execução D3; "
            "o critério original é reexecução de resultado já visto."
        ),
        "criterio_original": original,
        "rival_d_circularidade": rival_d,
        "rival_e_proximidade_editorial": rival_e,
        "conjuncao_rival_a": {"regra": REGRA_CONJUNCAO, "resultado": conjuncao},
        "nota": NOTA_DESCRITIVA,
    }


def _n(valor: Any) -> str:
    if valor is None:
        return "indisponível"
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, float):
        return f"{valor:.4f}"
    return str(valor)


def _percentis(resumo: Mapping[str, Any]) -> str:
    return f"P2,5 = {_n(resumo['P2,5'])}; P50 = {_n(resumo['P50'])}; P97,5 = {_n(resumo['P97,5'])}"


def secoes_h11(evidencia: Mapping[str, Any], temporal: Mapping[str, Any]) -> str:
    """Seções de H1.1 do relatório: evidência bilateral dos pares ausentes e consistência temporal."""
    leitura = evidencia["leitura"]
    if evidencia["regra_satisfeita"]:
        texto_leitura = ("incompatível com (a) esparsidade real e compatível com (b) artefato de extração "
                         "na ingestão")
    else:
        texto_leitura = f"(a)×(b) {leitura['a_x_b']}, como no texto original de H1.1"
    arestas, bilaterais = temporal["arestas_do_grafo"], temporal["pares_bilaterais"]
    linhas = [
        "## Evidência bilateral dos pares ausentes (H1.1)",
        f"- unidade: {evidencia['unidade']}; os pares ausentes não são acrescentados ao grafo",
        f"- derivado e ausente (ii) = {evidencia['derivado_e_ausente']}: bilateral = {evidencia[CLASSE_BILATERAL]}; "
        f"só ativa = {evidencia[CLASSE_SO_ATIVA]}; só passiva = {evidencia[CLASSE_SO_PASSIVA]}; "
        f"resíduo não bilateral = {evidencia[CLASSE_RESIDUO]}",
        f"- frac_bilateral = {_n(evidencia['frac_bilateral'])}",
        f"- regra registrada `{evidencia['regra']}`: {evidencia['bilateral_ausente']} contra "
        f"{evidencia['arestas_existentes']} → {'satisfeita' if evidencia['regra_satisfeita'] else 'não satisfeita'}",
        f"- leitura: {texto_leitura}",
        f"- ameaça remanescente: {evidencia['ameaca_remanescente']}",
        "",
        "## Consistência temporal (descritiva)",
        f"- {temporal['criterio']}; {temporal['papel']}",
    ]
    for rotulo, bloco in (("arestas do grafo", arestas), ("pares bilaterais", bilaterais)):
        linhas.append(
            f"- {rotulo}: relações dirigidas = {bloco['relacoes_dirigidas']}; violações = {bloco['violacoes']} "
            f"(em {bloco['pares_com_violacao']} par(es)); ordem correta = {bloco['ordem_correta']}; "
            f"anos iguais = {bloco['anos_iguais']}; sem ano = {bloco['sem_ano']}"
        )
    return "\n".join(linhas) + "\n"


_ROTULO_ENQUADRAMENTO = {
    "a": "(a) estrutura temática",
    "d": "(d) circularidade",
    "e": "(e) proximidade editorial",
    "nenhum": "nenhum: incompatível com (a) e com (e)",
    ESTADO_INDETERMINADO: "indeterminado",
}
_ROTULO_CONJUNCAO = {
    "sustentado": "(a) sustentado nos dois controles",
    "nao_sustentado": "(a) não sustentado",
    ESTADO_INDETERMINADO: "indeterminado quanto a (a)",
}


def secoes_h12(leitura: Mapping[str, Any], mascarada: Mapping[str, Any], estratificado: Mapping[str, Any]) -> str:
    """Seção de H1.2 do relatório: critério original rotulado como já observado, rivais (d) e (e) e a conjunção."""
    original = leitura["criterio_original"]
    rival_d, rival_e = leitura["rival_d_circularidade"], leitura["rival_e_proximidade_editorial"]
    linhas = ["## H1.2 — leitura por rival (desvio de 2026-11-29)", f"- {leitura['estatuto']}", f"- {leitura['nota']}", ""]

    linhas.append("### Critério original — já observado (O6)")
    linhas.append(f"- rótulo: {original['rotulo']}")
    if original["estado"] == ESTADO_OK:
        linhas.append(
            f"- ARI_obs = {_n(original['ari_obs'])}; P97,5 do nulo simples = {_n(original['p97_5'])}; "
            f"ARI_obs > P97,5: {_n(original['ari_obs_acima_de_p97_5'])}"
        )
    else:
        linhas.append(f"- não calculado: {original['motivo']}")

    mascara = mascarada["mascara"]
    linhas += ["", "### Rival (d): circularidade — vetorização mascarada",
               f"- máscara {mascara['versao']} (sha256 {mascara['sha256']})"]
    if "aplicacao" in mascarada:
        contagens = mascarada["aplicacao"]["contagens"]
        linhas.append(
            f"- documentos com remoção = {contagens['documentos_com_remocao']}; janelas removidas = "
            f"{contagens['janelas_removidas']}; âncoras associadas removidas = {contagens['ancoras_removidas']}; "
            "mesmo U_cmp e mesma partição de comunidades da análise sem máscara"
        )
    if mascarada["estado"] == ESTADO_OK:
        resumo = mascarada["nulo"]["resumo"]
        linhas.append(f"- ARI_masc = {_n(resumo['ari']['observado'])}; nulo mascarado (ARI): {_percentis(resumo['ari'])}")
        linhas.append(
            f"- NMI_masc = {_n(resumo['nmi_aritmetico']['observado'])}; nulo mascarado (NMI): "
            f"{_percentis(resumo['nmi_aritmetico'])}"
        )
    else:
        linhas.append(f"- comparação mascarada não produzida ({mascarada['estado']}): {mascarada['motivo']}")
    linhas.append(f"- enquadramento: {_ROTULO_ENQUADRAMENTO[rival_d['enquadramento']]}")

    linhas += ["", "### Rival (e): proximidade editorial — nulo estratificado por tipo × década"]
    if "estratos" in estratificado:
        linhas.append(
            f"- estratos = {len(estratificado['estratos'])}; frac_estratos_permutaveis = "
            f"{_n(estratificado['frac_estratos_permutaveis'])} (indeterminado abaixo de {_n(estratificado['limiar_frac'])})"
        )
    if estratificado["estado"] == ESTADO_OK:
        resumo = estratificado["resumo"]
        linhas.append(f"- ARI_obs = {_n(resumo['ari']['observado'])}; nulo estratificado (ARI): {_percentis(resumo['ari'])}")
        linhas.append(
            f"- NMI_obs = {_n(resumo['nmi_aritmetico']['observado'])}; nulo estratificado (NMI): "
            f"{_percentis(resumo['nmi_aritmetico'])}"
        )
    else:
        linhas.append(f"- nulo estratificado não produzido ({estratificado['estado']}): {estratificado['motivo']}")
    linhas.append(f"- enquadramento: {_ROTULO_ENQUADRAMENTO[rival_e['enquadramento']]}")

    conjuncao = leitura["conjuncao_rival_a"]
    linhas += ["", "### Conjunção para o rival (a)",
               f"- (a) só é sustentado se {conjuncao['regra']}",
               f"- resultado: {_ROTULO_CONJUNCAO[conjuncao['resultado']]}",
               "- os enquadramentos em (d) e em (e) não se excluem e são reportados os dois"]
    return "\n".join(linhas) + "\n"
