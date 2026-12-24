"""No test reaches anything but this PC (hireloop/netguard.py).

A test that tries fails at its end, naming the host, also when the code swallowed the refusal. A test
that tries on purpose says so: ``@pytest.mark.tries("127.0.0.2")``.
"""

import os
import tempfile
from pathlib import Path

import pytest

_LOG = Path(tempfile.mkdtemp(prefix="netguard-")) / "children.log"
os.environ["HIRELOOP_NO_OUTSIDE"] = "1"  # before hireloop is imported; child processes inherit it
os.environ["HIRELOOP_NETGUARD_LOG"] = str(_LOG)
os.environ["HIRELOOP_NETGUARD_PARENT"] = str(os.getpid())

from hireloop import netguard  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line("markers", "tries(host, ...): this test tries these outside hosts on purpose")


def _log() -> str:
    return _LOG.read_text(encoding="utf-8") if _LOG.exists() else ""


@pytest.fixture(autouse=True)
def nothing_left_this_pc(request):
    netguard.tried.clear()
    before = len(_log())
    yield
    declared = {host for mark in request.node.iter_markers("tries") for host in mark.args}
    hosts = sorted((set(netguard.tried) | set(_log()[before:].split("\n"))) - declared - {""})
    netguard.tried.clear()
    if hosts:
        pytest.fail(f"this test tried to reach: {', '.join(hosts)}")
