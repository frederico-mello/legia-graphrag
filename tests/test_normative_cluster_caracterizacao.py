"""Tarefa 3.7: caracterização e casos rastreáveis sobre dados sintéticos.

O ensaio de ponta a ponta usa normas e arestas inventadas (3 cadeias de 12 normas). Os valores de ARI e
NMI são só do sintético e não são resultado empírico. Os testes de ordem, de campos indisponíveis e de
separação entre hipótese e conferência não dependem desses valores.
"""

from __future__ import annotations

import unittest
import warnings

from sklearn.exceptions import ConvergenceWarning

from src.normative_cluster.agrupamento import ResultadoSelecaoK, avaliar_viabilidade, selecionar_k
from src.normative_cluster.caracterizacao import (
    CONFERENCIA_PENDENTE,
    EVIDENCIA_INDISPONIVEL,
    INDISPONIVEL,
    STATUS_HIPOTESE,
    caracterizar,
    estado_resultado_principal,
    renderizar_relatorio,
    termos_principais,
)
from src.normative_cluster.comparacao import comparar_particoes
from src.normative_cluster.comunidades import detectar_comunidades
from src.normative_cluster.grafo import construir_grafo_induzido
from src.normative_cluster.vetorizacao import vetorizar

TEMAS = (
    "ensino graduacao curso disciplina docente aula",
    "dotacao orcamento recurso financeiro despesa verba",
    "servidor carreira vencimento aposentadoria cargo progressao",
)


def cenario_sintetico():
    """Três cadeias de 12 normas, cada uma com vocabulário próprio. Totalmente inventado."""
    normas, registros, universo = [], [], []
    for grupo in range(3):
        ids = [f"{grupo + 1}{i:03d}" for i in range(12)]
        for i, nid in enumerate(ids):
            normas.append({"id_norma": nid, "full_text": f"{TEMAS[grupo]} regra {i} item {i * grupo}", "ementa": "e", "chunks": []})
            universo.append(nid)
        for origem, destino in zip(ids, ids[1:]):
            registros.append({"id_origem": origem, "id_destino": destino, "tipo": "REVOGA", "decisao_de_uso": "entra_no_grafo_induzido"})
    return normas, registros, universo


def pipeline(anos=None):
    normas, registros, universo = cenario_sintetico()
    v = vetorizar(normas)
    grafo = construir_grafo_induzido([u for u in universo if u in v.ids], registros)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        sel = selecionar_k(list(v.ids), v.matriz, arestas_elegiveis=grafo.contagens["arestas_simples"])
    com = detectar_comunidades(grafo, k_efetivo=sel.k_escolhido, k_maximo_testado=min(10, len(grafo.u_cmp) - 1))
    cmp = comparar_particoes({i: sel.rotulos_textuais[i] for i in com.particao}, com.particao)
    via = avaliar_viabilidade(len(grafo.u_cmp), grafo.contagens["arestas_simples"])
    caso = caracterizar(
        u_corpus=len(universo), u_cmp=len(grafo.u_cmp), arestas_elegiveis=grafo.contagens["arestas_simples"],
        viabilidade=via, selecao_k=sel, comunidades=com, comparacao=cmp, vetorizacao=v,
        registros_grafo=grafo.registros, anos=anos or {},
    )
    return caso, grafo, v, sel, com, cmp


class EnsaioSinteticoTest(unittest.TestCase):
    def test_ponta_a_ponta_produz_relatorio_com_todas_as_normas_e_estado_ok(self):
        caso, grafo, _, _, _, cmp = pipeline()
        self.assertEqual(caso["universo"]["u_cmp"], 36)
        self.assertEqual(caso["universo"]["arestas_elegiveis"], 33)
        self.assertEqual(caso["universo"]["cobertura_percentual"], 100.0)
        self.assertEqual(caso["estado_principal"]["estado"], "ok")
        self.assertEqual(len(caso["casos"]), 36)
        self.assertTrue(all(isinstance(c["termos"], list) and c["termos"] for c in caso["casos"]))
        self.assertEqual(caso["metricas"]["ari"], cmp.ari)

    def test_relatorio_e_deterministico(self):
        primeiro = renderizar_relatorio(pipeline()[0])
        segundo = renderizar_relatorio(pipeline()[0])
        self.assertEqual(primeiro, segundo)


