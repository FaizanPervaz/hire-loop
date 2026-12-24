"""No test reaches a real site.

``page.route`` stands in for a page the browser loads, but not for a request the agent makes itself
(``page.request``): a test with a real-looking address would call the real job board. Those requests
are refused here for every host that is not this PC, the same as a board that does not answer.
"""

from urllib.parse import urlsplit

import pytest
from playwright.sync_api import APIRequestContext

_LOCAL = ("127.0.0.1", "localhost")


@pytest.fixture(autouse=True, scope="session")
def no_real_requests():
    patch = pytest.MonkeyPatch()
    for name in ("get", "fetch", "post", "head", "put", "delete", "patch"):
        real = getattr(APIRequestContext, name)

        def only_local(self, url_or_request, *args, _real=real, **kwargs):
            address = url_or_request if isinstance(url_or_request, str) else url_or_request.url
            if urlsplit(address).hostname not in _LOCAL:
                raise ConnectionError("a test tried to reach a real site")
            return _real(self, url_or_request, *args, **kwargs)

        patch.setattr(APIRequestContext, name, only_local)
    yield
    patch.undo()
