"""A box that takes only a number is recorded as one, so the card can say what to type."""

from types import SimpleNamespace

from hireloop import agent
from hireloop.controls import Controls
from hireloop.types import Field, Locator, Meaning
from tests.test_agent import page  # noqa: F401  (fixtures)




def test_an_open_number_box_is_logged_as_one(page):
    body = '<form><label for="z">Zorp count*</label><input id="z" type="number" required><button>Submit</button></form>'
    page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
    page.goto("http://127.0.0.1:9/j")
    written = []
    run = agent.Run.__new__(agent.Run)
    run.person, run.waiting, run.frame = None, [], []
    run.profile = SimpleNamespace(facts={}, work_status={})  # a real run has one; its limits are shown with a question
    run.controls = Controls(page)
    run.step = lambda *a, **k: written.append(k.get("detail"))
    run.leave_open(Field(key="z", label="Zorp count*", control="text", locators=(Locator("id", "z"),)),
                   Meaning("unknown"), "no answer")
    assert written[0]["number"] is True
