"""arch: a known site, one new question, and the AI does not answer: the rest of the form is filled all the same."""
import json
import pytest
from hireloop import agent, ai
from hireloop.browser import open_page
FORM = ('<title>Engineer at {c}</title><form><label for="first_name">First Name*</label><input id="first_name" required>{more}<button>Submit application</button></form>')
HARMLESS = '<label for="a">Which zorp tool do you like?*</label><input id="a" required>'
LEGAL = '<label for="b">Have you worked for a government zorp agency?*</label><select id="b" required><option value="">Select</option><option>Yes</option><option>No</option></select>'


@pytest.mark.parametrize("more", [HARMLESS, LEGAL], ids=["short call", "full reading"])
def test_the_rest_is_filled_when_the_ai_is_down(tmp_path, monkeypatch, more):
    def visit(company, more):
        with open_page() as page:
            page.route("**/*", lambda r: r.fulfill(body=FORM.format(c=company, more=more), content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/{company}/jobs/1", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs", profile_path="profiles/test.json")
            return end, page.input_value("#first_name")
    def down(**k): raise ai.AIError("bad_json")
    monkeypatch.setattr(agent.ai, "ask", down)
    visit("acme", "")
    end, name = visit("other", more)
    assert name and end["outcome"] == "needs_person", (end["outcome"], end["reason"], name)
