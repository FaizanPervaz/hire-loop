"""ask(): the only place that calls a model (systemdesign 8).

Every call to ask() writes exactly one ai_call line before it returns or raises.
Nothing raw from a failure (envelope, headers, stderr, exception text) is logged
or carried in an exception.
"""

import json
import math
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from hireloop import private
from hireloop.runlog import TOKEN_FIELDS, RunLog

MODEL = "claude-opus-5-6"
PURPOSES = frozenset({"understand", "layout", "repair", "essay", "essay_check", "custom", "baseline_step", "cv"})

API_URL = "https://api.anthropic.com/v1/messages"
API_MAX_TOKENS = 16000
# Windows limits a command line to 32,767 characters, and reports more as a missing file.
MAX_COMMAND_LINE = 32_000

# US dollars per million tokens at list price.
PRICE_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
PRICE_READ = "2026-12-23"
PRICES = {
    "claude-opus-5-6": {
        "input_tokens": 4.0,
        "cache_read_tokens": 0.20,
        "cache_write_tokens": 5.0,  # 5 minute cache
        "cache_write_1h_tokens": 8.0,
        "output_tokens": 20.0,
    }
}

# Removed from the CLI's environment so the login route cannot be redirected,
# switched to another provider or billed to a key. Only the names are logged.
DROPPED_ENV = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)

_MESSAGES = {
    "not_installed": "the claude command was not found",
    "logged_out": "not logged in, or no usable API key",
    "rate_limited": "rate limited or overloaded",
    "timeout": "no answer within the time limit",
    "bad_json": "the reply is not JSON",
    "empty": "the reply is empty",
    "schema": "the reply does not match the schema",
    "other": "the call failed",
    "private": "the text holds a personal detail of the applicant; it was not sent",
}


# What the person reads for each kind: what happened and what to do, never a name of the program.
_PLAIN = {
    "not_installed": "Claude is not installed on this computer, or the app cannot find it. Install Claude Code, "
                     "then press {again}.",
    "logged_out": "Your Claude login has expired. Open a terminal, type claude, sign in, then press {again}.",
    "rate_limited": "Your Claude limit is reached, or Claude is busy. Wait a while, then press {again}.",
    "timeout": "The AI did not answer in time. Check your internet connection, then press {again}.",
    "bad_json": "The AI gave an answer that could not be read. Press {again}.",
    "empty": "The AI gave an empty answer. Press {again}.",
    "schema": "The AI gave an answer that could not be used. Press {again}.",
    "other": "The AI did not answer. Check your internet connection, then press {again}.",
    "private": "That text holds a personal detail of yours, so it was not sent. Press {again}.",
}


def plain(kind: str, again: str = "Try again") -> str:
    return _PLAIN.get(kind, _PLAIN["other"]).format(again=again)


class AIError(Exception):
    """A failed call. ``kind`` is one of the kinds of systemdesign 8."""

    def __init__(self, kind: str):
        super().__init__(f"AI call failed ({kind}): {_MESSAGES[kind]}")
        self.kind = kind


@dataclass
class _Result:
    kind: str | None = None  # None means a reply arrived
    tokens: dict | None = None  # None means unknown
    cost: float | None = None
    reply: str | None = None
    env_dropped: list = field(default_factory=list)


def list_cost(model: str, tokens: dict, write_1h: int = 0) -> float | None:
    """List-price cost of ``tokens``, or None for a model that is not in PRICES."""
    price = PRICES.get(model)
    if price is None:
        return None
    total = sum(tokens[name] * price[name] for name in TOKEN_FIELDS)
    total += write_1h * (price["cache_write_1h_tokens"] - price["cache_write_tokens"])
    return total / 1_000_000


