"""The four policies do what they say, and an attempt is judged by the whole form."""

import json
import threading
from concurrent.futures import ProcessPoolExecutor

import pytest

from experiments import bandit_compare as b
from experiments.local_form import AUTHORIZED, PATH, SPONSORSHIP, build
from experiments.local_form.__main__ import make_server
from hireloop.browser import open_page
from hireloop.controls import Controls


def world(change_at):
    """"a" works until the change, "b" always."""
    return lambda way, number: (way == "b" or number < change_at, 0.1)


def ways(policy, change_at=3, times=8, order=("a", "b"), seed=0):
    return "".join(h["way"] for h in b.play(b.Learner(policy, order, seed), world(change_at), times))


def test_the_simple_policies_do_what_their_names_say():
    assert ways("always_first") == "aaaaaaaa"
    assert ways("take_turns") == "abababab"
    assert ways("switch_after_failure") == "aaaabbbb"  # one failure, then the other way


def test_the_bandit_is_repeatable_and_leaves_a_way_that_broke():
    assert ways("thompson", 30, 90, seed=1) == ways("thompson", 30, 90, seed=1) != ways("thompson", 30, 90, seed=2)
    assert ways("thompson", 30, 90, seed=1)[-20:].count("b") >= 17


def test_unknown_policies_and_no_ways_are_refused():
    for policy, some in (("guess", ("a",)), ("thompson", ())):
        with pytest.raises(ValueError):
            b.Learner(policy, some)


def test_the_summary_counts_failures_and_what_a_change_cost():
    history = b.play(b.Learner("switch_after_failure", ("a", "b")), world(5), 12)
    assert b.summary(history, 5) == {"attempts": 12, "failed": 1, "failed_after_change": 1, "lost_after_change": 1,
                                     "seconds": 1.2}
    never = b.play(b.Learner("always_first", ("a", "b")), world(5), 12)
    assert b.summary(never, 5)["lost_after_change"] is None and b.summary(never, 5)["failed"] == 7


@pytest.fixture(scope="module")
def form():
    server = make_server((), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with open_page() as page:
        yield page, f"http://127.0.0.1:{server.server_port}{PATH}"
    server.shutdown()
    server.server_close()


def option(ident):
    return next(f for f in build()[0] if f["id"] == ident)["options"][0]


def test_the_wrong_field_scores_nothing_although_it_reads_back(form):
    page, url = form
    page.goto(url)
    picked = Controls(page, timeout_ms=1500).open_then_pick([{"by": "id", "value": SPONSORSHIP}], option(SPONSORSHIP))
    assert b.holds_only(page, SPONSORSHIP, picked) and not b.holds_only(page, AUTHORIZED, picked)


def test_a_value_left_in_any_other_kind_of_field_scores_nothing(form):
    page, url = form
    page.goto(url)
    Controls(page, timeout_ms=1500).open_then_pick([{"by": "id", "value": AUTHORIZED}], option(AUTHORIZED))
    assert b.holds_only(page, AUTHORIZED, option(AUTHORIZED))
    page.fill("#first_name", option(AUTHORIZED))
    assert not b.holds_only(page, AUTHORIZED, option(AUTHORIZED))


def test_one_series_on_the_copy_meets_the_change_and_logs_every_attempt(tmp_path):
    with ProcessPoolExecutor(1) as pool:  # a browser of its own, as in the experiment
        row = pool.submit(b.one, "find", ("id", "label"), "switch_after_failure", 0, 3, tmp_path).result()
    assert row["ways"] == ["id"] * 4 + ["label"] * 2 and row["failed"] == 1
    lines = [json.loads(x) for x in (tmp_path / f"{row['run_id']}.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines[0]["agent"] == "train" and sum(x["event"] == "step" for x in lines) == 6


def test_every_policy_meets_the_same_luck_in_the_scripted_part():
    rows = b.scripted(phase=5, worlds=2)
    assert len(rows) == 3 * 2 * 2 * 4
    assert rows == b.scripted(phase=5, worlds=2)
