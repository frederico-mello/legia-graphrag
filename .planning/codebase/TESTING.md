---
last_mapped_commit: 7e882af
last_mapped_at: 2026-11-28
---
# Testing Patterns

**Analysis Date:** 2026-11-28

## Test Framework

**Runner:**
- pytest, installed separately without a version pin in `.github/workflows/tests.yml`; not declared in `requirements.txt`.
- Shared configuration is `tests/conftest.py`; no root pytest configuration or formatter/linter configuration is detected.
- Both `unittest.TestCase` suites (`tests/test_hybrid_retriever.py`, `tests/test_normative_cluster_comunidades.py`) and pytest functions/fixtures/parametrization (`tests/test_normative_cluster_congelamento_v2.py`, `tests/test_structural_pilot_bundle.py`) are established patterns.

**Assertion Library:**
- Use `self.assert*`, `self.subTest`, `assertRaises` in existing unittest suites (`tests/test_normative_cluster_comunidades.py`).
- Use plain `assert`, `pytest.raises`, `pytest.fail` and `pytest.mark.parametrize` in pytest modules (`tests/test_normative_cluster_emissao_sintetica.py`). Neither style is exclusive.

**Run Commands:**
```bash
# Full CI command; run only in a disposable/approved working environment:
PYTHONPATH=src python -m pytest tests/ -q
# Focused modules (inspect output paths/preconditions before execution):
PYTHONPATH=src python -m pytest tests/test_normative_cluster_comunidades.py -q
PYTHONPATH=src python -m pytest tests/test_structural_pilot_bundle.py -q
PYTHONPATH=src python -m pytest tests/test_normative_cluster_congelamento_v2.py -q
```
- Watch mode: not configured in `.github/workflows/tests.yml`.
- Coverage: not configured in `.github/workflows/tests.yml`; no suite was executed for this mapping.

**CI:**
- `.github/workflows/tests.yml` runs Python 3.12 on Ubuntu on pull requests, main/master pushes and manual dispatch; installs `requirements.txt`, then pytest, then runs the complete suite.
- `requirements.txt` uses mostly lower bounds, including `networkx>=3.0`, and `neo4j-graphrag==1.19.*`; no dependency lockfile is detected. Pip caching is not a reproducible dependency lock.
- NetworkX 3.7 is admitted by that range. Historical Tests run `46044035684` installed 3.7 and failed the assertion that zero-edge modularity raises `ZeroDivisionError`, written against the recorded 3.6.1 behavior. Read-only CI log inspection confirmed the incident (see RISK-05 in `.planning/codebase/CONCERNS.md`); no local install or suite run was performed for this mapping. The test was subsequently corrected; dependency drift remains unresolved.
- Current zero-edge regression tests do not require NetworkX to raise `ZeroDivisionError`: they prove neither modularity nor Louvain is called, even if mocked modularity returns finite values or NaN (`tests/test_normative_cluster_comunidades.py`). The 3.6.1 exception discussion in `src/normative_cluster/comunidades.py` is explanatory historical context, not the current test oracle.
- The required PR gate is Tests while Mira is suspended, according to `AGENTS.md` and `docs/ops/README.md`. Workflow YAML presence does not prove Mira is enabled; suspension/quota status here is documented operational evidence, not a live GitHub check.

## Test File Organization

**Location:**
- Separate top-level package `tests/`, with `tests/__init__.py` and `tests/conftest.py`.
- Static offline materials live in `tests/fixtures/emissao_sintetica/`, `tests/fixtures/structural_pilot_bundle/`, and `tests/fixtures/structural_pilot_rehearsal/`.
- Shared helpers are `tests/normative_cluster_fakes.py`, `tests/normative_emissao_fixtures.py` and `tests/stage1_l1_fixtures.py` (fictitious norm fixtures plus a disposable GPG issuer that signs L1 packages for Stage 1 tests).

**Naming:**
- Use `tests/test_<concern>.py`; normative cases use `tests/test_normative_cluster_<concern>.py`.
- Test names describe behaviors in Portuguese or English to match the module (`tests/test_normative_cluster_emissao_sintetica.py`, `tests/test_structural_pilot_bundle.py`).
- Class naming is not exclusively `Test*`: `GrafoSemArestasTest` is a unittest class collected in `tests/test_normative_cluster_comunidades.py`.