class OrdemDoRelatorioTest(unittest.TestCase):
    def test_causa_de_granularidade_vem_antes_de_qualquer_metrica(self):
        texto = renderizar_relatorio(pipeline()[0])
        posicao_causa = texto.index("## Causa de granularidade")
        posicao_metricas = texto.index("## Métricas")
        self.assertLess(posicao_causa, posicao_metricas)
        self.assertLess(posicao_causa, texto.index("ARI ="))

    def test_causa_e_declarada_quando_comunidades_excedem_o_k_maximo(self):
        caso, grafo, v, sel, com, cmp = pipeline()
        acima = detectar_comunidades(grafo, k_efetivo=sel.k_escolhido, k_maximo_testado=2)
        caso_acima = caracterizar(
            u_corpus=36, u_cmp=36, arestas_elegiveis=33, viabilidade=avaliar_viabilidade(36, 33),
            selecao_k=sel, comunidades=acima, comparacao=cmp, vetorizacao=v, registros_grafo=grafo.registros, anos={},
        )
        texto = renderizar_relatorio(caso_acima)
        self.assertIn("maior que o k máximo testado (2)", texto)
        self.assertLess(texto.index("maior que o k máximo testado"), texto.index("## Métricas"))


class ResultadoBaixoTest(unittest.TestCase):
    def test_ari_negativo_e_nmi_zero_aparecem_com_valor_e_nao_somem(self):
        # Exemplo cruzado de regras.md §7 (ARI = -0,5 e NMI = 0), usado como resultado baixo.
        cruzado = comparar_particoes({"a": 0, "b": 0, "c": 1, "d": 1}, {"a": 0, "b": 1, "c": 0, "d": 1})
        self.assertAlmostEqual(cruzado.ari, -0.5)
        self.assertAlmostEqual(cruzado.nmi_aritmetico, 0.0)
        caso, grafo, v, sel, com, _ = pipeline()
        caso_baixo = caracterizar(
            u_corpus=36, u_cmp=36, arestas_elegiveis=33, viabilidade=avaliar_viabilidade(36, 33),
            selecao_k=sel, comunidades=com, comparacao=cruzado, vetorizacao=v, registros_grafo=grafo.registros, anos={},
        )
        texto = renderizar_relatorio(caso_baixo)
        self.assertIn("ARI = -0.5000; NMI aritmético = 0.0000", texto)
        self.assertEqual(caso_baixo["estado_principal"]["estado"], "ok")


class CamposIndisponiveisTest(unittest.TestCase):
    def test_ano_ausente_nao_e_inventado(self):
        caso, *_ = pipeline(anos={"1001": 1968})
        por_id = {c["id_norma"]: c for c in caso["casos"]}
        self.assertEqual(por_id["1001"]["ano"], 1968)
        self.assertEqual(por_id["1002"]["ano"], INDISPONIVEL)
        linha = [l for l in renderizar_relatorio(caso).splitlines() if l.startswith("- 1002 ")][0]
        campo_ano = next(c.strip() for c in linha.split("|") if c.strip().startswith("ano "))
        self.assertEqual(campo_ano, "ano indisponível")  # o campo não traz nenhum ano inventado

    def test_sem_vetorizacao_os_termos_ficam_indisponiveis(self):
        _, grafo, _, sel, com, cmp = pipeline()
        caso = caracterizar(
            u_corpus=36, u_cmp=36, arestas_elegiveis=33, viabilidade=avaliar_viabilidade(36, 33),
            selecao_k=sel, comunidades=com, comparacao=cmp, vetorizacao=None, registros_grafo=grafo.registros, anos={},
        )
        self.assertTrue(all(c["termos"] == INDISPONIVEL for c in caso["casos"]))

    def test_evidencia_ausente_aparece_como_indisponivel(self):
        caso, *_ = pipeline()
        vinculos = [v for c in caso["casos"] for v in c["vinculos"]]
        self.assertTrue(vinculos)
        self.assertTrue(all(v["evidencia"] == EVIDENCIA_INDISPONIVEL for v in vinculos))

    def test_termos_principais_ordenam_por_peso_e_ignoram_norma_fora_da_matriz(self):
        _, _, v, *_ = pipeline()
        termos = termos_principais(v, v.ids[0])
        self.assertEqual(len(termos), 5)
        self.assertIsNone(termos_principais(v, "nao_existe"))


class TermosPrincipaisTest(unittest.TestCase):
    def test_termos_sao_os_cinco_de_maior_peso_em_ordem_decrescente(self):
        v = vetorizar([
            {"id_norma": "1", "full_text": "ensino ensino ensino pesquisa extensao campus", "ementa": "e", "chunks": []},
            {"id_norma": "2", "full_text": "dotacao orcamento", "ementa": "e", "chunks": []},
        ])
        linha = v.matriz.getrow(v.ids.index("1"))
        pesos = {v.vocabulario[i]: float(w) for i, w in zip(linha.indices, linha.data)}
        termos = termos_principais(v, "1")
        self.assertEqual(len(termos), 5)
        self.assertEqual([pesos[t] for t in termos], sorted(pesos.values(), reverse=True)[:5])
        self.assertEqual(termos[0], max(pesos, key=pesos.get))


