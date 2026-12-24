"""READY means ready: every way a run looked finished and was not (ini-51r.43, qa1 on the practice portal)."""

import pytest

from hireloop.browser import open_page
from hireloop.controls import Controls
from hireloop import success
from hireloop.success import evaluate

ANY = [{"by": "css", "value": "button[type=submit], input[type=submit], form button:not([type])"}]
STAR = '<label for="a">Your name *</label><input id="a" value="Jordan">'
LAST = f"<form>{STAR}<button type=submit>Hand in</button></form>"
READ = ("Your name",)


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def judge(page, html, read=READ, **rest):
    page.goto("about:blank")
    page.set_content(html)
    return evaluate(Controls(page, ANY, timeout_ms=1000), ANY, (True,), None, read=read, **rest)


def failed(result):
    return [name for name, passed in result.items() if not passed and name != "ok"]


def test_the_last_page_with_everything_done_is_ready(page):
    result = judge(page, LAST)
    assert result["ok"] and failed(result) == []


@pytest.mark.parametrize("button", [
    "<button type=submit>Next</button>", "<button type=submit>Continue</button>", "<button type=submit>Next step</button>",
    "<button type=submit>Save and continue</button>", '<input type=submit value="Next">',
    '<div role=button tabindex=0>Continue</div><button type=submit>Hand in</button>'])
def test_a_page_with_a_next_button_is_not_the_last(page, button):
    result = judge(page, f"<form>{STAR}{button}</form>")
    assert not result["ok"] and "last_page" in failed(result)


def test_next_is_never_taken_for_the_final_button(page):
    assert "submit_reached" in failed(judge(page, f"<form>{STAR}<button type=submit>Next</button></form>"))


def test_no_final_button_is_not_reached(page):
    assert failed(judge(page, f"<form>{STAR}</form>")) == ["submit_reached"]


def test_continue_with_another_service_or_a_hidden_next_is_no_next(page):
    extra = '<button type=button>Continue with LinkedIn</button><button type=button hidden>Next</button>'
    assert judge(page, f"<form>{extra}{STAR}<button type=submit>Hand in</button></form>")["ok"]


def test_a_required_label_we_have_no_field_for_is_not_ready(page):
    dropdown = '<div><label>Pronouns *</label><button type=button aria-haspopup=listbox>Select an option</button></div>'
    html = f"<form>{STAR}{dropdown}<button type=submit>Hand in</button></form>"
    assert failed(judge(page, html)) == ["nothing_unread"]
    assert judge(page, html, read=("Your name", "Pronouns"))["ok"]


@pytest.mark.parametrize("mark", ["Travel (required)", "Travel*", "<span>Travel</span><span class=x>*</span>"])
def test_every_ordinary_required_mark_counts(page, mark):
    html = f"<form>{STAR}<div><label>{mark}</label><div>?</div></div><button type=submit>Hand in</button></form>"
    assert failed(judge(page, html)) == ["nothing_unread"]


def test_a_mark_on_a_hidden_block_or_on_an_ordinary_label_does_not_count(page):
    html = f"<form>{STAR}<div hidden><label>Old *</label></div><label>Portfolio</label><button type=submit>Hand in</button></form>"
    assert judge(page, html)["ok"]


def test_told_nothing_about_what_was_read_is_not_ready(page):
    assert failed(judge(page, LAST, read=None)) == ["nothing_unread"]


def test_typed_text_without_a_picked_place_is_empty(page):
    place = ('<div><label for=p>Where do you live now? *</label><input id=p value="San Francisco">'
             '<input type=hidden name=place value="" required></div>')
    html = f"<form>{STAR}{place}<button type=submit>Hand in</button></form>"
    read = ("Your name", "Where do you live now?")
    assert failed(judge(page, html, read)) == ["required_filled"]
    assert judge(page, html.replace('name=place value=""', 'name=place value="Seattle"'), read)["ok"]


def test_one_ticked_radio_answers_for_all_with_its_name(page):
    radios = ('<fieldset><legend>Travel *</legend><label><input type=radio name=t required checked>Yes</label>'
              '<label><input type=radio name=t required>No</label></fieldset>')
    html = f"<form>{STAR}{radios}<button type=submit>Hand in</button></form>"
    read = ("Your name", "Travel")
    assert judge(page, html, read)["ok"]
    assert failed(judge(page, html.replace("required checked", "required"), read)) == ["required_filled"]


def test_an_unfinished_earlier_page_is_never_forgotten(page):
    assert failed(judge(page, LAST, earlier_pages=(True, False))) == ["required_filled"]
    assert judge(page, LAST, earlier_pages=(True, True))["ok"]


ICON = '<svg width="8" height="8"><desc>SVGs not supported by this browser.</desc>SVGs not supported by this browser.</svg>'


def test_a_tick_icon_drawn_into_a_marked_label_does_not_make_it_unread(page):
    page.set_content(f'<form><fieldset><legend>*Are you based in Athens?{ICON}</legend>'
                     f'<label>{ICON}Yes<input type="radio" name="a" checked></label></fieldset></form>')
    assert success.unread_labels(page, ["*Are you based in Athens?"]) == []
    assert success.unread_labels(page, ["Email"]) == ["*Are you based in Athens?"]
