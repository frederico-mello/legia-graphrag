"""
Testes de contrato para o agente LangGraph de retrieval.

Valida a assinatura de create_retrieval_agent e run_retrieval_agent
sem depender de importar modulos com dependencias ausentes (langgraph, neo4j, etc.).
Usa AST parsing para verificar a estrutura das funcoes no codigo-fonte.
"""

import ast
import os
import unittest


class TestCreateRetrievalAgentContract(unittest.TestCase):
    """Valida a assinatura publica de create_retrieval_agent."""

    @classmethod
    def setUpClass(cls):
        filepath = os.path.join(
            os.path.dirname(__file__), "..", "src", "retrieval", "agent.py"
        )
        with open(filepath) as f:
            cls._tree = ast.parse(f.read())

    def _get_function(self, name: str) -> ast.FunctionDef:
        for node in ast.walk(self._tree):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return node
        self.fail(f"Funcao '{name}' nao encontrada no fonte")

    # ------------------------------------------------------------------
    # create_retrieval_agent
    # ------------------------------------------------------------------

    def test_create_retrieval_agent_aceita_zero_argumentos(self):
        """create_retrieval_agent() deve aceitar zero argumentos (sem driver)."""
        func = self._get_function("create_retrieval_agent")
        params = [p.arg for p in func.args.args if p.arg != "self"]
        defaults = func.args.defaults
        required = len(params) - len(defaults)
        self.assertEqual(
            required,
            0,
            f"create_retrieval_agent exige {required} argumento(s) obrigatorio(s) "
            f"(params={params}, defaults={len(defaults)}). "
            "A funcao deve aceitar zero argumentos.",
        )

    def test_create_retrieval_agent_nao_aceita_driver(self):
        """create_retrieval_agent nao deve ter parametro 'driver'."""
        func = self._get_function("create_retrieval_agent")
        param_names = [p.arg for p in func.args.args]
        self.assertNotIn(
            "driver",
            param_names,
            "create_retrieval_agent nao deve ter parametro 'driver' — "
            "toda configuracao runtime vai no estado.",
        )

    # ------------------------------------------------------------------
    # run_retrieval_agent
    # ------------------------------------------------------------------

    def test_run_retrieval_agent_aceita_driver_e_embedder(self):
        """run_retrieval_agent deve continuar aceitando driver e embedder."""
        func = self._get_function("run_retrieval_agent")
        param_names = [p.arg for p in func.args.args]
        self.assertIn("driver", param_names)
        self.assertIn("embedder", param_names)

    def test_run_retrieval_agent_parametros_opcionais_mantidos(self):
        """run_retrieval_agent mantem parametros opcionais com defaults."""
        func = self._get_function("run_retrieval_agent")
        param_names = [p.arg for p in func.args.args]
        for opt in ("max_attempts", "top_k", "alpha", "beta", "max_subqueries"):
            self.assertIn(
                opt,
                param_names,
                f"run_retrieval_agent deve manter parametro '{opt}'",
            )

    # ------------------------------------------------------------------
    # Docstring / example
    # ------------------------------------------------------------------

    def test_module_docstring_nao_sugere_create_retrieval_agent_sem_args(self):
        """O exemplo do module docstring nao deve sugerir create_retrieval_agent()
        sem argumentos quando a funcao ainda os exigir."""
        doc = ast.get_docstring(self._tree)
        self.assertIsNotNone(doc, "Modulo deve ter docstring")
        assert doc is not None  # type narrowing for type-checker
        # O exemplo deve usar run_retrieval_agent com driver e embedder,
        # nao create_retrieval_agent() vazio.
        self.assertIn("run_retrieval_agent", doc)
        # Nao deve conter chamada vazia a create_retrieval_agent
        self.assertNotIn(
            "create_retrieval_agent()",
            doc,
            "O docstring nao deve sugerir create_retrieval_agent() sem argumentos",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