class HipoteseVersusConferenciaTest(unittest.TestCase):
    def test_cada_vinculo_e_hipotese_automatica_com_conferencia_pendente(self):
        caso, *_ = pipeline()
        vinculos = [v for c in caso["casos"] for v in c["vinculos"]]
        self.assertTrue(all(v["status"] == STATUS_HIPOTESE for v in vinculos))
        self.assertTrue(all(v["conferencia_humana"] == CONFERENCIA_PENDENTE for v in vinculos))

    def test_relatorio_nao_declara_confirmacao_humana(self):
        self.assertNotIn("confirmad", renderizar_relatorio(pipeline()[0]).lower())


class EstadoPrincipalTest(unittest.TestCase):
    def test_qualquer_etapa_inconclusiva_torna_o_principal_inconclusivo(self):
        via_ok = avaliar_viabilidade(36, 33)
        via_no = avaliar_viabilidade(10, 33)
        _, _, v, sel, com, cmp = pipeline()
        self.assertEqual(estado_resultado_principal(via_ok, sel, com, cmp)[0], "ok")
        self.assertEqual(estado_resultado_principal(via_no, sel, com, cmp)[0], "inconclusivo")
        inconclusivo_k = ResultadoSelecaoK("inconclusivo", "nenhum candidato", None, {}, (), None)
        self.assertEqual(estado_resultado_principal(via_ok, inconclusivo_k, com, cmp)[0], "inconclusivo")
        self.assertEqual(estado_resultado_principal(via_ok, sel, None, cmp)[0], "inconclusivo")
        self.assertEqual(estado_resultado_principal(via_ok, sel, com, None)[0], "inconclusivo")

    def test_metrica_nao_produzida_aparece_com_motivo_e_nao_como_zero(self):
        _, grafo, v, sel, com, _ = pipeline()
        cmp_degenerada = comparar_particoes({i: 0 for i in com.particao}, com.particao)
        caso = caracterizar(
            u_corpus=36, u_cmp=36, arestas_elegiveis=33, viabilidade=avaliar_viabilidade(36, 33),
            selecao_k=sel, comunidades=com, comparacao=cmp_degenerada, vetorizacao=v, registros_grafo=grafo.registros, anos={},
        )
        self.assertIsNone(caso["metricas"]["ari"])
        self.assertIn("uma única classe", caso["metricas"]["motivo_nao_produzida"])
        self.assertEqual(caso["estado_principal"]["estado"], "inconclusivo")



class MetricasSoComEstadoOkTest(unittest.TestCase):
    """B1 (regras.md §7, :45 e :160): ARI e NMI só saem com o resultado principal ok, em cada via."""

    def setUp(self):
        self.caso, self.grafo, self.v, self.sel, self.com, self.cmp = pipeline()

    def _caracterizar(self, **trocas):
        campos = dict(
            u_corpus=36, u_cmp=36, arestas_elegiveis=33, viabilidade=avaliar_viabilidade(36, 33),
            selecao_k=self.sel, comunidades=self.com, comparacao=self.cmp, vetorizacao=self.v,
            registros_grafo=self.grafo.registros, anos={},
        )
        campos.update(trocas)
        return caracterizar(**campos)

    def _assert_sem_metricas(self, caso, trecho_do_motivo):
        self.assertEqual(caso["estado_principal"]["estado"], "inconclusivo")
        self.assertIsNone(caso["metricas"]["ari"])
        self.assertIsNone(caso["metricas"]["nmi_aritmetico"])
        self.assertIn(trecho_do_motivo, caso["metricas"]["motivo_nao_produzida"])
        self.assertEqual(caso["metricas"]["motivo_nao_produzida"], caso["estado_principal"]["motivo"])
        texto = renderizar_relatorio(caso)
        self.assertIn("ARI = indisponível", texto)
        self.assertNotRegex(texto, r"ARI = -?\d")

    def test_todas_as_etapas_ok_produzem_ari_e_nmi(self):
        caso = self._caracterizar()
        self.assertEqual(caso["estado_principal"]["estado"], "ok")
        self.assertEqual(caso["metricas"]["ari"], self.cmp.ari)
        self.assertEqual(caso["metricas"]["nmi_aritmetico"], self.cmp.nmi_aritmetico)
        self.assertIsNone(caso["metricas"]["motivo_nao_produzida"])

    def test_viabilidade_inconclusiva_nao_publica_ari_nem_nmi_mesmo_com_comparacao_ok(self):
        self.assertEqual(self.cmp.estado, "ok")
        caso = self._caracterizar(viabilidade=avaliar_viabilidade(10, 33))
        self._assert_sem_metricas(caso, "abaixo do mínimo")

    def test_selecao_de_k_inconclusiva_nao_publica_ari_nem_nmi(self):
        sem_candidato = ResultadoSelecaoK("inconclusivo", "nenhum candidato com silhouette aplicável", None, {}, (), None)
        caso = self._caracterizar(selecao_k=sem_candidato)
        self._assert_sem_metricas(caso, "nenhum candidato com silhouette aplicável")

    def test_comunidades_inconclusivas_nao_publicam_ari_nem_nmi(self):
        inconclusivas = detectar_comunidades(self.grafo, k_efetivo=1, k_maximo_testado=10)
        self.assertEqual(inconclusivas.estado, "inconclusivo")
        caso = self._caracterizar(comunidades=inconclusivas)
        self._assert_sem_metricas(caso, "k efetivo menor que 2")

    def test_comparacao_inconclusiva_nao_publica_ari_nem_nmi(self):
        degenerada = comparar_particoes({i: 0 for i in self.com.particao}, self.com.particao)
        caso = self._caracterizar(comparacao=degenerada)
        self._assert_sem_metricas(caso, "uma única classe")



