"""arch, second read of the pause: the exception for a portal's own check must not let an application out."""

import time

import pytest

from hireloop import agent, pause
from tests.test_pause import CHECK_SCRIPT, FORM, pages, passes, run, says, window  # noqa: F401

BADGE = '<iframe src="/recaptcha/anchor" style="width:1px;height:1px"></iframe>'
STEPS = """<h1>Apply</h1>{badge}<div id="a"><input id="n" type="text"><button type="button" id="go">Next</button></div>
<script>document.getElementById('go').onclick = () => {{
  document.getElementById('a').innerHTML = '<p>Anna Example</p><form method="post" action="/posted"><button id="yes">{name}</button></form>'}}</script>"""


def by_hand(shown):
    shown.locator("#n").fill("Anna Example")
    shown.locator("#go").click()
    shown.locator("#yes").click()


@pytest.mark.parametrize("name", ["Submit", "Send", "Confirm and finish", "Bewerbung absenden"])
@pytest.mark.parametrize("badge", [BADGE, "<p>Protected: are you a person?</p>"], ids=["badge", "words"])
def test_an_application_filled_by_hand_in_the_window_is_not_sent(pages, monkeypatch, name, badge):
    base, served, posts = pages
    served["/c"] = (STEPS.format(name=name, badge=badge),) * 2
    monkeypatch.setattr(pause, "WAIT_S", 3)
    window(base + "/c", by_hand)
    assert posts == []


def test_an_invisible_badge_alone_opens_nothing(pages, monkeypatch):
    base, served, posts = pages
    served["/c"] = (BADGE + '<form method="post" action="/posted"><button id="yes">Submit</button></form>',) * 2
    monkeypatch.setattr(pause, "WAIT_S", 3)
    window(base + "/c", passes)
    assert posts == []


def test_a_run_stopped_while_it_waits_still_has_its_record(pages, tmp_path, monkeypatch):
    base, served, _ = pages
    served["/j"] = (CHECK_SCRIPT, FORM)

    def stop(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(pause, "help_window", stop)
    end, _, lines = run({"url": base + "/j"}, tmp_path, says(runs=tmp_path / "runs"))
    assert end["outcome"] == "needs_person"
    assert sum(x["event"] == "run_start" for x in lines) == 1
