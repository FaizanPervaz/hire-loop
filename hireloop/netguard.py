"""With ``HIRELOOP_NO_OUTSIDE`` set, nothing this process does leaves this PC.

The tests set it. It only closes: any value, also empty or "0", means closed, and nothing opens
again. Without it this module does nothing. It is part of the package, so that every process that
imports ``hireloop`` is closed too, however a test started it and whatever else its environment says.

Closed: sockets and name lookups; every browser Playwright starts (no name resolves, and a proxy that
is not there takes the rest, numbers included); Playwright's own requests (``page.request``,
``context.request``, ``route.fetch``), which leave from its driver process; and the ``claude`` command.

A try is listed in ``tried`` so that the test fails. One kind is not: a lookup or a request of Playwright's
for a known job board (made-up companies are asked about all the time) is answered here, nothing is sent,
and nothing is listed.
"""

import ipaddress
import os
import socket
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

SWITCH = "HIRELOOP_NO_OUTSIDE"
_LOCAL = {"127.0.0.1", "::1", "localhost"}
_MADE_UP = (".test", ".example", ".invalid", ".localhost")  # reserved: never looked up
# The job boards the agent asks about made-up companies: answered here as "not found", never sent.
_BOARDS = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "teamtailor.com", "personio.com",
           "personio.de", "myworkdayjobs.com")
_PUBLIC = "93.184.216.34"  # what a lookup of a board answers; connecting to it is refused like any other
_BROWSER = ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
            "--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=<-loopback>;127.0.0.1;localhost"]

tried: list[str] = []  # outside hosts something tried to reach, for the test to fail on


class Refused(ConnectionError):
    pass


def closed() -> bool:
    return SWITCH in os.environ


def _name(host) -> str:
    return (host.decode() if isinstance(host, bytes) else str(host or "")).lower()


def _board(host: str) -> bool:
    return any(host == board or host.endswith("." + board) for board in _BOARDS)


def note(host: str) -> None:
    """Keep the try, also when the caller swallows the error. A child leaves it in a file."""
    tried.append(host)
    log = os.environ.get("HIRELOOP_NETGUARD_LOG")
    if log and str(os.getpid()) != os.environ.get("HIRELOOP_NETGUARD_PARENT"):
        with open(log, "a", encoding="utf-8") as out:
            out.write(host + "\n")


def _refuse(host: str, error=Refused):
    note(host)
    raise error(f"tried to reach {host}: nothing may leave this PC ({SWITCH} is set)")


def _sockets() -> None:
    real_connect, real_connect_ex, real_lookup = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def check(sock, address):
        if isinstance(address, tuple) and _name(address[0]) not in _LOCAL:
            _refuse(_name(address[0]))

    def connect(self, address):
        check(self, address)
        return real_connect(self, address)

    def connect_ex(self, address):
        check(self, address)
        return real_connect_ex(self, address)

    def getaddrinfo(host, port, *args, **kwargs):
        name = _name(host)
        if not name or name in _LOCAL or name == socket.gethostname().lower():
            return real_lookup(host, port, *args, **kwargs)
        try:
            ipaddress.ip_address(name)  # a number needs no lookup; connecting to it is refused
            return real_lookup(host, port, *args, **kwargs)
        except ValueError:
            pass
        if _board(name):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (_PUBLIC, port or 0))]
        if name.endswith(_MADE_UP):
            raise socket.gaierror(socket.EAI_NONAME, f"{name} is a made-up name")
        _refuse(name, lambda message: socket.gaierror(socket.EAI_NONAME, message))

    socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo


def _commands() -> None:
    real = subprocess.Popen.__init__

    def init(self, args, *rest, **kwargs):
        program = args if isinstance(args, str) else args[0]
        if Path(str(program)).stem.lower() == "claude":
            _refuse("the claude command")
        real(self, args, *rest, **kwargs)

    subprocess.Popen.__init__ = init


class _NotFound:
    ok, status, headers = False, 404, {}

    def __init__(self, url):
        self.url = url

    def json(self):
        return {}

    def text(self):
        return ""

    def body(self):
        return b""


def _seen(request) -> None:
    """A page, script, frame or beacon to an outside host fails in the browser: that is a try."""
    host = _name(urlsplit(request.url).hostname)
    failure = request.failure or ""
    if host and host not in _LOCAL and ("ERR_NAME_NOT_RESOLVED" in failure or "ERR_PROXY" in failure
                                        or "ERR_TUNNEL" in failure):
        note(host)


def _web_socket(socket_) -> None:
    """A refused web socket raises no failed request, so opening one to an outside host is the try."""
    host = _name(urlsplit(socket_.url).hostname)
    if host and host not in _LOCAL:
        note(host)


def _watch(page) -> None:
    page.on("websocket", _web_socket)


def _playwright() -> None:
    from playwright.sync_api import APIRequestContext, Browser, BrowserType, Route

    for name in ("launch", "launch_persistent_context"):
        def launch(self, *args, _real=getattr(BrowserType, name), **kwargs):
            kwargs["args"] = [*(kwargs.get("args") or []), *_BROWSER]
            return _real(self, *args, **kwargs)

        setattr(BrowserType, name, launch)

    real_context, real_page = Browser.new_context, Browser.new_page

    def new_context(self, *args, **kwargs):
        context = real_context(self, *args, **kwargs)
        context.on("requestfailed", _seen)
        context.on("page", _watch)
        return context

    def new_page(self, *args, **kwargs):
        page = real_page(self, *args, **kwargs)
        page.context.on("requestfailed", _seen)
        page.context.on("page", _watch)
        _watch(page)
        return page

    Browser.new_context, Browser.new_page = new_context, new_page

    def outside(address: str) -> str:
        host = _name(urlsplit(address).hostname)
        return "" if host in _LOCAL else host

    for name in ("get", "fetch", "post", "head", "put", "delete", "patch"):
        def request(self, url_or_request, *args, _real=getattr(APIRequestContext, name), **kwargs):
            address = url_or_request if isinstance(url_or_request, str) else url_or_request.url
            host = outside(address)
            if not host:
                return _real(self, url_or_request, *args, **kwargs)
            if _board(host) or host.endswith(_MADE_UP):
                return _NotFound(address)
            _refuse(host)

        setattr(APIRequestContext, name, request)

    real_fetch = Route.fetch

    def fetch(self, *args, **kwargs):
        host = outside(kwargs.get("url") or self.request.url)
        if host:
            _refuse(host)
        return real_fetch(self, *args, **kwargs)

    Route.fetch = fetch


_installed = False


def install_if_closed() -> None:
    global _installed
    if closed() and not _installed:
        _installed = True
        _sockets()
        _commands()
        _playwright()
