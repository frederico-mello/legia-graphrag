"""Spec semantic-relationships (task 2.1) e graph-ops-safety (task 2.2).

- verificador da fase ``semantic`` inclui REGULAMENTA e avisa quando zero;
- salvaguarda pós-operação destrutiva compara contagens por tipo antes/depois,
  falha listando cada tipo reduzido e indica a fase/comando de restauração;
- etapas do checkpoint marcadas como concluídas mas com fio zerado são
  detectadas como obsoletas (restauração via ``python main.py semantic``).

Nenhum teste precisa de Neo4j: os drivers são substituídos por fakes.
"""

import io
import os
import sys
import unittest
from contextlib import redirect_stdout

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")

from neo4j.exceptions import ServiceUnavailable  # noqa: E402

from src.graph_ops_safety import (  # noqa: E402
    RelationshipLossError,
    count_relationships_by_type,
    destructive_guard,
    diff_relationship_counts,
)
from src.semantic import cli as semantic_cli  # noqa: E402
from src.semantic import discute  # noqa: E402
from src.semantic.verify import verify_relationships  # noqa: E402


class _DictResult:
    def __init__(self, records):
        self._records = records

    def __iter__(self):
        return iter(self._records)

    def single(self):
        return self._records[0] if self._records else None


class _CountsSession:
    """Sessão fake: devolve a contagem do snapshot para a consulta recebida."""

    def __init__(self, driver):
        self._driver = driver

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        snapshot = self._driver.next_snapshot()
        if "AS count" in query:
            for label, value in snapshot.items():
                if f"[r:{label}]" in query:
                    return _DictResult([{"count": value}])
            return _DictResult([{"count": 0}])
        return _DictResult(
            [{"rel_type": label, "total": total} for label, total in snapshot.items()]
        )


class _CountsDriver:
    """Driver fake com uma sequência de snapshots {tipo: contagem}."""

    def __init__(self, snapshots):
        self._snapshots = list(snapshots)
        self.calls = 0

    def next_snapshot(self):
        if len(self._snapshots) == 1:
            return self._snapshots[0]
        snapshot = self._snapshots[min(self.calls, len(self._snapshots) - 1)]
        self.calls += 1
        return snapshot

    def session(self):
        return _CountsSession(self)


class VerifyRelationshipsTest(unittest.TestCase):
    """Task 2.1 — REGULAMENTA no verificador da fase semantic."""

    def test_contagem_zero_emite_aviso_explicito(self):
        driver = _CountsDriver(
            [
                {
                    "DISCUTE_SOBRE": 0,
                    "REGULAMENTA": 0,
                    "MENTIONS": 105734,
                    "SIMILAR_TO": 0,
                }
            ]
        )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            counts = verify_relationships(driver)
        out = buffer.getvalue()

        self.assertEqual(counts["REGULAMENTA"], 0)
        self.assertEqual(counts["DISCUTE_SOBRE"], 0)
        self.assertIn("REGULAMENTA: 0", out)
        self.assertIn("⚠️  AVISO: REGULAMENTA", out)
        self.assertIn("python main.py semantic", out)
        self.assertIn("⚠️  AVISO: DISCUTE_SOBRE", out)

    def test_contagem_nao_zero_sem_aviso_do_tipo(self):
        driver = _CountsDriver(
            [
                {
                    "DISCUTE_SOBRE": 1864,
                    "REGULAMENTA": 32017,
                    "MENTIONS": 105734,
                    "SIMILAR_TO": 0,
                }
            ]
        )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            counts = verify_relationships(driver)
        out = buffer.getvalue()

        self.assertEqual(counts["DISCUTE_SOBRE"], 1864)
        self.assertEqual(counts["REGULAMENTA"], 32017)
        self.assertIn("DISCUTE_SOBRE: 1864", out)
        self.assertIn("REGULAMENTA: 32017", out)
        self.assertNotIn("AVISO", out)


