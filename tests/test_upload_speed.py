"""One upload, and no fixed wait once the page shows the file (ini-51r.43-next)."""

import time
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page

ROOT = Path(__file__).resolve().parents[1]
# Workable's shape: after the upload the box shows the name and renames itself, which reads as a new field.
FORM = """<form><label for="first_name">First Name*</label><input id="first_name" required>
<label id="l" for="cv">Resume/CV*</label><input type="file" id="cv" required><p id="shown"></p>
<button>Submit application</button></form><script>
window.uploads = 0;
document.getElementById('cv').onchange = e => { window.uploads++; document.getElementById('shown').textContent =
  e.target.files[0].name; document.getElementById('l').textContent = 'Resume/CV Replace file*'; };</script>"""


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def test_the_resume_is_uploaded_once_and_without_a_fixed_wait(page, tmp_path):
    page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
    try:
        started = time.monotonic()
        end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=ROOT / "profiles" / "test.json", no_ai=True)
        took = time.monotonic() - started
    finally:
        page.unroute("**/*")
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert page.evaluate("window.uploads") == 1
    log = next((tmp_path / "r").glob("*.jsonl")).read_text(encoding="utf-8")
    ms = [int(line.split('"ms": ')[1].rstrip("}\n")) for line in log.splitlines() if '"method": "set_file"' in line]
    assert len(ms) == 1 and ms[0] < 1500, (ms, took)


def test_a_page_that_never_names_the_file_is_still_given_time(page, tmp_path):
    silent = FORM.replace("document.getElementById('shown').textContent =\n  e.target.files[0].name;", "")
    page.route("**/*", lambda route: route.fulfill(body=silent, content_type="text/html"))
    try:
        end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=ROOT / "profiles" / "test.json", no_ai=True)
    finally:
        page.unroute("**/*")
    assert end["outcome"] == "ready" and page.evaluate("window.uploads") == 1
