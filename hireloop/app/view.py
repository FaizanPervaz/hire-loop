"""A raw run log in plain words for the screen. Nothing is counted a second time."""

import re

from hireloop import limits
from hireloop import fields
from hireloop.person import _wording_may_be_saved, plain_why
from hireloop.runlog import totals
from hireloop.types import Field

_SITE_FILLED = "The site filled this in, please check"
_STATE = {"ready": "ready", "needs_person": "open", "failed": "could_not"}


# What a person says about one company or one job is never made their answer for all of them.
ONE_COMPANY = ("why_company", "why_role", "how_heard", "referral", "cover_letter", "preferred_office",
                "additional_info", "product_user")


def _field_path(meaning: str) -> str | None:
    """The one profile field a meaning is answered from."""
    if meaning in ONE_COMPANY:
        return None
    found = [e.path for e in fields.ENTRIES if meaning in e.meanings and "{country}" not in e.path]
    return found[0] if found else None


_AGREEMENT = re.compile(r"\b(?:i )?(?:consent|agree|acknowledge|accept|certify|confirm|understand)\b|\bprivacy\b", re.I)


_PRIVACY = re.compile(r"\bprivacy\b|\bprocessing of my (?:personal )?data\b", re.I)


def picked(lines: list) -> dict:
    """Field key -> the suggestion this run picked and read back: the next round picks the same one."""
    return {line["target"]: line["detail"]["actual"] for line in lines
            if line.get("event") == "step" and line.get("kind") == "fill" and line.get("ok")
            and line.get("method") == "type_then_pick" and line.get("detail", {}).get("actual")}


def keeps(label: str, key: str, understood: tuple | None, options: list | None = None) -> tuple[str, str | None]:
    """Where an answer typed at the end goes: ``("profile", path)``, ``("company", None)`` or ``("nothing", None)``."""
    # A privacy notice offered as Yes and No is a consent too. Only one that says it is about privacy or
    # the processing of data: a bare "I confirm" over two buttons could be a question about the person.
    yes_no = bool(options) and {option.strip().lower() for option in options} == {"yes", "no"}
    if _AGREEMENT.search(label) and (not options or yes_no and _PRIVACY.search(label)):
        return "agreement", None  # the person's own decision, saved by its exact text
    meaning, method, country = (*(understood or ("unknown", "")), None)[:3]
    path = _field_path(meaning)
    # A yes or no about one figure or place says nothing about the next one: it is this company's.
    particular = yes_no and meaning in ("willing_onsite", "willing_to_relocate", "at_least_18", "years_experience") \
        and limits.is_particular(label)
    if path and method in ("rule", "standard") and country is None and not particular:
        return "profile", path
    if _wording_may_be_saved(Field(key=key, label=label, control="text")):
        return "company", None
    return "nothing", None


# What a failure of the browser or the site means, said without its own words.
_FAILURES = (
    (r"^this site shows a restriction", "this site shows a restriction, so I stopped. I will not try it again by "
                                        "myself. Wait before you try, or apply on the site yourself."),
    (r"ERR_NAME_NOT_RESOLVED|ERR_ADDRESS|ERR_CONNECTION|ERR_INTERNET|invalid URL",
     "this address could not be opened. Check the link."),
    (r"ERR_CERT|ERR_SSL", "the site's secure connection failed, so nothing was filled."),
    (r"Timeout", "the page did not answer in time. Try again later."),
    (r"^no form|no form fields", "there is no application form at this link."),
    (r"^checks failed", "something on the form could not be filled. Check the picture."),
    (r"^ai not available", "the AI could not be reached. Try again later."),
    (r"Error:|Exception", "something went wrong on this page."),
)


def plain_failure(reason: str) -> str:
    return next((said for pattern, said in _FAILURES if re.search(pattern, reason)), reason[:200])


_LISTS = {"facts.prior_employers": "companies you have worked for",
          "facts.interviewed_companies": "companies you have interviewed with",
          "facts.relative_companies": "companies where a relative or close contact works"}


