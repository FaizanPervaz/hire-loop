"""Look at the filled form: a picture of every page, never a live form (ini-51r.43, item 5)."""

import json
import urllib.error

import pytest

from hireloop import agent
from tests.test_app import app, call  # noqa: F401  (fixtures)
from tests.test_agent import page  # noqa: F401  (fixtures)

PAGE_1 = """<title>Job at Acme</title><form action="/2" method="get">
<p>Step 1 of 2</p><label for="first_name">First Name*</label><input id="first_name" required>
<button type="button" onclick="document.body.innerHTML = document.getElementById('two').innerHTML">Next</button></form>
<template id="two"><form><p>Step 2 of 2</p><label for="email">Email*</label><input id="email" type="email" required>
<button type="submit">Submit application</button></form></template>"""


def filled(app, page, tmp_path):
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {},
                                   "answer_book": {}, "facts": {"first_name": "Robin", "email": "r@example.com"}}),
                       encoding="utf-8")
    link = "http://127.0.0.1:9/j"
    page.route("**/*", lambda r: r.fulfill(body=PAGE_1, content_type="text/html"))
    page.goto(link)
    empty = page.screenshot(full_page=True)
    end = agent.run(page, link, cache_dir=app.folder / "cache", runs_dir=app.folder / "runs", profile_path=profile,
                    no_ai=True)
    return end["run_id"], empty


def test_every_page_has_a_picture_of_what_was_filled_and_only_numbers_reach_it(app, page, tmp_path):
    run, empty = filled(app, page, tmp_path)
    status, body, _ = call(app, f"/api/runs/{run}/pages")
    data = json.loads(body)
    assert status == 200 and data["pages"] == [True, True]
    assert [f["value"] for f in data["filled"]] == ["Robin", "r@example.com"]
    pictures = []
    for number in (1, 2):
        status, png, headers = call(app, f"/api/runs/{run}/pages/{number}")
        assert status == 200 and png.startswith(b"\x89PNG") and headers["Cache-Control"] == "no-store"
        pictures.append(png)
    assert pictures[0] != empty and pictures[0] != pictures[1]
    for wrong in (f"{run}/pages/0", f"{run}/pages/99", f"{run}/pages/x", f"{run}/pages/..%2Fprofile",
                  "nothing/pages", "..%2F..%2Fprofile/pages/1"):
        assert call(app, f"/api/runs/{wrong}")[0] == 404, wrong
    assert call(app, f"/api/runs/{run}/pages/1", token=False)[0] == 403
    (app.folder / "runs" / run / "page-1.png").unlink()
    assert json.loads(call(app, f"/api/runs/{run}/pages")[1])["pages"] == [False, True]
    assert call(app, f"/api/runs/{run}/pages/1")[0] == 404


def test_the_screen_holds_no_form_and_only_the_marked_link_to_the_job_site():
    from pathlib import Path

    from hireloop.app import server

    script = (Path(server.__file__).with_name("static") / "app.js").read_text(encoding="utf-8")
    part = script[script.index("async function filledForm"):script.index("function draw(")]
    assert 'el("form"' not in part and "iframe" not in part and part.count("href:") == 1
    assert "opens an empty form" in part and "No picture of page" in part and "The application was not submitted" in part and "Nothing was submitted" not in script and '"True" ? "Ticked"' in part
