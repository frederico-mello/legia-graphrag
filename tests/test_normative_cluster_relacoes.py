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
from src.normative_cluster.tabela import ALCANCES, MOTIVO_AUTORRELACAO, MOTIVO_REFERENCIA_NAO_RESOLVIDA
from src.normative_cluster.relacoes import (
    ALCANCE_PADRAO,
    DECISAO_ENTRA,
    DECISAO_FORA,
    DECISAO_NAO_ELEGIVEL,
    MOTIVO_DESTINO,
    MOTIVO_DESTINO_FORA,
    MOTIVO_EXTREMO,
    MOTIVO_SEM_EVIDENCIA,
    MOTIVO_TIPO,
    derivar_registros,
    normalizar_direcao_relacoes,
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
        self.assertNotIn("motivo", r)
        self.assertEqual(r["evidencia"]["janelas"][0]["par"], ["1", "2"])
        self.assertEqual((r["evidencia"]["campo"], r["evidencia"]["janelas"][0]["voz"]), ("full_text", "ativa"))
        self.assertEqual(r["evidencia"]["trecho"], BASE[0]["full_text"][r["evidencia"]["inicio"]:r["evidencia"]["fim"]])
        self.assertEqual(r["decisao_de_uso"], DECISAO_ENTRA)

    def test_aresta_com_evidencia_passiva_e_buscada_no_texto_do_destino(self):
        # O texto da norma 3 diz "Fica revogada pela Lei 2/2000": a Lei 2 revoga a 3, então a aresta é 2 -> 3.
        _, regs = derivar(BASE, [relacao("2", "3")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["evidencia"]["janelas"][0]["voz"], "passiva")
        self.assertEqual(regs[0]["evidencia"]["norma_do_texto"], "3")
        self.assertEqual(regs[0]["evidencia"]["janelas"][0]["par"], ["2", "3"])

    def test_passiva_nao_sustenta_a_aresta_na_direcao_invertida(self):
        _, regs = derivar(BASE, [relacao("3", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertEqual(regs[0]["motivo"], MOTIVO_SEM_EVIDENCIA)

    def test_normalizacao_inverte_anotacao_passiva_e_mantem_direcao_com_evidencia_direta(self):
        aud = auditar_normas(BASE)
        normalizadas, contagens = normalizar_direcao_relacoes(BASE, aud, [relacao("3", "2")], LEXICO)
        self.assertEqual(contagens["invertidas"], 1)
        self.assertEqual((normalizadas[0]["id_origem"], normalizadas[0]["id_destino"]), ("2", "3"))
        regs = derivar_registros(BASE, aud, normalizadas, LEXICO)
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["decisao_de_uso"], DECISAO_ENTRA)
        self.assertEqual(regs[0]["evidencia"]["janelas"][0]["par"], ["2", "3"])

        normalizadas, contagens = normalizar_direcao_relacoes(BASE, aud, [relacao("1", "2")], LEXICO)
        self.assertEqual(contagens["mantidas_com_evidencia_direta"], 1)
        self.assertEqual((normalizadas[0]["id_origem"], normalizadas[0]["id_destino"]), ("1", "2"))

    def test_normalizacao_preserva_direcao_crua_sem_evidencia(self):
        normas = BASE + [norma("4", "LEI Nº 4/2000", "LEI Nº 4/2000. Texto sem operação.")]
        aud = auditar_normas(normas)
        normalizadas, contagens = normalizar_direcao_relacoes(normas, aud, [relacao("1", "4")], LEXICO)
        self.assertEqual(contagens["sem_evidencia"], 1)
        self.assertEqual((normalizadas[0]["id_origem"], normalizadas[0]["id_destino"]), ("1", "4"))

    def test_normalizacao_ambigua_preserva_direcao_e_autorrelacao(self):
        normas = [
            BASE[0],
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000. Revoga a Lei 1/2000."),
        ]
        aud = auditar_normas(normas)
        cruas = [relacao("2", "1", propriedades={"weight": 2}), relacao("1", "1"),
                 relacao("1", "not-fixture"), relacao("1", "2", "CITA")]
        normalizadas, contagens = normalizar_direcao_relacoes(normas, aud, cruas, LEXICO)
        self.assertEqual(normalizadas, cruas)
        self.assertEqual(contagens, {
            "total": 4, "invertidas": 0, "mantidas_com_evidencia_direta": 0,
            "ambiguas": 1, "sem_evidencia": 1, "tipo_nao_elegivel": 1, "extremos_nao_candidatos": 1,
        })
        auto = derivar_registros(normas, aud, [normalizadas[1]], LEXICO)[0]
        self.assertEqual(auto["motivo"], MOTIVO_AUTORRELACAO)

    def test_normalizacao_idempotente_nas_relacoes(self):
        aud = auditar_normas(BASE)
        cruas = [relacao("3", "2", propriedades={"weight": 3})]
        primeira, contagens = normalizar_direcao_relacoes(BASE, aud, cruas, LEXICO)
        segunda, repeticao = normalizar_direcao_relacoes(BASE, aud, primeira, LEXICO)
        self.assertEqual(cruas[0]["id_origem"], "3")
        self.assertEqual(primeira, segunda)
        self.assertEqual(primeira[0]["propriedades"], cruas[0]["propriedades"])
        self.assertEqual(contagens["invertidas"], 1)
        self.assertEqual(repeticao["invertidas"], 0)
        self.assertEqual(repeticao["mantidas_com_evidencia_direta"], 1)

    def test_filtro_de_tipo_janela_de_outro_verbo_nao_sustenta_a_aresta(self):
        """B1 (review do lote 5): a evidência tem de ser do tipo da aresta (critério 4). 'Revoga a Lei 2/2000.' não
        sustenta ALTERA, e 'Altera a Lei 2/2000.' não sustenta REVOGA. O controle com o verbo certo é elegível."""
        normas = BASE + [norma("4", "LEI Nº 4/2000", "LEI Nº 4/2000. Altera a Lei 2/2000.")]
        _, regs = derivar(
            normas,
            [relacao("1", "2", tipo="ALTERA"), relacao("4", "2", tipo="REVOGA"), relacao("4", "2", tipo="ALTERA")],
        )
        por_chave = {(r["id_origem"], r["tipo"]): r for r in regs}
        for r in (por_chave[("1", "ALTERA")], por_chave[("4", "REVOGA")]):
            with self.subTest(origem=r["id_origem"], tipo=r["tipo"]):
                self.assertFalse(r["elegivel"])
                self.assertEqual(r["motivo"], MOTIVO_SEM_EVIDENCIA)
        self.assertTrue(por_chave[("4", "ALTERA")]["elegivel"])
        self.assertEqual(por_chave[("4", "ALTERA")]["evidencia"]["janelas"][0]["tipo_sugerido"], "ALTERA")

    def test_aresta_sem_evidencia_textual_fica_fora_mesmo_com_tipo_e_destino_resolvidos(self):
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Texto sem operação alguma."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertEqual(regs[0]["motivo"], MOTIVO_SEM_EVIDENCIA)
        self.assertIsNone(regs[0]["evidencia"])

    def test_tipos_fora_do_marco_nao_entram_com_motivo_de_tipo(self):
        for tipo in ("REGULAMENTA", "SUPERSEEDS", "RELATED_TO", "APLICA_A", "MENCIONA"):
            with self.subTest(tipo=tipo):
                _, regs = derivar(BASE, [relacao("1", "2", tipo=tipo)])
                self.assertFalse(regs[0]["elegivel"])
                self.assertEqual(regs[0]["motivo"], MOTIVO_TIPO)

    def test_norma_tema_lexica_ou_alvo_que_nao_e_norma_nao_entra(self):
        _, regs = derivar(BASE, [relacao("1", "tema:tributacao"), relacao("1", "2", rotulo_destino="Tema")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertEqual(regs[0]["motivo"], MOTIVO_EXTREMO)
        self.assertFalse(regs[1]["elegivel"])
        self.assertEqual(regs[1]["motivo"], MOTIVO_EXTREMO)

    def test_autorrelacao_e_auditada_e_excluida_com_motivo(self):
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 1/2000.")]
        _, regs = derivar(normas, [relacao("1", "1")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertEqual(regs[0]["motivo"], MOTIVO_AUTORRELACAO)
        self.assertEqual(regs[0]["decisao_de_uso"], DECISAO_NAO_ELEGIVEL)

    def test_extremo_com_prefixo_de_nao_norma_nao_entra(self):
        normas = BASE + [norma("not-7", "LEI Nº 7/2000", "LEI Nº 7/2000.")]
        _, regs = derivar(normas, [relacao("not-7", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertEqual(regs[0]["motivo"], MOTIVO_EXTREMO)

    def test_identificador_nao_canonico_e_registrado_como_nao_elegivel(self):
        normas = BASE + [norma("5/2010", "LEI Nº 5/2010", "LEI Nº 5/2010. Revoga a Lei 2/2000.")]
        _, regs = derivar(normas, [relacao("5/2010", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertEqual(regs[0]["motivo"], MOTIVO_EXTREMO)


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
        self.assertEqual(r["motivo"], MOTIVO_DESTINO_FORA)
        self.assertEqual(r["decisao_de_uso"], DECISAO_FORA)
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
        self.assertEqual(regs[0]["motivo"], MOTIVO_DESTINO)


class ColisaoOrgaoEMultiplasReferenciasTest(unittest.TestCase):
    def test_colisao_de_chave_nao_gera_aresta_e_o_motivo_e_registrado(self):
        normas = [
            norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga a Lei 2/2000."),
            norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000."),
            norma("22", "LEI Nº 2/2000", "LEI Nº 2/2000 outro texto."),
        ]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertEqual(regs[0]["motivo"], MOTIVO_DESTINO)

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
        self.assertEqual(regs[0]["evidencia"]["janelas"], [])
        self.assertEqual(regs[0]["motivo"], MOTIVO_REFERENCIA_NAO_RESOLVIDA)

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
            self.assertEqual(r["motivo"], MOTIVO_DESTINO)
        self.assertEqual(aud.registros[0]["orgao_token"], "unesp")

    def test_orgao_nao_entra_na_chave_quando_nao_ha_colisao(self):
        normas = [
            norma("1", "RESOLUÇÃO UNESP Nº 1/1990", "RESOLUÇÃO UNESP Nº 1/1990 texto."),
            norma("3", "LEI Nº 3/2000", "LEI Nº 3/2000. Revoga a Resolução 1/1990."),
        ]
        _, regs = derivar(normas, [relacao("3", "1")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["evidencia"]["janelas"][0]["par"], ["3", "1"])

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
        self.assertEqual(regs[0]["motivo"], MOTIVO_REFERENCIA_NAO_RESOLVIDA)
        self.assertEqual(regs[0]["linha_tabela"], "ativa | 1, não resolvida | origem (O)")

    def test_revogacao_de_dispositivo_nao_vira_revogacao_integral(self):
        # "art." tem ponto, que é delimitador geral (regras.md, seção 3): usa-se "artigo" para manter a sentença.
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga o artigo 5 da Lei 2/2000."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertTrue(regs[0]["elegivel"])
        self.assertEqual(regs[0]["alcance"], "dispositivo_especifico")
        self.assertNotIn("alcance", regs[0]["evidencia"])  # o alcance agregado fica só no registro (seção 10)

    def test_art_com_ponto_nao_ganha_par_nem_alcance_pelo_caminho_da_janela(self):
        """Pedido do coordenador (lote 5): 'art.' corta a janela; a aresta não é elegível e o alcance fica padrão."""
        normas = [norma("1", "LEI Nº 1/2000", "LEI Nº 1/2000. Revoga o art. 5º da Lei 2/2000."), norma("2", "LEI Nº 2/2000", "LEI Nº 2/2000.")]
        _, regs = derivar(normas, [relacao("1", "2")])
        self.assertFalse(regs[0]["elegivel"])
        self.assertEqual(regs[0]["evidencia"]["janelas"], [])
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
        self.assertEqual((regs[0]["evidencia"]["janelas"][0]["voz"], regs[0]["alcance"]), ("passiva", "dispositivo_especifico"))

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
