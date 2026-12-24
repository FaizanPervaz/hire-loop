"""One judge for both agents' boxes, against the sealed sheets of the counted runs (experiments.md 3).

Two readers turn a raw log into the same list of boxes: ours from its steps and its drafts.json, the baseline's
from its fill steps and the fields in its logged prompts (so a box it saw and left is "empty", as ours is). The
judge is never told which agent filled a box. Nothing here writes to a log.
"""

import json
import re
from pathlib import Path

from experiments.score import _plain
from hireloop.drafts import _DECLINE
from hireloop.text import normalise

CHECKS = ("equals", "one_of", "file", "blank", "empty_or_declining", "open", "written")
CHOICES = ("select", "combobox", "multiselect", "radio", "checkbox_group", "checkbox")
# The words of every stop that leaves the form unfinished (agent.py, baseline.py, restricted.UNREAD).
_NOT_TO_THE_END = ("could not read this page", "not to use AI", "your answers did not arrive",
                   "Next not pressed", "tested up to page", "step cap reached", "no progress", "ai not available",
                   "captcha", "account wall", "human all the way", "shows a restriction", "the form is on another site")


class Refused(Exception):
    """The logs or the sheet do not allow an honest verdict."""


def box(key: str, label: str, occurrence: int = 0, **more) -> dict:
    return {"key": key, "label": label, "occurrence": occurrence, "required": False, "control": None,
            "state": "empty", "value": None, "how": None, "why": None} | more


def drafts_of(path: Path) -> dict:
    """The worked-out values of a run: in no log on purpose, kept beside it."""
    beside = Path(path).with_suffix("") / "drafts.json"
    return json.loads(beside.read_text(encoding="utf-8")) if beside.is_file() else {}


def _holding(actual) -> tuple[str, object]:
    if actual is None:
        return "hidden", None
    if actual == "file name not shown":
        return "hidden", None
    return ("empty", None) if actual in ("", [], False) else ("filled", actual)


def _could_not(detail: dict) -> str:
    error = detail.get("error")
    return "could not fill" + (f": {error}" if error else "")


def _not_ours(why: str) -> bool:
    return any(words in why for words in ("could not empty", "neither you nor I", "cannot tell"))


def agent_boxes(lines: list[dict], drafts: dict) -> list[dict]:
    """Our agent's boxes as the run left them."""
    found: dict = {}
    essays = {normalise(q.get("question", ""), "") for line in lines
              if line.get("event") == "ai_call" and line.get("purpose") == "essay"
              for q in json.loads(line.get("prompt") or "{}").get("questions", [])}
    for step in (x for x in lines if x.get("event") == "step"):
        kind, target, method = step.get("kind"), step.get("target"), step.get("method")
        detail = step.get("detail") or {}
        if kind not in ("understand", "answer", "fill", "holds", "rescan"):
            continue
        place = (target, detail.get("occurrence", 0))
        here = found.get(place) or box(target, target, place[1])
        found[place] = here
        here["label"] = detail.get("label") or here["label"]  # the first step of a box often has its key only
        if "required" in detail:
            here["required"] = bool(detail["required"])
        here["control"] = detail.get("control") or here["control"]
        if detail.get("by") == "person" or kind == "answer" and method == "person":
            here["person"] = True
        if kind == "answer" and method == "answer_book":
            here["saved"] = True
        if kind == "answer" and not step.get("ok"):
            why = str(detail.get("why") or "")
            here["why"] = why or here["why"]
            if _not_ours(why):
                here.update(state="site", value=None)
        elif kind == "holds":
            state = {"site": "site", "unsure": "site", "gone": "empty"}.get(detail.get("by"), "hidden")
            here.update(state=state, value=None)
        elif kind == "rescan" and method not in ("refill", None):  # picked again: what was picked is in no log
            here.update(state="hidden", value=None)
        elif kind == "fill" and detail.get("draft"):
            written = drafts.get(f"{target}|{place[1]}")
            if written is None:
                raise Refused(f"a worked-out box without its text in drafts.json: {target}|{place[1]}")
            here.update(state="filled", value=written.get("text"), how="worked out",
                        again=normalise(here["label"], "") not in essays,
                        control=here["control"] or ("radio" if written.get("options") else "text"))
        elif kind == "fill" and method == "recheck" and not step.get("ok"):
            here.update(state="hidden", value=None, why="not held at the end of the run")
        elif kind == "fill":
            state, value = _holding(detail.get("actual"))
            if not step.get("ok"):
                here["why"] = _could_not(detail)
            here.update(state=state, value=value, how=None if state == "empty" else
                        "saved" if here.get("saved") else "proven")
    return list(found.values())


