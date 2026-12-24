"""arch: the list may not say "the site filled this in" where the agent does not know it."""

from tests.test_agent import apply, calls, page, serve  # noqa: F401
from tests.test_list_blank import about, listed
from tests.test_window_answers import ASK, body, window

OWN_LIST = ('<label for="c">Zorp town</label><input id="c" role="combobox" readonly aria-expanded="false">'
            '<div id="o" role="option" onclick="document.querySelector(\'#c\').value = \'Bergen\'">Bergen</div>')


def test_a_choice_that_may_be_the_persons_is_not_called_the_sites(page, calls, tmp_path):
    serve(page, body(ASK + OWN_LIST))

    def act(p):
        p.fill("#q9", "tea")
        p.click("#o")  # the person picks; a script of the page writes it

    end = apply(page, "acme", tmp_path, person=window(page, act))
    said = about(listed(tmp_path, end), "Zorp town")
    assert page.input_value("#c") == "Bergen" and end["outcome"] == "needs_person", end["reason"]
    assert not any("the site filled this in" in line for found in said.values() for line in found), said
    assert list(said) == ["PLEASE CHECK"], said
