"""E1: where the baseline's tokens go. ``python -m experiments.token_split runs/``

Input, cache and output totals are measured. Their split among the system text and
the four prompt parts is an ESTIMATE, by character count.
"""

import json
import sys
from pathlib import Path

from hireloop.runlog import read_run

PARTS = ("system", "task", "profile", "page", "history")


def split(call: dict) -> dict | None:
    """Estimated input tokens per part for one call, or None when tokens are unknown."""
    if call.get("tokens_known") is not True:
        return None
    try:
        prompt = json.loads(call["prompt"])
        sizes = {name: len(json.dumps(prompt[name], ensure_ascii=False)) for name in PARTS[1:]}
    except (ValueError, KeyError, TypeError):
        return None
    sizes["system"] = len(call.get("system") or "")
    measured = call["input_tokens"] + call["cache_read_tokens"] + call["cache_write_tokens"]
    return {name: measured * sizes[name] / sum(sizes.values()) for name in PARTS}


def totals(runs_dir) -> tuple[dict, int, int, int]:
    """(estimated input tokens per part, measured output tokens, calls used, calls left out)."""
    parts, output, used, left = dict.fromkeys(PARTS, 0.0), 0, 0, 0
    for path in sorted(Path(runs_dir).glob("*.jsonl")):
        for line in read_run(path)[0]:
            if line.get("event") != "ai_call" or line.get("purpose") != "baseline_step":
                continue
            found = split(line)
            if found is None:
                left += 1
                continue
            used += 1
            output += line["output_tokens"]
            for name in PARTS:
                parts[name] += found[name]
    return parts, output, used, left


def main(argv: list[str] | None = None) -> int:
    parts, output, used, left = totals((argv or sys.argv[1:])[0])
    if not used:
        print("no baseline calls with known tokens")
        return 1
    total = sum(parts.values()) + output
    print(f"{used} baseline calls ({left} left out: tokens unknown or prompt unreadable)")
    for name, value in parts.items():
        print(f"{name:8} {value:10.0f}  {value / total:6.1%}  estimate, by characters")
    print(f"{'output':8} {output:10.0f}  {output / total:6.1%}  measured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
