"""arch, second attack on the window: what appears, or is corrected, while the person works in it."""

import pytest

from tests.test_agent import calls, page  # noqa: F401
from tests.test_arch_window import FAR, PUT, go, typed

MORE = ('<label for="s">Favourite blorp*</label><select id="s" required><option value="">Choose</option>'
        '<option value="1">Red</option><option value="2">Blue</option></select><div id="more"></div>')
def reveal(star, req, value):
    """Another question appears when the list is used."""
    return f"""document.getElementById('s').addEventListener('change', () => {{
      document.getElementById('more').innerHTML = `<label for="w">Why this blorp?{star}</label><input id="w" {req} {value}>`; }});"""



def choose(page):
    page.focus("#s")
    page.keyboard.type("Blue")
    page.keyboard.press("Tab")
    page.wait_for_selector("#w")


@pytest.mark.parametrize("star, req", [("*", "required"), ("", "")], ids=["required", "optional"])
def test_a_follow_up_that_appears_and_is_answered_in_the_window_is_theirs(page, calls, tmp_path, star, req):
    windows = []

    def act():
        windows.append(1)
        choose(page)
        typed(page, "#w", "It is blue")

    end = go(page, tmp_path, MORE, act, script=reveal(star, req, ""))
    assert len(windows) == 1, "the person had to answer it twice"
    assert page.input_value("#w") == "It is blue" and end["outcome"] == "ready", end["reason"]


def test_a_follow_up_the_site_fills_is_not_theirs(page, calls, tmp_path):
    end = go(page, tmp_path, MORE, lambda: choose(page),
             script=reveal("", "", 'value="because"'))
    assert page.input_value("#w") == "" or end["outcome"] != "ready"


def test_clicking_into_a_box_is_no_answer(page, calls, tmp_path):
    end = go(page, tmp_path, FAR, lambda: (page.click("#far"), page.evaluate(PUT)))
    assert page.input_value("#far") == "" or end["outcome"] != "ready"


def test_events_a_script_makes_are_no_hand(page, calls, tmp_path):
    fake = PUT + "; for (const t of ['input', 'change', 'click']) document.getElementById('far').dispatchEvent(new Event(t, {bubbles: true}))"
    end = go(page, tmp_path, FAR, lambda: page.evaluate(fake))
    assert page.input_value("#far") == "" or end["outcome"] != "ready"


def test_a_box_of_ours_the_person_corrects_keeps_their_words(page, calls, tmp_path):
    go(page, tmp_path, "", lambda: typed(page, "#n", "Jo Sample"))
    assert page.input_value("#n") == "Jo Sample"


INSIDE = ("<form><label for='n'>Full name*</label><input id='n' required><label for='q0'>Zorp preference*</label>"
          "<input id='q0' required>" + FAR.replace('"', "'") + "<button>Submit application</button></form>")


@pytest.mark.parametrize("by", ["person", "site"])
def test_a_form_in_a_frame(page, calls, tmp_path, by):
    """The embedded Greenhouse form: the note has to be in the frame."""
    from hireloop import agent
    from tests.test_agent import apply
    from tests.test_assist import Person

    def answer(route):
        inner = "job_app" in route.request.url and "inner=1" in route.request.url
        outer = '<iframe id="grnhse" src="https://boards.greenhouse.io/embed/job_app?for=acme&token=1&inner=1" width="900" height="900"></iframe>'
        route.fulfill(body=INSIDE if inner else outer, content_type="text/html")

    page.unroute("**/*")
    page.route("**/*", answer)

    def during():
        inside = next(f for f in page.frames if "inner=1" in f.url)
        inside.locator("#q0").press_sequentially("Blue zorp")
        if by == "person":
            inside.locator("#far").press_sequentially("5 km")
        else:
            inside.evaluate(PUT)

    end = apply(page, "acme", tmp_path, person=Person(lambda q: agent.IN_BROWSER, during=during))
    inside = next(f for f in page.frames if "inner=1" in f.url)
    held = inside.locator("#far").input_value()
    assert inside.locator("#q0").input_value() == "Blue zorp"
    if by == "person":
        assert held == "5 km" and end["outcome"] == "ready", end["reason"]
    else:
        assert held == "" or end["outcome"] != "ready"


def test_a_follow_up_the_agent_could_answer_itself_keeps_the_persons_words(page, calls, tmp_path):
    """Not emptied is not enough: it must not be written over with the profile's answer either."""
    script = reveal("*", "required", "").replace("Why this blorp?", "LinkedIn profile")
    end = go(page, tmp_path, MORE, lambda: (choose(page), typed(page, "#w", "https://www.linkedin.example.com/in/other-page")), script=script)
    assert page.input_value("#w") == "https://www.linkedin.example.com/in/other-page"
    assert end["outcome"] == "ready", end["reason"]


PHONE = '<label for="ph">Phone</label><input id="ph">'


def test_a_value_of_ours_the_person_takes_out_stays_out(page, calls, tmp_path):
    """The last look fills what a page dropped once more; what a hand took out was not dropped."""
    def clear():
        assert page.input_value("#ph"), "the agent had filled it"
        page.click("#ph")
        page.keyboard.press("Control+A")
        page.keyboard.press("Delete")
        page.keyboard.press("Tab")

    end = go(page, tmp_path, PHONE, clear)
    assert page.input_value("#ph") == "" and end["outcome"] == "ready", (page.input_value("#ph"), end["reason"])


def test_a_value_of_ours_the_person_corrects_may_be_ready(page, calls, tmp_path):
    end = go(page, tmp_path, PHONE, lambda: typed(page, "#ph", "+1 415 555 0199"))
    assert page.input_value("#ph") == "+1 415 555 0199" and end["outcome"] == "ready", end["reason"]


def test_an_empty_box_that_appears_and_nobody_touched_is_filled(page, calls, tmp_path):
    """arch's ruling: empty and untouched holds nothing of the person's, so the agent answers what it knows."""
    script = reveal("*", "required", "").replace("Why this blorp?", "LinkedIn profile")
    end = go(page, tmp_path, MORE, lambda: choose(page), script=script)
    assert "jordan-sample" in page.input_value("#w") and end["outcome"] == "ready", end["reason"]


def shown(tmp_path, end):
    """What the closing list and the card say, and every file of the run in one text."""
    from hireloop import summary
    from hireloop.app import view
    from hireloop.runlog import read_run
    lines = read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]
    listed = "\n".join(summary.lines([x for x in lines if x["event"] == "step"]))
    files = b"\n".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.suffix in (".json", ".jsonl", ".txt"))
    return listed, str(view.summary(lines)["filled"]), files.decode("utf-8", "replace")


@pytest.mark.parametrize("new", ["+1 415 555 0199", ""], ids=["corrected", "taken out"])
def test_the_list_and_the_card_never_show_a_value_that_is_gone(page, calls, tmp_path, new):
    """Read at the end: our old number is not said to be in the form. What the person typed is in no file."""
    def change():
        page.click("#ph")
        page.keyboard.press("Control+A")
        page.keyboard.type(new) if new else page.keyboard.press("Delete")
        page.keyboard.press("Tab")

    end = go(page, tmp_path, PHONE, change)
    listed, card, files = shown(tmp_path, end)
    assert page.input_value("#ph") == new
    for where, text in (("closing list", listed), ("card", card)):
        phone = [line for line in text.splitlines() if "Phone" in line] or [text]
        assert not any("555 0132" in line for line in phone), f"{where} still shows the old number"
    assert not new or "555 0199" not in files, "what the person typed was written to a file"
