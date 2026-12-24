"""The AI writes wording patterns once per meaning; code keeps only those that prove right.

    python -m experiments.patterns learn --out FILE            one logged AI call, sees no question
    python -m experiments.patterns filter FILE TUNING          score all, keep the proven ones
    python -m experiments.patterns score FILE TEST             kept patterns beside the rules

A pattern is data: {"all": [[phrase, ...], ...], "none": [phrase, ...], "max_words": n}. Every
group in "all" needs one of its phrases, no phrase of "none" may appear. A phrase may end in "*".
"""

import argparse
import json
import re
import sys
from pathlib import Path

from experiments.common import PARTS, ROOT, rows, write_result
from hireloop import ai
from hireloop.meanings import KINDS, understand
from hireloop.runlog import RunLog, totals
from hireloop.text import normalise
from hireloop.types import Field

ABOUT = {
    "preferred_name": "the name the applicant likes to be called",
    "address": "street address", "city": "city of residence", "state": "state or province of residence",
    "postal_code": "postal or zip code", "current_location": "where the applicant is now, in general",
    "country_of_residence": "which country the applicant lives in",
    "linkedin": "LinkedIn profile only", "github": "GitHub profile only",
    "website": "personal website or portfolio only", "other_links": "other links, or several kinds of links at once",
    "contact_preference": "how the applicant wants to be contacted",
    "current_company": "name of the current or latest employer", "current_title": "current or latest job title",
    "years_experience": "total years of work experience, not in one field",
    "languages": "human languages spoken", "education": "degree or school",
    "start_date": "earliest date the applicant can start", "notice_period": "length of notice at the current job",
    "salary_expectation": "pay the applicant wants",
    "willing_to_relocate": "yes/no: willing to move, or based there or willing to move",
    "willing_onsite": "yes/no: willing to work in an office on some or all days",
    "work_location": "where the applicant plans to work from", "preferred_office": "which office the applicant prefers",
    "how_heard": "how the applicant learned about the job or company",
    "referral": "who referred the applicant",
    "prior_employment": "yes/no: has the applicant worked at this company before",
    "prior_interview": "yes/no: has the applicant interviewed at this company before",
    "product_user": "yes/no: has the applicant used this company's product",
    "additional_info": "anything else the applicant wants to add",
    "why_company": "why the applicant wants to join this company", "why_role": "why the applicant wants this role",
}
# The parts a pattern stands for. Anything else a question could mean is not covered.
_PAST = {"country": None, "when": "past", "polarity": "positive", "employer": "this"}
_YES = {"country": None, "when": None, "polarity": "positive", "employer": None}
_PLAIN = dict.fromkeys(("country", "when", "polarity", "employer"))
RECORDS = {"prior_employment": _PAST, "prior_interview": _PAST, "product_user": _YES | {"employer": "this"},
           "willing_to_relocate": _YES, "willing_onsite": _YES}

SYSTEM = (
    "You write wording patterns that recognise questions on job application forms. Precision matters more than "
    "coverage: a pattern must never match a question with another meaning. Text is lower case without punctuation; "
    "the employer's name is written {company}. A pattern is {\"all\": [[phrases], ...], \"none\": [phrases], "
    "\"max_words\": n}: each group in all must have one of its phrases in the text, and no phrase in none may appear. "
    "A phrase is one to four words; a final * matches any ending. Write 3 to 5 patterns per meaning, for different "
    "ways to ask. Reply with JSON only: {\"meaning\": [pattern, ...], ...}."
)
_WORDS = {"type": "array", "items": {"type": "string"}}
_PATTERN = {"type": "object", "required": ["all", "none", "max_words"], "additionalProperties": False,
            "properties": {"all": {"type": "array", "minItems": 1, "items": _WORDS | {"minItems": 1}},
                           "none": _WORDS, "max_words": {"type": "integer"}}}
SCHEMA = {"type": "object", "additionalProperties": False,
          "properties": {name: {"type": "array", "items": _PATTERN} for name in ABOUT}}

# Refused before any pattern is tried: legal and consent wording, and anything that may turn "yes" round.
_KEEP_OUT = re.compile(
    r"\b(?:sponsor\w*|visas?|authori[sz]\w*|legal\w*|eligible|entitled|citizen\w*|export|sanction\w*|government"
    r"|convict\w*|compete|consent|acknowledge\w*|agree\w*|privacy|certify|confirm|policy|not|no|never|unable|cannot"
    r"|without|unless|except)\b")


def _has(phrase: str, text: str) -> bool:
    phrase = phrase.strip().lower()
    end = r"\w*" if phrase.endswith("*") else ""
    body = phrase.rstrip("*")
    return bool(body) and re.search(rf"(?<!\w){re.escape(body)}{end}(?!\w)", text) is not None


def matches(pattern: dict, text: str) -> bool:
    """Whether the normalised text fits the pattern."""
    return (len(text.split()) <= pattern["max_words"]
            and all(any(_has(p, text) for p in group) for group in pattern["all"])
            and not any(_has(p, text) for p in pattern["none"]))


