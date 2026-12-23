"""Fill one live Greenhouse form from hand-written values, read back, stop before Submit.

Usage: python scripts/handfill/run.py scripts/handfill/<company>.json
No AI and no cache. Each call writes a new runs/<run_id>.jsonl and never touches an old one.
"""

import json
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from hireloop.browser import open_page
from hireloop.controls import Controls

ROOT = Path(__file__).resolve().parents[2]
SUBMIT = [{"by": "role", "value": "button", "name": "Submit application"}]

# Every visible required control that is still empty, as the page itself shows it.
UNFILLED = """() => {
  const seen = new Set(), empty = [];
  for (const e of document.querySelectorAll('input[required], textarea[required], select[required], [aria-required=true]')) {
    const group = e.closest('fieldset.checkbox') || (e.matches('fieldset') ? e : null);
    const key = group ? group.id : e.id;
    if (!key || seen.has(key) || e.tabIndex === -1 && e.getAttribute('aria-hidden') === 'true') continue;
    seen.add(key);
    const box = e.closest('.select__control');
    const filled = group ? !!group.querySelector('input:checked')
      : box ? !!box.querySelector('.select__single-value, .select__multi-value__label')
      : e.type === 'checkbox' || e.type === 'radio' ? e.checked
      : e.type === 'file' ? e.files.length > 0 : e.value.trim() !== '';
    if (!filled) empty.push(key);
  }
  const resume = document.querySelector('#resume');
  if (resume && !resume.files.length && !seen.has('resume')) empty.push('resume (not marked required)');
  return empty;
}"""

RESUME = """<h1>Jordan Sample</h1><p>jordan.sample@example.com, +1 415 555 0132, San Francisco, CA</p>
<p><b>This is a fictional applicant used to test form filling.</b></p>
<h2>Experience</h2><p>Software Engineer, Example Widgets Inc., 2021 to present.</p>
<h2>Education</h2><p>BSc Computer Science, Example University, 2020.</p>"""


def form_scope(page, frame: list[str]):
    """The page, or the frame that holds the form."""
    for css in frame:
        page = page.wait_for_selector(css, timeout=20000).content_frame()
    return page


def apply(controls: Controls, field: dict, resume: Path) -> tuple[bool, object]:
    """Fill one field and read it back. Returns (ok, what the page holds)."""
    control, locators, value = field["control"], field.get("locators"), field.get("value")
    frame = field["frame"]
    if control == "file":
        controls.set_file(locators, resume, frame=frame)
        controls.page.wait_for_timeout(3000)
        # The site may replace the input after the upload, so read the file name the page shows.
        shown = form_scope(controls.page, frame).get_by_text(resume.name, exact=True).filter(visible=True).count() > 0
        return shown, resume.name if shown else "file name not shown"
    if control in ("text", "textarea"):
        controls.set_value(locators, value, frame=frame)
    elif control == "combobox":
        picked = controls.open_then_pick(locators, value, frame=frame)
    elif control == "multiselect":
        picked = [controls.open_then_pick(locators, option, frame=frame) for option in value]
    elif control == "typeahead":
        picked = controls.type_then_pick(locators, value, frame=frame, query=field.get("query"), place=True)
    elif control == "checkbox":
        controls.check(locators, frame=frame)
    else:
        raise ValueError(f"unknown control {control}")
    actual = controls.read(control, locators, frame=frame)
    if control == "checkbox":
        return actual is True, actual
    if control in ("combobox", "multiselect", "typeahead"):
        # "shows": what the page displays when that differs from the option's label.
        return actual == field.get("shows", picked), actual
    return actual == value, actual


def main(spec_path: str) -> int:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    company = spec["company"]
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-greenhouse-{company}-{secrets.token_hex(2)}"
    shots = ROOT / "runs" / run_id
    shots.mkdir(parents=True)
    log = (ROOT / "runs" / f"{run_id}.jsonl").open("x", encoding="utf-8")
    seq = 0

    def write(event: str, **data) -> None:
        nonlocal seq
        ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        log.write(json.dumps({"ts": ts, "run_id": run_id, "seq": seq, "event": event, **data}) + "\n")
        log.flush()
        seq += 1

    url = spec.get("url") or f"https://boards.greenhouse.io/embed/job_app?for={company}&token={spec['job_id']}"
    frame = spec.get("frame", [])
    write("run_start", agent="hand", url=url)
    rows, unfilled, outcome, reason = [], None, "failed", None
    try:
        with open_page() as page:
            resume = shots / "jordan-sample-resume.pdf"
            page.set_content(RESUME)
            page.pdf(path=str(resume))
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            form = form_scope(page, frame)
            form.wait_for_selector("#first_name", timeout=30000)
            page.wait_for_timeout(3000)
            controls = Controls(page, SUBMIT)
            for field in spec["fields"]:
                if controls.captcha_shown():
                    write("human_help", reason="captcha shown")
                    outcome, reason = "needs_person", "captcha"
                    break
                started = time.monotonic()
                try:
                    ok, actual = apply(controls, {**field, "frame": frame}, resume)
                    error = None
                except Exception as exc:  # one failed field must not hide the others
                    ok, actual, error = False, None, f"{type(exc).__name__}: {str(exc)[:300]}"
                    page.screenshot(path=shots / f"fail-{len(rows)}.png", full_page=True)
                default = "checked" if field["control"] == "checkbox" else "resume"
                rows.append((field["label"], field.get("value", default), actual, ok))
                write("step", kind="fill", target=field["label"], method=field["control"], ok=ok,
                      detail={"expected": field.get("value"), "actual": actual, "error": error},
                      ms=int((time.monotonic() - started) * 1000))
            page.wait_for_timeout(1000)
            unfilled = form.evaluate(UNFILLED)
            page.screenshot(path=shots / "final.png", full_page=True)
            submit_reached = form.get_by_role("button", name="Submit application").filter(visible=True).count() == 1
            blocked = controls.blocked_submits()
            if reason is None:
                good = all(r[3] for r in rows) and not unfilled and submit_reached and not blocked
                outcome = "ready" if good else "failed"
            write("step", kind="stop", target="submit", method="rule", ok=submit_reached,
                  detail={"required_unfilled": unfilled, "blocked_submits": blocked})
    except Exception as exc:
        reason = f"{type(exc).__name__}: {str(exc)[:300]}"
        write("error", reason=reason)
    finally:
        failed = sum(not r[3] for r in rows)
        write("run_end", outcome=outcome, reason=reason, fields=len(rows), fields_failed=failed,
              required_unfilled=unfilled, ai_calls=0, total_tokens=0)
        log.close()
    print(f"| field | meant | page holds | ok |\n|---|---|---|---|")
    for label, meant, actual, ok in rows:
        print(f"| {label} | {meant} | {actual} | {'yes' if ok else 'NO'} |")
    print(f"{run_id}: {outcome} {reason or ''} fields={len(rows)} failed={failed} required_unfilled={unfilled}")
    return 0 if outcome == "ready" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
