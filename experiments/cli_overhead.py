"""E1: the tokens the default CLI setup adds to the same yes/no question.

``python -m experiments.cli_overhead`` makes three calls with the default setup and
three with the lean one, alternating. Every call is logged in ``runs/`` and one
result file is written to ``evidence/experiments/``.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from hireloop import ai
from hireloop.runlog import TOKEN_FIELDS, RunLog, totals

PROMPT = 'Is Paris the capital of France? Reply only with JSON: {"answer": "yes"} or {"answer": "no"}.'
LEAN_SYSTEM = "You answer with JSON only."
SCHEMA = {"type": "object", "required": ["answer"], "properties": {"answer": {"enum": ["yes", "no"]}}}
CALLS_EACH = 3


def _git_sha() -> str:
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
    return done.stdout.strip() or "unknown"


def run(runs_dir="runs", out_dir="evidence/experiments") -> Path:
    """Make the calls and return the path of the result file."""
    sha = _git_sha()
    inputs = json.dumps([PROMPT, LEAN_SYSTEM, SCHEMA], sort_keys=True)
    log = RunLog(runs_dir, site="experiment", company="cli-overhead", counter=sys.stderr)
    log.write("run_start", agent="experiment", experiment="cli_overhead", model=ai.MODEL, git_sha=sha)
    items = []
    for number in range(1, CALLS_EACH + 1):
        for setup, lean, system in (("default", False, ""), ("lean", True, LEAN_SYSTEM)):
            error = None
            try:
                ai.ask(purpose="custom", system=system, prompt=PROMPT, schema=SCHEMA, log=log,
                       timeout_s=180, lean=lean)
            except ai.AIError as failed:
                error = failed.kind
            line = log.lines[-1]
            items.append({
                "setup": setup, "call": number, "call_id": line["call_id"], "ok": error is None, "error": error,
                **{name: line[name] for name in TOKEN_FIELDS},
                "total_tokens": totals([line])["total_tokens"], "tokens_known": line["tokens_known"],
                "list_cost_usd": line["list_cost_usd"],
            })
    log.end(outcome="ready" if all(item["ok"] for item in items) else "failed")
    result = {
        "experiment": "cli_overhead", "run_id": log.run_id, "git_sha": sha, "model": ai.MODEL,
        "input_sha256": "sha256:" + hashlib.sha256(inputs.encode("utf-8")).hexdigest(), "items": items,
    }
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{log.run_id}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    return path


if __name__ == "__main__":
    print(run())
