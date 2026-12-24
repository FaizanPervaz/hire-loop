"""A bot check that draws itself late, behind the button that opens the form: the person is told, nothing is tried."""

from pathlib import Path

from hireloop import agent
from hireloop.browser import open_page

# As seen: right after the press, boxes that are no form pass for one, and the check comes a moment later.
PAGE = """<title>Job</title><h1>Job</h1>
<button onclick="this.remove(); document.body.insertAdjacentHTML('beforeend',
'<div hidden><input type=checkbox><input type=checkbox><input type=checkbox></div>'); setTimeout(() => document.body.insertAdjacentHTML(
'beforeend', '<iframe src=https://geo.captcha-delivery.com/captcha/?c=1 width=600 height=400></iframe>'), 1200)">I'm interested</button>"""


def test_it_is_reported_as_a_captcha(tmp_path, monkeypatch):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"n": 0})
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(
            body="<p>bot check</p>" if "captcha-delivery" in route.request.url else PAGE, content_type="text/html"))
        end = agent.run(page, "https://jobs.example.test/1", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=Path(__file__).resolve().parents[1] / "profiles" / "test.json")
    assert end["outcome"] == "needs_person" and end["reason"] == "captcha", end["reason"]