**Structure:**
```text
tests/
├── conftest.py
├── normative_cluster_fakes.py
├── normative_emissao_fixtures.py
├── stage1_l1_fixtures.py
├── fixtures/
│   ├── emissao_sintetica/
│   ├── structural_pilot_bundle/
│   └── structural_pilot_rehearsal/
├── test_normative_cluster_congelamento_v2.py
├── test_normative_cluster_emissao_versionada.py
├── test_normative_cluster_stage1.py
├── test_normative_cluster_rq1_exploratorio.py
├── test_structural_noise_study.py
├── test_structural_pilot_bundle.py
├── test_structural_stage2_manifest.py
├── test_structural_stage2_report.py
└── test_evaluation_metrics.py
```
- Static inspection finds 80 `tests/test_*.py` modules and 1,608 `def test_*` definitions. This is not a pytest-collected case count: parametrization, skips and optional imports change runtime collection.

## Test Structure

**Suite Organization:**
```python
# tests/test_normative_cluster_congelamento_v2.py
@pytest.fixture(autouse=True)
def referencia_inativa_da_fixture(monkeypatch):
    for nome in cg.CAMPOS_ATIVACAO_V2:
        monkeypatch.delattr(cg, nome, raising=False)

@pytest.mark.parametrize('nome', CAMPOS)
def test_metadado_parcial_recusa(monkeypatch, nome):
    monkeypatch.setattr(cg, nome, None, raising=False)
    with pytest.raises(cg.CongelamentoDivergente):
        cg.bloco_congelamento()
```
- The fixture deliberately models pre-activation in memory. Production v2 metadata is present in `src/normative_cluster/congelamento.py`; these tests do not imply production v2 is inactive.
- Use fixture copies and restore module state through `monkeypatch`, not edits to `src/normative_cluster/congelado/`.

**Setup / teardown:**
- `tests/conftest.py` autouse fixture `base_dos_testes_de_emissao` enters `base_de_prova` only for filenames starting with `test_normative_cluster_emissao`; unrelated tests simply yield.
- `tests/normative_emissao_fixtures.py` creates `/tmp/opencode` if absent and removes only the empty base it created. It never recursively deletes shared contents.
- Its `tmp_path` is an explicitly imported local fixture override using `TemporaryDirectory(prefix="pytest-emissao-", dir=raiz)`. It is not a global replacement for pytest's `tmp_path`.
- Legacy retrieval tests set synthetic environment defaults before imports or use `patch.dict` around imports (`tests/test_hybrid_retriever.py`, `tests/test_turn_evidence.py`). Pure normative/structural tests do not require this preamble.
- Keep environment isolation through `patch.dict(..., clear=True)` where appropriate (`tests/test_reranker_fallback.py`).

**Patterns:**
- Assert contracts and refusal-before-side-effect ordering, not just successful outputs (`tests/test_normative_cluster_emissao_versionada.py`, `tests/test_normative_cluster_leitura_segura.py`).
- Exercise absent, duplicate, malformed and partially configured states with parametrization (`tests/test_normative_cluster_congelamento_v2.py`).
- Preserve sensitive-data non-disclosure assertions (`tests/test_reranker_fallback.py`, `tests/test_normative_cluster_nomes_sensiveis.py`).
- Repository documentation can be executable input to assertions (`tests/test_turn_evidence.py`); review file writes and paths before running the entire suite during documentation-only tasks.

## Mocking

**Framework:** pytest `monkeypatch` plus `unittest.mock`, selected to match the module.

**Patterns:**
```python
# tests/test_structural_pilot_bundle.py
def test_static_fixture_preserves_inputs_without_network_or_replay(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline import attempted network access")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    # Load the static bundle with the separately pinned origin receipts.
```
- Patch where the dependency is looked up (`tests/test_reranker_fallback.py`); patch `_sleep` for retry tests instead of waiting.
- `tests/test_normative_cluster_emissao_sintetica.py` forbids `subprocess.Popen` and empties PATH to prove synthetic emission does not invoke Git/processes.
- `tests/test_normative_cluster_emissao_versionada.py` instruments file operations to test failures during fstat, close, reread and partial writes. Keep sentinels asserting preexisting artifacts survive.
- `tests/normative_cluster_fakes.py` re-exports `FakeDriver`, `ServiceUnavailable` and `TransactionError` from `src/normative_cluster/driver_sintetico.py`; `grafo_com` uses `dataclasses.replace`.
- `tests/test_normative_cluster_stage1.py` does not mock GPG: `tests/stage1_l1_fixtures.py` generates a throwaway key in a temporary home and signs real fixture bytes with the system `gpg` binary, and the fixture tears down the agent with `gpgconf --kill gpg-agent`. Refusal cases alter the signed material (missing/invalid signature, untrusted key, tampered payload, divergent frozen copies) and assert refusal before analysis. The suite therefore needs `gpg` on PATH and has no skip for its absence.
- The integrated Stage 1 test replaces socket resolution/connection and the Neo4j driver factories with failing sentinels, and wraps `TfidfVectorizer.fit_transform` / `comparar_particoes` to assert a single fit and the exact compared ID sets.
- Stage 2 tests (`tests/test_structural_stage2_manifest.py`, `tests/test_structural_stage2_report.py`) build small in-memory cohorts and `describe` outputs; adulterated rounds, altered CSVs and out-of-range component counts must end in a protocol error or a blocked regime, never in an interpreted result.

