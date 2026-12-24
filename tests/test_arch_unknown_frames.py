"""arch: an odd frame never makes a page unreadable."""
import pytest
from hireloop.browser import open_page
from hireloop.controls import Controls


@pytest.mark.parametrize("frame", [
    '<iframe src="https://blocked.test/ad"></iframe>', '<iframe sandbox srcdoc="<p>ad</p>"></iframe>',
    '<iframe src="about:blank" style="display:none"></iframe>', '<object data="https://blocked.test/x.pdf"></object>',
    '<div id="h"></div><script>const f=document.createElement("iframe");f.srcdoc="ad";h.attachShadow({mode:"closed"}).append(f)</script>',
    '<iframe loading="lazy" src="https://blocked.test/far" style="margin-top:9000px"></iframe>',
], ids=["blocked", "sandbox", "hidden", "object", "closed shadow", "lazy"])
def test_an_odd_frame_never_makes_a_page_unreadable(frame):
    with open_page() as p:
        p.route("**/*", lambda r: r.abort() if "blocked" in r.request.url else r.fulfill(
            body="<h1>Job</h1><p>text</p>" + frame, content_type="text/html"))
        p.goto("http://127.0.0.1:9/j")
        p.wait_for_timeout(400)
        assert Controls(p).form_shows() is False
