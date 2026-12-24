"""The list a person reads at the end of an Assist run, made from the run's own step records.

Every field is in exactly one group. PLEASE CHECK holds what the person should look at before
relying on it: an answer resting on an AI reading (made now or saved), work status, consent,
and a value that did not read back as intended.
"""

from hireloop import meanings
from hireloop.cache import AI_UNTRUSTED

_GROUPS = ("FILLED", "ANSWERED BY YOU", "LEFT BLANK", "PLEASE CHECK")
# Saved readings were bought from the AI, so they count as its reading too.
_AI_SOURCES = ("ai", "cache")
_WIDTH = 90  # of a question's wording


def lines(steps, values: dict | None = None) -> list[str]:
    """The summary, one string per line. `steps` are the run log's lines, in order.

    `values` holds what was typed or chosen and is in no file, by (wording, occurrence).
    """
    records: list[dict] = []
    fields: dict[tuple, dict] = {}  # by wording and occurrence
    pending: dict[str, dict] = {}  # understood, and not yet tied to an occurrence
    for step in steps:
        kind, target, detail = step.get("kind"), step.get("target"), step.get("detail") or {}
        if kind == "next_page" and step.get("ok"):  # what a site wrote on the page left has gone with it
            for record in records:
                record["sent"] = record.get("stands") == "site"
        if kind not in ("understand", "answer", "fill", "holds"):
            continue
        if kind == "understand":  # it does not say which occurrence: the field's next step does
            pending[target] = {"name": target}
            records.append(pending[target])
            record = pending[target]
        else:
            key = (target, detail.get("occurrence", 0))
            # A person's answer goes back to its own field, not to one understood since.
            if target in pending and not (step.get("method") == "person" and key in fields):
                fields[key] = pending.pop(target)
            if key not in fields:
                fields[key] = {"name": target}
                records.append(fields[key])
            record = fields[key]
            record["required"] = record.get("required") or detail.get("required")
            record["label"] = detail.get("label") or record.get("label")
            record["given"] = (values or {}).get(key, record.get("given"))
        if kind == "understand":
            record["meaning"] = detail.get("meaning")
            record["source"] = step.get("method")
        elif kind == "answer":
            record["how"], record["answered"] = step.get("method"), step.get("ok")
            if step.get("method") == "person":  # what the agent filled before no longer stands
                record.pop("ok", None)
                record.pop("value", None)
                record["given"] = (values or {}).get(key)
        elif kind == "holds":  # read at the end: "site" put something there, or ours is "gone"
            record["stands"] = detail.get("by")
        else:
            record["ok"], record["value"] = step.get("ok"), detail.get("expected")
            record["saved"] = detail.get("saved")

    found: dict[str, list[str]] = {group: [] for group in _GROUPS}
    for record in records:
        group, text = _place(record)
        if group == "LEFT BLANK" and record.get("required"):
            text = f"REQUIRED: {text}"
        found[group].append(text)
    found["LEFT BLANK"].sort(key=lambda text: not text.startswith("REQUIRED: "))  # order otherwise kept
    out = []
    for group in _GROUPS:
        out.append(f"{group} ({len(found[group])})")
        out += [f"  {text}" for text in found[group]]
    out += [x["detail"]["note"] for x in steps if x.get("kind") == "read" and (x.get("detail") or {}).get("note")]
    out.append("Test profile: do not submit")  # every profile is fictional; submission stays blocked
    return out


def _place(record: dict) -> tuple[str, str]:
    """The one group of a field, and its line."""
    name = " ".join(str(record.get("label") or record["name"]).replace("{company}", "the company").split())
    if len(name) > _WIDTH:
        name = name[:_WIDTH].rstrip() + "…"
    value = record.get("given") or record.get("value")
    if "ok" in record and not record["ok"]:
        return "PLEASE CHECK", f"{name}: not filled as intended"
    if record.get("stands"):  # never "blank", and never what stands there
        said = {"site": "the site filled this in", "unsure": "I cannot tell who filled this in",
                "gone": "filled by the app, empty at the end",
                "unread": "I could not read this box, please check it"}[record["stands"]]
        return "PLEASE CHECK", f"{name}: {said}" + (", already sent with Next" if record.get("sent") else "")
    person = record.get("how") == "person"
    if "ok" not in record:  # nothing was filled by the agent
        if person and record.get("answered"):
            return "ANSWERED BY YOU", f"{name}: {value}" if value else name
        return "LEFT BLANK", name
    if isinstance(value, list):
        value = ", ".join(map(str, value))
    text = f"{name}: {'ticked' if value is True else value}"
    if person:
        return "ANSWERED BY YOU", text + (" (saved from last time)" if record.get("saved") else "")
    meaning = record.get("meaning")
    if (record.get("source") in _AI_SOURCES or meaning in AI_UNTRUSTED
            or meanings.KINDS.get(meaning) == "consent"):
        return "PLEASE CHECK", text
    return "FILLED", text
