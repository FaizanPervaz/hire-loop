"""The apprentice: a small local model trained once on AI-labelled public questions.

    python -m experiments.apprentice label QUESTIONS --out FILE   AI labels each distinct wording once
    python -m experiments.apprentice test LABELS TUNING           train, fix thresholds, score on tuning

The AI cost is a learning cost, logged through ai.ask. Nothing here costs tokens when it answers.
"""

import argparse
import json
import random
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.common import PARTS, ROOT, rows, write_result
from experiments.patterns import _KEEP_OUT, RECORDS
from hireloop import ai
from hireloop.meanings import KINDS, guard, understand
from hireloop.runlog import RunLog, totals
from hireloop.text import normalise
from hireloop.types import Field, Meaning

SEED = 32
BATCH = 80
MAX_WRONG = 0.01
ANSWERS = {"contact", "document", "work", "logistics", "essay"}
SHAPES = ("plain", "yesno", "other_employer", "named_country")
NAMES = sorted({*KINDS, "custom", "unknown"})

SYSTEM = (
    "You label questions from job application forms. For each numbered question reply with i (its number), m (one "
    "meaning from the list) and s (its shape). Text is normalised; the employer's name is {company}. Meanings are "
    "never stretched: 'custom' is one understandable question no listed meaning covers, 'unknown' is two or more "
    "different asks or a question unclear on its own. Years or skill in one particular field is custom; "
    "years_experience is total experience. 'Based in X or willing to relocate' is willing_to_relocate. 'Authorized to "
    "work for any employer' is authorized_without_sponsorship. Several kinds of links, or an unspecific link or "
    "portfolio, is other_links. Shape: other_employer if it asks about a named company that is not {company}; "
    "named_country if it names a country; yesno if it is answered by yes or no; otherwise plain. "
    'Reply with JSON only: {"labels": [{"i": 1, "m": "...", "s": "..."}, ...]}. Meanings: ' + " ".join(NAMES)
)
SCHEMA = {"type": "object", "required": ["labels"], "properties": {"labels": {"type": "array", "items": {
    "type": "object", "required": ["i", "m", "s"],
    "properties": {"i": {"type": "integer"}, "m": {"type": "string"}, "s": {"type": "string"}}}}}}


def key_of(row: dict) -> str:
    """The normalised wording, with the employer's shown name and board name taken out."""
    key = normalise(row["label"], row.get("name") or row["company"])
    board = normalise(row["company"], "")
    # Never normalise twice: that would strip the braces of {company}.
    return re.sub(rf"(?<![\w{{]){re.escape(board)}(?![\w}}])", "{company}", key) if len(board) > 3 else key


def batches(keys: list[str]) -> list[list[str]]:
    """The wordings in fixed order, split into equal calls."""
    return [keys[i:i + BATCH] for i in range(0, len(keys), BATCH)]


def read_labels(batch: list[str], reply: dict) -> dict[str, tuple[str, str]]:
    """Labels by wording. A number that is missing, repeated or out of range,
    or a name outside the lists, gives no label and spoils no other."""
    seen = defaultdict(list)
    for item in reply["labels"]:
        seen[item["i"]].append((item["m"], item["s"]))
    return {key: seen[n][0] for n, key in enumerate(batch, 1) if len(seen[n]) == 1
            and seen[n][0][0] in NAMES and seen[n][0][1] in SHAPES}


def recover(questions: list[dict], logs: list[Path]) -> tuple[dict, list[dict]]:
    """Labels from logged replies that were paid for but refused, and what they cost."""
    keys, labels, costs = sorted({key_of(row) for row in questions} - {""}), {}, []
    sent = {"\n".join(f"{n}. {key}" for n, key in enumerate(batch, 1)): batch for batch in batches(keys)}
    for path in logs:
        lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        costs.append(totals(lines))
        for line in lines:
            if line["event"] == "ai_call" and line.get("prompt") in sent:
                labels.update(read_labels(sent[line["prompt"]], json.loads(line["reply"])))
    return labels, costs