class DestructiveGuardTest(unittest.TestCase):
    """Task 2.2 — salvaguarda de operação destrutiva."""

    LOSS_BEFORE = {"DISCUTE_SOBRE": 1864, "HAS_ARTIGO": 67957, "BELONGS_TO": 256607}
    LOSS_AFTER = {"DISCUTE_SOBRE": 0, "HAS_ARTIGO": 67957, "BELONGS_TO": 256607}

    def test_cenario_sem_perda_conclui_normalmente(self):
        driver = _CountsDriver([dict(self.LOSS_AFTER)])
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            with destructive_guard(driver, "DETACH DELETE inofensivo"):
                pass
        out = buffer.getvalue()

        self.assertIn("Nenhum relacionamento destruído", out)
        self.assertIn("DISCUTE_SOBRE", out)

    def test_cenario_com_perda_falha_listando_tipo(self):
        driver = _CountsDriver([dict(self.LOSS_BEFORE), dict(self.LOSS_AFTER)])
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            with self.assertRaises(RelationshipLossError) as ctx:
                with destructive_guard(driver, "DETACH DELETE de nós Artigo"):
                    pass
        out = buffer.getvalue()

        self.assertEqual(ctx.exception.losses, {"DISCUTE_SOBRE": (1864, 0)})
        self.assertIn("❌ FALHA", out)
        self.assertIn("DISCUTE_SOBRE: 1864 → 0 (perda de 1864)", out)
        self.assertIn("fase `semantic`", out)
        self.assertIn("python main.py semantic", out)

    def test_relatorio_traz_antes_depois_e_diferenca(self):
        driver = _CountsDriver([dict(self.LOSS_BEFORE), dict(self.LOSS_AFTER)])
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            with self.assertRaises(RelationshipLossError):
                with destructive_guard(driver, "DETACH DELETE de nós Artigo"):
                    pass
        out = buffer.getvalue()

        header = [line for line in out.splitlines() if "Antes" in line]
        self.assertTrue(header, "relatório sem cabeçalho Antes/Depois/Diferença")
        row = [line for line in out.splitlines() if line.strip().startswith("DISCUTE_SOBRE")]
        self.assertTrue(row)
        self.assertIn("1864", row[0])
        self.assertIn("-1864", row[0])

    def test_contagem_que_aumenta_nao_e_perda(self):
        before = {"HAS_ARTIGO": 100}
        after = {"HAS_ARTIGO": 67957, "DISCUTE_SOBRE": 1864}
        self.assertEqual(diff_relationship_counts(before, after), {})

    def test_estado_zerado_nao_e_conclusao_limpa(self):
        driver = _CountsDriver([{"DISCUTE_SOBRE": 1864}, {"DISCUTE_SOBRE": 0}])
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            with self.assertRaises(RelationshipLossError):
                with destructive_guard(driver, "DETACH DELETE de nós Artigo"):
                    print("[OK] Reconstrucao concluida")
        out = buffer.getvalue()

        self.assertIn("[OK] Reconstrucao concluida", out)
        self.assertIn("NÃO é conclusão limpa", out)

    def test_excecao_da_operacao_e_propagada(self):
        driver = _CountsDriver([dict(self.LOSS_BEFORE)])
        with self.assertRaises(ValueError):
            with destructive_guard(driver, "op que falhou"):
                raise ValueError("boom")

    def test_contagem_por_tipo_usa_query_de_agregacao(self):
        driver = _CountsDriver([{"DISCUTE_SOBRE": 10, "REGULAMENTA": 5}])
        counts = count_relationships_by_type(driver)
        self.assertEqual(counts, {"DISCUTE_SOBRE": 10, "REGULAMENTA": 5})


class StaleCheckpointStepsTest(unittest.TestCase):
    """Checkpoint concluído com fio zerado → etapa a restaurar (task 4.1)."""

    def test_fio_zerado_dispara_restauracao(self):
        stale = semantic_cli._find_stale_steps(
            {"DISCUTE_SOBRE": 0, "REGULAMENTA": 0}, {}
        )
        self.assertEqual(
            [step for step, _ in stale],
            ["discute_sobre_created", "regulamenta_created"],
        )

    def test_restaura_apenas_o_tipo_zerado(self):
        stale = semantic_cli._find_stale_steps(
            {"DISCUTE_SOBRE": 0, "REGULAMENTA": 32017}, {}
        )
        self.assertEqual([step for step, _ in stale], ["discute_sobre_created"])

    def test_fio_presente_nao_e_obsoleto(self):
        stale = semantic_cli._find_stale_steps(
            {"DISCUTE_SOBRE": 1864, "REGULAMENTA": 32017}, {}
        )
        self.assertEqual(stale, [])

    def test_flag_skip_protege_etapa(self):
        stale = semantic_cli._find_stale_steps(
            {"DISCUTE_SOBRE": 0, "REGULAMENTA": 32017},
            {"discute_sobre_created": True},
        )
        self.assertEqual(stale, [])

    def test_etapa_nunca_executada_tambem_entra(self):
        stale = semantic_cli._find_stale_steps({}, {})
        self.assertEqual(len(stale), 2)


