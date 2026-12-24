"""Shapes seen on Workable forms (tuning company), rebuilt as local pages."""

import pytest

from hireloop.reader import read_fields
from tests.test_agent import page, serve  # noqa: F401  (fixtures)

PHONE = """<form><label for="phone">Phone *</label>
<div class="tel"><div class="country"><button type="button">+1</button>
<ul role="listbox" hidden><li role="option">United States +1</li></ul></div>
<input id="phone" type="tel" required></div></form>"""


@pytest.mark.parametrize("kind, control", [("tel", "text"), ("text", "typeahead")])
def test_a_phone_box_beside_a_country_list_is_typed(page, kind, control):
    serve(page, PHONE.replace('type="tel"', f'type="{kind}"'))
    page.goto("https://apply.example.test/j/1")
    [field] = [f for f in read_fields(page, "Acme") if f.label.startswith("Phone")]
    assert field.control == control


# The privacy box as the saved structure shows it: a drawn box over a hidden input, icons with fallback text.
PRIVACY = """<form><div data-ui="privacy_policy"><label>
<div role="checkbox" tabindex="0" aria-checked="false" style="width:18px;height:18px;border:1px solid"
     onclick="if (event.target.tagName !== 'INPUT') { const i = this.querySelector('input'); i.checked = !i.checked; event.preventDefault() }">
<input type="checkbox" name="privacy_policy" HIDDEN required></div>
<span><svg width="1" height="1"><text>SVGs not supported by this browser.</text></svg>
I consent to the processing of my personal data. *</span></label></div></form>"""


@pytest.mark.parametrize("hidden", ['aria-hidden="true" tabindex="-1"', 'style="display:none"',
                                    'style="visibility:hidden"'])
def test_a_box_drawn_over_a_hidden_input_is_read_and_ticked(page, hidden):
    from hireloop.controls import Controls

    serve(page, PRIVACY.replace("HIDDEN", hidden))
    page.goto("https://apply.example.test/j/1")
    [field] = [f for f in read_fields(page, "Acme") if f.control == "checkbox"]
    assert field.required and field.label.startswith("I consent") and "SVG" not in field.label
    controls = Controls(page)
    controls.check([{"by": "name", "value": "privacy_policy"}], [])
    assert page.locator("input[name=privacy_policy]").is_checked()
    assert controls.read("checkbox", [{"by": "name", "value": "privacy_policy"}], [])


@pytest.mark.parametrize("style, required", [('.t::before { content: "*"; color: red }', True), ("", False)])
def test_a_star_drawn_by_the_stylesheet_marks_a_box_required(page, style, required):
    body = f"""<style>{style}</style><form><p>* Required fields</p><label for="n">Name *</label><input id="n" required>
    <div><label><input type="checkbox" name="privacy"><span class="t">I consent to the processing of my data.</span>
    </label></div></form>"""
    serve(page, body)
    page.goto("https://apply.example.test/j/1")
    [field] = [f for f in read_fields(page, "Acme") if f.control == "checkbox"]
    assert field.required is required


def test_icon_fallback_text_does_not_make_a_read_label_look_unread(page):
    from hireloop import success
    from hireloop.controls import Controls

    body = PRIVACY.replace("HIDDEN", 'style="display:none"')
    serve(page, body)
    page.goto("https://apply.example.test/j/1")
    read = [f.label for f in read_fields(page, "Acme")]
    judged = success.evaluate(Controls(page), [{"by": "css", "value": "button"}], [], [], read=read)
    assert judged["nothing_unread"], read


@pytest.mark.parametrize("control", ['<textarea id="a" required></textarea>',
                                     '<select id="a" required><option>Athens</option></select>'])
def test_an_answer_inside_its_label_does_not_change_the_question(page, control):
    from hireloop import success
    from hireloop.controls import Controls

    serve(page, f"<form><label>Are you based in Athens? *{control}</label><button>Submit</button></form>")
    page.goto("https://apply.example.test/j/1")
    read = [f.label for f in read_fields(page, "Acme")]
    page.evaluate("() => { const e = document.getElementById('a'); if (e.tagName === 'TEXTAREA') e.textContent = e.value = 'No, I am in Austin' }")
    judged = success.evaluate(Controls(page), [{"by": "css", "value": "button"}], [], [], read=read)
    assert judged["nothing_unread"], read
