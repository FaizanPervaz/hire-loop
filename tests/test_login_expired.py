"""The operator's first minute on I: "The CV could not be read (AIError)". His Claude login had expired (ini-51r.46)."""

import json
import re

import pytest

from hireloop import ai, cv
from hireloop.app import server, view
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)

EXPIRED = {"type": "result", "subtype": "success", "is_error": True, "api_error_status": None,
           "result": "Failed to authenticate: OAuth session expired and could not be refreshed", "modelUsage": {}}
SAY = "Your Claude login has expired. Open a terminal, type claude, sign in, then press Try again."


def test_an_expired_session_is_logged_out_not_an_unknown_failure():
    got = ai._read_envelope(1, json.dumps(EXPIRED), "")
    assert got.kind == "logged_out" and got.cost == 0.0
    assert ai._classify(None, "failed to authenticate") == "logged_out"
    assert ai._classify(None, "something else broke") == "other"


@pytest.mark.parametrize("kind", [k for k in ai._MESSAGES])
def test_every_kind_is_said_in_plain_words_never_by_a_name_of_the_program(kind):
    said = ai.plain(kind)
    assert said.endswith(".") and not re.search(r"Error|_|\bkind\b|schema|json", said), said
    assert view.plain_failure(f"ai not available: {kind}") == ai.plain(kind, again="Run again")


def test_the_cv_screen_says_what_to_do_and_tries_again(app, monkeypatch):
    calls = []

    def read(path, log, **k):
        calls.append(1)
        if len(calls) == 1:
            raise ai.AIError("logged_out")
        return {"found": [], "dropped": 0}

    monkeypatch.setattr(cv, "read", read)
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.locator("input[type=file]").set_input_files(
            files=[{"name": "cv.pdf", "mimeType": "application/pdf", "buffer": b"%PDF invented"}])
        page.get_by_role("button", name="Read my CV").click()
        page.get_by_text(SAY).wait_for()
        assert "AIError" not in page.locator("main").inner_text()
        page.get_by_role("button", name="Try again").click()
        page.get_by_text("0 details found").wait_for()
    assert len(calls) == 2


def test_any_other_failure_names_no_error_class(app, monkeypatch):
    monkeypatch.setattr(cv, "read", lambda *a, **k: 1 / 0)
    (app.folder / "cv.pdf").write_bytes(b"%PDF")
    app._read_cv()
    assert app.cv["state"] == "failed" and "Error" not in app.cv["message"] and "Try again" in app.cv["message"]


def test_the_start_of_the_app_says_in_one_line_that_the_ai_does_not_answer(app, monkeypatch):
    up = []

    def ask(**call):
        assert call["purpose"] == "start_check"
        if not up:
            raise ai.AIError("logged_out")
        return {"ok": True}

    monkeypatch.setattr(ai, "ask", ask)
    assert app.check_ai(wait=True) == {"state": "down", "message": SAY}
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_text(SAY).wait_for()
        up.append(1)
        page.get_by_role("button", name="Try again").click()
        page.get_by_text(SAY).wait_for(state="hidden")


def test_no_check_is_made_where_nothing_may_leave_this_pc(app, monkeypatch, tmp_path):
    """Every test and gate run starts the app: none of them may spend a call."""
    monkeypatch.setattr(ai, "ask", lambda **k: pytest.fail("a call was made"))
    monkeypatch.setenv("HIRELOOP_NO_OUTSIDE", "1")
    server.start_check(app)
    assert app.ai == {"state": "not checked", "message": ""}
