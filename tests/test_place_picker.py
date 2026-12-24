"""A box that only keeps what is picked from its own suggestions, which have no ARIA role."""

from pathlib import Path

import pytest

from hireloop.browser import open_page
from hireloop.controls import ControlError, Controls

PAGE = (Path(__file__).parent / "fixtures" / "place_picker.html").read_text(encoding="utf-8")
BOX = [{"by": "id", "value": "location-input"}]


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def test_a_suggestion_that_typing_creates_is_picked_and_kept(page):
    page.set_content('<select><option>Unrelated</option></select>' + PAGE)
    controls = Controls(page)
    assert controls.type_then_pick(BOX, "San Francisco, CA, USA", query="San Francisco") == "San Francisco, CA, USA"
    page.locator("#location-input").blur()
    assert controls.read("text", BOX) == "San Francisco, CA, USA"
    assert page.locator("#selected-location").input_value() == "San Francisco, CA, USA"


def test_no_suggestion_that_says_the_same_is_picked(page):
    page.set_content("<script>window.PLACES = ['San Francisco, Petén, GTM', 'San Francisco, CO, USA'];</script>" + PAGE)
    with pytest.raises(ControlError):
        Controls(page, timeout_ms=1500).type_then_pick(BOX, "San Francisco, California, United States",
                                                       query="San Francisco", place=True)
    assert page.locator("#selected-location").input_value() == ""


def test_text_that_was_already_on_the_page_is_never_a_suggestion(page):
    page.set_content('<div>San Francisco</div><input id="location-input">')
    with pytest.raises(ControlError):
        Controls(page, timeout_ms=1000).type_then_pick(BOX, "San Francisco")


def test_the_same_city_written_short_is_picked_and_no_other(page):
    fresh = page.context.browser.new_page()  # the fixture's script cannot run twice in one window
    fresh.set_content(PAGE)
    picked = Controls(fresh).type_then_pick(BOX, "San Francisco, California, United States", query="San Francisco",
                                            place=True)
    assert picked == "San Francisco, CA, USA"
    assert fresh.locator("#selected-location").input_value() == picked
    fresh.close()


def test_a_list_that_shows_other_countries_for_the_city_alone_is_asked_again_with_the_region(page):
    fresh = page.context.browser.new_page()
    fresh.set_content("""<input id="location-input"><div id="list"></div><script>
      const box = document.getElementById('location-input'), list = document.getElementById('list');
      box.addEventListener('input', () => { list.innerHTML = '';
        const places = box.value.includes(', CA') ? ['San Francisco, CA, USA'] : ['San Francisco, Campeche, MEX'];
        for (const p of box.value.length > 3 ? places : []) { const d = document.createElement('div'); d.textContent = p;
          d.addEventListener('click', () => { box.value = p; list.innerHTML = ''; }); list.append(d); } });
    </script>""")
    picked = Controls(fresh, timeout_ms=1500).type_then_pick_place(BOX, "San Francisco, California, United States")
    assert picked == "San Francisco, CA, USA" and fresh.locator("#location-input").input_value() == picked
    fresh.close()
