"""arch: the ways a site can treat the box the CV was put into. The file goes to the site once; what cannot be told, or
is lost afterwards, is not ready and said."""
import pytest
from hireloop import agent
from hireloop.browser import open_page
from hireloop.runlog import read_run
from tests.test_cv_box import ROOT

KEEP = ""
LATER = "r.value = ''; r.required = false; setTimeout(() => nm.textContent = f, %d);"
WAYS = {  # what the page does with the file -> (ready, uploads)
    "keeps it, says nothing": (KEEP, True, 1),
    "keeps it, names it": ("nm.textContent = f;", True, 1),
    "empties, names at once": ("r.value = ''; r.required = false; nm.textContent = f;", True, 1),
    "empties, names after 2 s": (LATER % 2000, True, 1),
    "empties, names after 5 s": (LATER % 5000, True, 1),
    "empties, names after 12 s": (LATER % 12000, True, 1),
    "a new empty box, named after 4 s": ("const n = r.cloneNode(); r.replaceWith(n); n.required = false; n.addEventListener('change', took); setTimeout(() => nm.textContent = f, 4000);", True, 1),
    "no box any more, named after 4 s": ("setTimeout(() => nm.textContent = f, 4000); r.remove();", True, 1),
    "no box any more, never named": ("r.remove();", False, 1),
    "empties, never named": ("r.value = '';", False, 1),
    "refuses with a message": ("r.value = ''; nm.textContent = 'This file could not be uploaded.'; nm.setAttribute('role', 'alert');", False, 1),
    "names it, then a message": ("r.value = ''; nm.textContent = f; setTimeout(() => nm.textContent = 'Upload failed, try again.', 1500);", False, 1),
}
PAGE = """<!doctype html><title>Engineer at Acme</title><form><label for="resume">Resume/CV*</label><input type="file" id="resume" required>
<div id="nm"></div><label for="first_name">First Name*</label><input id="first_name" required><label for="email">Email*</label><input id="email" type="email" required>
<button>Submit application</button></form><script>window.got = 0; const nm = document.getElementById('nm');
function took(e) { const r = e.target; if (!r.files.length) return; const f = r.files[0].name; window.got++; %s }
document.getElementById('resume').addEventListener('change', took); %s</script>"""


def once(tmp_path, does, more=""):
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=PAGE % (does, more), content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=ROOT / "profiles" / "test.json", no_ai=True)
        return end, page.evaluate("window.got"), page.evaluate("(document.getElementById('resume') || {files: []}).files.length")


@pytest.mark.parametrize("way", WAYS)
def test_what_the_site_does_with_the_file(tmp_path, monkeypatch, way):
    monkeypatch.setattr(agent, "UPLOAD_S", 15)
    does, ready, uploads = WAYS[way]
    end, got, _ = once(tmp_path, does)
    assert (end["outcome"] == "ready", got) == (ready, uploads), (end["outcome"], end["reason"], got)
    if not ready:
        assert any(word in end["reason"] for word in ("CV", "Resume")), end["reason"]


def test_a_file_lost_because_another_box_changed_is_said_and_not_uploaded_again(tmp_path):
    drop = "document.getElementById('email').addEventListener('change', () => { document.getElementById('resume').value = ''; nm.textContent = ''; });"
    end, got, _ = once(tmp_path, "nm.textContent = f;", drop)
    assert end["outcome"] != "ready" and got == 1 and "Resume" in end["reason"], (end["outcome"], end["reason"], got)
