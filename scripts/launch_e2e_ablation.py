"""
Launches the end-to-end alpha sweep in the background.
Monitors progress by counting cache files in data/eval/results/.

Usage:
    python scripts/launch_e2e_ablation.py             # launches and detaches
    python scripts/launch_e2e_ablation.py --status    # checks progress
    python scripts/launch_e2e_ablation.py --kill       # kills the running process
"""
import io
import os
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "data" / "eval" / "results"
LOG_FILE = PROJECT_ROOT / "data" / "eval" / "e2e_ablation.log"
PID_FILE = PROJECT_ROOT / "data" / "eval" / "e2e_ablation.pid"
PROGRESS_FILE = PROJECT_ROOT / "data" / "eval" / "e2e_ablation_progress.json"

DEFAULT_ALPHAS = "0.2,0.4,0.6,0.8,1.0"


def count_e2e_runs():
    """Count runs in data/eval/results/ with mode='ablation' and LLM involved."""
    import json
    count = 0
    total = 0
    for f in RESULTS_DIR.glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        cfg = d.get("config", {})
        if cfg.get("mode") == "ablation":
            total += 1
            out = d.get("output", {})
            if not out.get("error"):
                count += 1
    return count, total


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--status", action="store_true")
    p.add_argument("--launch", action="store_true")
    p.add_argument("--kill", action="store_true")
    p.add_argument("--alphas", default=DEFAULT_ALPHAS)
    args = p.parse_args()

    if args.kill:
        if PID_FILE.exists():
            try:
                import subprocess
                pid = int(PID_FILE.read_text().strip())
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=False)
                print(f"Killed PID {pid}")
            except Exception as e:
                print(f"Error killing: {e}")
        else:
            print("No PID file")
        return 0

    if args.status:
        completed, total = count_e2e_runs()
        print(f"E2E alpha sweep progress: {completed}/{total} completed (in data/eval/results/, mode=ablation)")
        if PID_FILE.exists():
            pid = PID_FILE.read_text().strip()
            print(f"PID file: {pid}")
            import subprocess
            r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True)
            if pid in r.stdout:
                print(f"Process {pid} is alive")
            else:
                print(f"Process {pid} is NOT alive")
        if LOG_FILE.exists():
            log_lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
            print(f"Log: {LOG_FILE} ({len(log_lines)} lines)")
        if PROGRESS_FILE.exists():
            print(f"Progress: {PROGRESS_FILE.read_text(encoding='utf-8')}")
        return 0

    if args.launch or (not args.status and not args.launch and not args.kill):
        cmd_parts = [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "run_e2e_ablation.py"),
            "--alphas", args.alphas,
            "--top-k", "5",
            "--max-workers", "1",
            "--replicas", "1",
            "--limit", "20",
        ]
        import subprocess
        DETACHED_PROCESS = 0x00000008
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        with open(LOG_FILE, "w", encoding="utf-8") as logf:
            p_obj = subprocess.Popen(
                cmd_parts,
                stdout=logf,
                stderr=subprocess.STDOUT,
                creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                cwd=str(PROJECT_ROOT),
            )
        PID_FILE.write_text(str(p_obj.pid))
        print(f"Launched PID {p_obj.pid}")
        print(f"Alphas: {args.alphas}")
        print(f"Log: {LOG_FILE}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
