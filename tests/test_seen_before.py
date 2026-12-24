"""The card says "First time on this site" only the first time (ini-51r.46, E2E)."""

import json

import pytest

from hireloop import agent
from hireloop.app import view
from hireloop.browser import open_page
from hireloop.runlog import read_run
from tests.test_cv_box import ROOT

FORM = ('<title>Engineer at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" required>'
        '{}<button type="submit">Submit application</button></form>')


@pytest.mark.parametrize("extra", ["", '<label for="z">Zorp preference*</label><input id="z" required>'],
                         ids=["filled to the end", "one box left empty"])
def test_a_second_job_on_the_same_site_is_not_called_the_first_time(tmp_path, extra):
    said = []
    for job in (1, 2, 2):
        with open_page() as page:
            page.route("**/*", lambda route: route.fulfill(body=FORM.format(extra), content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/acme/jobs/{job}", cache_dir=tmp_path / "c",
                            runs_dir=tmp_path / "r", profile_path=ROOT / "profiles" / "test.json", no_ai=True)
        said.append(view.summary(read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0])["site"])
    # A form left unfinished is not learned: it was seen, and the card does not claim more.
    assert said == ["first", "seen", "seen"] if extra else said == ["first", "known", "known"], said
