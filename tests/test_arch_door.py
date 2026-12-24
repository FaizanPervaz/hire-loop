"""arch: after the person had the window, the agent writes to no box past ``may_write`` (one door, RC C).

Reads the code, runs nothing. Every call in agent.py that can change a box is found; the function around it
either asks the door before it, or stands below with the reason why it need not. A new writer turns this red.
"""

import ast
from pathlib import Path

HIRELOOP = Path(__file__).resolve().parents[1] / "hireloop"
KEYS = {"fill", "click", "press", "press_sequentially", "type", "select_option", "set_input_files", "check", "uncheck",
        "dispatch_event", "clear", "tap", "set_checked"}
DOORS = {"may_write", "kept_after_window"}  # the second asks who filled the box, and ends there when it holds anything

WITHOUT = {  # function -> why it may change a box without asking the door itself
    "reach_form": "opens the page: before anything is filled, never after a window",
    "go_on": "presses Next; page 2 is new",
    "fill": "only writes; each of its callers is checked below",
    "pick_searched": "only writes; each of its callers is checked below",
    "_learn_to_pick": "whoever calls it asks in the same condition (checked below)",
    "site_filled": "returns before any emptying once the window was handed over (checked below)",
}
CALLERS = {  # caller of fill or pick_searched -> why it need not ask
    "apply_reply": "the person's own reply in the terminal: their newer word (use_saved asks before it)",
}


def name(call):
    return call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")


def on(call):
    return ast.unparse(call.func.value) if isinstance(call.func, ast.Attribute) else ""


def functions(file):
    tree = ast.parse((HIRELOOP / file).read_text(encoding="utf-8"))
    return {f.name: f for owner in ast.walk(tree) if isinstance(owner, (ast.ClassDef, ast.Module))
            for f in owner.body if isinstance(f, ast.FunctionDef)}


def calls(function):
    return [node for node in ast.walk(function) if isinstance(node, ast.Call)]


def writers():
    """Every method of Controls that changes a page, also through another one."""
    methods = functions("controls.py")
    source = (HIRELOOP / "controls.py").read_text(encoding="utf-8")
    scripts = {t.id for n in ast.parse(source).body if isinstance(n, ast.Assign) and "dispatchEvent" in ast.unparse(n.value)
               for t in n.targets if isinstance(t, ast.Name)}
    found = {n for n, f in methods.items() if any(
        name(c) in KEYS and on(c) != "self" or name(c) == "evaluate" and c.args
        and (ast.unparse(c.args[0]) in scripts or ".click()" in ast.unparse(c.args[0])) for c in calls(f))}
    while more := {n for n, f in methods.items() if n not in found
                   and any(on(c) == "self" and name(c) in found for c in calls(f))}:
        found |= more
    return found


NEAR = 12  # lines: the door is asked right before the writing, not once at the start of a long function


def asks_before(function, line):
    return any(name(c) in DOORS and line - NEAR <= c.lineno <= line for c in calls(function))


def asked_in_the_same_condition(function, call_name):
    """``may_write(...) and call(...)`` or ``not may_write(...) or not call(...)``: the door comes first."""
    found = []
    for test in ast.walk(function):
        if isinstance(test, ast.BoolOp):
            names = [{name(c) for c in calls(part)} for part in test.values]
            at = next((n for n, part in enumerate(names) if call_name in part), None)
            if at is not None:
                found.append(any("may_write" in part for part in names[:at]))
    return bool(found) and all(found)


def test_every_writer_asks_the_door_or_is_named_here():
    changes = writers()
    assert {"set_value", "check", "set_file", "empty", "list_options", "search_options"} <= changes  # it does see them
    past = {}
    for who, function in functions("agent.py").items():
        for call in calls(function):
            direct = name(call) in changes and "controls" in on(call)
            raw = name(call) in KEYS and ("find(" in on(call) or "locator" in on(call) or on(call) in ("page", "self.page", "box"))
            if (direct or raw) and not asks_before(function, call.lineno):
                past.setdefault(who, []).append(f"{call.lineno}: {ast.unparse(call)[:70]}")
    assert set(past) == set(WITHOUT), past


def test_whoever_calls_a_plain_writer_asks_the_door():
    past = {}
    for who, function in functions("agent.py").items():
        for call in calls(function):
            if name(call) in ("fill", "pick_searched") and on(call) == "self" and not asks_before(function, call.lineno):
                past.setdefault(who, []).append(call.lineno)
    learns = [f for f in functions("agent.py").values() if any(name(c) == "_learn_to_pick" for c in calls(f))]
    assert learns and all(asked_in_the_same_condition(f, "_learn_to_pick") for f in learns)
    past.pop("_learn_to_pick", None)
    assert asked_in_the_same_condition(functions("agent.py")["use_saved"], "apply_reply")
    assert set(past) == set(CALLERS), past


def test_after_the_window_a_site_value_is_never_taken_out():
    body = functions("agent.py")["site_filled"]
    after = next(n for n in ast.walk(body) if isinstance(n, ast.If) and ast.unparse(n.test) == "self.handed_over")
    assert isinstance(after.body[-1], ast.Return)
    empties = [c.lineno for c in calls(body) if name(c) == "empty"]
    assert empties and min(empties) > after.end_lineno


# The second list (ini-51r.42 H11): once the window is the person's to send from, no writer acts at all.
def test_every_writer_is_held_back_after_the_hand_over():
    from hireloop.controls import Controls

    open_ones = {name for name in writers() if not getattr(getattr(Controls, name), "changes_the_page", False)}
    assert not open_ones, f"changes the page and does not refuse after the hand-over: {sorted(open_ones)}"
