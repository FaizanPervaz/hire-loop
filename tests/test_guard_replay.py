"""The replay judges the AI's own words, pairs them with the right labels, and never counts silence as right."""

import json

import pytest

from experiments import guard_replay as g
from hireloop import profile as profiles
from hireloop.meanings import UNKNOWN
from hireloop.types import Field, Meaning

NEEDS = Meaning("needs_sponsorship", "JOB", "now_or_future", "positive", "this")


def row(label, meaning, **parts):
    return {"company": "acme", "label": label, "control": "input_text",
            "record": dict.fromkeys(g.PARTS) | {"meaning": meaning} | parts}


def log(tmp_path, ok, answers, labels):
    line = {"event": "ai_call", "ok": ok, "reply": json.dumps({"answers": answers}),
            "prompt": json.dumps({"questions": [{"n": n, "label": label} for n, label in enumerate(labels)]})}
    path = tmp_path / "x-full-compare.jsonl"
    path.write_text(json.dumps(line) + "\n", encoding="utf-8")
    return [path]


def test_a_missing_failed_or_invented_reply_is_no_claim(tmp_path):
    good = {"n": 0, "meaning": {"meaning": "github"}}
    invented = {"n": 1, "meaning": {"meaning": "shoe_size"}}
    found = g.recorded(log(tmp_path, True, [good, invented], ["GitHub", "Shoe", "Silence"]))
    assert found == [("GitHub", Meaning("github")), ("Shoe", UNKNOWN), ("Silence", UNKNOWN)]
    assert g.recorded(log(tmp_path, False, [good], ["GitHub"])) == [("GitHub", UNKNOWN)]


def test_equal_labels_are_paired_in_order():
    data = [row("Name", "first_name"), row("Skipped", "github"), row("Name", "last_name")]
    pairs = g.pair(data, [("Name", UNKNOWN), ("Name", UNKNOWN)])
    assert [r["record"]["meaning"] for r, _, _ in pairs] == ["first_name", "last_name"]


@pytest.mark.parametrize("reading, expected", [
    (NEEDS, ("correct", "right")), (UNKNOWN, ("unknown", "none")),
    (Meaning("work_authorized", "JOB", "now", "positive"), ("wrong", "wrong"))])
def test_a_wrong_answer_differs_from_the_labels_answer(reading, expected):
    question = row("Will you need sponsorship?", "needs_sponsorship", country="JOB", when="now_or_future",
                   polarity="positive", employer="this")
    assert g.judge(profiles.load("profiles/test.json"), question, reading) == expected


def test_an_answer_where_the_label_allows_none_is_wrong():
    assert g.judge(profiles.load("profiles/test.json"), row("Odd one", "custom"), Meaning("github"))[1] == "wrong"


def test_the_stop_rule_drops_every_work_status_reading_and_nothing_else():
    field = Field(key="q", label="Will you now or in the future need sponsorship?", control="text")
    kept = g.layers(field, NEEDS)
    assert kept["nothing"] == NEEDS and kept["stop rule"] == UNKNOWN == kept["guard and stop rule"]
    assert g.layers(field, Meaning("github"))["stop rule"] == Meaning("github")


def test_the_guard_column_really_applies_the_guard():
    field = Field(key="q", label="Are you authorized to work in Canada?", control="text")
    refused = Meaning("work_authorized", "US", "now", "positive")  # another country than the one named
    kept = g.layers(field, refused)
    assert kept["nothing"] == refused and kept["guard"] == UNKNOWN
    github = Meaning("github")
    assert g.layers(Field(key="github", label="GitHub", control="text"), github)["guard"] == github