def label(questions: list[dict], out: Path, budget: int, runs_dir="runs", workers=5, earlier=None) -> dict:
    """Label every distinct wording once, skipping earlier labels; stop before the token budget is passed."""
    earlier = earlier or {}
    keys = sorted({key_of(row) for row in questions} - {""} - earlier.keys())
    work, costs, labels = batches(keys), [], {}

    def one(batch):
        spent = sum(c["total_tokens"] or 0 for c in costs)
        if spent + workers * 8000 > budget or any(not c["tokens_known"] for c in costs):
            return False
        log = RunLog(runs_dir, site="experiment", company="apprentice", counter=sys.stderr)
        log.write("run_start", agent="experiment", experiment="apprentice_label", model=ai.MODEL)
        try:
            reply = ai.ask(purpose="understand", system=SYSTEM, schema=SCHEMA, log=log, timeout_s=200,
                           prompt="\n".join(f"{n}. {key}" for n, key in enumerate(batch, 1)))
            labels.update(read_labels(batch, reply))
            log.end(outcome="ready")
        except ai.AIError as failed:
            log.end(outcome="failed", reason=failed.kind)
        costs.append(totals(log.lines))
        return True

    with ThreadPoolExecutor(workers) as pool:
        done = list(pool.map(one, work))
    body = {"schema": 1, "distinct": len(keys), "labelled": len(labels), "batches": len(work),
            "batches_not_sent": done.count(False),
            "learning_cost": {"ai_calls": sum(c["ai_calls"] for c in costs), "tokens_known": all(c["tokens_known"] for c in costs),
                              "total_tokens": sum(c["total_tokens"] or 0 for c in costs)},
            "labels": {key: list(value) for key, value in sorted((earlier | labels).items())}}
    with out.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(body, file, indent=0, ensure_ascii=False)
    return body


def record(meaning: str, shape: str) -> dict:
    """The five parts an answer stands for."""
    parts = RECORDS.get(meaning) or dict.fromkeys(("country", "when", "polarity", "employer"))
    if meaning not in RECORDS and shape == "yesno":
        parts = parts | {"polarity": "positive"}
    return {"meaning": meaning} | parts


def allowed(key: str, meaning: str) -> bool:
    """Whether the apprentice may answer this wording with this meaning at all."""
    if KINDS.get(meaning) not in ANSWERS or _KEEP_OUT.search(key):
        return False
    if meaning == "state":
        return re.search(r"\b(?:state|province)\b", key) is not None
    if meaning == "country_of_residence":
        return re.search(r"\bcountry\b", key) is not None
    if meaning in ("prior_employment", "prior_interview", "product_user"):
        return re.search(r"\{company\}|\b(?:us|here|this company|our)\b", key) is not None
    return True


def shape_of(key: str) -> str:
    """A yes/no question starts with a yes/no verb."""
    return "yesno" if re.match(r"(?:do|does|did|are|is|have|has|can|could|will|would)\b", key) else "plain"


def answer(key: str, meaning: str, sure: float, threshold: float) -> dict | None:
    """The full record, or None when not sure, not allowed or refused by the guard."""
    if sure < threshold or not allowed(key, meaning):
        return None
    got = record(meaning, shape_of(key))
    if guard(Field(key=key, label=key, control="text"), Meaning(**got)).meaning == "unknown":
        return None
    return got