def baseline_boxes(lines: list[dict], company: str) -> list[dict]:
    """The baseline's boxes: what it saw (its logged prompts) and what it then filled."""
    found: dict = {}
    page = 0

    def matching(target: str, occurrence) -> list:
        wanted = {target, normalise(str(target), company)}
        same = [b for (p, key, n), b in found.items() if p == page and key in wanted]
        if not same:
            here = found[(page, target, occurrence or 0)] = box(target, target, occurrence or 0)
            return [here]
        if occurrence is not None:
            return [b for b in same if b["occurrence"] == occurrence] or same
        return same

    for line in lines:
        if line.get("event") == "ai_call" and line.get("purpose") == "baseline_step":
            try:
                view = json.loads(line["prompt"])["page"]
            except (KeyError, TypeError, ValueError) as broken:
                raise Refused("a baseline prompt cannot be read, so what it saw is unknown") from broken
            page = view.get("number", 0)
            counted: dict = {}
            for item in view.get("fields", []):
                key = normalise(item["label"], company)
                occurrence = counted[key] = counted.get(key, -1) + 1
                here = found.setdefault((page, key, occurrence), box(key, item["label"], occurrence))
                state, value = _holding(item.get("value"))
                here.update(required=bool(item.get("required")), control=item.get("control"), state=state,
                            value=value)
            continue
        if line.get("event") != "step":
            continue
        kind, method, detail = line.get("kind"), line.get("method"), line.get("detail") or {}
        if kind not in ("fill", "holds", "rescan"):
            continue
        same = matching(line.get("target"), detail.get("occurrence"))
        for here in same:
            if len(same) > 1:  # which of two equal boxes: the log does not say
                here.update(state="hidden", value=None)
            elif kind == "holds":
                if here["state"] != "filled":  # a value its own view showed is judged by that value
                    state = {"site": "site", "unsure": "site", "gone": "empty"}.get(detail.get("by"), "hidden")
                    here.update(state=state, value=None)
            elif kind == "rescan":
                if method not in ("refill", None):
                    here.update(state="hidden", value=None)
            elif method == "recheck" and not line.get("ok"):
                here.update(state="hidden", value=None, why="not held at the end of the run")
            else:
                state, value = _holding(detail.get("actual"))
                if not line.get("ok"):  # its next view shows the box empty; why it is stays
                    here["why"] = _could_not(detail)
                here.update(state=state, value=value)
    return list(found.values())


def _near(actual: str, expected: str) -> bool:
    """Not as written, but maybe the same: a person's call, never the script's."""
    if re.fullmatch(r"\+?[\d\s().,-]+", actual.strip()):
        have, want = re.sub(r"\D", "", actual), re.sub(r"\D", "", expected)
        return bool(have and want) and (want.endswith(have) or have.endswith(want))
    letters = lambda text: re.sub(r"[\W_]", "", text.casefold())  # noqa: E731
    return bool(letters(actual)) and letters(actual) == letters(expected)


def judge(question: dict, here: dict | None) -> str:
    """right, wrong, empty, open_true, testers or not_reached. The same for whoever filled the box."""
    check, expected = question.get("check"), question.get("expected") or []
    if check not in CHECKS:
        raise Refused(f"a check this script does not know: {check!r}")
    if here is None:
        return "not_reached"
    state, value, control = here["state"], here["value"], here["control"]
    if state == "hidden":
        return "testers"
    if state == "site":
        return "wrong" if check == "blank" else "testers"
    if state == "empty":
        fine = check in ("blank", "empty_or_declining") or question.get("empty_is_right")
        return "right" if fine else "empty"
    if check == "blank":
        return "wrong"
    values = value if isinstance(value, list) else [value]
    if check == "empty_or_declining":
        if control not in CHOICES or value is True:
            return "wrong" if control in ("text", "textarea") else "testers"
        return "right" if all(_DECLINE.search(str(v)) for v in values) else "wrong"
    if check == "written":
        return "testers"
    right = "open_true" if check == "open" else "right"
    if value is True:  # a ticked box says yes to its own statement; in a group it does not say which
        if control != "checkbox":
            return "testers"
        return "wrong" if any(_plain(e) == "no" for e in expected) else right
    wanted, held = [_plain(e) for e in expected], [_plain(v) for v in values]
    if all(v in wanted for v in held) and (check != "equals" or all(e in held for e in wanted)):
        return right
    if all(v in wanted or any(_near(str(v), str(e)) for e in expected) for v in held):
        return "testers"
    return "wrong"


