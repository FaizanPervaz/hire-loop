"""The start list shows the sentences made from the CV; the person changes or strikes them (ini-51r.37)."""

import json
import re

import pytest

from hireloop import cv, cvlines, sentences
from hireloop.app import home
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)
from tests.test_sentences_store import cv as files


def test_the_lines_are_made_when_the_cv_is_uploaded(app, monkeypatch):
    made = []
    found = [{"path": "facts.full_name", "value": "Robin Example", "quote": "Robin Example"}]
    monkeypatch.setattr(cv, "read", lambda path, log, **k: {"found": found, "dropped": 0})
    monkeypatch.setattr(cvlines, "lines", lambda folder, log, person: made.append(folder))
    (app.folder / "cv.pdf").write_bytes(b"%PDF")
    app._read_cv()
    assert made == [app.folder] and app.cv["state"] == "done"
    monkeypatch.setattr(cvlines, "lines", lambda folder, log, person: 1 / 0)
    app._read_cv()
    assert app.cv["state"] == "done"  # without lines the CV is still read


def test_the_person_sees_each_sentence_and_can_change_or_strike_it(app):
    files(app.folder, b"%PDF one")
    home.save_profile(app.folder, home.apply(home.new_profile(True), {"facts.first_name": "Robin"}))
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name=re.compile("Your details")).click()
        page.get_by_text("Sentences made from your CV").wait_for()
        boxes = page.locator(".sentence-row textarea")
        assert boxes.evaluate_all("all => all.map(b => b.value)") == ["I built the booking site.",
                                                                    "I ran services in Docker."]
        boxes.nth(0).fill("I built the site alone.")
        boxes.nth(0).dispatch_event("change")
        page.locator(".sentence-row").nth(0).get_by_text("Your words").wait_for()
        page.locator(".sentence-row").nth(1).get_by_role("button", name="Strike out").click()
        page.locator(".sentence-row").nth(1).get_by_role("button", name="Put back").wait_for()
    assert sentences.sentences(app.folder) == [{"line": 0, "text": "I built the site alone.", "yours": True}]
    log = [p.read_text(encoding="utf-8") for p in app.folder.rglob("*.jsonl")]
    assert not any("alone" in text for text in log)


def test_delete_everything_takes_the_sentence_files_too():
    assert {"cv.sentences.json", "cv.sentences.yours.json"} <= set(home.OURS)


def upload(app, monkeypatch, found):
    """A CV with the person's name read into an empty folder; what was sent for the lines."""
    sent = []

    def ask(**call):
        sent.append(call["prompt"])
        return {"lines": [{"n": n, "kind": "job", "not_done": False} for n, _ in json.loads(call["prompt"])]}

    monkeypatch.setattr(cv, "read", lambda path, log, **k: {"found": found, "dropped": 0})
    monkeypatch.setattr(cvlines.ai, "ask", ask)
    monkeypatch.setattr(cvlines.cv, "text", lambda path: "Hamza Qureshi\nPortfolio of Hamza Qureshi: a booking site")
    (app.folder / "cv.pdf").write_bytes(b"%PDF invented")
    app._read_cv()
    return sent


NAMED = [{"path": "facts.first_name", "value": "Hamza", "quote": "Hamza"},
         {"path": "facts.last_name", "value": "Qureshi", "quote": "Qureshi"}]


def test_the_name_stays_out_of_the_lines_made_at_upload(app, monkeypatch):
    """arch N1: no profile exists yet, so nothing took the name out."""
    sent = upload(app, monkeypatch, NAMED)
    kept = (app.folder / "cv.lines.json").read_text(encoding="utf-8")
    assert len(sent) >= 1 and "booking site" in kept
    assert "Qureshi" not in kept and "Hamza" not in kept and not any("Qureshi" in p or "Hamza" in p for p in sent)


def test_with_no_name_found_the_lines_wait_until_the_list_is_saved(app, monkeypatch):
    sent = upload(app, monkeypatch, [])
    assert sent == [] and not (app.folder / "cv.lines.json").exists()
    app.put_profile({"facts.first_name": "Hamza", "facts.last_name": "Qureshi"})
    app.lines_thread.join(10)
    assert "Qureshi" not in (app.folder / "cv.lines.json").read_text(encoding="utf-8")


def test_no_run_starts_while_the_lines_are_being_made(app):
    app.jobs.items.append({"id": "1", "state": "waiting", "host": "h", "link": "l", "problem": None})
    app.making = True
    assert app.jobs._next() is None
    app.making = False
    assert app.jobs._next() is not None
    app.jobs.items.clear()


@pytest.mark.parametrize("found", [NAMED[:1], NAMED[1:]], ids=["first name only", "last name only"])
def test_half_a_name_is_no_name_the_lines_wait(app, monkeypatch, found):
    """arch on 18d12c7: with only the first name found, the last name stayed in every line."""
    assert upload(app, monkeypatch, found) == [] and not (app.folder / "cv.lines.json").exists()


def test_a_full_name_is_enough(app, monkeypatch):
    upload(app, monkeypatch, [{"path": "facts.full_name", "value": "Hamza Qureshi", "quote": "Hamza Qureshi"}])
    assert "Qureshi" not in (app.folder / "cv.lines.json").read_text(encoding="utf-8")
