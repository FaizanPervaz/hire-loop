"""arch B1, B2: the real AI writes "detail" beside "meaning"; and a verb that starts a line is no skill."""

import json
from pathlib import Path

import pytest

from hireloop import agent, proof

REPLY = json.loads((Path(__file__).parent / "data" / "real_split_reply.json").read_text(encoding="utf-8"))["answers"]


def test_the_real_reply_is_read_with_the_detail_beside_the_meaning():
    split = [agent.split_of(answer["meaning"], answer) for answer in REPLY]
    assert all(split) and split[0]["parts"] == ["Python", "TypeScript/JavaScript"]
    assert split[9]["places"][0] == {"name": "San Francisco", "country": "US"}


def test_the_detail_inside_the_meaning_is_read_too_and_other_meanings_have_none():
    inside = {"meaning": "has_skill", "detail": {"parts": ["Go"]}}
    assert agent.split_of(inside, {"meaning": inside}) == {"parts": ["Go"]}
    assert agent.split_of({"meaning": "city"}, {"detail": {"parts": ["Go"]}}) is None


def line(text, kind="job"):
    return [{"n": 0, "text": text, "kind": kind, "not_done": False}]


def has(part, text, listed=(), kind="job"):
    detail = {"parts": [part], "need": "any", "degree": "none", "more": []}
    return proof.has_skill(detail, f"Do you have experience with {part}?", [{"name": n} for n in listed], line(text, kind))


@pytest.mark.parametrize("part, text", [
    ("React", "React quickly to incidents in production"), ("React", "Had to react quickly to incidents"),
    ("Swift", "Swift delivery of features"), ("Excel", "We excel at support"), ("Spring", "Hired in spring"),
    ("REST APIs", "the rest apis were fine"), ("Python", "python"),
])
def test_a_word_in_other_letters_or_a_first_word_nobody_listed_proves_nothing(part, text):
    assert has(part, text) is None


@pytest.mark.parametrize("part, text, listed", [
    ("React", "Built the web app in React", ()), ("React", "React and TypeScript front end", ("React",)),
    ("web APIs", "Designed Web APIs for partners", ()), ("WebSockets", "Built a WebSocket feed", ()),
    ("real-time data", "Pipelines for real-time data", ()),
])
def test_the_skill_itself_still_proves(part, text, listed):
    assert has(part, text, listed)


def test_the_one_skill_rule_keeps_the_capitals_the_question_wrote():
    """arch: "experience with Excel" asked for "excel" and was proven by "excel at teamwork"."""
    from hireloop import skills

    label = "Do you have experience with Excel?"
    assert skills.question(label)[1] == "excel"  # what the rule gives: the code has to take the written form
    assert has("Excel", "I excel at teamwork") is None and has("Excel", "Reports built in Excel")
