"""The end of a run: nothing is asked, and one box stands in one list (ini-51r.46 S1)."""

from hireloop.app import view


def step(kind, target, ok=True, method="rule", **detail):
    return {"event": "step", "kind": kind, "target": target, "method": method, "ok": ok,
            "detail": {"label": target, "occurrence": 0} | detail}


def card(*steps, outcome="needs_person"):
    lines = [{"event": "run_start", "job": {"url": "u"}, "agent": "learn"}, *steps,
             {"event": "run_end", "outcome": outcome, "reason": "x"}]
    return view.summary(lines)


def test_a_box_that_is_still_open_is_not_also_listed_as_filled():
    """qa1: "Current location: Karachi" stood as filled and as still needed."""
    said = card(step("fill", "location", actual="Karachi"),
                step("answer", "location", ok=False, required=True, why="no answer for required contact question"))
    assert said["filled"] == [] and [q["label"] for q in said["open"]] == ["location"]


def test_an_optional_box_with_nothing_is_listed_blank_and_a_filled_one_is_not():
    said = card(step("answer", "twitter", ok=False, required=False),
                step("answer", "name", required=True), step("fill", "name", actual="Robin"), outcome="ready")
    assert said["blank"] == ["twitter"] and [f["label"] for f in said["filled"]] == ["name"]
