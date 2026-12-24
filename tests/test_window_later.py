"""--assist after the release: a second window does not count the agent's own writing as the person's,
and a page the person never had the window on is treated as in any run."""

from hireloop import agent
from tests.test_agent import apply, calls, page, serve  # noqa: F401  (fixtures)
from tests.test_cv_box import ROOT
from tests.test_list_blank import about, listed
from tests.test_window_answers import ASK, body, window

from hireloop.runlog import read_run
from hireloop import summary


def test_what_the_agent_filled_between_two_windows_is_not_called_the_persons(page, calls, tmp_path):
    more = body(ASK + '<div id="m"></div><script>document.querySelector("#q9").addEventListener("input", () => {'
                "const m = document.querySelector('#m'); if (!m.firstChild) m.innerHTML = "
                "'<label for=\"ln\">LinkedIn Profile*</label><input id=\"ln\" required>"
                "<label for=\"w\">Favourite second*</label><input id=\"w\" required>'; })</script>")
    serve(page, more)
    rounds = []

    def act(p):
        rounds.append(1)
        p.fill("#q9" if len(rounds) == 1 else "#w", "tea")
    groups = listed(tmp_path, apply(page, "acme", tmp_path, person=window(page, act)))
    assert len(rounds) == 2 and page.locator("#ln").input_value()
    assert list(about(groups, "LinkedIn Profile")) == ["FILLED"], groups


def test_a_value_of_the_site_on_a_page_the_person_never_had_is_taken_out(page, calls, tmp_path):
    two = (f'<form><div id="one"><p>Step 1 of 2</p><label for="fn">First Name*</label><input id="fn" required>{ASK}'
           '<button type="button" id="next">Next</button></div><div id="two" hidden></div></form><template id="t">'
           '<label for="e">Email*</label><input id="e" required><label for="h">Blorp town</label>'
           '<input id="h" value="GuessTown"><button>Submit application</button></template><script>'
           "document.querySelector('#next').addEventListener('click', () => { document.querySelector('#one').hidden = true;"
           " const t = document.querySelector('#two'); t.append(document.querySelector('#t').content.cloneNode(true));"
           " t.hidden = false; });</script>")
    page.unroute("**/*")
    page.route("**/*", lambda route: route.fulfill(body=two, content_type="text/html"))
    end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path=ROOT / "profiles" / "test.json", person=window(page, lambda p: p.fill("#q9", "tea")))
    steps = [x for x in read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    assert page.input_value("#q9") == "tea" and page.input_value("#h") == "", summary.lines(steps)
    assert end["outcome"] == "ready", end["reason"]
