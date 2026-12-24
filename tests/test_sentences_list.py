"""The start list shows the sentences made from the CV; the person changes or strikes them (ini-51r.37)."""

import json
import re

from hireloop import cv, cvlines, sentences
from hireloop.app import home
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)
from tests.test_sentences_store import cv as files


def test_the_lines_are_made_when_the_cv_is_uploaded(app, monkeypatch):
    made = []
    monkeypatch.setattr(cv, "read", lambda path, log, **k: {"found": [], "dropped": 0})
    monkeypatch.setattr(cvlines, "lines", lambda folder, log: made.append(folder))
    (app.folder / "cv.pdf").write_bytes(b"%PDF")
    app._read_cv()
    assert made == [app.folder] and app.cv["state"] == "done"
    monkeypatch.setattr(cvlines, "lines", lambda folder, log: 1 / 0)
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