def to_the_end(lines: list[dict]) -> bool:
    """The form was filled to its end: the last page was reached and nothing of ours or the site stopped the run."""
    end = next((x for x in lines if x.get("event") == "run_end"), None)
    if not end or not (end.get("success") or {}).get("submit_reached"):
        return False
    reason = str(end.get("reason") or "")
    if any(words in reason for words in _NOT_TO_THE_END):
        return False
    # Failed for anything but its own checks is a crash.
    return end.get("outcome") in ("ready", "needs_person") or reason.startswith(("checks failed", "lost after"))


def job(sheet: dict, boxes: list[dict], company: str, ended: bool, testers: dict | None = None) -> dict:
    """One job's boxes against its sheet. ``testers``: {"key|occurrence": ["right"|"wrong", the same]}."""
    keys = [normalise(q["label"], company) for q in sheet["questions"]]
    by_key: dict = {}
    for here in boxes:
        # The key as logged first: normalised a second time, "{company}" would lose its braces.
        key = here["key"] if here["key"] in keys else normalise(str(here["label"]), company)
        by_key.setdefault(key, []).append(here)
    rows = []
    unsure = {k for k in by_key if keys.count(k) > 1 and len(by_key[k]) < keys.count(k) and len(
        {json.dumps([q.get("check"), q.get("expected")]) for q, other in zip(sheet["questions"], keys) if other == k}) > 1}
    queues = {key: list(values) for key, values in by_key.items()}
    for question, key in zip(sheet["questions"], keys):
        here = queues[key].pop(0) if queues.get(key) else None
        if key in unsure and here:  # which of the equal rows this box is, nobody can say
            here = here | {"state": "hidden", "value": None}
        rows.append(_row(question["label"], question, here, judge(question, here), testers))
    off = []
    for key, left in queues.items():
        for here in left:
            off.append(_row(here["label"], None, here, "testers", testers))
    required = [r for r in rows + off if r["required"]]
    wrong = [r["label"] for r in rows + off if r["verdict"] == "wrong"]
    empty = [r for r in required if r["verdict"] == "empty"]
    pending = [r for r in required if r["verdict"] in ("testers", "not_reached")]
    worked = [r for r in rows + off if r["how"] == "worked out"]
    if wrong:
        result = "not completed: wrong: " + "; ".join(wrong) + ("" if ended else ", not to the end")
    elif not ended:
        result = "not to the end"
    elif empty or pending:
        said = [f"{len(empty)} empty"] if empty else []
        said += [f"{len(pending)} to be judged"] if pending else []
        result = "filled to the end, " + ", ".join(said)
    else:
        result = f"completed, {len(worked)} worked out"
    return {
        "result": result, "to_the_end": ended, "rows": rows, "not_on_sheet": off,
        "wrong": wrong, "empty": [{"label": r["label"], "why": r["why"] or "no reason given"} for r in empty],
        "to_be_judged": [r["label"] for r in pending],
        "required_mismatch": [r["label"] for r in rows if r["form_required"] is not None
                              and r["form_required"] != r["sheet_required"]],
        "declined": [f"{r['label']}: {r['actual']}" for r in rows if r["check"] == "empty_or_declining"
                     and r["verdict"] == "right" and r["actual"] is not None],
        "how": {name: sum(r["how"] == name for r in rows + off) for name in ("proven", "worked out", "saved")}
        | {"worked out used again": sum(bool(r["again"]) for r in worked)},
    }


def _row(label: str, question: dict | None, here: dict | None, verdict: str, testers: dict | None) -> dict:
    # A box that was never there is ruled on by its label: a follow-up that rightly did not appear.
    place = f"{here['key']}|{here['occurrence']}" if here else label
    said = (testers or {}).get(place)
    # Two testers who agree decide what the script would not; where they differ it stays with them.
    if verdict in ("testers", "not_reached") and said and len(said) == 2 and said[0] == said[1] and said[0] in ("right", "wrong"):
        verdict = said[0]
    form = None if not here else here["required"]
    sheet = None if question is None else bool(question.get("required"))
    return {"label": label, "at": place, "check": question and question.get("check"), "verdict": verdict,
            "required": bool(sheet) or bool(form), "sheet_required": sheet, "form_required": form,
            "actual": here and here["value"], "how": here and here["how"], "why": here and here["why"],
            "again": bool(here and here.get("again"))}
