"""The CV box as the new Greenhouse form may draw it (ini-51r.46): hidden behind "Attach", taken away once
it has the file, and the name shown only when the upload is through. While the app has the CV, it is never a
question to the person."""

import json

import pytest

import pytest

from hireloop import agent
from hireloop.app import view
from hireloop.browser import open_page
from hireloop.runlog import read_run
from tests.test_cv_box import ROOT

BOX = """<title>Engineer at Acme</title><form>
<label for="first_name">First Name*</label><input id="first_name" required>
<div id="box"><div id="label">Resume/CV*</div><button type="button">Attach</button>
<label for="resume" style="position:absolute;width:1px;height:1px;overflow:hidden">Resume/CV*</label>
<input type="file" id="resume" style="position:absolute;width:1px;height:1px;opacity:0" required></div>
<button type="submit">Submit application</button></form><script>
document.getElementById('resume').addEventListener('change', e => { const name = e.target.files[0].name,
  box = document.getElementById('box'); box.innerHTML = '<div>Resume/CV*</div><div>Uploading...</div>';
  SHOW });</script>"""
LATE = "setTimeout(() => box.innerHTML = '<div>Resume/CV*</div><div>' + name + ' (12 KB)</div>', 6000);"
REFUSED = "setTimeout(() => box.innerHTML = '<div>Resume/CV*</div><div>Upload failed</div>', 500);"


def once(tmp_path, show):
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=BOX.replace("SHOW", show), content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=ROOT / "profiles" / "test.json", no_ai=True)
    return end, read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0]


def test_a_name_that_shows_late_is_waited_for(tmp_path):
    end, _ = once(tmp_path, LATE)
    assert end["outcome"] == "ready", end["reason"]


def test_a_refused_upload_is_said_plainly_and_never_asked(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "UPLOAD_S", 4)
    end, lines = once(tmp_path, REFUSED)
    card = view.summary(lines)
    assert end["outcome"] == "needs_person" and agent.CV_FAILED in end["reason"], end["reason"]
    assert card["open"] == [] and agent.CV_FAILED in card["notes"]


def test_a_text_that_names_another_file_sends_nothing_but_the_cv(tmp_path):
    """arch F1: a typed text became a file path."""
    secret = tmp_path / "secret.txt"
    secret.write_text("private", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    (home / "cv.pdf").write_bytes(b"%PDF-1.4")
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"]["resume"] = str(secret)  # as a typed text on the card once ended up
    (home / "profile.json").write_text(json.dumps(data), encoding="utf-8")
    body = BOX.replace("SHOW", "box.innerHTML = '<div>' + name + '</div>'; document.title = name;")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=home / "profile.json", no_ai=True)
        sent = page.title()
    assert sent == "cv.pdf" and end["outcome"] == "ready", (sent, end["reason"])


def test_without_the_app_only_the_files_the_profile_names_are_sent(tmp_path):
    run = agent.Run.__new__(agent.Run)
    run.profile_path = tmp_path / "p" / "profile.json"
    run.profile = type("P", (), {"facts": {"resume": "p/resume.pdf"}})()
    assert run.own_file("p/resume.pdf") == (tmp_path / "p" / "resume.pdf").resolve()
    for other in (str(tmp_path / "secret.txt"), "p/../secret.txt", "I will send it later"):
        with pytest.raises(Exception, match="only your own CV"):
            run.own_file(other)
