"""A portal's page structure is kept, with nothing anyone typed and nothing secret (ini-51r.43)."""

import json

import pytest

from hireloop import pages
from hireloop.browser import open_page

PAGE = """<!doctype html><meta charset="utf-8"><form id="apply" action="/send?token=SECRET1">
<input type="hidden" name="csrf" value="SECRET2"><script>var key = "SECRET3";</script>
<label for="n">Full name*</label><input id="n" name="n" required value="TYPED1">
<label for="c">Country</label><select id="c"><option>Jordan</option><option selected>Kenya</option></select>
<textarea id="t">TYPED2</textarea>
<button type="submit">Send it</button><a href="https://x.test/help?session=SECRET4">Help</a></form>"""


@pytest.fixture(scope="module")
def saved():
    with open_page() as page:
        page.set_content(PAGE)
        yield pages.structure(page.main_frame)


def test_the_shape_is_kept(saved):
    text = json.dumps(saved)
    for word in ('"apply"', "Full name*", '"Jordan"', '"Kenya"', "Send it", '"required": true', '"textarea"'):
        assert word in text


def test_no_value_script_token_hidden_field_or_query_is_kept(saved):
    assert not any(secret in json.dumps(saved) for secret in ("SECRET", "TYPED", "?"))


def test_one_file_per_shape(saved, tmp_path):
    first = pages.save(saved, tmp_path, ["jordan sample", "jordan.sample@example.com"])
    assert first == pages.save(saved, tmp_path, []) and first.is_file() and len(list(tmp_path.iterdir())) == 1


def test_a_page_holding_the_applicants_details_is_not_saved(saved, tmp_path):
    assert pages.save(saved, tmp_path, ["full name*"]) is None and list(tmp_path.iterdir()) == []
