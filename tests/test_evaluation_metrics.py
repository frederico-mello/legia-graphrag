"""Testes unitários para src/evaluation/metrics.py.

Foco: parser de citações, normalização, recall/precision/F1.
Casos sintéticos — não dependem de Neo4j ou LLM.
"""
from __future__ import annotations

import unittest

from src.evaluation.metrics import (
    Citation,
    compute_metrics,
    citation_sets_match,
    evaluate_citations,
    parse_citations,
    parse_citations_with_documents,
    parse_ground_truth,
)


class TestParseCitations(unittest.TestCase):
    def test_resolution_canonical(self):
        text = "Conforme a Resolução 9/2024, art. 11 e 12"
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "resolucao")
        self.assertEqual(cits[0].numero, "9")
        self.assertEqual(cits[0].ano, 2024)

    def test_resolution_abbrev_res(self):
        text = "Res 9/2024"
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "resolucao")

    def test_resolution_unesp(self):
        text = "Resolução UNESP 9/2024"
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)

    def test_resolution_short_year(self):
        text = "Res 9/24"
        cits = parse_citations(text)
        self.assertEqual(cits[0].ano, 2024)

    def test_portaria(self):
        text = "Portaria 50/2024 e Portaria 50/2024"
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "portaria")
        self.assertEqual(cits[0].numero, "50")

    def test_portaria_abbrev_por(self):
        text = "Por 50/2024"
        cits = parse_citations(text)
        self.assertEqual(cits[0].tipo, "portaria")

    def test_deliberacao(self):
        text = "Deliberação 12/2023"
        cits = parse_citations(text)
        self.assertEqual(cits[0].tipo, "deliberacao")

    def test_lei(self):
        text = "Lei 10.261/1968"
        cits = parse_citations(text)
        self.assertEqual(cits[0].tipo, "lei")
        self.assertEqual(cits[0].numero, "10.261")
        self.assertEqual(cits[0].ano, 1968)

    def test_lei_complementar(self):
        text = "Lei Complementar 1234/2020"
        cits = parse_citations(text)
        self.assertEqual(cits[0].tipo, "lei_complementar")

    def test_decreto(self):
        text = "Decreto 12345/2020"
        cits = parse_citations(text)
        self.assertEqual(cits[0].tipo, "decreto")

    def test_multiple_citations(self):
        # parse_citations puro: só pega citações com prefixo explícito
        text = "Conforme Res 132/24, 72/22, 55/21, 69/20"
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "resolucao")
        self.assertEqual(cits[0].numero, "132")

    def test_ground_truth_inherits_type(self):
        # parse_ground_truth herda o tipo entre vírgulas
        from src.evaluation.metrics import parse_ground_truth
        cits = parse_ground_truth("Res 132/24, 72/22, 55/21, 69/20")
        self.assertEqual(len(cits), 4)
        for c in cits:
            self.assertEqual(c.tipo, "resolucao")
        nums = sorted(int(c.numero) for c in cits)
        self.assertEqual(nums, [55, 69, 72, 132])

    def test_dedup(self):
        text = "Res 9/2024 e Resolução 9/2024"
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)

    def test_empty(self):
        self.assertEqual(parse_citations(""), [])
        self.assertEqual(parse_citations(None), [])  # type: ignore[arg-type]

    def test_resolution_long_format(self):
        text = "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982."
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "resolucao")
        self.assertEqual(cits[0].numero, "09")
        self.assertEqual(cits[0].ano, 1982)

    def test_portaria_long_format(self):
        text = "PORTARIA UNESP Nº 50, DE 29 DE ABRIL DE 2024."
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "portaria")
        self.assertEqual(cits[0].numero, "50")
        self.assertEqual(cits[0].ano, 2024)

    def test_deliberacao_long_format(self):
        text = "DELIBERAÇÃO Nº 12, DE 15 DE MARÇO DE 2023."
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "deliberacao")
        self.assertEqual(cits[0].numero, "12")
        self.assertEqual(cits[0].ano, 2023)

    def test_lei_long_format(self):
        text = "LEI 10.261, DE 04 DE JULHO DE 1968."
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "lei")
        self.assertEqual(cits[0].numero, "10.261")
        self.assertEqual(cits[0].ano, 1968)

    def test_long_format_with_accented_chars(self):
        # Acentos sao removidos via NFKD antes do regex
        text = "Resolução UNESP Nº 32, de 29 de abril de 2024."
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "resolucao")
        self.assertEqual(cits[0].ano, 2024)

    def test_dedup_short_and_long(self):
        # Mesma norma em formatos curto e longo (mesmo ano, mesmo tipo) nao duplica
        text = "Res 50/2024. RESOLUÇÃO UNESP Nº 50, DE 29 DE ABRIL DE 2024."
        cits = parse_citations(text)
        self.assertEqual(len(cits), 1)
        self.assertEqual(cits[0].tipo, "resolucao")
        self.assertEqual(cits[0].ano, 2024)


