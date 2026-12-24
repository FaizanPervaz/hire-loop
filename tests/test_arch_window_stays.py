"""arch: the first part of the form stays on the screen after Next. What the person did there stays theirs."""
import pytest
from hireloop import agent, summary
from hireloop.runlog import read_run
from tests.test_agent import calls, page  # noqa: F401
from tests.test_cv_box import ROOT
from tests.test_window_answers import ASK, window

GUESS = '<label for="h">Blorp town</label><input id="h" value="GuessTown">'


def run(page, tmp_path, act):
    form = (f'<form><p>Step 1 of 2</p><label for="fn">First Name*</label><input id="fn" required>{ASK}{GUESS}'
            '<button type="button" id="next">Next</button><div id="two"></div></form><template id="t">'
            '<label for="e">Email*</label><input id="e" required><button>Submit application</button></template><script>'
            "document.querySelector('#next').addEventListener('click', e => { e.target.remove();"
            "document.querySelector('#two').append(document.querySelector('#t').content.cloneNode(true)); });</script>")
    page.unroute("**/*")
    page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
    end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path=ROOT / "profiles" / "test.json", person=window(page, act))
    steps = [x for x in read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    assert page.locator("#e").count(), ("Next was not pressed", end["reason"])
    return end, summary.lines(steps)


@pytest.mark.parametrize("name", ["typed", "corrected", "emptied"])
def test_what_the_person_did_stands_when_the_first_part_stays_visible(page, calls, tmp_path, name):
    def act(p):
        p.fill("#q9", "tea")
        p.fill("#h", "Lahti") if name == "typed" else None
        p.fill("#fn", "Zorro") if name == "corrected" else None
        p.fill("#h", "") if name != "typed" else None
        p.fill("#fn", "Quux") if name == "emptied" else None
    end, lines = run(page, tmp_path, act)
    got = {k: page.input_value(k) for k in ("#q9", "#h", "#fn")}
    want = {"#q9": "tea", "#h": "Lahti" if name == "typed" else "",
            "#fn": {"corrected": "Zorro", "emptied": "Quux"}.get(name, got["#fn"])}
    assert got == want and got["#fn"], (end["outcome"], end["reason"], lines)
