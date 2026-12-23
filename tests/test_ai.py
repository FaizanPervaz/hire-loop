"""Tests for ask(): a fake CLI, a fake API server, and every failure."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop import ai
from hireloop.runlog import RunLog

MARKER = "sk-MARKER-do-not-log-7f3a"
SCHEMA = {"type": "object", "required": ["ok"], "additionalProperties": False,
          "properties": {"ok": {"type": "boolean"}}}
NAMES = ("input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens")

FAKE_CLI = r'''
import json, os, sys, time
spec = json.loads(open(sys.argv[1], encoding="utf-8").read())
record = {"argv": sys.argv[2:], "stdin": sys.stdin.buffer.read().decode("utf-8"), "cwd": os.getcwd(),
          "env": [n for n in os.environ if n.startswith(("ANTHROPIC", "CLAUDE_CODE_USE"))],
          "files": os.listdir(".")}
open(sys.argv[1] + ".seen", "w", encoding="utf-8").write(json.dumps(record))
time.sleep(spec.get("sleep", 0))
sys.stdout.write(spec.get("stdout", ""))
sys.stderr.write(spec.get("stderr", ""))
sys.exit(spec.get("rc", 0))
'''


def envelope(result='{"ok": true}', models=None, **extra):
    models = {"claude-opus-5-6": usage(2, 0, 720, 9)} if models is None else models
    return json.dumps({"is_error": False, "result": result, "total_cost_usd": 0.005948,
                       "modelUsage": models, **extra})


def usage(i, r, w, o):
    return {"inputTokens": i, "cacheReadInputTokens": r, "cacheCreationInputTokens": w, "outputTokens": o}


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in (*ai.DROPPED_ENV, "HIRELOOP_AI_ROUTE"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def log(tmp_path):
    run = RunLog(tmp_path / "runs")
    yield run
    run.close()


@pytest.fixture
def cli(tmp_path, monkeypatch):
    script = tmp_path / "fake_claude.py"
    script.write_text(FAKE_CLI, encoding="utf-8")
    spec = tmp_path / "spec.json"

    def set_up(**values):
        spec.write_text(json.dumps(values), encoding="utf-8")
        monkeypatch.setattr(ai, "_find_cli", lambda: [sys.executable, str(script), str(spec)])
        return lambda: json.loads((tmp_path / "spec.json.seen").read_text(encoding="utf-8"))

    return set_up


def ask(log, **extra):
    values = {"purpose": "understand", "system": "sys", "prompt": "Zürich — 東京", "schema": SCHEMA, **extra}
    return ai.ask(log=log, **values)


def calls(log):
    return [json.loads(x) for x in log.path.read_text(encoding="utf-8").splitlines()]


def failed(log, kind, **extra):
    """Assert ask() raises ``kind`` after writing exactly one line, and return it."""
    with pytest.raises(ai.AIError) as error:
        ask(log, **extra)
    assert error.value.kind == kind
    assert error.value.__context__ is None
    assert MARKER not in str(error.value)
    (line,) = calls(log)
    assert line["ok"] is False and line["error"]["kind"] == kind
    assert MARKER not in log.path.read_text(encoding="utf-8")
    return line


def tokens(line):
    return [line[name] for name in NAMES]


# --- cli route ---------------------------------------------------------------


def test_cli_success_logs_the_four_token_types_and_the_lean_flags(log, cli):
    seen = cli(stdout=envelope())
    assert ask(log) == {"ok": True}
    (line,) = calls(log)
    assert tokens(line) == [2, 0, 720, 9]
    assert (line["route"], line["model"], line["list_cost_usd"], line["ok"]) == ("cli", ai.MODEL, 0.005948, True)
    assert (line["system"], line["prompt"], line["reply"]) == ("sys", "Zürich — 東京", '{"ok": true}')
    record = seen()
    assert record["argv"] == ["-p", "--model", ai.MODEL, "--output-format", "json", "--no-session-persistence", "--tools", "",
                              "--strict-mcp-config", "--setting-sources", "", "--system-prompt", "sys"]
    assert record["stdin"] == "Zürich — 東京"
    assert record["files"] == []


def test_cli_adds_the_tokens_of_every_model(log, cli):
    cli(stdout=envelope(models={"a": usage(1, 2, 3, 4), "b": usage(10, 20, 30, 40)}))
    ask(log)
    assert tokens(calls(log)[0]) == [11, 22, 33, 44]


def test_cli_child_never_gets_key_token_url_or_provider_switch(log, cli, monkeypatch):
    for name in ai.DROPPED_ENV:
        monkeypatch.setenv(name, MARKER)
    seen = cli(stdout=envelope())
    ask(log)
    assert seen()["env"] == []
    assert calls(log)[0]["env_dropped"] == list(ai.DROPPED_ENV)
    assert MARKER not in log.path.read_text(encoding="utf-8")


@pytest.mark.parametrize("models", [{}, {"a": {"inputTokens": 1}}, {"a": usage(1, 2, -3, 4)}])
def test_cli_success_without_full_usage_has_unknown_tokens_not_zero(log, cli, models):
    cli(stdout=envelope(models=models))
    ask(log)
    (line,) = calls(log)
    assert tokens(line) == [None] * 4
    assert line["tokens_known"] is False and line["list_cost_usd"] is None


def test_cli_missing(log, monkeypatch):
    monkeypatch.setattr(ai.shutil, "which", lambda name: None)
    assert tokens(failed(log, "not_installed")) == [0] * 4


@pytest.mark.parametrize(
    "status, text, kind",
    [
        (None, "Not logged in · Please run /login", "logged_out"),
        (401, "nope", "logged_out"),
        (429, "slow down", "rate_limited"),
        (None, "Claude usage limit reached", "rate_limited"),
        (404, "no such model", "other"),
    ],
)
def test_cli_error_envelopes(log, cli, status, text, kind):
    cli(stdout=envelope(result=f"{text} {MARKER}", models={}, is_error=True, api_error_status=status), rc=1)
    line = failed(log, kind)
    assert line["reply"] is None


def test_cli_server_error_with_no_usage_has_unknown_tokens(log, cli):
    cli(stdout=envelope(result="boom", models={}, is_error=True, api_error_status=500), rc=1)
    assert tokens(failed(log, "other")) == [None] * 4


def test_cli_timeout_has_unknown_tokens(log, cli):
    cli(sleep=5)
    line = failed(log, "timeout", timeout_s=0.5)
    assert tokens(line) == [None] * 4 and line["tokens_known"] is False


@pytest.mark.parametrize("stdout, rc", [("", 0), ("", 1), ("not json", 0), ("[]", 0), ("{}", 0)])
def test_cli_without_an_envelope_fails_and_never_logs_its_output(log, cli, stdout, rc):
    cli(stdout=stdout, stderr=f"trace {MARKER}", rc=rc)
    assert tokens(failed(log, "other")) == [None] * 4


def test_cli_nonzero_exit_is_a_failure_even_without_is_error(log, cli):
    cli(stdout=envelope(), rc=1)
    failed(log, "other")


@pytest.mark.parametrize(
    "reply, kind",
    [("", "empty"), ("   ", "empty"), ("sure!", "bad_json"), ('{"ok": 1}', "schema"), ("{}", "schema"),
     ('{"ok": true, "url": "x"}', "schema"), ("[true]", "schema")],
)
def test_unusable_replies_fail_closed_with_their_tokens(log, cli, reply, kind):
    cli(stdout=envelope(result=reply))
    line = failed(log, kind)
    assert tokens(line) == [2, 0, 720, 9] and line["reply"] == reply


@pytest.mark.parametrize("cost", ["NaN", "Infinity", "-1"])
def test_a_cli_cost_that_is_not_a_number_is_unknown_and_still_logged(log, cli, cost):
    cli(stdout=envelope().replace("0.005948", cost))
    ask(log)
    (line,) = calls(log)
    assert line["list_cost_usd"] is None and tokens(line) == [2, 0, 720, 9]


def test_a_system_prompt_too_long_for_the_command_line_is_not_reported_as_missing_cli(log, cli):
    cli(stdout=envelope())
    assert tokens(failed(log, "other", system="x" * 40_000)) == [0] * 4


def test_the_default_setup_sends_no_lean_flags(log, cli):
    seen = cli(stdout=envelope())
    ask(log, system="", lean=False)
    assert seen()["argv"] == ["-p", "--model", ai.MODEL, "--output-format", "json", "--no-session-persistence"]
    assert calls(log)[0]["setup"] == "default"


@pytest.mark.parametrize("extra", [{"system": "sys"}, {"system": "", "route": "api"}])
def test_the_default_setup_is_refused_where_it_cannot_be_honoured(log, monkeypatch, extra):
    monkeypatch.setenv("HIRELOOP_AI_ROUTE", extra.pop("route", "cli"))
    with pytest.raises(ValueError):
        ask(log, lean=False, **extra)
    assert calls(log) == []


def test_a_fenced_reply_is_read(log, cli):
    cli(stdout=envelope(result='```json\n{"ok": true}\n```'))
    assert ask(log) == {"ok": True}


def test_an_interrupted_call_still_writes_its_line(log, monkeypatch):
    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(ai, "_ask_cli", interrupt)
    with pytest.raises(KeyboardInterrupt):
        ask(log)
    (line,) = calls(log)
    assert line["ok"] is False and line["tokens_known"] is False


def test_a_second_attempt_writes_its_own_line(log, cli):
    cli(stdout=envelope(result="x"))
    for attempt in (1, 2):
        with pytest.raises(ai.AIError):
            ask(log, attempt=attempt)
    assert [(c["call_id"], c["attempt"]) for c in calls(log)] == [("c1", 1), ("c2", 2)]


@pytest.mark.parametrize("bad", [{"purpose": "chat"}, {"schema": {}}, {"schema": {"pattern": "x"}},
                                 {"schema": {"type": "thing"}},
                                 {"schema": {"properties": {"a": {"format": "uri"}}}}])
def test_a_caller_mistake_is_refused_before_any_call(log, monkeypatch, bad):
    monkeypatch.setattr(ai, "_find_cli", lambda: pytest.fail("called"))
    with pytest.raises(ValueError):
        ask(log, **bad)
    assert calls(log) == []


@pytest.mark.parametrize(
    "value, schema, ok",
    [
        ("a", {"enum": ["a"]}, True), ("b", {"enum": ["a"]}, False), (1, {"const": True}, False),
        (True, {"type": "integer"}, False), (None, {"type": ["string", "null"]}, True),
        ([1], {"type": "array", "items": {"type": "string"}}, False),
        ([], {"minItems": 1}, False), ([1, 2], {"maxItems": 1}, False),
        (1, {"anyOf": [{"type": "string"}]}, False),
        ({"a": 1}, {"additionalProperties": {"type": "string"}}, False),
    ],
)
def test_schema_checks(value, schema, ok):
    assert ai._matches(value, schema) is ok


# --- choosing the route ------------------------------------------------------


def test_an_unknown_route_calls_nothing(log, monkeypatch):
    monkeypatch.setenv("HIRELOOP_AI_ROUTE", MARKER)
    monkeypatch.setattr(ai, "_find_cli", lambda: pytest.fail("called"))
    assert failed(log, "other")["route"] == "unknown"


def test_a_key_alone_does_not_turn_the_api_route_on(log, cli, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", MARKER)
    monkeypatch.setattr(ai, "_ask_api", lambda *a: pytest.fail("api used"))
    cli(stdout=envelope(result="x", models={}, is_error=True, api_error_status=429), rc=1)
    assert failed(log, "rate_limited")["route"] == "cli"


# --- api route ---------------------------------------------------------------


@pytest.fixture
def server(monkeypatch):
    state = {"status": 200, "body": {}, "seen": [], "headers": {}}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["content-length"]))
            state["seen"].append((self.path, dict(self.headers), json.loads(body)))
            data = state["body"] if isinstance(state["body"], bytes) else json.dumps(state["body"]).encode()
            self.send_response(state["status"])
            for name, value in state["headers"].items():
                self.send_header(name, value)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            state["seen"].append((self.path, dict(self.headers), None))
            self.send_response(200)
            self.send_header("content-length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{httpd.server_port}/v1/messages"
    monkeypatch.setenv("HIRELOOP_AI_ROUTE", "api")
    monkeypatch.setenv("ANTHROPIC_API_KEY", MARKER)
    monkeypatch.setattr(ai, "_find_cli", lambda: pytest.fail("fell back to the cli"))
    yield state
    httpd.shutdown()
    httpd.server_close()


def message(text='{"ok": true}', model=ai.MODEL, **extra):
    return {"model": model, "stop_reason": "end_turn", "content": [{"type": "text", "text": text}],
            "usage": {"input_tokens": 100, "cache_read_input_tokens": 200,
                      "cache_creation_input_tokens": 300, "output_tokens": 40}, **extra}


def test_api_success_is_priced_from_the_table(log, server, capsys):
    server["body"] = message()
    assert ask(log, api_url=server["url"]) == {"ok": True}
    (line,) = calls(log)
    assert line["route"] == "api" and tokens(line) == [100, 200, 300, 40]
    assert line["list_cost_usd"] == pytest.approx((100 * 4 + 200 * 0.2 + 300 * 5 + 40 * 20) / 1e6)
    path, headers, body = server["seen"][0]
    assert {k.lower(): v for k, v in headers.items()}["x-api-key"] == MARKER
    assert (body["model"], body["system"], body["messages"][0]["content"]) == (ai.MODEL, "sys", "Zürich — 東京")
    out = capsys.readouterr()
    assert MARKER not in log.path.read_text(encoding="utf-8") + out.out + out.err


def test_api_one_hour_cache_writes_cost_more():
    counts = dict(zip(NAMES, (2, 0, 720, 9)))
    assert ai.list_cost(ai.MODEL, counts, write_1h=720) == pytest.approx(0.005948)


def test_api_unlisted_model_costs_unknown_not_zero(log, server):
    server["body"] = message(model="claude-next")
    ask(log, api_url=server["url"])
    assert calls(log)[0]["list_cost_usd"] is None


@pytest.mark.parametrize(
    "status, kind, counts",
    [(401, "logged_out", 0), (403, "logged_out", 0), (429, "rate_limited", 0), (400, "other", 0),
     (500, "other", None), (529, "rate_limited", None)],
)
def test_api_http_errors_never_log_the_echoed_key(log, server, status, kind, counts):
    server.update(status=status, body={"error": {"message": f"bad key {MARKER}"}})
    assert tokens(failed(log, kind, api_url=server["url"])) == [counts] * 4


@pytest.mark.parametrize("status", [301, 302, 303, 307])
def test_api_redirect_is_refused(log, server, status):
    # urllib would follow 301 to 303 and carry the key header along.
    server.update(status=status, headers={"location": server["url"] + "/elsewhere"})
    failed(log, "other", api_url=server["url"])
    assert [seen[0] for seen in server["seen"]] == ["/v1/messages"]


@pytest.mark.parametrize("body", [b"not json", {}, {"usage": {}}, []])
def test_api_unreadable_answers_fail_with_unknown_tokens(log, server, body):
    server["body"] = body
    assert tokens(failed(log, "other", api_url=server["url"])) == [None] * 4


@pytest.mark.parametrize("extra", [{"stop_reason": "max_tokens"}, {"stop_reason": "refusal"}])
def test_api_cut_off_or_refused_answers_fail(log, server, extra):
    server["body"] = message(**extra)
    assert tokens(failed(log, "other", api_url=server["url"])) == [100, 200, 300, 40]


def test_api_key_echoed_in_a_reply_is_redacted(log, server):
    server["body"] = message(text=f"your key is {MARKER}")
    assert failed(log, "bad_json", api_url=server["url"])["reply"] == "your key is [redacted]"


def test_api_key_echoed_in_a_usable_reply_is_not_returned(log, server):
    server["body"] = message(text=json.dumps({"note": MARKER}))
    value = ask(log, api_url=server["url"], schema={"type": "object"})
    assert value == {"note": "[redacted]"}


@pytest.mark.parametrize("key", ["", "   "])
def test_api_without_a_key_sends_nothing(log, server, monkeypatch, key):
    monkeypatch.setenv("ANTHROPIC_API_KEY", key)
    failed(log, "logged_out", api_url=server["url"])
    assert server["seen"] == []


def test_api_key_with_a_newline_leaks_nowhere(log, server, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", MARKER + "\nx")
    failed(log, "other", api_url=server["url"])


@pytest.mark.parametrize("url", ["http://example.com/v1", "https://127.0.0.1.example.com/v1",
                                 "http://127.0.0.1@example.com/v1"])
def test_api_key_is_never_sent_to_another_host(log, server, monkeypatch, url):
    monkeypatch.setattr(ai.urllib.request, "build_opener", lambda *a: pytest.fail("request made"))
    failed(log, "other", api_url=url)


def test_api_unreachable_server_is_logged(log, server):
    failed(log, "other", api_url="http://127.0.0.1:1/v1")