def record(meaning: str) -> dict:
    """The full meaning record a pattern of this meaning stands for."""
    return {"meaning": meaning} | RECORDS.get(meaning, _PLAIN)


def read(patterns: list[dict], text: str) -> str | None:
    """The one meaning the patterns give, or None for none, several, or kept-out wording."""
    if _KEEP_OUT.search(text):
        return None
    found = {p["meaning"] for p in patterns if matches(p, text)}
    return found.pop() if len(found) == 1 else None


def prepare(data: list[dict]) -> list[dict]:
    """Each question with its key and whether today's rules know it."""
    out = []
    for row in data:
        key = normalise(row["label"], row["company"])
        known = understand(Field(key=key, label=row["label"], control="text"), row["company"]).meaning != "unknown"
        out.append(row | {"key": key, "known": known})
    return out


def right(meaning: str, row: dict) -> bool:
    """Equal in all five parts."""
    return all(record(meaning)[part] == row["record"][part] for part in PARTS)


def judge(patterns: list[dict], data: list[dict]) -> list[dict]:
    """The patterns with their correct and wrong counts, each scored alone."""
    out = []
    for pattern in patterns:
        hit = [r for r in data if read([pattern], r["key"])]
        good = sum(right(pattern["meaning"], r) for r in hit)
        out.append(pattern | {"correct": good, "wrong": len(hit) - good})
    return out


def proven(judged: list[dict]) -> list[dict]:
    """At least one correct match and no wrong one."""
    return [p for p in judged if p["correct"] and not p["wrong"]]


def score(patterns: list[dict], data: list[dict]) -> dict:
    """Counts for the patterns together, only on questions the rules do not know."""
    left = [r for r in data if not r["known"]]
    got = [(r, m) for r in left if (m := read(patterns, r["key"]))]
    wrong = [(r, m) for r, m in got if not right(m, r)]
    return {"questions": len(data), "known_to_rules": len(data) - len(left), "extra_correct": len(got) - len(wrong),
            "extra_wrong": len(wrong),
            "extra_wrong_legal_or_consent": sum(KINDS.get(r["record"]["meaning"]) in ("legal", "consent") for r, _ in wrong),
            "wrong_items": [{"label": r["label"], "read_as": m, "is": r["record"]["meaning"]} for r, m in wrong]}


def halves(patterns: list[dict], data: list[dict]) -> list[dict]:
    """Choose on half the companies, score on the other half, then swap."""
    names = sorted({r["company"] for r in data})
    parts = [[r for r in data if names.index(r["company"]) % 2 == side] for side in (0, 1)]
    return [score(proven(judge(patterns, parts[a])), parts[b]) for a, b in ((0, 1), (1, 0))]


def learn(out: Path, runs_dir="runs") -> dict:
    """The one AI call. It is given meaning names and descriptions, never a question."""
    log = RunLog(runs_dir, site="experiment", company="patterns", counter=sys.stderr)
    log.write("run_start", agent="experiment", experiment="patterns", model=ai.MODEL)
    try:
        reply = ai.ask(purpose="understand", system=SYSTEM, prompt=json.dumps(ABOUT), schema=SCHEMA, log=log,
                       timeout_s=280)
    except ai.AIError as failed:
        log.end(outcome="failed", reason=failed.kind)
        raise SystemExit(f"no patterns: {failed}")
    log.end(outcome="ready")
    body = {"schema": 1, "run_id": log.run_id, "learning_cost": totals(log.lines),
            "patterns": [{"meaning": name} | p for name, found in reply.items() for p in found]}
    with out.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(body, file, indent=1)
    return body


def main(argv: list[str] | None = None) -> None:
    """Run one of the three steps and print counts."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    one = steps.add_parser("learn")
    one.add_argument("--out", type=Path, required=True)
    for name in ("filter", "score"):
        step = steps.add_parser(name)
        step.add_argument("file", type=Path)
        step.add_argument("questions", type=Path)
        step.add_argument("--out", type=Path, default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    if args.step == "learn":
        body = learn(args.out)
        print(len(body["patterns"]), "patterns; learning cost", body["learning_cost"])
        return
    body = json.loads(args.file.read_text(encoding="utf-8"))
    data = prepare(rows(args.questions))
    if args.step == "score":
        result = score(body["patterns"], data)
    else:
        judged = judge(body["patterns"], data)
        kept = proven(judged)
        result = {"all_raw": score(body["patterns"], data), "kept": score(kept, data),
                  "halves": halves(body["patterns"], data), "patterns": len(judged), "kept_count": len(kept),
                  "untested": sum(not p["correct"] and not p["wrong"] for p in judged),
                  "refused": sum(p["wrong"] > 0 for p in judged)}
        target = args.file.with_name(args.file.stem + "-kept.json")
        with target.open("x", encoding="utf-8", newline="\n") as file:
            json.dump(body | {"patterns": kept, "chosen_on": args.questions.name}, file, indent=1)
    print(json.dumps(result, indent=1))
    print(write_result(args.out, "patterns_" + args.step, [args.file, args.questions], result))


if __name__ == "__main__":
    main()
