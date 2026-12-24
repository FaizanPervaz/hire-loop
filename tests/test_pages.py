"""A portal's page structure is kept, with nothing anyone typed and nothing secret (systemdesign §14)."""

import json

import pytest

from hireloop import pages
from hireloop.browser import open_page

PERSON = ["Jordan Sample", "jordan.sample@example.com", "+1 415 555 0132"]
PAGE = """<!doctype html><meta charset="utf-8"><form id="apply" action="/send?token=SECRET1">
<input type="hidden" name="csrf" value="SECRET2"><script>var key = "SECRET3";</script>
<label for="n">Full name*</label><input id="n" name="n" required value="TYPED1">
<label for="c">Country</label><select id="c"><option>Jordan</option><option selected>Kenya</option></select>
<textarea id="t">TYPED2</textarea>
<button type="submit">Send it</button><a href="https://x.test/help?session=SECRET4">Help</a></form>"""


@pytest.fixture(scope="module")
def shape():
    with open_page() as page:
        page.set_content(PAGE)
        yield pages.structure(page.main_frame)


def test_the_shape_is_kept(shape):
    text = json.dumps(shape)
    for word in ('"apply"', "Full name*", '"Jordan"', '"Kenya"', "Send it", '"required"', '"textarea"'):
        assert word in text


def test_no_value_script_token_or_query_is_kept(shape):
    assert not any(secret in json.dumps(shape) for secret in ("SECRET", "TYPED", "token=", "session="))


def test_the_same_shape_keeps_its_file_and_another_is_the_next_version(shape, tmp_path):
    first = pages.save(shape, tmp_path, 0, PERSON)
    assert first.name == "1-0.json" and pages.save(shape, tmp_path, 0, PERSON) == first
    assert pages.save(shape | {"assets": ["cdn.test"]}, tmp_path, 0, PERSON).name == "2-0.json"


@pytest.mark.parametrize("personal", [["Full name*"], [], ["ab"]])
def test_a_page_holding_a_personal_value_or_with_none_to_look_for_is_not_saved(shape, tmp_path, personal):
    assert pages.save(shape, tmp_path, 0, personal) is None and list(tmp_path.iterdir()) == []


def test_the_questions_of_a_portal_are_kept_by_page_and_wording(tmp_path):
    folder = tmp_path / "structures" / "greenhouse"
    first = {"page": 0, "label": "Notice period*", "required": True, "options": ["2 weeks"], "meaning": "notice_period"}
    second = {"page": 1, "label": "Start date", "required": False, "options": [], "meaning": "unknown"}
    pages.remember_questions(folder, [second, first])
    pages.remember_questions(folder, [first | {"options": ["2 weeks", "1 month"]}])
    url = "https://boards.greenhouse.io/embed/job_app?for=acme&token=1"
    assert pages.known_questions(tmp_path, url) == [first | {"options": ["2 weeks", "1 month"]}, second]
    assert pages.known_questions(tmp_path, "https://jobs.lever.co/acme/1") == []
    (folder / "questions.json").write_text("not json", encoding="utf-8")
    assert pages.known_questions(tmp_path, url) == []


def test_pages_and_agent_name_the_same_systems():
    from hireloop import agent

    assert pages._SYSTEMS == agent.SITE_HOSTS
