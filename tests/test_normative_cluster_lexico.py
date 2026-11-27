"""Tarefa 2.5 (parte [S]): léxico de busca congelado, casamento por forma e classificação de pares.

O oráculo da tabela de verbos é a seção 9 da **cópia congelada** da v1 (`congelado/regras_v1.md`), lida aqui: o teste
não depende do JSON que ele deveria confirmar, nem do documento vivo, que o Archive move. Pares e arestas são sintéticos (a montagem por janela de sentença é 2.2).
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path

from src.normative_cluster.congelamento import CAMINHO_REGRAS_V1
from src.normative_cluster.lexico import (
    ARQUIVO_LEXICO,
    LEXICO_SHA256,
    LexicoAlterado,
    LexicoInvalido,
    ParBusca,
    buscar_formas,
    carregar_lexico,
    classificar_capturas,
    ler_lexico,
)
from src.normative_cluster.texto import normalizar_texto

REGRAS = CAMINHO_REGRAS_V1


def tabela_de_regras_secao_9():
    """Linhas `| \\`lema\\` | \\`formas\\` | \\`tipo\\` |` de regras.md, seção 9, sem o cabeçalho."""
    tabela = {}
    for linha in REGRAS.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\| `[a-z]+` \| `[a-z]", linha) or linha.startswith("| `lema`"):
            continue
        celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
        tipo = celulas[2].strip("`")
        tabela[celulas[0].strip("`")] = (tuple(re.findall(r"`([^`]+)`", celulas[1])), None if tipo == "nulo" else tipo)
    return tabela


def lexico_de_teste(verbos):
    """Léxico em memória com a mesma estrutura do arquivo, para testar a busca sem depender do arquivo."""
    return ler_lexico(json.dumps({"versao": 1, "data": "2026-11-09", "verbos": verbos}).encode("utf-8"))


def verbo_com_voz(lema, formas, tipo):
    """Verbo de tipo não nulo com subdivisão por voz válida: ativa, particípio e reflexiva, nessa ordem."""
    return {"lema": lema, "formas": list(formas), "tipo_sugerido": tipo,
            "ativas": [formas[0]], "participios": [formas[1]], "reflexivas": [formas[2]]}


class CongelamentoDoLexicoTest(unittest.TestCase):
    def test_arquivo_versionado_bate_com_o_hash_congelado(self):
        digest = hashlib.sha256(ARQUIVO_LEXICO.read_bytes()).hexdigest()
        self.assertEqual(digest, LEXICO_SHA256)
        self.assertEqual(carregar_lexico().sha256, LEXICO_SHA256)

    def test_alteracao_do_arquivo_e_recusada_pelo_hash(self):
        original = ARQUIVO_LEXICO.read_bytes()
        alterado = original.replace(b'"revogou"', b'"revogou_x"', 1)
        self.assertNotEqual(alterado, original)
        with self.assertRaises(LexicoAlterado):
            ler_lexico(alterado, sha256_esperado=LEXICO_SHA256)
        with tempfile.TemporaryDirectory() as tmp:
            copia = Path(tmp) / "lexico_busca.json"
            copia.write_bytes(alterado)
            with self.assertRaises(LexicoAlterado):
                carregar_lexico(copia)


class ConteudoDoLexicoTest(unittest.TestCase):
    def test_cada_lema_da_tabela_tem_exatamente_as_formas_declaradas_e_o_mesmo_tipo(self):
        esperado = tabela_de_regras_secao_9()
        self.assertEqual(len(esperado), 8)
        lexico = carregar_lexico()
        obtido = {v.lema: (v.formas, v.tipo_sugerido) for v in lexico.verbos}
        self.assertEqual(obtido, esperado)

    def test_formas_sao_minusculas_e_sem_acentos(self):
        for verbo in carregar_lexico().verbos:
            for forma in verbo.formas:
                with self.subTest(forma=forma):
                    self.assertEqual(forma, normalizar_texto(forma))
                    self.assertTrue(forma.isascii())

    def test_verbo_de_busca_tem_tipo_nulo(self):
        verbos = {v.lema: v.tipo_sugerido for v in carregar_lexico().verbos}
        for lema in ("regulamenta", "acresce", "extingue"):
            self.assertIsNone(verbos[lema])
        self.assertEqual(verbos["revoga"], "REVOGA")
        self.assertEqual(verbos["substitui"], "ALTERA")

    def test_lexico_com_forma_acentuada_ou_maiuscula_e_recusado(self):
        with self.assertRaisesRegex(LexicoInvalido, "minúsculas e sem acentos"):
            ler_lexico(json.dumps({"versao": 1, "data": "d", "verbos": [
                {"lema": "revoga", "formas": ["revogação"], "tipo_sugerido": "REVOGA"}]}).encode())
        with self.assertRaisesRegex(LexicoInvalido, "minúsculas e sem acentos"):
            ler_lexico(json.dumps({"versao": 1, "data": "d", "verbos": [
                {"lema": "revoga", "formas": ["Revoga"], "tipo_sugerido": "REVOGA"}]}).encode())

    def test_forma_repetida_em_dois_verbos_e_recusada(self):
        with self.assertRaisesRegex(LexicoInvalido, "mais de um lugar"):
            ler_lexico(json.dumps({"versao": 1, "data": "d", "verbos": [
                verbo_com_voz("a", ["x", "xa", "xb"], "ALTERA"),
                verbo_com_voz("b", ["x", "ya", "yb"], "REVOGA")]}).encode())

    def test_lema_de_tipo_nao_nulo_sem_subdivisao_por_voz_e_recusado(self):
        with self.assertRaisesRegex(LexicoInvalido, "exige ativas, participios e reflexivas"):
            ler_lexico(json.dumps({"versao": 1, "data": "d", "verbos": [
                {"lema": "a", "formas": ["x"], "tipo_sugerido": "ALTERA"}]}).encode())

    def test_subdivisao_que_nao_particiona_as_formas_e_recusada(self):
        with self.assertRaisesRegex(LexicoInvalido, "união das listas de voz"):
            ler_lexico(json.dumps({"versao": 1, "data": "d", "verbos": [
                {**verbo_com_voz("a", ["x", "xa", "xb"], "ALTERA"), "formas": ["x", "xa", "xb", "extra"]}]}).encode())

    def test_forma_em_duas_listas_de_voz_e_recusada(self):
        with self.assertRaisesRegex(LexicoInvalido, "repetida entre ativas"):
            ler_lexico(json.dumps({"versao": 1, "data": "d", "verbos": [
                {"lema": "a", "formas": ["x", "xa"], "tipo_sugerido": "ALTERA",
                 "ativas": ["x", "xa"], "participios": ["xa"], "reflexivas": ["x"]}]}).encode())

    def test_lema_de_tipo_nulo_nao_pode_trazer_subdivisao_por_voz(self):
        with self.assertRaisesRegex(LexicoInvalido, "chaves devem ser"):
            ler_lexico(json.dumps({"versao": 1, "data": "d", "verbos": [
                {"lema": "a", "formas": ["x"], "tipo_sugerido": None, "ativas": ["x"],
                 "participios": ["y"], "reflexivas": ["z"]}]}).encode())

    def test_todo_lema_de_tipo_nao_nulo_tem_voz_que_particiona_as_formas(self):
        lexico = carregar_lexico()
        for verbo in lexico.verbos:
            if verbo.tipo_sugerido is None:
                self.assertEqual((verbo.ativas, verbo.participios, verbo.reflexivas), ((), (), ()), verbo.lema)
                continue
            unidas = verbo.ativas + verbo.participios + verbo.reflexivas
            self.assertEqual(sorted(unidas), sorted(verbo.formas), verbo.lema)
            self.assertEqual(len(set(unidas)), len(unidas), verbo.lema)
            self.assertTrue(all(forma.endswith("-se") for forma in verbo.reflexivas), verbo.lema)


class BuscaPorFormaTest(unittest.TestCase):
    def setUp(self):
        self.lexico = carregar_lexico()

    def test_offsets_do_lexico_indexam_o_texto_normalizado_e_nao_o_original(self):
        """N11: a posição do léxico é da cópia normalizada. Com acento e espaço repetido, ela não é a do original."""
        original = "REVOGAÇÃO   da Lei;  revoga a Lei 2/2000."
        ocorrencia = [o for o in buscar_formas({"ementa": original}, self.lexico) if o.forma == "revoga"][0]
        normalizado = normalizar_texto(original)
        self.assertEqual(normalizado[ocorrencia.inicio:ocorrencia.fim], "revoga")
        self.assertNotEqual(original[ocorrencia.inicio:ocorrencia.fim], "revoga")

    def test_forma_declarada_casa_e_registra_campo_posicao_e_tipo(self):
        ocorrencias = buscar_formas({"ementa": "Altera o artigo 2"}, self.lexico)
        self.assertEqual(len(ocorrencias), 1)
        o = ocorrencias[0]
        self.assertEqual((o.campo, o.lema, o.forma, o.tipo_sugerido), ("ementa", "altera", "altera", "ALTERA"))
        self.assertEqual((o.inicio, o.fim), (0, 6))

    def test_forma_nao_declarada_no_arquivo_nao_casa(self):
        self.assertEqual(buscar_formas({"t": "Dispositivo revogava a norma"}, self.lexico), ())

    def test_revoga_nao_casa_com_revogacao_e_casa_so_com_revogado_declarado(self):
        self.assertEqual(buscar_formas({"t": "a revogação do ato"}, self.lexico), ())
        ocorrencias = buscar_formas({"t": "norma revogado"}, self.lexico)
        self.assertEqual([o.forma for o in ocorrencias], ["revogado"])
        self.assertNotIn("revoga", [o.forma for o in ocorrencias])

    def test_busca_e_feita_campo_a_campo_e_nunca_concatenada(self):
        # "revoga" no fim de um campo e "-se" no começo do outro não formam "revoga-se".
        ocorrencias = buscar_formas({"ementa": "norma que revoga", "full_text": "-se o ato"}, self.lexico)
        self.assertEqual([(o.campo, o.forma) for o in ocorrencias], [("ementa", "revoga")])

    def test_forma_mais_longa_vence_na_mesma_posicao(self):
        ocorrencias = buscar_formas({"t": "fica revoga-se"}, self.lexico)
        self.assertEqual([o.forma for o in ocorrencias], ["revoga-se"])

    def test_maiusculas_e_acentos_do_texto_sao_normalizados_antes_do_casamento(self):
        ocorrencias = buscar_formas({"t": "REVOGAM as disposições"}, self.lexico)
        self.assertEqual([o.forma for o in ocorrencias], ["revogam"])

    def test_verbo_so_de_busca_aparece_como_ocorrencia_sem_tipo(self):
        ocorrencias = buscar_formas({"t": "regulamenta o artigo"}, self.lexico)
        self.assertEqual(len(ocorrencias), 1)
        self.assertIsNone(ocorrencias[0].tipo_sugerido)


class ClassificacaoDeCapturasTest(unittest.TestCase):
    def test_par_com_tipo_divergente_conta_como_capturado_com_divergencia(self):
        resultado = classificar_capturas(
            [ParBusca("B", "A", "REVOGA")],
            [("A", "B", "ALTERA")],
        )
        self.assertEqual(len(resultado["capturados"]), 1)
        self.assertIs(resultado["capturados"][0]["divergencia_tipo"], True)
        self.assertEqual(resultado["capturados"][0]["par"], ["A", "B"])
        self.assertEqual(resultado["nao_capturados"], [])

    def test_par_com_tipo_igual_nao_tem_divergencia(self):
        resultado = classificar_capturas([ParBusca("A", "B", "REVOGA")], [("B", "A", "REVOGA")])
        self.assertIs(resultado["capturados"][0]["divergencia_tipo"], False)

    def test_par_ausente_das_arestas_vai_para_nao_capturados(self):
        resultado = classificar_capturas([ParBusca("A", "C", "ALTERA")], [("A", "B", "ALTERA")])
        self.assertEqual(resultado["capturados"], [])
        self.assertEqual(resultado["nao_capturados"], [{"par": ["A", "C"], "tipo_sugerido": "ALTERA", "divergencia_tipo": None}])

    def test_verbo_so_de_busca_nao_cria_aresta_e_nao_tem_coluna_de_divergencia(self):
        sem_aresta = classificar_capturas([ParBusca("A", "B", None)], [])
        self.assertEqual(sem_aresta["nao_capturados"][0]["divergencia_tipo"], None)
        self.assertEqual(sem_aresta["capturados"], [])
        com_aresta = classificar_capturas([ParBusca("A", "B", None)], [("A", "B", "REVOGA")])
        self.assertIsNone(com_aresta["capturados"][0]["divergencia_tipo"])

    def test_autorrelacao_na_busca_e_descartada_e_contada(self):
        resultado = classificar_capturas([ParBusca("A", "A", "REVOGA"), ParBusca("A", "B", "REVOGA")], [("A", "B", "REVOGA")])
        self.assertEqual(resultado["autorrelacoes_descartadas"], 1)
        self.assertEqual(len(resultado["capturados"]), 1)

    def test_autorrelacao_nas_arestas_elegiveis_e_recusada(self):
        with self.assertRaisesRegex(ValueError, "autorrelação"):
            classificar_capturas([], [("A", "A", "REVOGA")])


if __name__ == "__main__":
    unittest.main()
