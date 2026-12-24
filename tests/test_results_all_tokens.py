"""Every token spent for the person stands in the sum of the results screen, named apart (super on ini-51r.37)."""

import re

from hireloop.browser import open_page
from hireloop.runlog import RunLog
from tests.test_app import app  # noqa: F401  (fixtures)


def spend(folder, sub, tokens, event=None, agent="learn", known=True):
    log = RunLog(folder / sub, site="x", company="y")
    log.write("run_start", agent=agent, url="u")
    if event:
        log.write("read_again", reason="read again after update", question=event)
    log.write("ai_call", purpose="essay", input_tokens=tokens, cache_read_tokens=0, cache_write_tokens=0,
              output_tokens=0, tokens_known=known, list_cost_usd=0.001 if known else None, ok=True)


def test_the_sum_holds_every_kind_named_apart(app):
    spend(app.folder, "runs", 1000, event="why|us")
    spend(app.folder, "runs", 200)
    spend(app.folder, "runs", 9999, agent="baseline")  # the comparison is shown apart, as before
    spend(app.folder, "cv-runs", 3000)
    spend(app.folder, "better-runs", 4000)
    spent = app.results()["spent"]
    assert (spent["applications"], spent["cv"], spent["written_again"], spent["total"]) == (1200, 3000, 4000, 8200)
    assert spent["read_again"] == 1 and spent["all_known"] is True
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name=re.compile("Results")).click()
        page.get_by_text("All tokens spent for you").wait_for()
        said = page.locator("main").inner_text()
    for words in ("Applications", "1,200", "Your CV", "3,000", "Texts written again", "4,000", "8,200",
                  "1 question read again after an update"):
        assert words in said, words


def test_a_call_that_did_not_say_what_it_cost_makes_the_sum_at_least(app):
    spend(app.folder, "cv-runs", 3000)
    spend(app.folder, "better-runs", 0, known=False)
    spent = app.results()["spent"]
    assert spent["total"] == 3000 and spent["all_known"] is False and spent["cost_usd"] is not None
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name=re.compile("Results")).click()
        page.get_by_text("at least 3,000").first.wait_for()
