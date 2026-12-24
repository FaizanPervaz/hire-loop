"""arch: a legal question reworded into another one: what stands in the BOX, whatever the AI makes of the wording."""
import json
import pytest
from hireloop import agent
from tests.test_repair_portal import Portal, page  # noqa: F401

READINGS = {
    "unknown": {"meaning": "unknown"},
    "true": {"meaning": "needs_sponsorship", "country": "US", "when": "now_or_future", "polarity": "positive"},
    "job country": {"meaning": "needs_sponsorship", "country": "JOB", "when": "now", "polarity": "positive"},
    "the old one": {"meaning": "work_authorized", "country": "US", "when": "now", "polarity": "positive"},
    "skill": {"meaning": "has_skill", "polarity": "positive", "detail": {"parts": ["visa"], "need": "any", "degree": "none", "more": []}},
    "custom": {"meaning": "custom", "polarity": "positive"},
}


@pytest.mark.parametrize("reading", READINGS)
def test_what_stands_in_the_box(page, tmp_path, monkeypatch, reading):  # noqa: F811
    portal = Portal(page, tmp_path, monkeypatch)
    first = portal.ask
    data = json.loads(portal.profile.read_text(encoding="utf-8")); data["skills"] = [{"name": "visa", "years": 3}]
    portal.profile.write_text(json.dumps(data), encoding="utf-8")

    def ask(**k):
        reply = first(**k)
        sent = json.loads(k["prompt"])
        if isinstance(sent, dict) and "questions" in sent:
            for q, a in zip(sent["questions"], reply["answers"]):
                if "visa" in q["label"].lower():
                    a["meaning"], a["options"] = READINGS[reading], {"Yes": "yes", "No": "no"}
        return reply
    monkeypatch.setattr(agent.ai, "ask", ask)
    portal.run()
    look = """words => { const hold = [...document.querySelectorAll('fieldset, label, .field, div, p')].filter(e => e.textContent.includes(words) && e.querySelector('input, select')).pop();
      if (!hold) return 'NOT FOUND'; return [...hold.querySelectorAll('input, select')].map(c => /radio|checkbox/.test(c.type) ? (c.checked ? 'CHECKED ' + c.value : '') : c.value).join('') }"""
    fill = """words => { const hold = [...document.querySelectorAll('fieldset, label, .field, div, p')].filter(e => e.textContent.includes(words) && e.querySelector('input, select')).pop();
      const c = hold.querySelector('input, select'); if (/radio|checkbox/.test(c.type)) c.checked = true; else if (c.tagName === 'SELECT') c.selectedIndex = 1; else c.value = 'x' }"""
    seen = []
    for _ in range(3):
        end, filled = portal.run("legal-reword")
        seen.append({"box": page.evaluate(look, "visa to work in the United States"), "after the test filled it itself": [page.evaluate(fill, "visa to work in the United States"), page.evaluate(look, "visa to work in the United States")][1],
                     "read": sum("visa to work" in q for q in portal.asked), "outcome": end["outcome"], "reason": end["reason"], "logged as filled": [f for f in filled if "visa to work" in f]})
    print("\nREADING:", reading, *seen, sep="\n   ")
    for visit in seen:
        assert visit["box"] == "" and not visit["logged as filled"], visit
        assert visit["outcome"] == "needs_person" and "visa to work" in visit["reason"], visit
        assert visit["after the test filled it itself"] not in ("", "NOT FOUND"), "the look into the box sees nothing at all"
    assert sum(visit["read"] for visit in seen) <= 1 and not seen[1]["read"] and not seen[2]["read"], seen
