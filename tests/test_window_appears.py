"""After the window was handed over nothing is emptied or filled over (RC B): a box that appears is read
as it stands. Touched by the person it is theirs; anything else in it stays, is named, and is not ready."""

import pytest

from tests.test_agent import apply, calls, page, serve  # noqa: F401  (fixtures)
from tests.test_window_answers import ASK, body, window


def appearing(required, value=""):
    """A second box that is drawn only once the first one is answered."""
    star, attr = ("*", " required") if required else ("", "")
    set_ = f' value="{value}"' if value else ""
    return body(ASK + f'<div id="more"></div><template id="t"><label for="n">Zorp town{star}</label>'
                f'<input id="n"{attr}{set_}></template><script>document.querySelector("#q9").addEventListener('
                "'input', () => { const m = document.querySelector('#more'); if (!m.firstChild) "
                "m.append(document.querySelector('#t').content.cloneNode(true)); });</script>")


@pytest.mark.parametrize("required", [False, True], ids=["optional", "required"])
def test_an_answer_in_a_box_that_appeared_is_kept(page, calls, tmp_path, required):
    serve(page, appearing(required))

    def act(p):
        p.fill("#q9", "tea")
        p.fill("#n", "Bergen")
    end = apply(page, "acme", tmp_path, person=window(page, act))
    assert page.locator("#n").input_value() == "Bergen"
    assert end["outcome"] == "ready", end["reason"]


@pytest.mark.parametrize("required", [False, True], ids=["optional", "required"])
def test_a_value_the_site_put_in_a_box_that_appeared_stays_and_is_not_ready(page, calls, tmp_path, required):
    serve(page, appearing(required, value="GuessTown"))
    end = apply(page, "acme", tmp_path, person=window(page, lambda p: p.fill("#q9", "tea")))
    assert page.locator("#n").input_value() == "GuessTown"
    assert end["outcome"] == "needs_person" and "Zorp town" in end["reason"], end["reason"]


def test_without_a_window_the_guess_is_still_taken_out(page, calls, tmp_path):
    serve(page, body('<label for="n">Zorp town</label><input id="n" value="GuessTown">'))
    apply(page, "acme", tmp_path)
    assert page.locator("#n").input_value() == ""


@pytest.mark.parametrize("how", ["typing", "a clear button"])
def test_a_value_of_ours_the_person_deletes_is_not_put_back(page, calls, tmp_path, how):
    serve(page, body(ASK + '<button type="button" id="x" onclick="document.querySelector(\'#email\').value = \'\'">'
                     "x</button>"))

    def act(p):
        p.fill("#q9", "tea")
        p.fill("#email", "") if how == "typing" else p.click("#x")
    end = apply(page, "acme", tmp_path, person=window(page, act))
    assert page.locator("#email").input_value() == ""
    assert end["outcome"] == "needs_person" and "Email" in end["reason"], end["reason"]
