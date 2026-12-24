"""Control types and the Submit guard, on a local form."""

from pathlib import Path

import pytest

from hireloop.browser import open_page
from hireloop.controls import ControlError, Controls, SubmitRefused

FORM = (Path(__file__).parent / "fixtures" / "form.html").read_text(encoding="utf-8")
URL = "http://form.test/"


@pytest.fixture(scope="module")
def browser_page():
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        yield page


@pytest.fixture
def controls(browser_page):
    browser_page.goto(URL)
    return Controls(browser_page, [{"by": "id", "value": "listed"}], timeout_ms=1500)


def at(element_id):
    return [{"by": "id", "value": element_id}]


@pytest.mark.parametrize("control,element_id,value", [("text", "first", "Jordan"), ("textarea", "about", "Hello")])
def test_text_is_read_back(controls, control, element_id, value):
    controls.set_value(at(element_id), value)
    assert controls.read(control, at(element_id)) == value


def test_native_select(controls):
    controls.select_option(at("size"), "Small")
    assert controls.read("select", at("size")) == "Small"


def test_open_then_pick_prefers_the_exact_label(controls):
    assert controls.open_then_pick(at("combo"), "Yes") == "Yes"
    assert controls.read("combobox", at("combo")) == "Yes"


def test_type_then_pick_filtering_typeahead(controls):
    controls.type_then_pick(at("combo"), "San Francisco, California", query="San F", place=True)
    assert controls.read("typeahead", at("combo")) == "San Francisco, California, United States"


def test_ambiguous_option_is_refused_and_nothing_is_picked(controls):
    with pytest.raises(ControlError):
        controls.type_then_pick(at("combo"), "San F")
    assert controls.read("combobox", at("combo")) == ""


def test_picking_returns_the_full_label_the_page_will_show(controls):
    assert controls.open_then_pick(at("combo"), "  yellow ") == "Yellow"


def test_multiselect(controls):
    controls.type_then_pick(at("multi"), "Yes")
    controls.type_then_pick(at("multi"), "No")
    assert controls.read("multiselect", at("multi")) == ["Yes", "No"]


@pytest.mark.parametrize("control,element_id", [("radio", "yes"), ("checkbox", "agree")])
def test_radio_and_checkbox(controls, control, element_id):
    assert controls.read(control, at(element_id)) is False
    controls.check(at(element_id))
    assert controls.read(control, at(element_id)) is True


def test_upload_to_a_hidden_file_input(controls, tmp_path):
    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"%PDF-1.4 fictional")
    controls.set_file(at("resume"), resume)
    assert controls.read("file", at("resume")) == ["resume.pdf"]


@pytest.mark.parametrize("locators", [[], at("missing"), [{"by": "css", "value": ".twin"}]])
def test_a_locator_must_match_exactly_one_element(controls, locators):
    with pytest.raises(ControlError):
        controls.find(locators)


def test_fields_inside_an_iframe(controls):
    controls.page.set_content('<iframe id="emb" srcdoc="<input id=first>"></iframe>')
    controls.set_value(at("first"), "Jordan", frame=["iframe#emb"])
    assert controls.read("text", at("first"), frame=["iframe#emb"]) == "Jordan"


@pytest.mark.parametrize("element_id", ["send-btn", "inner", "unnamed", "finish", "apply", "listed", "forsubmit"])
def test_guard_refuses_a_click_that_could_submit(controls, element_id):
    controls.page.evaluate("window.clicks = 0; document.addEventListener('click', () => window.clicks++, true)")
    with pytest.raises(SubmitRefused):
        controls.click(controls.page.locator(f"#{element_id}"))
    assert controls.page.evaluate("window.clicks") == 0


@pytest.mark.parametrize("element_id", ["attach", "next-plain", "next"])
def test_guard_allows_plain_buttons_and_continue(controls, element_id):
    controls.click(controls.page.locator(f"#{element_id}"))
    assert controls.page.url == URL


