"""A saved answer the site did not take twice is no longer used for that box (ini-51r.46 c)."""

import json

from hireloop import agent
from hireloop.browser import open_page
from tests.test_cv_box import ROOT

PAGE = """<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Engineer",
"hiringOrganization":{"@type":"Organization","name":"Acme"}}</script><title>Engineer at Acme</title><form>
<label for="first_name">First Name*</label><input id="first_name" required>
<label for="l">LinkedIn Profile*</label><input id="l" required><button type="submit">Submit application</button></form>
<script>const l = document.getElementById("l"); for (const t of ["input", "blur"]) l.addEventListener(t, () =>
  setTimeout(() => { if (l.value && !l.value.startsWith("https://")) l.value = ""; }, 30));</script>"""


def test_after_two_refusals_the_saved_answer_is_left_and_the_details_fill_the_box(tmp_path):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"]["linkedin"] = "https://www.linkedin.com/in/jordan-sample"
    data["answer_book"] = {"linkedin profile|127.0.0.1|acme": "ask me on the phone"}
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")
    held = []
    for visit in (1, 2, 3, 4):
        with open_page() as page:
            page.route("**/*", lambda route: route.fulfill(body=PAGE, content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/apply?v={visit}", cache_dir=tmp_path / "c",
                            runs_dir=tmp_path / "r", profile_path=tmp_path / "p.json", no_ai=True)
            held.append((page.input_value("#l"), end["outcome"] == "ready"))
    assert held[2:] == [(data["facts"]["linkedin"], True)] * 2, held
    kept = (tmp_path / "c" / "not-taken.json").read_text(encoding="utf-8")
    assert "ask me" not in kept and "jordan" not in kept  # what was refused is not written, only that it was