def ask(
    *,
    purpose: str,
    system: str,
    prompt: str,
    schema: dict,
    log: RunLog,
    attempt: int = 1,
    timeout_s: float = 60,
    api_url: str = API_URL,
    lean: bool = True,
) -> dict:
    """One model call, one ai_call log line. Returns JSON valid against schema, or raises AIError.

    The schema is checked here, not sent: ``system`` states the wanted shape.
    ``api_url`` exists for tests and may only be changed to a loopback address.
    ``lean=False`` runs the CLI with its default setup, for the overhead experiment
    only: it needs the cli route and an empty ``system``.
    """
    if purpose not in PURPOSES:
        raise ValueError(f"unknown purpose: {purpose}")
    _check_schema(schema)
    # The applicant's details travel with no call but the one that reads the CV.
    held = private.find(prompt, getattr(log, "private", None) or []) if purpose != "cv" else []
    if held:
        log.write("ai_refused", purpose=purpose, fields=held)
        raise AIError("private")

    route = os.environ.get("HIRELOOP_AI_ROUTE") or "cli"
    key = os.environ.get("ANTHROPIC_API_KEY", "") if route == "api" else ""
    if not lean and (route != "cli" or system):
        raise ValueError("the default setup needs the cli route and an empty system")
    log.doing(f"asking the AI ({purpose})")
    started = time.monotonic()
    interrupted = None
    try:
        if route == "cli":
            result = _ask_cli(system, prompt, timeout_s, lean)
        elif route == "api":
            result = _ask_api(system, prompt, timeout_s, key, api_url)
        else:
            route, result = "unknown", _Result("other")
    except Exception:  # the line must be written whatever went wrong
        result = _Result("other")
    except BaseException as stop:  # Ctrl-C during a paid call: log it, then stop
        result, interrupted = _Result("other"), stop

    # An echoed key is removed before the reply is parsed, logged or returned.
    if key and result.reply:
        result.reply = result.reply.replace(key, "[redacted]")
    value = None
    if result.kind is None:
        result.kind, value = _parse(result.reply, schema)

    def clean(text):
        return text.replace(key, "[redacted]") if key and text else text

    tokens = result.tokens or dict.fromkeys(TOKEN_FIELDS)
    extra = {"env_dropped": result.env_dropped} if result.env_dropped else {}
    if not lean:
        extra["setup"] = "default"
    log.write(
        "ai_call",
        call_id=f"c{1 + sum(line['event'] == 'ai_call' for line in log.lines)}",
        purpose=purpose,
        attempt=attempt,
        route=route,
        model=MODEL,
        **tokens,
        tokens_known=result.tokens is not None,
        list_cost_usd=result.cost,
        latency_ms=round((time.monotonic() - started) * 1000),
        ok=result.kind is None,
        error=None if result.kind is None else {"kind": result.kind, "message": _MESSAGES[result.kind]},
        system=clean(system),
        prompt=clean(prompt),
        reply=result.reply,
        **extra,
    )
    if interrupted is not None:
        raise interrupted
    if result.kind is not None:
        raise AIError(result.kind)
    return value


def _parse(reply: str | None, schema: dict) -> tuple[str | None, dict | None]:
    text = (reply or "").strip()
    if not text:
        return "empty", None
    if text.startswith("```") and text.endswith("```") and "\n" in text:
        text = text[text.index("\n") + 1 : -3].strip()
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return "bad_json", None
    if not isinstance(value, dict) or not _matches(value, schema):
        return "schema", None
    return None, value


# --- schema -----------------------------------------------------------------

_KEYWORDS = frozenset(
    {"type", "properties", "required", "additionalProperties", "items", "enum", "const",
     "minItems", "maxItems", "anyOf", "title", "description"}
)
_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _check_schema(schema) -> None:
    """Refuse, before any call, a schema this module would not fully enforce."""
    if not isinstance(schema, dict) or not schema:
        raise ValueError("schema must be a non-empty object")
    unknown = schema.keys() - _KEYWORDS
    if unknown:
        raise ValueError(f"unsupported schema keyword: {sorted(unknown)}")
    types = schema.get("type", [])
    for name in [types] if isinstance(types, str) else types:
        if name not in _TYPES:
            raise ValueError(f"unsupported schema type: {name}")
    children = list(schema.get("properties", {}).values()) + list(schema.get("anyOf", []))
    children += [schema[k] for k in ("items", "additionalProperties") if isinstance(schema.get(k), dict)]
    for child in children:
        _check_schema(child)


def _same(a, b) -> bool:
    return type(a) is type(b) and a == b


def _matches(value, schema: dict) -> bool:
    types = schema.get("type")
    if types is not None:
        names = [types] if isinstance(types, str) else types
        if not any(_TYPES[name](value) for name in names):
            return False
    if "enum" in schema and not any(_same(value, item) for item in schema["enum"]):
        return False
    if "const" in schema and not _same(value, schema["const"]):
        return False
    if "anyOf" in schema and not any(_matches(value, child) for child in schema["anyOf"]):
        return False
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        if any(name not in value for name in schema.get("required", [])):
            return False
        rest = schema.get("additionalProperties", True)
        for name, item in value.items():
            if name in properties:
                if not _matches(item, properties[name]):
                    return False
            elif rest is False or (isinstance(rest, dict) and not _matches(item, rest)):
                return False
    if isinstance(value, list):
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            return False
        if "items" in schema and not all(_matches(item, schema["items"]) for item in value):
            return False
    return True


# --- cli route --------------------------------------------------------------


def _find_cli() -> list[str] | None:
    path = shutil.which("claude")
    return [path] if path else None


def _count(value) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError("not a token count")
    return value


def _sum_models(usage_by_model) -> dict | None:
    """Add up every model the CLI reports. Any missing count makes all unknown."""
    names = ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens", "outputTokens")
    try:
        entries = list(usage_by_model.values())
        if not entries:
            return None
        return {ours: sum(_count(e[theirs]) for e in entries) for ours, theirs in zip(TOKEN_FIELDS, names)}
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _zero() -> dict:
    return dict.fromkeys(TOKEN_FIELDS, 0)


