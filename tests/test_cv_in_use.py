"""X10: a CV is used from the moment it is there, whenever the details were saved."""

import json

import pytest

from hireloop import agent
from hireloop.app import home, view
from hireloop.runlog import read_run
from tests.test_agent import page  # noqa: F401  (fixtures)
from tests.test_app import app  # noqa: F401  (fixtures)

FORM = """<title>Job at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" required>
<label for="resume">Resume/CV</label><input id="resume" type="file"><span id="n"></span>
<button type="submit">Submit application</button></form>
<script>document.getElementById('resume').addEventListener('change', e => {
  document.getElementById('n').textContent = e.target.files[0].name })</script>"""


def run(app, page, tmp_path):
    page.route("**/*", lambda r: r.fulfill(body=FORM, content_type="text/html"))
    end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=app.folder / "cache", runs_dir=app.folder / "runs",
                    profile_path=app.folder / "profile.json", private=True, no_ai=True)
    return end, view.summary(read_run(app.folder / "runs" / f"{end['run_id']}.jsonl")[0])


@pytest.mark.parametrize("by", ["upload", "run start"])
def test_a_cv_uploaded_after_the_details_were_saved_is_in_the_form(app, page, tmp_path, monkeypatch, by):
    monkeypatch.setattr(app, "_read_cv", lambda: None)
    app.put_profile({"facts.first_name": "Robin"})
    if by == "upload":
        app.upload(b"%PDF-1.4 invented")
    else:  # the file is in the folder, the profile does not name it
        (app.folder / "cv.pdf").write_bytes(b"%PDF-1.4 invented")
        home.use_cv(app.folder)
    end, shown = run(app, page, tmp_path)
    assert end["outcome"] == "ready", end["reason"]
    assert page.locator("#n").inner_text() == "cv.pdf"


def test_without_any_cv_a_form_with_a_cv_box_runs_and_the_card_says_so(app, page, tmp_path):
    app.put_profile({"facts.first_name": "Robin"})
    end, shown = run(app, page, tmp_path)
    said = json.dumps([shown["notes"], shown["now"], shown["open"], end["reason"]])
    assert page.locator("#n").inner_text() == "" and ("CV" in said or "Resume" in said), said