def _not_ours(detail: dict) -> bool:
    """A value stands there that we did not put in and leave standing: never listed as blank."""
    return any(word in str(detail.get("why")) for word in ("could not empty", "neither you nor I", "cannot tell"))


_ASKS = {"captcha": "This site wants to check that you are a person."}
# A run that ended at a wall: the reason is a word of the program, the card says what happened and what to do.
_WALLS = {
    "captcha": "This site wants to check that you are a person. {}I stopped. Nothing was submitted. Try again.",
    "this portal wants a human all the way": "This site keeps asking to check that you are a person, so I "
                                             "stopped. Nothing was submitted. Try again.",
    "account wall": "This site asks you to sign in, so I stopped. Nothing was submitted. Apply on the site yourself.",
}
_ENDED = {"closed": "You closed the window, so ", "nobody": "Nobody answered in time, so "}


def at_a_wall(reason: str, lines: list[dict]) -> str | None:
    """The card's words for a run that ended at a wall, else None."""
    ended = next((x.get("ended") for x in reversed(lines) if x.get("event") == "human_help" and "ended" in x), None)
    said = _WALLS.get(reason)
    return said and said.format(_ENDED.get(ended, "So "))


def waits(lines: list[dict]) -> dict | None:
    """What a run that is still going asks of the person right now, if anything."""
    asked = None
    for line in lines:
        if line.get("event") == "human_help" and "waiting" in line:
            why = _ASKS.get(line.get("reason", ""), line.get("reason", ""))
            asked = {"need": line.get("need", "check"), "why": why} if line["waiting"] else None
        elif line.get("event") == "run_end":
            asked = None
    return asked


def contact(lines: list[dict]) -> str:
    """What may have reached the site in this run: "sent", "opened" (nothing was put in) or "none"."""
    if any(x.get("event") == "step" and x.get("kind") in ("fill", "next_page") for x in lines):
        return "sent"  # a failed fill may still have typed
    reason = next((x.get("reason") or "" for x in lines if x.get("event") == "run_end"), "")
    started = any(x.get("event") in ("run_start", "step") for x in lines)
    if not lines or not started and re.search(r"Page\.goto|net::ERR|invalid URL", reason):
        return "none"
    return "opened"


