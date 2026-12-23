"""E7: accept the answer of the most similar known question when its score passes a threshold.

The threshold comes from the known (tuning) file only, each company matched against the others.
Prints counts only.
"""

import argparse
from difflib import SequenceMatcher

from experiments.common import PARTS, ROOT, rows, write_result
from hireloop.meanings import KINDS
from hireloop.text import normalise


def _words(a: str, b: str) -> float:
    x, y = set(a.split()), set(b.split())
    return len(x & y) / len(x | y) if x | y else 0.0


def _characters(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


SCORES = {"word_overlap": _words, "characters": _characters}
STEPS = [n / 100 for n in range(0, 101)]


def nearest(data: list[dict], known: list[dict], score) -> list[dict]:
    """For each question, the most similar known question from another company."""
    saved = [(normalise(r["label"], r["company"]), r) for r in known]
    matches = []
    for row in data:
        key = normalise(row["label"], row["company"])
        best, found = max(((score(key, k), r) for k, r in saved if r["company"] != row["company"]),
                          key=lambda pair: pair[0], default=(0.0, None))
        expected = row["record"]
        got = found["record"] if found else {"meaning": "unknown"}
        right = got["meaning"] != "unknown" and all(got[p] == expected[p] for p in PARTS)
        matches.append({
            "company": row["company"], "label": row["label"], "matched": found and found["label"], "score": best,
            "verdict": "unknown" if got["meaning"] == "unknown" else "correct" if right else "wrong",
            "legal": "legal" in (KINDS.get(expected["meaning"]), KINDS.get(got["meaning"])),
        })
    return matches


def at(matches: list[dict], threshold: float) -> dict:
    """Counts when only matches scoring at least `threshold` are accepted."""
    found = [(m["verdict"] if m["score"] >= threshold else "unknown", m["legal"]) for m in matches]
    counts = {v: sum(verdict == v for verdict, _ in found) for v in ("correct", "unknown", "wrong")}
    return counts | {"wrong_legal": sum(v == "wrong" and legal for v, legal in found), "n": len(found)}


def choose(matches: list[dict]) -> float | None:
    """Most correct with no wrong legal match; None when no threshold gives a correct one."""
    safe = [(at(matches, t)["correct"], t) for t in STEPS if at(matches, t)["wrong_legal"] == 0]
    correct, threshold = max(safe, key=lambda pair: (pair[0], pair[1]), default=(0, None))
    return threshold if correct else None


def main(argv: list[str] | None = None) -> None:
    """Choose on the known file, then score the test file once."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--known", required=True)
    parser.add_argument("--test", required=True)
    parser.add_argument("--out", default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    known, test = rows(args.known), rows(args.test)
    results = {}
    for name, score in SCORES.items():
        threshold = choose(nearest(known, known, score))
        matches = nearest(test, known, score)
        results[name] = {
            "threshold": threshold,
            "at_threshold": None if threshold is None else at(matches, threshold),
            "curve": [{"threshold": t} | at(matches, t) for t in STEPS],
            "items": matches,
        }
        print(f"{name}: threshold={threshold} " +
              ("no threshold gives a correct match without a wrong legal one" if threshold is None else
               " ".join(f"{k}={v}" for k, v in results[name]["at_threshold"].items())))
    print(write_result(args.out, "similarity", [args.known, args.test], {"scores": results}))


if __name__ == "__main__":
    main()
