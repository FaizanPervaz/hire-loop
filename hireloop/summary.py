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


def lines(steps) -> list[str]:
    """The summary, one string per line. `steps` are the run log's lines, in order."""
    records: list[dict] = []
    latest: dict[str, dict] = {}
    for step in steps:
        kind, target = step.get("kind"), step.get("target")
        if kind not in ("understand", "answer", "fill"):
            continue
        if kind == "understand" or target not in latest:
            latest[target] = {"name": target}
            records.append(latest[target])
        record = latest[target]
        if kind == "understand":
            record["meaning"] = step.get("detail", {}).get("meaning")
            record["source"] = step.get("method")
        elif kind == "answer":
            record["how"], record["answered"] = step.get("method"), step.get("ok")
            if step.get("method") == "person":  # what the agent filled before no longer stands
                record.pop("ok", None)
                record.pop("value", None)
        else:
            record["ok"], record["value"] = step.get("ok"), step.get("detail", {}).get("expected")

    found: dict[str, list[str]] = {group: [] for group in _GROUPS}
    for record in records:
        group, text = _place(record)
        found[group].append(text)
    out = []
    for group in _GROUPS:
        out.append(f"{group} ({len(found[group])})")
        out += [f"  {text}" for text in found[group]]
    out.append("Test profile: do not submit")  # every profile is fictional; submission stays blocked
    return out


def _place(record: dict) -> tuple[str, str]:
    """The one group of a field, and its line."""
    name, value = str(record["name"]).replace("{company}", "the company"), record.get("value")
    if "ok" in record and not record["ok"]:
        return "PLEASE CHECK", f"{name}: not filled as intended"
    person = record.get("how") == "person"
    if "ok" not in record:  # nothing was filled by the agent
        return ("ANSWERED BY YOU" if person and record.get("answered") else "LEFT BLANK"), name
    if isinstance(value, list):
        value = ", ".join(map(str, value))
    text = f"{name}: {'ticked' if value is True else value}"
    if person:
        return "ANSWERED BY YOU", text
    meaning = record.get("meaning")
    if (record.get("source") in _AI_SOURCES or meaning in AI_UNTRUSTED
            or meanings.KINDS.get(meaning) == "consent"):
        return "PLEASE CHECK", text
    return "FILLED", text
