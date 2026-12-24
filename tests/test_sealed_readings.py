"""The sealed test's script: the same reply judged four ways, totals only, nothing of it in the repo. Stand-in AI."""

import json

import pytest

from experiments import sealed_readings
from hireloop import ai

NONE = {"country": None, "when": None, "polarity": None, "employer": None}
SPONSOR = {"meaning": "needs_sponsorship", "country": "US", "when": "now_or_future", "polarity": "positive", "employer": None}
ROWS = [  # invented
    ("Will you now or in the future require zorp visa sponsorship to work in the United States?", SPONSOR, "No", SPONSOR),
    # Read as its opposite: the reply claims "yes" affirms the need, the wording denies it. The guard must refuse it.
    ("Can you work in the United States without needing visa sponsorship now or in the future?", SPONSOR | {"polarity": "negative"},
     "Yes", SPONSOR),
    ("Do you hold a zorp licence?", NONE | {"meaning": "custom"}, "stop", NONE | {"meaning": "at_least_18", "polarity": "positive"}),
    ("Do you enjoy walking by rivers?", NONE | {"meaning": "custom"}, "stop", NONE | {"meaning": "unknown"}),
]


@pytest.fixture
def sealed(tmp_path, monkeypatch, capsys):
    file = tmp_path / "wordings.jsonl"
    file.write_text("\n".join(json.dumps({"id": n, "kind": "flipped", "text": text, "options": ["Yes", "No"], "record": record,
                                          "answer": answer}) for n, (text, record, answer, _) in enumerate(ROWS)), encoding="utf-8")

    def go(fails=0, *more):
        left = [fails]

        def ask(**call):
            if left[0]:
                left[0] -= 1
                raise ai.AIError("timeout")
            by_text = {text: said for text, _, _, said in ROWS}
            return {"answers": [{"n": q["n"], "meaning": by_text[q["label"]], "options": {}}
                                for q in json.loads(call["prompt"])["questions"]]}
        monkeypatch.setattr(sealed_readings.agent.ai, "ask", ask)
        sealed_readings.main([str(file), "--profile", str(sealed_readings.ROOT / "profiles" / "test.json"),
                              "--private", str(tmp_path / "private"), "--out", str(tmp_path / "out"), *more])
        printed = capsys.readouterr().out
        made = list((tmp_path / "out").glob("*.json"))
        return printed, json.loads(made[0].read_text(encoding="utf-8")) if made else None
    return go


def test_the_same_reply_is_judged_with_and_without_the_guard_and_the_stop_rule(sealed):
    _, result = sealed()
    ways = {name: c["answer"] for name, c in result["counts"]["all"].items()}
    assert ways["nothing"] == {"right": 1, "WRONG": 2, "none": 1}
    assert ways["guard"] == {"right": 1, "none": 3}
    assert ways["stop rule"] == {"WRONG": 1, "none": 3}  # the licence question is no work status
    assert ways["guard and stop rule"] == {"none": 4}
    assert result["effect"]["guard"] == {"wrong answers removed": 2, "right answers refused": 0}


def test_no_wording_leaves_the_private_folder(sealed):
    printed, result = sealed()
    for text, *_ in ROWS:
        assert text not in printed and text not in json.dumps(result)


def test_a_failed_call_is_made_again_once_and_then_counts_as_nothing_read(sealed):
    _, result = sealed(1)
    assert result["counts"]["all"]["nothing"]["answer"]["WRONG"] == 2
    printed, _ = sealed(2)
    assert "failed twice: ai not available" in printed


def test_the_check_asks_no_ai_and_writes_no_result(sealed):
    printed, result = sealed(9, "--check")
    assert result is None and "4 questions" in printed


def test_a_private_folder_inside_the_repo_is_refused(tmp_path):
    with pytest.raises(SystemExit):
        sealed_readings.main(["x", "--profile", "y", "--private", str(sealed_readings.ROOT / "evidence")])