**What to Mock:**
- Neo4j, HTTP, LLM/embedding services and sleeps for retrieval unit tests (`tests/test_retrieval_failure_contract.py`, `tests/test_reranker_fallback.py`).
- Module freeze references and fixture paths, never the real frozen repository bytes (`tests/test_normative_cluster_congelamento_v2.py`).
- Socket/process entry points as failure sentinels for offline contracts (`tests/test_structural_pilot_bundle.py`, `tests/test_normative_cluster_emissao_sintetica.py`).

**What NOT to Mock:**
- Pure metrics, graph construction, schemas, hashing and serialization under test (`tests/test_evaluation_metrics.py`, `tests/test_normative_cluster_grafo.py`, `tests/test_structural_pilot_bundle.py`).
- Artifact filesystem semantics: use real temporary files, symlinks, modes and adversarial changes, then instrument only the failure boundary (`tests/test_normative_cluster_leitura_segura.py`, `tests/test_normative_cluster_escrita_segura.py`).
- Do not turn invalid provenance into an accepted synthetic receipt just to exercise the success path (`tests/test_structural_pilot_bundle.py`).

## Fixtures and Factories

**Test Data:**
```python
# tests/test_structural_pilot_bundle.py
@pytest.fixture
def material():
    return tuple(
        json.loads((FIXTURE / f"{name}.json").read_text())
        for name in ("bundle", "origin")
    )
```
- The fixture bundle and origin receipt JSON are imaginary local materials, not empirical evidence (`tests/test_structural_pilot_bundle.py`).
- `validate` writes mutated copies under `tmp_path` and invokes `load_bundle` with a separately pinned receipts SHA-256; `_reseal` and `_attest_rows` model deliberate mutations for structural checks, not operational authorization.
- `tests/test_structural_noise_study.py` builds `Study`, `GraphFixture`, `QueryInput`, `Source` and `Candidate` objects from small inline data; preserves paired-arm cases for empty results, upstream failure, rank-only effects and shared/exclusive evidence.
- Normative helpers provide small synthetic graphs and false read-only environment values (`tests/normative_cluster_fakes.py`). Do not substitute live environment credentials.

**Location:**
- Static materials: `tests/fixtures/`; reusable Python factories: `tests/normative_cluster_fakes.py`, `tests/normative_emissao_fixtures.py`.
- Emission tests also embed small synthetic rules/lexicon bytes directly (`tests/test_normative_cluster_emissao_sintetica.py`).
- External snapshot acquisition is not a fixture factory: `snapshot_externo` only reads the explicit `NORMATIVE_SNAPSHOT` path (`tests/normative_emissao_fixtures.py`).

## Coverage

**Requirements:** No percentage threshold or coverage job is enforced by `.github/workflows/tests.yml`.

**View Coverage:**
```bash
# Optional, requires separately installed pytest-cov; not the CI gate:
PYTHONPATH=src python -m pytest tests/ --cov=src --cov-report=term-missing
```
- No coverage percentage, green-suite claim or current skip total is inferred from static inspection.
- Metrics have direct tests in `tests/test_evaluation_metrics.py`; structural contracts have dedicated input/retrieval/study/bundle/rehearsal tests. These do not prove the live `EvaluationHarness` orchestration/provider path is covered end to end (`src/evaluation/harness.py`, `src/evaluation/runner.py`).

## Test Types

**Unit Tests:**
- Retrieval parsing/ranking/failure/configuration contracts (`tests/test_hybrid_retriever.py`, `tests/test_retrieval_failure_contract.py`, `tests/test_llm_factory.py`).
- Normative audit, graph, vectorization, clustering, comparison and freeze guards (`tests/test_normative_cluster_auditoria.py`, `tests/test_normative_cluster_comunidades.py`, `tests/test_normative_cluster_vetorizacao.py`, `tests/test_normative_cluster_congelamento_v2.py`).
- Safety regressions cover confined roots, names, enumeration, CSV provenance, malformed JSON, symlinks, races and publication behavior (`tests/test_normative_cluster_raiz_segura.py`, `tests/test_normative_cluster_enumeracao_segura.py`, `tests/test_normative_cluster_proveniencia_csv.py`, `tests/test_normative_cluster_leitura_local.py`).

