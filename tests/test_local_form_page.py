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
