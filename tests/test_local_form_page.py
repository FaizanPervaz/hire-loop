"""The changeable local form, without a browser."""

import pytest

from experiments.local_form import CHANGES, build, render


@pytest.mark.parametrize("name", sorted(CHANGES))
def test_every_change_alters_the_page(name):
    assert build([name]) != build()
    assert render([name]) != render()


def test_the_page_says_it_is_a_local_copy_and_submit_only_on_the_last_page():
    assert "LOCAL COPY" in render()
    html = render(["extra-page"])
    assert html.count('type="submit"') == 1 and html.index('class="next"') < html.index('type="submit"')


def test_any_two_changes_work_together_in_either_order():
    """qa1: --change rename --change move died with StopIteration."""
    for first in CHANGES:
        for second in CHANGES:
            render([first, second])
    render(list(CHANGES))
    render(list(reversed(CHANGES)))


def test_a_later_change_still_reaches_a_renamed_or_moved_field():
    pages = build(["rename", "extra-page", "sponsorship"])
    (field,) = [f for page in pages for f in page if f["id"] == "q_work_permit"]
    assert field in pages[1] and "visa sponsorship" in field["label"]
    assert build(["add-field", "add-field"]) == build(["add-field"])