def words_model(texts, targets):
    """Word and character features with logistic regression."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline, make_union
    model = make_pipeline(
        make_union(TfidfVectorizer(ngram_range=(1, 2), token_pattern=r"[^\s]+", sublinear_tf=True),
                   TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=2)),
        LogisticRegression(C=20, max_iter=400, random_state=SEED))
    return model.fit(texts, targets)


class VectorModel:
    """bge-small vectors with logistic regression."""

    vectors: dict = {}

    def __init__(self, texts, targets):
        from sklearn.linear_model import LogisticRegression
        self.model = LogisticRegression(C=20, max_iter=400, random_state=SEED).fit(self.embed(texts), targets)
        self.classes_ = self.model.classes_

    @classmethod
    def embed(cls, texts):
        """Vectors, each wording computed once."""
        new = [t for t in dict.fromkeys(texts) if t not in cls.vectors]
        if new:
            from fastembed import TextEmbedding
            cls.vectors.update(zip(new, TextEmbedding("BAAI/bge-small-en-v1.5", cache_dir=cls.cache).embed(new)))
        return [cls.vectors[t] for t in texts]

    def predict_proba(self, texts):
        """Class probabilities."""
        return self.model.predict_proba(self.embed(texts))


def guesses(model, keys: list[str]) -> list[tuple[str, str, float]]:
    """Each wording with its best meaning and how sure the model is."""
    return [(key, str(model.classes_[p.argmax()]), float(p.max())) for key, p in zip(keys, model.predict_proba(keys))] if keys else []


def fix_threshold(found, truth) -> tuple[float | None, int, int]:
    """The lowest threshold with at most MAX_WRONG among the answered, on calibration only."""
    scored = []
    for key, meaning, sure in found:
        got = answer(key, meaning, sure, 0)
        if got:
            scored.append((sure, truth[key][1] in ("plain", "yesno") and got == record(truth[key][0], shape_of(key))))
    best = (None, 0, 0)
    for limit in sorted({s for s, _ in scored}, reverse=True):
        taken = [ok for s, ok in scored if s >= limit]
        if taken.count(False) <= MAX_WRONG * len(taken):
            best = (limit, len(taken), taken.count(False))
    return best


def score(model, threshold, data: list[dict]) -> dict:
    """Counts on hand-labelled questions the rules do not know, and forms that need no AI."""
    left, out, free = [r for r in data if not r["known"]], defaultdict(int), {r["company"]: True for r in data}
    wrong = []
    for row, (key, meaning, sure) in zip(left, guesses(model, [r["key"] for r in left])):
        got = answer(key, meaning, sure, threshold) if threshold is not None else None
        good = got is not None and all(got[p] == row["record"][p] for p in PARTS)
        out["unknown" if got is None else "correct" if good else "wrong"] += 1
        if got and not good:
            wrong.append({"label": row["label"], "read_as": got, "is": row["record"], "sure": round(sure, 3)})
        if row["required"] and not good:
            free[row["company"]] = False
    return {"left_by_rules": len(left), "correct": out["correct"], "wrong": out["wrong"], "unknown": out["unknown"],
            "forms_all_required_right": sum(free.values()), "forms": len(free), "wrong_items": wrong}


def test(questions: list[dict], labels: dict, tuning: list[dict], cache: str) -> dict:
    """Every candidate at every size: train, fix the threshold on calibration, score once."""
    VectorModel.cache = cache
    names = sorted({r["company"] for r in questions})
    random.Random(SEED).shuffle(names)
    held = set(names[:len(names) // 5])
    pool = names[len(names) // 5:]
    of = defaultdict(set)
    for row in questions:
        if key_of(row) in labels:
            of[row["company"]].add(key_of(row))
    data = [r | {"key": key_of(r)} for r in tuning]
    for row in data:
        row["known"] = understand(Field(key=row["key"], label=row["label"], control="text"), row["company"]).meaning != "unknown"
    results = []
    for size in [n for n in (40, 80, 160) if n < len(pool)] + [len(pool)]:
        train = sorted(set().union(*(of[c] for c in pool[:size])))
        calibration = sorted(set().union(*(of[c] for c in held)) - set(train))
        targets = [labels[k][0] for k in train]
        for name, make in (("words", words_model), ("vectors", VectorModel)):
            model = make(train, targets)
            limit, answered, wrong = fix_threshold(guesses(model, calibration), labels)
            results.append({"candidate": name, "train_companies": size, "train_wordings": len(train),
                            "calibration_wordings": len(calibration), "threshold": limit,
                            "calibration_answered": answered, "calibration_wrong": wrong,
                            "tuning": score(model, limit, data)})
    return {"companies": len(names), "calibration_companies": len(held), "results": results}


def agreement(labels: dict, tuning: list[dict]) -> dict:
    """How often the AI's blind label equals the hand label, on the tuning questions."""
    pairs = [(r["record"]["meaning"], labels[key_of(r)][0], r["label"]) for r in tuning if key_of(r) in labels]
    return {"compared": len(pairs), "same_meaning": sum(a == b for a, b, _ in pairs),
            "differ": [{"hand": a, "ai": b, "label": q} for a, b, q in pairs if a != b]}


def main(argv: list[str] | None = None) -> None:
    """Label or test, and print counts."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    one = steps.add_parser("label")
    one.add_argument("questions", type=Path)
    one.add_argument("--out", type=Path, required=True)
    one.add_argument("--budget", type=int, required=True)
    one.add_argument("--earlier", type=Path)
    two = steps.add_parser("test")
    for name in ("questions", "labels", "tuning", "tuning_labels"):
        two.add_argument(name, type=Path)
    two.add_argument("--models", required=True)
    two.add_argument("--out", type=Path, default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    if args.step == "label":
        earlier = json.loads(args.earlier.read_text(encoding="utf-8"))["labels"] if args.earlier else None
        body = label(rows(args.questions), args.out, args.budget, earlier=earlier)
        print({k: v for k, v in body.items() if k != "labels"})
        return
    labels = json.loads(args.labels.read_text(encoding="utf-8"))
    blind = json.loads(args.tuning_labels.read_text(encoding="utf-8"))
    tuning = rows(args.tuning)
    result = {"learning_cost": [labels["learning_cost"], blind["learning_cost"]],
              "ai_against_hand": agreement(blind["labels"], tuning),
              **test(rows(args.questions), labels["labels"], tuning, args.models)}
    print(json.dumps(result, indent=1, ensure_ascii=True))
    print(write_result(args.out, "apprentice", [args.questions, args.labels, args.tuning, args.tuning_labels], result))


if __name__ == "__main__":
    main()