**Integration Tests:**
- Offline vertical integration is real integration without live services (`tests/test_normative_cluster_agrupamentos_vertical.py`, `tests/test_normative_cluster_emissao_integracao_nucleo.py`, `tests/test_structural_pilot_rehearsal.py`).
- Stage 1 acceptance in fixtures: `tests/test_normative_cluster_stage1.py::test_reensaio_processos_distintos` runs the diagnosis in separate processes and directories and compares every product and the manifest by SHA-256; `tests/test_normative_cluster_rq1_exploratorio.py` covers the selective copy, the exploratory profile replay and its refusal as a D3 input. These prove the mechanism on test packages only; the empirical run (task 5.2) is not covered by any test.
- `tests/test_vector_retriever.py` is module-skipped for authenticated Neo4j/local Ollama requirements. Its own instructions require removing the skip for manual infrastructure testing; selecting the file alone does not override it.
- `tests/test_normative_cluster_acesso.py` conditionally skips Neo4j-dependent cases when the package is unavailable; `tests/test_corpus_stats.py` has an optional-Gradio skip.
- `snapshot_externo` skips when `NORMATIVE_SNAPSHOT` is absent. A configured nonexistent/invalid path is not silently fabricated or skipped (`tests/test_normative_emissao_fixtures.py`, `tests/test_normative_cluster_emissao_leitor.py`).
- Platform/configuration skips include disabled Python integer limits and unsuitable external ancestor permissions (`tests/test_normative_cluster_leitura_local.py`, `tests/test_normative_cluster_leitura_segura.py`). Report these as precondition limits, not successful validation.

**E2E Tests:**
- Synthetic CLI chain and TTY tests exist in `tests/`: `tests/test_normative_cluster_cadeia_cli_e2e.py`, `tests/test_normative_cluster_cli_tty.py`, `tests/test_normative_cluster_autorizacao_tty.py`.
- Live smoke/evaluation scripts are distinct: `scripts/smoke_e2e.py`, `scripts/run_e2e_ablation.py`, `scripts/run_retrieval_eval.py`, `scripts/run_evaluation.py`. They can use services, incur API calls and write outputs; they are not substitutes for offline pytest contracts.

## Common Patterns

**Async Testing:**
- The inspected harness is synchronous with `ThreadPoolExecutor` (`src/evaluation/harness.py`), not an asyncio test harness. Match its synchronous interfaces.

**Error Testing:**
```python
# tests/test_normative_cluster_congelamento_v2.py
with pytest.raises(cg.CongelamentoDivergente):
    cg.bloco_congelamento()

# tests/test_normative_cluster_comunidades.py
with mock.patch.object(nxc, "modularity",
                       side_effect=AssertionError("não deve ser chamada")) as mod:
    resultado = detectar_comunidades(grafo, k_efetivo=3, k_maximo_testado=10)
mod.assert_not_called()
```
- Empty-edge graphs must return inconclusive/no partition/no modularity without calling NetworkX community algorithms (`src/normative_cluster/comunidades.py`).
- Frozen-reference tests cover absent/altered copies, symlinks, invalid timestamps/commit/hash/version/path, partial activation and no fallback; live-document reads are forbidden (`tests/test_normative_cluster_congelamento_v2.py`).
- Artifact readers are synthetic and explicitly limited: retained bytes and hashes do not authenticate L1, deep-freeze returned dictionaries, impose RAM limits or prove historical privileges (`src/normative_cluster/leitura_local.py`, `src/normative_cluster/leitor_preparacao.py`).

## Writing New Tests

1. Add a focused `tests/test_<concern>.py`; follow the surrounding pytest or unittest idiom, not a universal legacy preamble.
2. Keep generated artifacts in approved temporary directories; import the emission `tmp_path` helper when its confinement contract applies (`tests/normative_emissao_fixtures.py`).
3. Add refusal-before-read/write/network assertions alongside the successful case; retain sentinel files and test cleanup ownership.
4. Distinguish historical references from active state: production v2 is active, while tests can model inactive/partial states in memory (`src/normative_cluster/congelamento.py`, `tests/test_normative_cluster_congelamento_v2.py`).
5. Keep empirical authorization separate from synthetic coverage. D3's GPG-authenticated L1/signature/fingerprint adapter tests and two-process deterministic Stage 1 replays are open work (`openspec/changes/stage1-normative-degradation/tasks.md`).
6. Do not execute the hibernated Frente B to satisfy a test or close Stage 1 checkboxes. `docs/ops/README.md` records the pause; `openspec/changes/stage1-normative-degradation/tasks.md` is the active, unexecuted implementation plan. Missing authorized L1 blocks empirical execution, not independent offline test preparation.
7. Before a full run, inspect output paths and external preconditions; for scope-limited documentation mapping use static inspection and report that no suite was run.

---

*Testing analysis: 2026-11-28 (refreshed at `7e882af`; previous map at `d547842`, 2026-11-27)*
