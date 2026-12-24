"""The guard of conftest.py: a request of the agent's own to a real host never leaves this PC."""

import pytest

from hireloop import agent
from hireloop.browser import open_page


def test_the_agents_own_requests_to_a_real_host_are_refused():
    with open_page() as page:
        with pytest.raises(ConnectionError):
            page.request.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs/1")
        job = agent.job_of("https://boards.greenhouse.io/embed/job_app?for=acme&token=1")
        assert agent.listed_job(page, job)[:2] == ("", "")