def summary(lines: list[dict]) -> dict:
    """What the screen shows of one run: what it does now, the events, what was filled and what is open."""
    out = {"company": None, "site": None, "host": None, "now": "Opening the page", "state": "working",
           "filled": [], "open": [], "written": [], "events": [], "saving": None}
    understood, questions, blank, changeable = {}, {}, {}, []

    places: list = []  # the box of each entry of out["filled"]

    def event(line, kind, text):
        out["events"].append({"n": line.get("seq", 0), "at": line.get("ts"), "kind": kind, "text": text})
        out["now"] = text

    for line in lines:
        name, kind, detail = line.get("event"), line.get("kind"), line.get("detail") or {}
        full = detail.get("label") or line.get("target") or ""
        label = full[:120]
        if name == "run_start":
            out["company"] = line["job"].get("company_name")
            here = line.get("known_from")  # learned by somebody on this PC: the system's shape, nothing personal
            out["site"] = "known_here" if here else "known" if line.get("site_known") \
                else "seen" if line.get("seen_before") else "first"
            event(line, "opening", {"known_here": "Known on this PC: reusing what a system looks like",
                                    "known": "Known site: reusing what was learned", "seen": "Seen before, not learned yet",
                                    "first": "First time on this site: learning"}[out["site"]])
        elif name == "ai_call":
            event(line, "asking_ai", "Asking the AI how to read this form")
        elif name == "step" and kind == "open":
            event(line, "opening", "Opening the application form")
        elif name == "step" and kind == "read":
            event(line, "reading", f"Read {detail.get('fields', 0)} questions")
        elif name == "step" and kind == "understand":
            understood[line["target"]] = (detail.get("meaning", "unknown"), line.get("method"), detail.get("country"),
                                          detail.get("polarity"))
        elif name == "step" and kind == "fill" and detail.get("draft"):  # the text itself is in no log
            questions.pop((line["target"], detail.get("occurrence", 0)), None)
            out["written"].append({"question": f"w{len(out['written'])}", "key": line["target"],
                                   "at": f"{line['target']}|{detail.get('occurrence', 0)}", "label": label})
            event(line, "filling", f"Wrote for you: {label}")
        elif name == "step" and kind == "fill" and line.get("ok"):
            questions.pop((line["target"], detail.get("occurrence", 0)), None)
            value = f"agreed by you on {detail['agreed']}" if detail.get("agreed") else str(detail.get("actual", ""))
            places.append((line["target"], detail.get("occurrence", 0)))
            out["filled"].append({"label": label, "value": value, "check": detail.get("control") != "file"
                                  and understood.get(line["target"], ("", ""))[1] == "ai"}
                                 | ({"cv_lines": detail["cv_lines"]} if detail.get("cv_lines") else {})
                                 | ({"source": detail["because"]} if detail.get("because") else {}))
            if detail.get("control") not in ("file", "checkbox") and not detail.get("agreed"):
                # Changeable at the end; a file only by a new CV, a tick or agreement not here.
                changeable.append((out["filled"][-1], line["target"], detail.get("options") or []))
            event(line, "filling", f"Filled {label}")
        elif name == "step" and kind == "answer" and not line.get("ok") and not detail.get("required") \
                and line.get("method") != "person" and not detail.get("check") and not _not_ours(detail):
            blank[(line["target"], detail.get("occurrence", 0))] = label  # optional, and nothing put in
        elif name == "step" and kind == "fill" and detail.get("required"):
            questions[(line["target"], detail.get("occurrence", 0))] = (full, detail | {"why": "could not fill"})
            event(line, "open_question", f"Left for you: {label}")
        elif name == "step" and kind == "answer" and line.get("method") == "person" \
                and (line["target"], detail.get("occurrence", 0)) in places:
            # The person corrected or took out what we filled: our old value is not in the form any more.
            at = places.index((line["target"], detail.get("occurrence", 0)))
            del places[at], out["filled"][at]
            if not line.get("ok") and detail.get("required"):
                questions[(line["target"], detail.get("occurrence", 0))] = (full, detail | {"why": "you emptied it"})
        elif name == "step" and kind == "holds" and detail.get("by") == "site" \
                and (line["target"], detail.get("occurrence", 0)) in questions:
            at = (line["target"], detail.get("occurrence", 0))
            questions[at] = (questions[at][0], questions[at][1] | {"why": _SITE_FILLED})
        elif name == "step" and kind == "answer" and not line.get("ok") \
                and _not_ours(detail):
            # A value we did not put there and leave standing is the person's to check, required or not.
            said = detail["why"] if "cannot tell" in str(detail.get("why")) else _SITE_FILLED
            questions[(line["target"], detail.get("occurrence", 0))] = (full, detail | {"why": said})
            event(line, "open_question", f"Left for you: {label}")
        elif name == "step" and kind == "answer" and detail.get("yours"):  # theirs to tick: listed, required or not
            questions[(line["target"], detail.get("occurrence", 0))] = (full, detail)
            event(line, "open_question", f"Left for you: {label}")
        elif name == "step" and kind == "answer" and detail.get("check"):  # said, never asked
            questions.pop((line["target"], detail.get("occurrence", 0)), None)
            event(line, "open_question", detail.get("note") or detail["why"])
        elif name == "step" and kind == "answer" and not line.get("ok") and detail.get("required"):
            questions[(line["target"], detail.get("occurrence", 0))] = (full, detail)
            event(line, "open_question", f"Left for you: {label}")
        elif name == "human_help":
            event(line, "problem", "This page needs a person: " + str(line.get("reason", "")))
        elif name == "run_end":
            out["state"] = _STATE.get(line.get("outcome"), "could_not")
            reason = line.get("reason") or ""
            event(line, "done", {"ready": "Filled and ready for you to check",
                                 "open": "Filled, except for a short list"}.get(out["state"], "Could not finish"))
            if out["state"] == "could_not":
                out["now"] = "Could not finish: " + plain_failure(reason)
    for number, ((key, occurrence), (label, detail)) in enumerate(questions.items()):
        where, path = keeps(label, key, understood.get(key), detail.get("options"))
        hint = "Type one number, with no currency sign." if detail.get("number") else ""
        why = detail.get("why") or "no answer"
        out["open"].append({"question": f"q{number}", "key": key, "at": f"{key}|{occurrence}", "label": label, "help": "",
                            "options": detail.get("options", []), "why": plain_why(why), "keeps": where, "hint": hint,
                            "path": path, "polarity": (understood.get(key) or (None,) * 4)[3]})
    # One box stands in one list: what is still open is not also said to be filled, or left blank.
    for at in [place for place in places if place in questions]:
        index = places.index(at)
        del places[index], out["filled"][index]
    out["blank"] = [text for place, text in blank.items() if place not in questions and place not in places]
    for number, (entry, key, options) in enumerate(changeable):
        where, path = keeps(entry["label"], key, understood.get(key), options or None)
        if where != "agreement":
            entry |= {"question": f"f{number}", "key": key, "options": options, "keeps": where, "path": path,
                      "polarity": (understood.get(key) or (None,) * 4)[3]}
    if out["state"] == "open" and not out["open"]:
        out["now"] = next((plain_why(x.get("reason") or "") for x in lines if x.get("event") == "run_end"), out["now"])
    if out["state"] == "could_not" and out["open"] and out["filled"]:
        out["state"], out["now"] = "open", "Filled, except for a short list"
    ended = next((x.get("reason") or "" for x in lines if x.get("event") == "run_end"), "")
    if ended.startswith("this site shows a restriction"):  # said over anything else the card would say
        said = plain_failure(ended)
        out["now"] = said[0].upper() + said[1:]
    # Whose answer it is: without a sure company key nothing may be kept for "this company".
    out["answer_key"] = next((x.get("answer_key") for x in lines if x.get("event") == "run_start"), None)
    for entry in out["written"]:  # changed by the person, it is saved like any answer they typed
        where, path = keeps(entry["label"], entry["key"], understood.get(entry["key"]), [])
        entry |= {"keeps": where if out["answer_key"] else "nothing", "path": path, "options": [],
                  "polarity": None, "help": ""}
    for question in out["open"]:
        if not out["answer_key"] and question["keeps"] == "company":
            question["keeps"] = "nothing"
        question["company_known"] = bool(out["answer_key"])
        listed = _LISTS.get(question["path"] or "")
        if listed and not (out["answer_key"] and out["company"]):
            question["keeps"] = "nothing"  # nothing is added to a list about a company not known for sure
        elif listed:  # the person sees it before it is saved
            question["adds"] = f"If yes, “{out['company']}” is added to your list of {listed}."
    end = next((x for x in lines if x.get("event") == "run_end"), {})
    moved = re.fullmatch(r"the form is on another site: ([\w.-]{1,253})", end.get("reason") or "")
    out["other_site"] = moved[1] if moved else None
    if moved:
        out["state"], out["now"] = "open", f"The form is on {moved[1]}."
    walled = at_a_wall(end.get("reason") or "", lines)
    if walled:
        out["now"] = walled
    out["more_pages"] = (end.get("success") or {}).get("last_page") is False
    # Things a person must know even when the run is ready, such as a form with no place for a CV.
    out["notes"] = [line["detail"]["note"] for line in lines
                    if line.get("event") == "step" and (line.get("detail") or {}).get("note")]
    out["contact"] = contact(lines)
    out["needs"] = waits(lines)
    if out["needs"]:
        out["now"] = "Needs you for a moment"
    used = totals(lines)
    seconds = next((x["duration_ms"] / 1000 for x in lines if x.get("event") == "run_end" and x.get("duration_ms")), None)
    return out | {"tokens": used["total_tokens"], "tokens_known": used["tokens_known"],
                  "cost_usd": used["list_cost_usd"], "ai_calls": used["ai_calls"], "seconds": seconds}