def _ask_cli(system: str, prompt: str, timeout_s: float, lean: bool = True) -> _Result:
    command = _find_cli()
    if command is None:
        return _Result("not_installed", _zero(), 0.0)
    env = dict(os.environ)
    dropped = [name for name in DROPPED_ENV if env.pop(name, None) is not None]
    # Without the last flag the command line keeps a copy of every call, a CV included, on disk.
    command += ["-p", "--model", MODEL, "--output-format", "json", "--no-session-persistence"]
    if lean:
        command += ["--tools", "", "--strict-mcp-config", "--setting-sources", "", "--system-prompt", system]
    if len(subprocess.list2cmdline(command)) > MAX_COMMAND_LINE:
        return _Result("other", _zero(), 0.0, env_dropped=dropped)
    try:
        # An empty folder: project instruction files would otherwise add tokens.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            done = subprocess.run(
                command, input=prompt, capture_output=True, encoding="utf-8",
                errors="replace", cwd=folder, env=env, timeout=timeout_s,
            )
    except subprocess.TimeoutExpired:
        return _Result("timeout", env_dropped=dropped)
    except FileNotFoundError:
        return _Result("not_installed", _zero(), 0.0, env_dropped=dropped)
    result = _read_envelope(done.returncode, done.stdout, done.stderr)
    result.env_dropped = dropped
    return result


def _read_envelope(returncode: int, stdout: str, stderr: str) -> _Result:
    try:
        envelope = json.loads(stdout)
        is_error = envelope["is_error"]
    except (ValueError, KeyError, TypeError):
        # No envelope: usage is unknown. The text is only used to pick a kind.
        return _Result(_classify(None, stderr + stdout) if returncode else "other")
    tokens = _sum_models(envelope.get("modelUsage"))
    cost = envelope.get("total_cost_usd")
    usable = isinstance(cost, (int, float)) and math.isfinite(cost) and cost >= 0
    cost = float(cost) if tokens is not None and usable else None
    text = envelope.get("result")
    if is_error is False and returncode == 0:
        return _Result(None, tokens, cost, text if isinstance(text, str) else None)
    status = envelope.get("api_error_status")
    kind = _classify(status, str(text))
    refused = kind in ("logged_out", "rate_limited") or (isinstance(status, int) and 400 <= status < 500)
    if tokens is None and refused and not envelope.get("modelUsage"):
        tokens, cost = _zero(), 0.0  # refused before the model ran
    return _Result(kind, tokens, cost)


def _classify(status, text: str) -> str:
    text = text.lower()
    if status in (401, 403):
        return "logged_out"
    if status in (429, 529):
        return "rate_limited"
    if status is None:
        # The last three: an OAuth session that ran out, as the command line words it.
        if any(said in text for said in ("not logged in", "/login", "invalid api key", "failed to authenticate",
                                         "session expired", "could not be refreshed")):
            return "logged_out"
        if any(said in text for said in ("rate limit", "usage limit", "hit your limit", "credit balance")):
            return "rate_limited"
    return "other"


# --- api route --------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _is_loopback(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "http" and parts.hostname in ("127.0.0.1", "::1", "localhost")


def _ask_api(system: str, prompt: str, timeout_s: float, key: str, url: str) -> _Result:
    if url != API_URL and not _is_loopback(url):
        return _Result("other", _zero(), 0.0)  # the key goes nowhere else
    if not key.strip():
        return _Result("logged_out", _zero(), 0.0)
    body = {"model": MODEL, "max_tokens": API_MAX_TOKENS, "system": system,
            "messages": [{"role": "user", "content": prompt}]}
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
    )
    handlers = [_NoRedirect()]
    if _is_loopback(url):
        handlers.append(urllib.request.ProxyHandler({}))  # never send the key to a proxy in clear
    try:
        with urllib.request.build_opener(*handlers).open(request, timeout=timeout_s) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as error:
        status = error.code
        error.close()
        if 400 <= status < 500:
            return _Result(_classify(status, ""), _zero(), 0.0)
        return _Result(_classify(status, ""))
    except TimeoutError:
        return _Result("timeout")
    except urllib.error.URLError as error:
        return _Result("timeout" if isinstance(error.reason, TimeoutError) else "other")
    return _read_message(data)


def _read_message(data) -> _Result:
    try:
        usage = data["usage"]
        tokens = {
            "input_tokens": _count(usage["input_tokens"]),
            "cache_read_tokens": _count(usage.get("cache_read_input_tokens") or 0),
            "cache_write_tokens": _count(usage.get("cache_creation_input_tokens") or 0),
            "output_tokens": _count(usage["output_tokens"]),
        }
        write_1h = _count((usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0)
    except (KeyError, TypeError, AttributeError, ValueError):
        return _Result("other")
    model = data.get("model")
    cost = list_cost(model if isinstance(model, str) else "", tokens, write_1h)
    content = data.get("content")
    blocks = content if isinstance(content, list) else []
    reply = "".join(
        b["text"] for b in blocks
        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)
    )
    kind = "other" if data.get("stop_reason") in ("max_tokens", "refusal") else None
    return _Result(kind, tokens, cost, reply)