class _FakeCheckpoint:
    """Checkpoint mínimo: registra etapas marcadas e as que já estão feitas."""

    def __init__(self, done=()):
        self._done = set(done)
        self.marked = []

    def is_step_done(self, step_name):
        return step_name in self._done

    def mark_step_done(self, step_name):
        self._done.add(step_name)
        self.marked.append(step_name)


class PlanStepsTest(unittest.TestCase):
    """P2a — fio zerado vale também quando o checkpoint está incompleto."""

    def test_checkpoint_incompleto_com_fio_zerado_reexecuta_o_criador(self):
        plan, stale = semantic_cli._plan_steps(
            completed=False,
            counts={"DISCUTE_SOBRE": 0, "REGULAMENTA": 32017},
            skip_flags={},
        )
        self.assertEqual(plan, "run")
        self.assertEqual([step for step, _ in stale], ["discute_sobre_created"])

    def test_checkpoint_concluido_sem_perda_nao_tem_nada_a_fazer(self):
        plan, stale = semantic_cli._plan_steps(
            completed=True,
            counts={"DISCUTE_SOBRE": 1864, "REGULAMENTA": 32017},
            skip_flags={},
        )
        self.assertEqual(plan, "done")
        self.assertEqual(stale, [])

    def test_checkpoint_concluido_com_fio_zerado_entra_no_modo_restore(self):
        plan, stale = semantic_cli._plan_steps(
            completed=True,
            counts={"DISCUTE_SOBRE": 0, "REGULAMENTA": 32017},
            skip_flags={},
        )
        self.assertEqual(plan, "restore")
        self.assertEqual([step for step, _ in stale], ["discute_sobre_created"])

    def test_flag_skip_protege_etapa_nos_dois_fluxos(self):
        skip = {"discute_sobre_created": True}
        counts = {"DISCUTE_SOBRE": 0, "REGULAMENTA": 0}

        plan_run, stale_run = semantic_cli._plan_steps(False, counts, skip)
        plan_restore, stale_restore = semantic_cli._plan_steps(True, counts, skip)

        self.assertEqual([step for step, _ in stale_run], ["regulamenta_created"])
        self.assertEqual(stale_run, stale_restore)
        self.assertEqual(plan_run, "run")
        self.assertEqual(plan_restore, "restore")


class RunStepForceTest(unittest.TestCase):
    """P2a — a etapa obsoleta é reexecutada mesmo com o checkpoint marcada."""

    def _run(self, *, done=(), skip=False, force=False, driver=None):
        checkpoint = _FakeCheckpoint(done=done)
        calls = []

        def step_func(drv):
            calls.append(drv)
            return 7

        count = semantic_cli._run_step(
            driver if driver is not None else object(),
            "discute_sobre_created",
            skip,
            checkpoint,
            step_func,
            force=force,
        )
        return count, calls, checkpoint

    def test_forca_reexecuta_etapa_marcada_no_checkpoint(self):
        driver = object()
        count, calls, checkpoint = self._run(
            done={"discute_sobre_created"}, force=True, driver=driver
        )
        self.assertEqual(count, 7)
        self.assertEqual(calls, [driver])
        self.assertEqual(checkpoint.marked, ["discute_sobre_created"])

    def test_sem_forca_etapa_marcada_continua_pulada(self):
        count, calls, _ = self._run(done={"discute_sobre_created"})
        self.assertEqual(count, 0)
        self.assertEqual(calls, [])

    def test_flag_skip_vence_o_force(self):
        count, calls, checkpoint = self._run(
            done={"discute_sobre_created"}, skip=True, force=True
        )
        self.assertEqual(count, 0)
        self.assertEqual(calls, [])
        self.assertEqual(checkpoint.marked, [])


