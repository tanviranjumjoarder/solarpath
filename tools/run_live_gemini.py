"""Run the two live AI evaluations with Google Gemini, once.

    .venv/bin/python tools/run_live_gemini.py

The key is read with hidden input, checked with one free model-list request, passed only to the two
evaluation commands through their environment, and never written to disk or printed.
1. Condition B: the AI reader on the six locked synthetic projects (tools/evaluate_ai.py)
2. The AI reader on the three public real-format documents (tools/evaluate_realformat.py)
Calls are spaced five seconds apart so a free-tier key stays under its per-minute limit.
"""
import getpass
import os
import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def main() -> int:
    key = ""
    while not key:
        key = getpass.getpass("Paste your Gemini API key (input hidden), then press Return: ").strip()
        if not key:
            print("Nothing was pasted (0 characters). Try again, or press Ctrl-C to stop.")
    r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models", params={"pageSize": 1},
                  headers={"x-goog-api-key": key}, timeout=30)
    if r.status_code != 200:
        try:
            msg = (r.json().get("error") or {}).get("message", "")
        except ValueError:
            msg = ""
        print(f"Google rejected the key (HTTP {r.status_code}): {str(msg)[:200]}\nNothing was run.")
        return 1
    print("Key accepted.")
    env = {**os.environ, "GEMINI_API_KEY": key, "SOLARPATH_AI_MIN_INTERVAL_S": "5", "PYTHONPATH": "src"}
    if not (ROOT / "realformat_cache" / "RF1").is_dir():
        subprocess.run(["sh", "tools/fetch_realformat.sh"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    steps = [
        ("1/2 Condition B on the six locked projects (budget USD 2.00, about 6 minutes)",
         [PY, "tools/evaluate_ai.py", "--live", "--provider", "gemini", "--budget-usd", "2"]),
        ("2/2 Real-format documents (budget USD 1.00)",
         [PY, "tools/evaluate_realformat.py", "--live", "--provider", "gemini", "--budget-usd", "1"]),
    ]
    for label, cmd in steps:
        print(label + "...", flush=True)
        done = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL)
        print("    finished" if done.returncode == 0 else f"    exited with code {done.returncode}")
    key = ""
    env.clear()
    print("Done. The key was not saved. Tell Claude the run has finished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