class KEfetivoEvidenciaERelatorioTest(unittest.TestCase):
    def test_k_efetivo_e_o_do_candidato_escolhido_e_nao_o_k_pedido(self):
        # N2: o k pedido (3) virou 2 grupos no lado textual; o relatório declara 2.
        _, grafo, v, _, com, cmp = pipeline()
        candidatos = (
            {"k_pedido": 2, "k_efetivo": 2, "silhouette": 0.1, "falha": None},
            {"k_pedido": 3, "k_efetivo": 2, "silhouette": 0.9, "falha": None},
        )
        escolhido = ResultadoSelecaoK("ok", None, 3, {"a": 0, "b": 1}, candidatos, None)
        caso = caracterizar(
            u_corpus=36, u_cmp=36, arestas_elegiveis=33, viabilidade=avaliar_viabilidade(36, 33),
            selecao_k=escolhido, comunidades=com, comparacao=cmp, vetorizacao=v, registros_grafo=grafo.registros, anos={},
        )
        self.assertEqual(caso["granularidade"]["k_efetivo"], 2)
        self.assertIn("k efetivo = 2", renderizar_relatorio(caso))

    def test_evidencia_presente_chega_ao_caso_e_aparece_legivel_no_relatorio(self):
        _, grafo, v, sel, com, cmp = pipeline()
        evidencia = {"campo": "full_text", "trecho": "fica revogada pela Lei nº 2", "localizacao": "posição 12"}
        registros = [{"aresta": ["1000", "1001"], "tipo": "REVOGA", "evidencia": evidencia}]
        caso = caracterizar(
            u_corpus=36, u_cmp=36, arestas_elegiveis=33, viabilidade=avaliar_viabilidade(36, 33),
            selecao_k=sel, comunidades=com, comparacao=cmp, vetorizacao=v, registros_grafo=registros, anos={},
        )
        vinculo = next(vinc for c in caso["casos"] for vinc in c["vinculos"] if c["id_norma"] == "1000")
        self.assertEqual(vinculo["evidencia"], evidencia)
        texto = renderizar_relatorio(caso)
        self.assertIn("evidência: campo: full_text; localizacao: posição 12; trecho: fica revogada pela Lei nº 2", texto)
        self.assertNotIn("{'", texto)

    def test_relatorio_traz_coincidencia_com_componentes_e_grupos_junto_ao_nmi(self):
        # N4 (regras.md §7, :157 e :158): os valores vêm do próprio caso, sem número fixado à mão.
        caso, *_ = pipeline()
        texto = renderizar_relatorio(caso)
        g, m = caso["granularidade"], caso["metricas"]
        self.assertIsNotNone(g["coincidencia_com_componentes"])
        self.assertIsNotNone(g["coincidencia_trivial_por_construcao"])
        sim_nao = lambda valor: "sim" if valor else "não"
        self.assertIn(f"coincidência com componentes: {sim_nao(g['coincidencia_com_componentes'])}", texto)
        self.assertIn(f"trivial por construção (números de comunidades e de componentes não unitários iguais): "
                      f"{sim_nao(g['coincidencia_trivial_por_construcao'])}", texto)
        self.assertIsInstance(m["grupos_textual"], int)
        self.assertIn(f"(grupos: textual = {m['grupos_textual']}; comunidades = {m['grupos_comunidades']})", texto)

    def test_comunidades_inconclusivas_tornam_o_principal_inconclusivo_com_motivo(self):
        _, grafo, _, sel, _, cmp = pipeline()
        inconclusivas = detectar_comunidades(grafo, k_efetivo=1, k_maximo_testado=10)
        estado, motivo = estado_resultado_principal(avaliar_viabilidade(36, 33), sel, inconclusivas, cmp)
        self.assertEqual(estado, "inconclusivo")
        self.assertIn("k efetivo menor que 2", motivo)


if __name__ == "__main__":
    unittest.main()
