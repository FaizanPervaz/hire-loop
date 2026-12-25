"""The operator's first minute on I: "The CV could not be read (AIError)". His Claude login had expired (ini-51r.46)."""

import json
import os
import re

import pytest

from hireloop import ai, cv
from hireloop.app import login, server, view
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


def status(monkeypatch, **said):
    monkeypatch.setattr(login, "status", lambda: {"loggedIn": True, "email": "robin@example.com"} | said)


def test_the_first_screen_shows_the_account_and_no_token_is_spent(app, monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda **k: pytest.fail("a call was made at the start"))
    status(monkeypatch)
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_text("Claude account: robin@example.com").wait_for()
    kept = [p.read_text(encoding="utf-8", errors="ignore") for p in app.folder.rglob("*") if p.is_file()]
    assert not any("robin@example.com" in text for text in kept)  # the screen only: no log, file or prompt


def test_signed_out_is_said_before_the_cv(app, monkeypatch):
    status(monkeypatch, loggedIn=False, email=None)
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_text(SAY).wait_for()


def test_the_login_folder_is_chosen_kept_and_used(app, monkeypatch, tmp_path):
    for name in ("personal", "work"):
        (tmp_path / "instances" / name).mkdir(parents=True)
    monkeypatch.setattr(login, "INSTANCES", tmp_path / "instances")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    status(monkeypatch)
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_label("Claude login").select_option("work")
        page.get_by_text("Claude account: robin@example.com").wait_for()
        page.wait_for_timeout(300)
        assert os.environ["CLAUDE_CONFIG_DIR"] == str(tmp_path / "instances" / "work")  # every call and run inherits
        status(monkeypatch, loggedIn=False, email=None)
        page.reload()
        page.get_by_text("type ccs work").wait_for()
    assert login.chosen(app.folder) == "work"
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    login.apply(app.folder)  # the next start
    assert os.environ["CLAUDE_CONFIG_DIR"].endswith("work")
    login.choose(app.folder, "")
    assert "CLAUDE_CONFIG_DIR" not in os.environ


def test_a_login_the_app_was_started_with_becomes_the_setting(tmp_path, monkeypatch):
    """start-app.cmd of the operator carries a local line; after the next update the setting does it."""
    (tmp_path / "instances" / "work").mkdir(parents=True)
    monkeypatch.setattr(login, "INSTANCES", tmp_path / "instances")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "instances" / "work"))
    login.apply(tmp_path)
    assert login.chosen(tmp_path) == "work"


@pytest.mark.parametrize("name", ["..", "nope", "work/../..", "C:/Windows"])
def test_only_a_login_folder_that_is_there_can_be_chosen(tmp_path, monkeypatch, name):
    (tmp_path / "instances" / "work").mkdir(parents=True)
    monkeypatch.setattr(login, "INSTANCES", tmp_path / "instances")
    assert login.choose(tmp_path, name) is False and login.chosen(tmp_path) == ""


def test_no_status_is_asked_where_nothing_may_leave_this_pc(monkeypatch):
    monkeypatch.setattr(login.subprocess, "run", lambda *a, **k: pytest.fail("the command line was run"))
    monkeypatch.setenv("HIRELOOP_NO_OUTSIDE", "1")
    assert login.status() == {}


@pytest.mark.parametrize("text", ["You've hit your limit · resets 3pm", "You have hit your limit",
                                  "Credit balance is too low"])
def test_a_limit_or_an_empty_balance_is_not_blamed_on_the_internet(text):
    """arch G1."""
    assert ai._classify(None, text) == "rate_limited"


def test_normal_chosen_stays_normal_though_the_start_file_names_a_login(tmp_path, monkeypatch):
    """arch H1: the screen said normal, and work was used."""
    (tmp_path / "instances" / "work").mkdir(parents=True)
    monkeypatch.setattr(login, "INSTANCES", tmp_path / "instances")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "instances" / "work"))
    login.apply(tmp_path)
    assert login.choose(tmp_path, "") is True
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "instances" / "work"))  # the start file again
    login.apply(tmp_path)
    assert "CLAUDE_CONFIG_DIR" not in os.environ and login.chosen(tmp_path) == ""


def test_a_login_folder_that_is_gone_is_said_and_nothing_is_called(app, monkeypatch, tmp_path):
    """arch H2."""
    monkeypatch.setattr(login, "INSTANCES", tmp_path / "instances")
    (app.folder / "claude-login.txt").write_text("work", encoding="utf-8")
    monkeypatch.setattr(login, "status", lambda: pytest.fail("a call was made"))
    said = login.shown(app.folder)["message"]
    assert said == 'The Claude login "work" is not there any more. Choose another login on this screen.'
    with pytest.raises(server.Problem, match="not there any more"):
        app.upload(b"%PDF invented")
    with pytest.raises(server.Problem, match="not there any more"):
        app.add_jobs(["https://jobs.example.test/1"])
