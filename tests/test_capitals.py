"""A value the site writes in its own capitals is still held (arch list, after RC D)."""

import pytest

from tests.test_agent import FORM, apply, calls, page, serve  # noqa: F401  (fixtures)


def rewritten(script):
    return FORM + ("<script>const f = document.querySelector('#first_name'); f.addEventListener('blur', () => "
                   f"{{ {script} }});</script>")


@pytest.mark.parametrize("script", ["f.value = f.value.toUpperCase()", "f.value = f.value.toLowerCase()"],
                         ids=["capitals", "small letters"])
def test_the_same_text_in_other_capitals_is_held(page, calls, tmp_path, script):
    serve(page, rewritten(script))
    end = apply(page, "acme", tmp_path)
    assert end["success"]["readback_equal"] and end["outcome"] != "failed", end["reason"]


def test_another_text_is_still_not_held(page, calls, tmp_path):
    serve(page, rewritten("f.value = 'JORDANA'"))
    end = apply(page, "acme", tmp_path)
    assert not end["success"]["readback_equal"] and end["outcome"] == "failed"