class RealCreatedTest(unittest.TestCase):
    """P2b — o relatório usa o delta real, não a contagem de MERGE."""

    def test_reexecucao_idempotente_reporta_zero(self):
        self.assertEqual(
            semantic_cli._real_created(
                {"DISCUTE_SOBRE": 1864}, {"DISCUTE_SOBRE": 1864}, "DISCUTE_SOBRE"
            ),
            0,
        )

    def test_fios_novos_contam_como_criados(self):
        self.assertEqual(
            semantic_cli._real_created(
                {"DISCUTE_SOBRE": 0}, {"DISCUTE_SOBRE": 1864}, "DISCUTE_SOBRE"
            ),
            1864,
        )

    def test_tipo_ausente_no_relatorio_nao_vira_numero_negativo(self):
        self.assertEqual(
            semantic_cli._real_created({}, {"DISCUTE_SOBRE": 0}, "DISCUTE_SOBRE"), 0
        )


class _DiscuteResult:
    def __init__(self, records):
        self._records = list(records)

    def __iter__(self):
        return iter(self._records)

    def single(self):
        return self._records[0] if self._records else None


class _DiscuteSession:
    def __init__(self, state):
        self._state = state

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        state = self._state
        if "DISCUTE_SOBRE" in query and "count(r) AS count" in query:
            return _DiscuteResult([{"count": state["counts"].pop(0)}])
        if "RETURN t.nome AS nome" in query:
            return _DiscuteResult([{"nome": "pesca"}])
        if "RETURN a.numero AS artigo_numero" in query:
            return _DiscuteResult([{"artigo_numero": 1, "id_norma": "N1"}])
        if "RETURN c.content AS content" in query:
            return _DiscuteResult([{"content": "norma sobre pesca"}])
        state["merges"] += 1
        return _DiscuteResult([])


class _DiscuteDriver:
    """Driver fake: contagens antes/depois e contagem de MERGE executados."""

    def __init__(self, counts):
        self.state = {"counts": list(counts), "merges": 0}

    def session(self):
        return _DiscuteSession(self.state)


class DiscuteRealCreationTest(unittest.TestCase):
    """P2b — MERGE que só casa um fio existente não é criação."""

    def test_merge_sem_criacao_reporta_zero(self):
        driver = _DiscuteDriver([1864, 1864])
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            created = discute.create_discute_sobre_relationships(driver)

        self.assertEqual(driver.state["merges"], 1)
        self.assertEqual(created, 0)
        self.assertIn("0 relacionamentos DISCUTE_SOBRE criados", buffer.getvalue())

    def test_delta_antes_depois_e_o_valor_reportado(self):
        driver = _DiscuteDriver([0, 5])
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            created = discute.create_discute_sobre_relationships(driver)

        self.assertEqual(created, 5)
        self.assertIn("5 relacionamentos DISCUTE_SOBRE criados", buffer.getvalue())


class _FailingCountSession:
    """Sessão fake: a consulta de contagem sempre falha."""

    def __init__(self, error):
        self._error = error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        raise self._error


class _FailingCountDriver:
    """Driver fake: contagem indisponível (ex.: queda transitória)."""

    def __init__(self, error):
        self._error = error

    def session(self):
        return _FailingCountSession(self._error)


class DiscuteCountErrorPropagationTest(unittest.TestCase):
    """Mira PR 440 — falha de contagem não vira contagem zero silenciosa."""

    def test_count_propaga_erro_de_neo4j_em_vez_de_retornar_zero(self):
        driver = _FailingCountDriver(ServiceUnavailable("conexao caiu"))
        with self.assertRaises(ServiceUnavailable):
            discute.count_discute_sobre(driver)

    def test_falha_na_contagem_inicial_nao_infla_delta(self):
        driver = _FailingCountDriver(ServiceUnavailable("conexao caiu"))
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            with self.assertRaises(ServiceUnavailable):
                discute.create_discute_sobre_relationships(driver)


if __name__ == "__main__":
    unittest.main()
