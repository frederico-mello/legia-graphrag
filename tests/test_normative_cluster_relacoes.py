"""Tarefa 2.2 (registros derivados e seis critérios), 2.3 (multiplas_referencias e "sem aresta") e 2.4 (alcance,
destino externo e órgão que não desambigua), em normas sintéticas no formato do retrato.

Os registros são produzidos por `derivar_registros` a partir de `auditar_normas`, como no fluxo real: a identidade vem
do cabeçalho do chunk 0, o índice é o da auditoria e o U_corpus é o da auditoria. Não há base, rede nem Neo4j.
"""

from __future__ import annotations

import unittest

from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.grafo import construir_grafo_induzido
from src.normative_cluster.lexico import carregar_lexico
from src.normative_cluster.tabela import ALCANCES
from src.normative_cluster.relacoes import (
    ALCANCE_PADRAO,
    SITUACAO_FORA_DO_CORPUS,
    SITUACAO_NO_CORPUS,
    USO_FORA_DO_GRAFO,
    USO_GRAFO,
    derivar_registros,
)

LEXICO = carregar_lexico()


def norma(i, cabecalho, corpo, ementa="ementa distinta"):
    return {"id_norma": i, "data": "2000-01-01", "ementa": ementa, "full_text": corpo,
            "chunks": [{"chunk_id": f"{i}-chunk-0000", "split": 0, "texto": cabecalho}]}


def derivar(normas, relacoes):
    aud = auditar_normas(normas)
    return aud, derivar_registros(normas, aud, relacoes, LEXICO)


def relacao(origem, destino, tipo="REVOGA", **extra):
    return {"id_origem": origem, "id_destino": destino, "tipo": tipo, **extra}


BASE = [
    norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000."),
    norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000. Texto sem operação."),
    norma("3", "LEI Nº 3/2000", "LEI Nº 3/2000. Fica revogada pela Lei 2/2000."),
]