class TestDocCitations(unittest.TestCase):
    def test_estatuto(self):
        cits = parse_citations_with_documents("Conforme o Estatuto da UNESP")
        tipos = {c.tipo for c in cits}
        self.assertIn("estatuto", tipos)

    def test_regimento(self):
        cits = parse_citations_with_documents("Regimento Geral da UNESP")
        tipos = {c.tipo for c in cits}
        self.assertIn("regimento", tipos)

    def test_no_doc(self):
        cits = parse_citations_with_documents("Res 9/2024")
        tipos = {c.tipo for c in cits}
        self.assertNotIn("estatuto", tipos)
        self.assertNotIn("regimento", tipos)


class TestParseGroundTruth(unittest.TestCase):
    def test_csv_format_single(self):
        out = parse_ground_truth("Res 9/2024, art 11 e 12")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].tipo, "resolucao")
        self.assertEqual(out[0].numero, "9")
        self.assertEqual(out[0].ano, 2024)

    def test_csv_format_multiple(self):
        out = parse_ground_truth("Res 132/24, 72/22, 55/21, 69/20")
        # 4 citações do tipo resolução
        self.assertGreaterEqual(len(out), 1)
        nums = {c.numero for c in out}
        self.assertIn("132", nums)

    def test_csv_format_mixed(self):
        out = parse_ground_truth("Por 50/2024, art 1, Res 32/24")
        tipos = {c.tipo for c in out}
        self.assertIn("portaria", tipos)
        self.assertIn("resolucao", tipos)

    def test_empty(self):
        self.assertEqual(parse_ground_truth(""), [])
        self.assertEqual(parse_ground_truth("  "), [])


class TestComputeMetrics(unittest.TestCase):
    def test_perfect(self):
        r = {Citation("resolucao", "9", 2024).key()}
        m = compute_metrics(citation_sets_match(r, r))
        self.assertEqual(m["precision"], 1.0)
        self.assertEqual(m["recall"], 1.0)
        self.assertEqual(m["f1"], 1.0)
        self.assertEqual(m["tp"], 1)
        self.assertEqual(m["fp"], 0)
        self.assertEqual(m["fn"], 0)

    def test_no_overlap(self):
        r = {Citation("resolucao", "9", 2024).key()}
        e = {Citation("resolucao", "10", 2024).key()}
        m = compute_metrics(citation_sets_match(r, e))
        self.assertEqual(m["precision"], 0.0)
        self.assertEqual(m["recall"], 0.0)
        self.assertEqual(m["f1"], 0.0)
        self.assertEqual(m["tp"], 0)
        self.assertEqual(m["fp"], 1)
        self.assertEqual(m["fn"], 1)

    def test_partial(self):
        r = {
            Citation("resolucao", "9", 2024).key(),
            Citation("resolucao", "10", 2024).key(),
        }
        e = {
            Citation("resolucao", "9", 2024).key(),
            Citation("resolucao", "11", 2024).key(),
        }
        m = compute_metrics(citation_sets_match(r, e))
        # tp=1, fp=1, fn=1
        self.assertEqual(m["tp"], 1)
        self.assertEqual(m["fp"], 1)
        self.assertEqual(m["fn"], 1)
        self.assertAlmostEqual(m["precision"], 0.5)
        self.assertAlmostEqual(m["recall"], 0.5)
        self.assertAlmostEqual(m["f1"], 0.5)

    def test_empty_retrieved(self):
        e = {Citation("resolucao", "9", 2024).key()}
        m = compute_metrics(citation_sets_match(set(), e))
        self.assertEqual(m["precision"], 0.0)
        self.assertEqual(m["recall"], 0.0)
        self.assertEqual(m["f1"], 0.0)

    def test_empty_expected(self):
        r = {Citation("resolucao", "9", 2024).key()}
        m = compute_metrics(citation_sets_match(r, set()))
        self.assertEqual(m["precision"], 0.0)
        self.assertEqual(m["recall"], 0.0)
        self.assertEqual(m["f1"], 0.0)


class TestEvaluateCitations(unittest.TestCase):
    def test_end_to_end(self):
        result = evaluate_citations(
            answer="Conforme a Resolução 9/2024, art 11, o comitê foi criado.",
            ground_truth="Res 9/2024, art 11 e 12",
            context_text="Resolução UNESP 9/2024 artigo 11 e 12",
        )
        # answer: 1 cit (Res 9/2024)
        # gt: 1 cit (Res 9/2024)
        # context: 1 cit (Res 9/2024)
        self.assertEqual(result["from_answer"]["tp"], 1)
        self.assertEqual(result["from_answer"]["f1"], 1.0)
        self.assertEqual(result["from_context"]["tp"], 1)

    def test_implicit_citation_ignored(self):
        # "a Lei X" sem número/ano não conta
        result = evaluate_citations(
            answer="A Lei Federal trata do tema, e a Resolução 9/2024 define.",
            ground_truth="Res 9/2024",
            context_text="",
        )
        # answer cits: 1 (Res 9/2024). Lei Federal sem número é ignorada.
        self.assertEqual(result["from_answer"]["tp"], 1)


if __name__ == "__main__":
    unittest.main()
