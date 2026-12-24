"""--assist after the release: a second window does not count the agent's own writing as the person's,
and a later page still empties nothing (the narrowing was taken out: it lost copies of their own words)."""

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


def two_pages(second, script=""):
    return (f'<form><div id="one"><p id="step">Step 1 of 2</p><label for="fn">First Name*</label><input id="fn" required>'
            f'{ASK}<button type="button" id="next">Next</button></div><div id="two" hidden>'
            '<button type="button" id="back">Back</button><label for="e">Email*</label><input id="e" required>'
            f'{second}<button>Submit application</button></div></form><script>'
            "const show = n => { document.querySelector('#one').hidden = n !== 1;"
            " document.querySelector('#two').hidden = n !== 2; };"
            "document.querySelector('#next').addEventListener('click', () => show(2));"
            f"document.querySelector('#back').addEventListener('click', () => show(1));{script}</script>")


def run_two(page, tmp_path, body_, act):
    page.unroute("**/*")
    page.route("**/*", lambda route: route.fulfill(body=body_, content_type="text/html"))
    end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path=ROOT / "profiles" / "test.json", person=window(page, act))
    steps = [x for x in read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    return end, summary.lines(steps)


def test_a_page_the_person_turned_to_themselves_and_left_again_keeps_what_stands_there(page, calls, tmp_path):
    """Condition a: they were on page 2 with the window and came back."""
    def act(p):
        p.fill("#q9", "tea")
        p.click("#next")
        p.click("#back")
    end, text = run_two(page, tmp_path, two_pages('<label for="h">Blorp town</label><input id="h" value="GuessTown">'), act)
    assert page.input_value("#h") == "GuessTown", text
    assert end["outcome"] == "needs_person" and "Blorp town" in end["reason"], end["reason"]


def test_a_copy_of_what_the_person_typed_on_a_later_page_is_not_lost(page, calls, tmp_path):
    """Condition c: the site copies page 1 into page 2."""
    body_ = two_pages('<label for="h">Blorp drink</label><input id="h">',
                      "document.querySelector('#next').addEventListener('click', () => "
                      "{ document.querySelector('#h').value = document.querySelector('#q9').value.toUpperCase(); });")
    end, text = run_two(page, tmp_path, body_, lambda p: p.fill("#q9", "tea"))
    assert page.input_value("#h") == "TEA", text
    assert end["outcome"] == "needs_person" and "Blorp drink" in end["reason"], end["reason"]
