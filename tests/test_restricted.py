"""A site that shows a restriction ends the run at once, said plainly, with no retry (ini-51r.43)."""

import pytest

from hireloop import agent
from hireloop.app import view
from hireloop.browser import open_page
from hireloop.restricted import restriction
from hireloop.runlog import read_run

BLOCK = "<h1>Sorry</h1><p>We have detected unusual activity from your network.</p>"


@pytest.mark.parametrize("body, status, restricted", [
    (BLOCK, 200, True), ("<p>Too Many Requests</p>", 200, True), ("<p>ok</p>", 429, True), ("<p>ok</p>", 403, True),
    ("<p>You will detect unusual activity for our customers.</p><input type='text'>", 200, False),
    ("<p>Thank you for your interest.</p>", 200, False),
])
def test_what_counts_as_a_restriction(body, status, restricted):
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(status=status, body=body, content_type="text/html"))
        response = page.goto("http://127.0.0.1:9/j")
        assert bool(restriction(page, response)) is restricted


def test_the_run_stops_after_one_load_and_says_so(tmp_path):
    loads = []
    with open_page() as page:
        page.route("**/*", lambda r: (loads.append(r.request.url), r.fulfill(body=BLOCK, content_type="text/html")))
        end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "c", runs_dir=tmp_path / "runs",
                        profile_path="profiles/test.json", no_ai=True)
    assert end["outcome"] == "needs_person" and end["reason"].startswith("this site shows a restriction")
    assert len([u for u in loads if u.endswith("/j")]) == 1
    shown = view.summary(read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0])
    assert "will not try it again by myself" in shown["now"]


WORDS = "<p>You will investigate unusual activity and too many requests.</p>"


@pytest.mark.parametrize("body", [
    WORDS + "<a href='/apply'>Apply now</a>",
    WORDS + '<script type="application/ld+json">{"@type": "JobPosting"}</script>',
    WORDS + "<p>About the role.</p>" * 200,
], ids=["apply", "posting", "long"])
def test_a_job_page_that_talks_about_it_is_not_a_restriction(body):
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
        assert restriction(page, page.goto("http://127.0.0.1:9/j")) is None