@pytest.mark.parametrize("element_id,key", [("first", "Enter"), ("send-btn", "Space"), ("combo", "Enter")])
def test_guard_refuses_keys_that_could_submit(controls, element_id, key):
    with pytest.raises(SubmitRefused):
        controls.press(controls.page.locator(f"#{element_id}"), key)


def test_guard_allows_enter_inside_an_open_dropdown(controls):
    combo = controls.page.locator("#combo")
    controls.click(combo)
    controls.press(combo, "Enter")


@pytest.mark.parametrize("script", [
    "document.getElementById('send-btn').click()",
    "document.getElementById('f').submit()",
    "document.getElementById('f').requestSubmit()",
])
def test_page_barrier_cancels_a_submit_the_guard_never_saw(controls, script):
    controls.page.evaluate(script)
    controls.page.wait_for_timeout(200)
    assert controls.page.url == URL
    assert controls.blocked_submits() == 1


@pytest.mark.parametrize("html,shown", [
    ('<iframe src="https://www.recaptcha.net/recaptcha/enterprise/bframe?k=x"></iframe>', True),
    ('<iframe src="https://www.recaptcha.net/recaptcha/enterprise/bframe?k=x" style="visibility:hidden"></iframe>', False),
    ('<iframe src="https://www.recaptcha.net/recaptcha/enterprise/anchor?k=x"></iframe>', False),
    ('<iframe src="https://geo.captcha-delivery.com/captcha/?initialCid=x"></iframe>', True),
])
def test_captcha_challenge_is_detected_but_not_the_badge(controls, html, shown):
    controls.page.set_content(html)
    assert controls.captcha_shown() is shown


def test_captcha_challenge_inside_an_embedded_form_is_detected(controls):
    inner = "<iframe src='https://www.recaptcha.net/recaptcha/enterprise/bframe?k=x'></iframe>"
    controls.page.set_content(f'<iframe id="emb" srcdoc="{inner}"></iframe>')
    controls.page.wait_for_timeout(500)
    assert controls.captcha_shown() is True


def offer(controls, *labels):
    """A dropdown offering exactly these labels."""
    items = "".join(f"<li role=option>{label}</li>" for label in labels)
    controls.page.set_content(f'<input id="q" role="combobox" aria-expanded="true" aria-controls="l"><ul id="l">{items}</ul>')


@pytest.mark.parametrize("wanted,offered", [
    ("No", ["Yes", "Not applicable"]),
    ("No", ["Yes", "None of the above"]),
    ("No", ["Yes", "No, I do not require sponsorship"]),
    ("No", ["No preference"]),
    ("Yes", ["Yes, but I will need sponsorship"]),
    ("San Francisco, California", ["San Francisco, California, United States"]),
    ("Male", ["Female"]),
])
def test_only_an_exact_option_is_ever_picked(controls, wanted, offered):
    offer(controls, *offered)
    with pytest.raises(ControlError):
        controls.open_then_pick(at("q"), wanted)


@pytest.mark.parametrize("wanted,offered", [
    ("San Francisco", ["San Francisco County, California"]),
    ("Paris", ["Paris, France", "Paris, Texas, United States"]),
])
def test_a_place_may_only_gain_one_unambiguous_tail(controls, wanted, offered):
    offer(controls, *offered)
    with pytest.raises(ControlError):
        controls.type_then_pick(at("q"), wanted, place=True)


@pytest.mark.parametrize("name", ["Finish application", "SubmitApplication", "Complete", "Confirm and finish"])
def test_guard_refuses_custom_buttons_that_read_as_finishing(controls, name):
    controls.page.set_content(f'<div role="button" id="b">{name}</div>')
    with pytest.raises(SubmitRefused):
        controls.click(controls.page.locator("#b"))


def test_list_options_reads_them_all_picks_none_and_closes(controls):
    assert controls.list_options(at("combo"))[:3] == ["Yellow", "Yes", "No"]
    assert controls.page.locator("[role=option]").count() == 0
    assert controls.read("combobox", at("combo")) == ""


def test_list_options_of_a_box_that_only_fills_from_typing_is_empty(controls):
    controls.page.set_content('<input id="q" role="combobox">')
    assert controls.list_options(at("q")) == []
