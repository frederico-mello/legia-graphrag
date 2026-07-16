"""Direct single-question test using harness.run() with 1 question, 1 alpha."""
import io
import json
import logging
import os
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

logging.getLogger("neo4j").setLevel(logging.ERROR)
logging.getLogger("neo4j.notifications").setLevel(logging.CRITICAL)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import tempfile
import time

OUTPUT_PATH = Path("data/eval/smoke_e2e_result.json")
OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

result = {"status": "started", "errors": [], "details": {}}

try:
    tmpdir = Path(tempfile.mkdtemp(prefix="legia_smoke_"))
    result["cache_dir"] = str(tmpdir)
    print(f"cache_dir: {tmpdir}", flush=True)

    from src.evaluation.harness import EvaluationHarness

    h = EvaluationHarness(
        dataset_path="data/raw/testes-rag.csv",
        results_dir=str(tmpdir),
        top_k=5,
        max_workers=1,
        replicas=1,
    )
    h.load_dataset()
    h.dataset = h.dataset[:1]
    result["n_questions"] = len(h.dataset)
    print(f"n_questions: {len(h.dataset)}", flush=True)

    print("Starting run() at " + time.strftime("%H:%M:%S"), flush=True)
    t0 = time.time()
    new_runs = h.run(
        modes=[("vector_llm", 1.0, 0.0)],
        in_scope_only=True,
    )
    print(f"run() returned after {time.time()-t0:.1f}s, new_runs={new_runs}", flush=True)
    result["new_runs"] = new_runs

    details = []
    for f in tmpdir.glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        out = d.get("output", {})
        cfg = d.get("config", {})
        gm = out.get("graph_metadata") or {}
        details.append({
            "file": f.name,
            "mode": cfg.get("mode"),
            "alpha": cfg.get("alpha"),
            "error": out.get("error"),
            "f1": out.get("metrics_from_union", {}).get("f1"),
            "latency_total_s": out.get("latency_total_s"),
            "graph_metadata_keys": list(gm.keys()),
            "entities_detected": gm.get("entities_detected"),
            "chunks_returned": gm.get("chunks_returned"),
            "tools_executed": gm.get("tools_executed"),
            "subgraph_density": gm.get("subgraph_density"),
        })
    result["details"] = details
    result["status"] = "completed"
except Exception as e:
    result["status"] = "error"
    result["errors"].append(f"{type(e).__name__}: {e}")
    import traceback
    result["errors"].append(traceback.format_exc())

OUTPUT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
print(f"Result saved to: {OUTPUT_PATH}", flush=True)
print(f"Status: {result['status']}", flush=True)
