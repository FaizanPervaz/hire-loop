"""arch, 9b: a page the person had the window on stays theirs, also when they went there and back by themselves;
and what the site copied on a later page from their words is not silently lost."""
import pytest
from hireloop import agent, summary
from hireloop.runlog import read_run
from tests.test_agent import calls, page  # noqa: F401
from tests.test_cv_box import ROOT
from tests.test_window_answers import ASK, window


def run(page, tmp_path, second, act):
    """Two pages in one document; the second is built at the first Next and kept when somebody goes back."""
    form = (f'<form><div id="one"><p>Step 1 of 2</p><label for="fn">First Name*</label><input id="fn" required>{ASK}'
            '<button type="button" id="next">Next</button></div><div id="two" hidden></div></form><template id="t">'
            f'<label for="e">Email*</label><input id="e" required>{second}<button type="button" id="back">Back</button>'
            '<button>Submit application</button></template><script>const one = document.querySelector("#one"), '
            'two = document.querySelector("#two"); const show = n => { one.hidden = n !== 1; two.hidden = n !== 2; };'
            'document.querySelector("#next").addEventListener("click", () => { if (!two.firstChild) {'
            'two.append(document.querySelector("#t").content.cloneNode(true));'
            'const c = two.querySelector("#copy"); if (c) c.value = document.querySelector("#q9").value;'
            'two.querySelector("#back").addEventListener("click", () => show(1)); } show(2); });</script>')
    page.unroute("**/*")
    page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
    end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path=ROOT / "profiles" / "test.json", person=window(page, act))
    steps = [x for x in read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    assert page.locator("#two").is_visible(), ("the second page is not reached", end["reason"])
    return end, "\n".join(map(str, summary.lines(steps)))


@pytest.mark.parametrize("does", ["typed", "emptied"])
def test_a_page_the_person_visited_and_left_again_is_theirs(page, calls, tmp_path, does):
    def act(p):
        p.fill("#q9", "tea")
        p.click("#next")
        p.fill("#h", "Lahti" if does == "typed" else "")
        p.click("#back")
    end, lines = run(page, tmp_path, '<label for="h">Blorp town</label><input id="h" value="GuessTown">', act)
    assert page.input_value("#h") == ("Lahti" if does == "typed" else ""), (end["outcome"], end["reason"], lines)


def test_a_copy_of_their_words_on_a_later_page_is_not_silently_lost(page, calls, tmp_path):
    end, lines = run(page, tmp_path, '<label for="copy">Blorp drink</label><input id="copy">',
                     lambda p: p.fill("#q9", "tea"))
    assert page.input_value("#copy") == "tea" or "Blorp drink" in lines, (end["outcome"], end["reason"], lines)