class CriteriosDeElegibilidadeTest(unittest.TestCase):
    def test_aresta_com_evidencia_ativa_e_elegivel_com_par_e_campo_da_evidencia(self):
        _, regs = derivar(BASE, [relacao("1", "2")])
        r = regs[0]
        self.assertTrue(r["elegivel"])
        self.assertIsNone(r["motivo"])
        self.assertEqual(r["evidencia"]["par"], ["1", "2"])
        self.assertEqual((r["evidencia"]["campo"], r["evidencia"]["voz"]), ("full_text", "ativa"))
        self.assertEqual(r["evidencia"]["trecho"], BASE[0]["full_text"][r["evidencia"]["inicio"]:r["evidencia"]["fim"]])
        self.assertEqual(r["decisao_de_uso"], USO_GRAFO)

    def test_aresta_com_evidencia_passiva_e_buscada_no_texto_do_destino(self):
        # O texto da norma 3 diz "Fica revogada pela Lei 2/2000": a Lei 2 revoga a 3, então a aresta é 2 -> 3.
        _, regs = derivar(BASE, [relacao("2", "3")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["evidencia"]["voz"], "passiva")
        self.assertEqual(regs[0]["evidencia"]["norma_do_texto"], "3")
        self.assertEqual(regs[0]["evidencia"]["par"], ["2", "3"])

    def test_passiva_nao_sustenta_a_aresta_na_direcao_invertida(self):
        _, regs = derivar(BASE, [relacao("3", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("nenhuma janela produz o par", regs[0]["motivo"])

    def test_filtro_de_tipo_janela_de_outro_verbo_nao_sustenta_a_aresta(self):
        """B1 (review do lote 5): a evidência tem de ser do tipo da aresta (critério 4). 'Revoga a Lei 2/2000.' não
        sustenta ALTERA, e 'Altera a Lei 2/2000.' não sustenta REVOGA. O controle com o verbo certo é elegível."""
        normas = BASE + [norma("4", "LEI Nº 4/2000", "LEI Nº 4/2000. Altera a Lei 2/2000.")]
        _, regs = derivar(
            normas,
            [relacao("1", "2", tipo="ALTERA"), relacao("4", "2", tipo="REVOGA"), relacao("4", "2", tipo="ALTERA")],
        )
        for r in regs[:2]:
            with self.subTest(origem=r["id_origem"], tipo=r["tipo"]):
                self.assertFalse(r["elegivel"])
                self.assertIn("nenhuma janela produz o par", r["motivo"])
        self.assertTrue(regs[2]["elegivel"])
        self.assertEqual(regs[2]["evidencia"]["tipo_sugerido"], "ALTERA")

    def test_aresta_sem_evidencia_textual_fica_fora_mesmo_com_tipo_e_destino_resolvidos(self):
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Texto sem operação alguma."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("evidência textual não recuperável", regs[0]["motivo"])
        self.assertIsNone(regs[0]["evidencia"])

    def test_tipos_fora_do_marco_nao_entram_com_motivo_de_tipo(self):
        for tipo in ("REGULAMENTA", "SUPERSEEDS", "RELATED_TO", "APLICA_A", "MENCIONA"):
            with self.subTest(tipo=tipo):
                _, regs = derivar(BASE, [relacao("1", "2", tipo=tipo)])
                self.assertFalse(regs[0]["elegivel"])
                self.assertIn("tipo fora do marco", regs[0]["motivo"])

    def test_norma_tema_lexica_ou_alvo_que_nao_e_norma_nao_entra(self):
        _, regs = derivar(BASE, [relacao("1", "tema:tributacao"), relacao("1", "2", rotulo_destino="Tema")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("extremo não é Norma", regs[0]["motivo"])
        self.assertFalse(regs[1]["elegivel"])
        self.assertIn("alvo com rótulo Tema", regs[1]["motivo"])

    def test_autorrelacao_e_auditada_e_excluida_com_motivo(self):
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 1/2000.")]
        _, regs = derivar(normas, [relacao("1", "1")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("autorrelação", regs[0]["motivo"])
        self.assertEqual(regs[0]["decisao_de_uso"], "excluida")

    def test_extremo_com_prefixo_de_nao_norma_nao_entra(self):
        normas = BASE + [norma("not-7", "LEI Nº 7/2000", "LEI Nº 7/2000.")]
        _, regs = derivar(normas, [relacao("not-7", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("prefixo", regs[0]["motivo"])

    def test_identificador_nao_canonico_e_registrado_como_nao_elegivel(self):
        normas = BASE + [norma("5/2010", "LEI Nº 5/2010", "LEI Nº 5/2010. Revoga a Lei 2/2000.")]
        _, regs = derivar(normas, [relacao("5/2010", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("identificador não canônico: 5/2010", regs[0]["motivo"])


class DestinoResolvidoETrianguloDoGrafoTest(unittest.TestCase):
    def test_destino_resolvido_fora_de_u_corpus_e_elegivel_mas_fica_fora_do_grafo_e_do_limiar(self):
        normas = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 5/2000."),
            # Identidade completa e única, mas texto igual à ementa (D13): fora de U_corpus, dentro do índice.
            norma("5", "LEI Nº 5/2000", "LEI Nº 5/2000 texto da ementa", ementa="LEI Nº 5/2000 texto da ementa"),
        ]
        aud, regs = derivar(normas, [relacao("1", "5")])
        r = regs[0]
        self.assertTrue(r["elegivel"])
        self.assertEqual(r["situacao_destino"], SITUACAO_FORA_DO_CORPUS)
        self.assertEqual(r["situacao_origem"], SITUACAO_NO_CORPUS)
        self.assertIn("fora de U_corpus", r["motivo_fora_do_grafo"])
        self.assertEqual(r["decisao_de_uso"], USO_FORA_DO_GRAFO)
        grafo = construir_grafo_induzido(aud.u_corpus, regs)
        self.assertEqual(grafo.contagens["arestas_simples"], 0)
        self.assertEqual(grafo.contagens["extremo_fora_de_u_corpus"], 1)

    def test_limiar_conta_so_arestas_elegiveis_com_as_duas_extremidades_em_u_corpus(self):
        normas = BASE + [norma("4", "LEI Nº 4/2000", "LEI Nº 4/2000. Revoga a Lei 2/2000.")]
        aud, regs = derivar(normas, [relacao("1", "2"), relacao("4", "2"), relacao("1", "1")])
        grafo = construir_grafo_induzido(aud.u_corpus, regs)
        # (1,2) e (2,4) são pares distintos; a autorrelação não entra na contagem.
        self.assertEqual(grafo.contagens["arestas_simples"], 2)
        self.assertEqual(grafo.contagens["autorrelacoes_excluidas"], 1)

    def test_destino_com_identidade_incompleta_e_nao_resolvido_e_nao_elegivel_e_sem_marca_de_fora_do_corpus(self):
        normas = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 7/2000."),
            # Cabeçalho sem ano: identidade incompleta, fora do índice (regras.md, seção 4).
            norma("7", "LEI Nº 7", "LEI Nº 7. Texto sem ano no cabeçalho."),
        ]
        _, regs = derivar(normas, [relacao("1", "7")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("identidade incompleta", regs[0]["motivo"])
        self.assertIsNone(regs[0]["motivo_fora_do_grafo"])


class ColisaoOrgaoEMultiplasReferenciasTest(unittest.TestCase):
    def test_colisao_de_chave_nao_gera_aresta_e_o_motivo_e_registrado(self):
        normas = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000."),
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000."),
            norma("22", "LEI Nº 2/2000", "LEI Nº 2/2000 outro texto."),
        ]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("destino não resolvido de modo único: colisão de chave", regs[0]["motivo"])

    def test_voz_passiva_com_referencia_em_colisao_nao_gera_aresta_mesmo_com_destino_unico(self):
        """B2 (review do lote 5): em voz passiva o destino é a norma do texto, e ela resolve, então o pré-check passa.
        A referência 'Lei 2/2000' está em colisão e a origem é um dos nós colididos. A guarda da tabela é a que recusa;
        sem ela, a aresta sairia com a primeira identidade do índice."""
        normas = [
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000 texto."),
            norma("22", "LEI Nº 2/2000", "LEI Nº 2/2000 outro texto."),
            norma("3", "LEI Nº 3/2000", "LEI Nº 3/2000. Fica revogada pela Lei 2/2000."),
        ]
        _, regs = derivar(normas, [relacao("2", "3")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIsNone(regs[0]["evidencia"])
        self.assertIn("referência colisao", regs[0]["motivo"])

    def test_orgao_unesp_nao_desambigua_a_colisao_nem_a_chave(self):
        normas = [
            norma("1", "RESOLUÇÃO UNESP Nº 1/1990", "RESOLUÇÃO UNESP Nº 1/1990 texto."),
            norma("2", "RESOLUÇÃO Nº 1/1990", "RESOLUÇÃO Nº 1/1990 texto."),
            norma("3", "LEI Nº 3/2000", "LEI Nº 3/2000. Revoga a Resolução UNESP 1/1990."),
        ]
        aud, regs = derivar(normas, [relacao("3", "1"), relacao("3", "2")])
        self.assertEqual(aud.indice[("resolucao", "1", 1990)], ("1", "2"))
        for r in regs:
            self.assertFalse(r["elegivel"])
            self.assertIn("colisão de chave", r["motivo"])
        self.assertEqual(aud.registros[0]["orgao_token"], "unesp")

    def test_orgao_nao_entra_na_chave_quando_nao_ha_colisao(self):
        normas = [
            norma("1", "RESOLUÇÃO UNESP Nº 1/1990", "RESOLUÇÃO UNESP Nº 1/1990 texto."),
            norma("3", "LEI Nº 3/2000", "LEI Nº 3/2000. Revoga a Resolução 1/1990."),
        ]
        _, regs = derivar(normas, [relacao("3", "1")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["evidencia"]["par"], ["3", "1"])

    def test_sem_aresta_quando_a_janela_tem_duas_referencias_distintas(self):
        normas = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2 e a Lei 2/2000."),
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000 texto."),
        ]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("multiplas_referencias", regs[0]["motivo"])


class AlcanceEDestinoExternoTest(unittest.TestCase):
    def test_alcance_padrao_e_nao_determinado_e_nunca_integral_sem_regra(self):
        normas = BASE + [norma("6", "LEI Nº 6/2000", "LEI Nº 6/2000. Revoga o art. 5 da Lei 2/2000.")]
        _, regs = derivar(normas, [relacao("6", "2"), relacao("1", "2")])
        for r in regs:
            self.assertIn("alcance", r)
            self.assertIn(r["alcance"], ALCANCES)
            self.assertEqual(r["alcance"], ALCANCE_PADRAO)
            self.assertNotEqual(r["alcance"], "integral")

    def test_registro_sem_campo_alcance_seria_recusado_pelo_teste_de_oraculo(self):
        _, regs = derivar(BASE, [relacao("1", "2")])
        self.assertIn("alcance", regs[0])

    def test_destino_externo_com_referencia_fora_do_corpus_fica_marcado_e_sem_aresta(self):
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 9/1999."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIn("referencia_nao_resolvida", regs[0]["motivo"])
        self.assertIn("referência fora_do_corpus", regs[0]["motivo"])

    def test_revogacao_de_dispositivo_nao_vira_revogacao_integral(self):
        # "art." tem ponto, que é delimitador geral (regras.md, seção 3): usa-se "artigo" para manter a sentença.
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga o artigo 5 da Lei 2/2000."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["alcance"], "dispositivo_especifico")
        self.assertEqual(regs[0]["evidencia"]["alcance"], "dispositivo_especifico")

    def test_art_com_ponto_nao_ganha_par_nem_alcance_pelo_caminho_da_janela(self):
        """Pedido do coordenador (lote 5): 'art.' corta a janela; a aresta não é elegível e o alcance fica padrão."""
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga o art. 5º da Lei 2/2000."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertIsNone(regs[0]["evidencia"])
        self.assertEqual(regs[0]["alcance"], "nao_determinado")

    def test_autorreferencia_na_voz_passiva_chega_ao_registro_como_dispositivo_especifico(self):
        """M1 (lote 5): o texto da Lei 1 diz que o artigo 5 'desta Lei' fica revogado pela Lei 2. A aresta é 2 -> 1,
        a janela é passiva e o alcance registrado é dispositivo_especifico, sem afirmar integral."""
        normas = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. O artigo 5 desta Lei fica revogado pela Lei 2/2000."),
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000."),
        ]
        _, regs = derivar(normas, [relacao("2", "1")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual((regs[0]["evidencia"]["voz"], regs[0]["alcance"]), ("passiva", "dispositivo_especifico"))

    def test_limitacao_m2_termo_de_outra_norma_no_texto_nao_afirma_integral(self):
        """M2 (lote 5): o registro sai com dispositivo_especifico, a limitação declarada, e nunca com integral."""
        normas = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Com base no artigo 5 da Constituição, revoga a Lei 2/2000."),
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000."),
        ]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["alcance"], "dispositivo_especifico")
        self.assertNotEqual(regs[0]["alcance"], "integral")

    def test_relacao_sem_dispositivo_e_nao_determinado_e_nunca_integral(self):
        _, regs = derivar(BASE, [relacao("1", "2")])
        self.assertEqual(regs[0]["alcance"], "nao_determinado")

    def test_abreviatura_art_ponto_quebra_a_sentenca_e_nao_sustenta_a_aresta(self):
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga o art. 5 da Lei 2/2000."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])


class EvidenciaPorCampoGTest(unittest.TestCase):
    def test_sem_full_text_a_evidencia_vem_do_chunk_que_contem_a_sentenca_inteira(self):
        normas = [
            {"id_norma": "1", "data": None, "ementa": "e", "full_text": None, "chunks": [
                {"chunk_id": "1-chunk-0000", "split": 0, "texto": "LEI Nº 1/2000"},
                {"chunk_id": "1-chunk-0001", "split": 1, "texto": "Revoga a Lei 2/2000."}]},
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000."),
        ]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["evidencia"]["campo"], "chunk:1-chunk-0001")

    def test_chunks_nao_se_concatenam_e_a_referencia_partida_entre_eles_nao_e_evidencia(self):
        normas = [
            {"id_norma": "1", "data": None, "ementa": "e", "full_text": None, "chunks": [
                {"chunk_id": "1-chunk-0000", "split": 0, "texto": "LEI Nº 1/2000"},
                {"chunk_id": "1-chunk-0001", "split": 1, "texto": "Revoga a Lei"},
                {"chunk_id": "1-chunk-0002", "split": 2, "texto": "2/2000."}]},
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000."),
        ]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])

    def test_ementa_nunca_e_fonte_de_evidencia(self):
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Texto sem operação.", ementa="Revoga a Lei 2/2000."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])


if __name__ == "__main__":
    unittest.main()
