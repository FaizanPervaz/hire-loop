"""Shared by the offline experiments: read a labelled file, write one result file per execution."""

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = ("meaning", "country", "when", "polarity", "employer")


def rows(path: Path | str) -> list[dict]:
    """The labelled questions in a JSON-lines file. An empty file is refused."""
    found = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not found:
        raise SystemExit(f"no questions in {path}")
    return found


def write_result(out_dir: Path | str, name: str, inputs: list, body: dict) -> Path:
    """Save the git sha, the input hashes and every item's result under a new file name."""
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "hireloop", "experiments"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    result = {
        "experiment": name, "at": stamp, "git_sha": sha, "uncommitted_changes": bool(dirty),
        "inputs": {Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in inputs},
    } | body
    path = Path(out_dir) / f"{name}-{stamp}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=1, ensure_ascii=False)
    return path
