"""LEFT BLANK is said only of a box read as empty at the end (RC C): one that holds something that is
neither the agent's nor the person's is under PLEASE CHECK, and what stands there is not written."""

import pytest

from hireloop import agent, summary
from hireloop.app import view
from hireloop.runlog import read_run
from tests.test_agent import apply, calls, page, serve  # noqa: F401  (fixtures)
from tests.test_cv_box import paged
from tests.test_window_answers import ASK, body, window


def listed(tmp_path, end):
    lines = read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]
    text = summary.lines([x for x in lines if x["event"] == "step"])
    groups, group = {}, None
    for line in text:
        if line.startswith("  "):
            groups[group].append(line.strip())
        else:
            group = line.split(" (")[0]
            groups.setdefault(group, [])
    return groups


def about(groups, name):
    return {group: [x for x in found if name in x] for group, found in groups.items() if any(name in x for x in found)}


def test_a_value_the_site_put_in_during_the_window_is_not_listed_blank(page, calls, tmp_path):
    serve(page, body(ASK + '<label for="g">Zorp town</label><input id="g">'))

    def act(p):
        p.fill("#q9", "tea")
        p.evaluate("document.querySelector('#g').value = 'LateGuess'")
    groups = listed(tmp_path, apply(page, "acme", tmp_path, person=window(page, act)))
    assert about(groups, "Zorp town") == {"PLEASE CHECK": ["Zorp town: the site filled this in"]}


@pytest.mark.parametrize("box", [
    '<label for="g">Zorp town</label><input id="g" value="GuessTown" readonly>',  # locked by the page
    '<label for="g">Zorp town</label><input id="g"><script>const g = document.querySelector("#g"); '
    'g.value = "GuessTown"; g.addEventListener("input", () => setTimeout(() => g.value = "GuessTown", 20));'
    '</script>',  # a guess that comes straight back
], ids=["locked", "cannot be emptied"])
def test_without_a_window_a_value_of_the_site_is_not_listed_blank(page, calls, tmp_path, box):
    serve(page, body(box))
    end = apply(page, "acme", tmp_path)
    assert page.locator("#g").input_value() == "GuessTown"
    assert about(listed(tmp_path, end), "Zorp town") == {"PLEASE CHECK": ["Zorp town: the site filled this in"]}


def test_an_empty_box_is_still_listed_blank_and_the_persons_answer_is_theirs(page, calls, tmp_path):
    serve(page, body(ASK + '<label for="g">Zorp town</label><input id="g">'))
    groups = listed(tmp_path, apply(page, "acme", tmp_path, person=window(page, lambda p: p.fill("#q9", "tea"))))
    assert about(groups, "Zorp town") == {"LEFT BLANK": ["Zorp town"]}
    assert list(about(groups, "Favourite thing")) == ["ANSWERED BY YOU"]
    assert not any(b"LateGuess" in p.read_bytes() for p in tmp_path.rglob("*.jsonl"))


def test_our_value_that_is_gone_after_the_window_is_named_without_saying_who(page, calls, tmp_path):
    serve(page, body(ASK + '<button type="button" id="x" onclick="document.querySelector(\'#email\').value = \'\'">'
                     "x</button>"))

    def act(p):
        p.fill("#q9", "tea")
        p.click("#x")
    groups = listed(tmp_path, apply(page, "acme", tmp_path, person=window(page, act)))
    assert about(groups, "Email") == {"PLEASE CHECK": ["Email*: filled by the app, empty at the end"]}


def test_a_value_of_the_site_on_page_one_is_said_to_be_sent_and_page_two_is_not(page, calls, tmp_path):
    box = '<label for="{0}">{1}</label><input id="{0}" value="GuessTown" readonly>'
    name = '<label for="fn">First Name*</label><input id="fn" required>'
    end, text = paged(page, tmp_path, name + box.format("g", "Zorp town"),
                      '<label for="e">Email*</label><input id="e" required>' + box.format("h", "Blorp town"))
    assert page.input_value("#g") == "GuessTown"  # the box of page 1 went on with Next
    assert "Zorp town: the site filled this in, already sent with Next" in text
    assert "Blorp town: the site filled this in\n" in text + "\n"


@pytest.mark.parametrize("required", [False, True], ids=["optional", "required"])
def test_the_card_names_a_guess_that_could_not_be_emptied(page, calls, tmp_path, required):
    star, attr = ("*", " required") if required else ("", "")
    serve(page, body(f'<label for="g">Zorp town{star}</label><input id="g"{attr}><script>const g = '
                     'document.querySelector("#g"); g.value = "GuessTown"; g.addEventListener("input", () => '
                     'setTimeout(() => g.value = "GuessTown", 20));</script>'))
    end = apply(page, "acme", tmp_path)
    card = view.summary(read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0])
    assert [x["why"] for x in card["open"] if "Zorp town" in x["label"]] == ["The site filled this in, please check"]
