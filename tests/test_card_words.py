"""No word of the program stands alone on a card, for any reason a run can end with (ini-51r.44)."""

import ast
from pathlib import Path

import pytest

from hireloop.app import view

SOURCE = ast.parse((Path(__file__).parent.parent / "hireloop" / "agent.py").read_text(encoding="utf-8"))


def whole(node):
    """The strings an argument can be as written: itself, or either side of an ``a if x else b``."""
    if isinstance(node, ast.IfExp):
        return whole(node.body) + whole(node.orelse)
    return [node.value] if isinstance(node, ast.Constant) and isinstance(node.value, str) else []


def reasons():
    """Every reason written out whole in agent.py as the word of a Stop or a Wall."""
    found = set()
    for node in ast.walk(SOURCE):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("Stop", "Wall"):
            found |= set(whole(node.args[1 if node.func.id == "Stop" else 0]))
    assert {"captcha", "account wall"} <= found
    return sorted(found)


def card(reason, ended=None):
    lines = [{"event": "run_start", "job": {"url": "u"}, "agent": "learn"}]
    if ended:
        lines.append({"event": "human_help", "reason": "captcha", "waiting": False, "ended": ended})
    return view.summary(lines + [{"event": "run_end", "outcome": "needs_person", "reason": reason}])["now"]


@pytest.mark.parametrize("reason", reasons())
def test_no_reason_is_a_bare_word_on_the_card(reason):
    assert len(card(reason).split()) >= 3, card(reason)


@pytest.mark.parametrize("ended, words", [("closed", "You closed the window"), ("nobody", "Nobody answered in time")])
def test_the_card_of_a_check_says_what_happened_and_what_to_do(ended, words):
    said = card("captcha", ended)
    assert said == ("This site wants to check that you are a person. "
                    f"{words}, so I stopped. Nothing was submitted. Try again.")
