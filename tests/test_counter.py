"""The live counter moves during a run, stays out of a question's way, and works without a terminal."""

import io
import time

from hireloop import ai
from hireloop.runlog import RunLog
from tests.test_assist import BODY, Person, answers
from tests.test_agent import apply, calls, page, serve  # noqa: F401  (fixtures)


class Terminal(io.StringIO):
    def isatty(self):
        return True


def test_the_line_moves_while_nothing_is_logged(tmp_path):
    screen = Terminal()
    log = RunLog(tmp_path, counter=screen, tick=0.05)
    log.doing("asking the AI")
    before = screen.getvalue().count("\r")
    time.sleep(0.4)
    log.close()
    assert screen.getvalue().count("\r") >= before + 3 and "asking the AI" in screen.getvalue()


def test_the_line_says_what_was_just_done(tmp_path):
    screen = Terminal()
    log = RunLog(tmp_path, counter=screen)
    log.write("step", kind="fill", target="email", method="set_value", ok=True)
    log.close()
    assert "| fill email" in screen.getvalue()


def test_a_paused_counter_writes_nothing(tmp_path):
    screen = Terminal()
    log = RunLog(tmp_path, counter=screen, tick=0.05)
    with log.paused():
        held = screen.getvalue()
        time.sleep(0.3)
        log.write("human_help", reason="asked 1 questions")
        assert screen.getvalue() == held and held.endswith("\n") or held == screen.getvalue() == ""
    log.close()


def test_without_a_terminal_each_change_is_a_plain_line(tmp_path):
    screen = io.StringIO()
    log = RunLog(tmp_path, counter=screen, tick=0.05)
    log.doing("opening the page")
    time.sleep(0.2)
    log.doing("asking the AI")
    log.end(outcome="ready")
    out = screen.getvalue()
    assert "\r" not in out and out.count("opening the page") == 1 and out.count("\n") == 3


def test_the_ai_call_is_announced_before_it_is_made(tmp_path, monkeypatch):
    screen = Terminal()
    log = RunLog(tmp_path, counter=screen)
    seen = []

    def cli(*args, **kwargs):
        seen.append(screen.getvalue())
        return ai._Result("other")

    monkeypatch.setattr(ai, "_ask_cli", cli)
    try:
        ai.ask(purpose="understand", system="s", prompt="p", schema={"type": "object"}, log=log)
    except ai.AIError:
        pass
    log.close()
    assert "asking the AI" in seen[0]


def test_nothing_is_drawn_over_a_question(page, calls, tmp_path):
    screen, held = Terminal(), []

    def read_slowly():
        held.append(screen.getvalue())
        time.sleep(1.3)
        held.append(screen.getvalue())

    serve(page, BODY)
    apply(page, "acme", tmp_path, person=Person(answers, during=read_slowly), counter=screen)
    assert held[0] == held[1]
