"""Two public forms: a place list that writes its value late, and a "how did you hear" option with a list inside."""

from dataclasses import replace
from pathlib import Path

import pytest

from hireloop.browser import open_page
from hireloop.controls import Controls
from hireloop.profile import MissingFact, load
from hireloop.types import Job, Meaning

ME = load(Path(__file__).resolve().parents[1] / "profiles" / "test.json")
JOB = Job("u", "teamtailor", "acme", "1", "US", "Acme")
CHOSEN = "1 Market St, San Francisco CA 94105-1301, United States"
LATE = f"""<input id="a" role="combobox" aria-controls="l" aria-expanded="true"><ul id="l" role="listbox"></ul>
<script>a.oninput = () => l.innerHTML = '<li role=option>{CHOSEN}</li>';
l.onclick = () => {{ l.innerHTML = ''; setTimeout(() => a.value = '{CHOSEN}', 700); }};</script>"""


def test_the_picked_address_is_read_after_the_box_has_it():
    with open_page() as page:
        page.set_content(LATE)
        controls = Controls(page)
        picked = controls.type_then_pick_place([{"by": "id", "value": "a"}], "1 Market Street, San Francisco, CA 94105, United States")
        assert page.locator("#a").input_value() == picked == CHOSEN


def heard(*options):
    me = replace(ME, facts=ME.facts | {"how_heard": ["LinkedIn", "Job board"]})
    return me.answer(Meaning("how_heard"), JOB, options=options)


def test_the_option_that_lists_the_persons_answer_beats_other():
    assert heard("Friend", "Social Media (LinkedIn, Facebook etc)", "Other").text == "Social Media (LinkedIn, Facebook etc)"


@pytest.mark.parametrize("options,expected", [
    (("Job board (not LinkedIn)", "Other"), "Other"),  # "not LinkedIn" is not LinkedIn
    (("Social (LinkedIn)", "Ads (LinkedIn)", "Other"), "Other"),  # two list it: neither is sure
    (("Social Media (Facebook etc)", "Other"), "Other"),
])
def test_nothing_is_guessed_from_brackets(options, expected):
    assert heard(*options).text == expected


def test_with_nothing_true_offered_it_stays_open():
    assert isinstance(heard("Friend", "Ads (Facebook)"), MissingFact)
