"""Recognising a system from the page, not the address (systemdesign §14, arch's prototype).

Three kinds of marks are taken from the saved structure of a form: the hosts its scripts and styles
come from, the patterns of its field names, and the fixed parts of its form. A page is a known
system only when two kinds agree and no other known system has as many. A wrongly recognised page
can only add to what the Submit guard refuses, never take away (the caller's part).
"""

import re

KINDS = ("assets", "names", "form")


def pattern(value: str) -> str:
    """An id or name with numbers and long codes replaced: question_123 and question_987 are one kind."""
    return re.sub(r"\d+", "#", re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}|\b[0-9a-f]{16,}\b", "#", value or "", flags=re.I))


def marks(structure: dict) -> dict[str, set[str]]:
    """What a system is known by."""
    names, fixed = set(), set()

    def walk(node):
        if node.get("tag") in ("input", "select", "textarea"):
            # The reader's own ids say nothing about the system.
            names.update(pattern(node[a]) for a in ("name", "id") if node.get(a) and not node[a].startswith("hireloop-"))
        if node.get("tag") == "form":
            # Each word of the address by itself: the company or job stands in it too and differs every time.
            fixed.update(f"path {pattern(word)}" for word in node.get("action", "").split("/")[1:] if word)
            if node.get("id"):
                fixed.add(f"form {pattern(node['id'])}")
        for kid in node.get("kids", ()):
            walk(kid)

    walk(structure.get("tree") or {})
    return {"assets": set(structure.get("assets", ())), "names": names - {"", "#", "~"}, "form": fixed - {"path #"}}


def recognise(here: dict[str, set[str]], known: dict[str, dict[str, set[str]]]) -> str | None:
    """The one known system of which two kinds of marks agree, else None: then the page is new.

    A mark found on several systems ("email", a font host) tells nothing and is left out. A kind agrees when
    at least half of that system's own marks are here; field names only with three or more.
    """
    def agrees(system, kind):
        others = set().union(*(m.get(kind, set()) for name, m in known.items() if name != system))
        own = set(known[system].get(kind, ())) - others
        found = own & here[kind]
        return len(found) >= (3 if kind == "names" else 1) and 2 * len(found) >= len(own)

    counts = {system: sum(agrees(system, kind) for kind in KINDS) for system in known}
    best = [system for system, count in counts.items() if count >= 2 and count == max(counts.values())]
    return best[0] if len(best) == 1 else None
