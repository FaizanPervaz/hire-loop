"""The offline experiment scripts, on small made-up questions."""

import json

import pytest

from experiments import meaning_eval, reuse_count, similarity
from experiments.common import ROOT, rows
from hireloop.meanings import propose


def row(company, label, meaning, country=None, when=None, polarity=None, employer=None):
    record = {"meaning": meaning, "country": country, "when": when, "polarity": polarity, "employer": employer}
    return {"company": company, "label": label, "control": "input_text", "required": True, "record": record}


AUTH = ("work_authorized", "US", "now", "positive")
DATA = [
    row("acme", "Email", "email"),
    row("acme", "Are you authorized to work in the US?", *AUTH),
    row("bolt", "Email", "email"),
    row("bolt", "Favourite colour?", "custom"),
]


def write(tmp_path, name, data):
    path = tmp_path / name
    path.write_text("".join(json.dumps(r) + "\n" for r in data), encoding="utf-8")
    return str(path)


def result(out):
    [path] = out.glob("*.json")
    return json.loads(path.read_text(encoding="utf-8"))


def test_meaning_eval_counts_and_prints_no_wording(tmp_path, capsys):
    meaning_eval.main([write(tmp_path, "q.jsonl", DATA), "--out", str(tmp_path / "out")])
    counts = result(tmp_path / "out")["sources"]["rules"]["counts"]
    assert counts["guard_on.all"] == {"correct": 3, "unknown": 1, "wrong": 0, "n": 4}
    assert counts["guard_on.legal"]["correct"] == 1
    assert "colour" not in capsys.readouterr().out


def test_meaning_eval_guard_is_the_only_difference_for_saved_wording(tmp_path):
    test = write(tmp_path, "q.jsonl", [row("cara", "Email", "custom")])
    known = write(tmp_path, "k.jsonl", [row("acme", "Email", "email")])
    meaning_eval.main([test, "--saved", known, "--out", str(tmp_path / "out")])
    counts = result(tmp_path / "out")["sources"]["saved_wording"]["counts"]
    assert counts["guard_off.all"]["wrong"] == counts["guard_on.all"]["wrong"] == 1


def test_meaning_eval_scores_recorded_proposals_through_the_guard(tmp_path):
    test = write(tmp_path, "q.jsonl", [row("acme", "Are you authorized to work in Canada?", *AUTH[:1], "CA", *AUTH[2:])])
    said = write(tmp_path, "p.jsonl", [dict(meaning="work_authorized", country="US", when="now",
                                            polarity="positive", employer=None)])
    meaning_eval.main([test, "--proposals", said, "--out", str(tmp_path / "out")])
    counts = result(tmp_path / "out")["sources"]["recorded"]["counts"]
    assert counts["guard_off.all"]["wrong"] == 1
    assert counts["guard_on.all"]["unknown"] == 1


def test_reuse_count_separates_links_and_counts_both_ways():
    found = reuse_count.count(DATA)["totals"]["all"]
    assert found == {"occurrences": 4, "occurrences_shared": 2, "distinct": 3, "distinct_shared": 1}


def test_similarity_never_matches_a_company_with_itself():
    matches = similarity.nearest(DATA, DATA, similarity.SCORES["word_overlap"])
    assert matches[0]["matched"] == "Email" and matches[0]["score"] == 1.0
    assert similarity.nearest(DATA[:2], DATA[:2], similarity.SCORES["characters"])[0]["matched"] is None


def test_similarity_threshold_excludes_wrong_legal_matches():
    matches = [{"score": 0.9, "verdict": "correct", "legal": True},
               {"score": 0.5, "verdict": "wrong", "legal": True}]
    assert 0.5 < similarity.choose(matches) <= 0.9
    assert similarity.choose([{"score": 1.0, "verdict": "wrong", "legal": True}]) is None


def test_an_empty_file_is_refused(tmp_path):
    with pytest.raises(SystemExit):
        rows(write(tmp_path, "empty.jsonl", []))


def test_rules_give_no_wrong_meaning_on_the_tuning_set():
    data = rows(ROOT / "tests" / "data" / "questions_tuning.jsonl")
    counts = meaning_eval.score(data, [propose(f, r["company"]) for f, r in zip(meaning_eval.fields(data), data)])["counts"]
    assert counts["guard_on.all"]["wrong"] == counts["guard_off.all"]["wrong"] == 0
    assert counts["guard_on.all"]["correct"] >= 100  # positive twin: rules that propose nothing must not pass
