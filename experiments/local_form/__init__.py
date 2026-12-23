"""A LOCAL COPY of a real Greenhouse form that can be changed on purpose (experiments E8, E9).

The questions and options come from the job's public question list (form.json). The
page around them is our own: it is not the live site, and every page says so.

``python -m experiments.local_form --change rename --change move`` serves it.
"""

import json
from html import escape
from pathlib import Path

PORT = 8765
PATH = "/local-copy/jobs/8474208"

AUTHORIZED = "question_71584013"
HEARD = "question_71584008"
SPONSORSHIP = "question_71584014"
NONCOMPETE = "question_71584016"


def _field(fields: list[dict], ident: str) -> dict:
    return next(f for f in fields if f["id"] == ident)


def _rename_id(pages):
    _field(pages[0], AUTHORIZED)["id"] = "q_work_permit"


def _rename(pages):
    field = _field(pages[0], AUTHORIZED)
    field["id"] = "q_work_permit"
    field["label"] = "Is your right to take up this job already in place?"


def _move(pages):
    field = _field(pages[0], AUTHORIZED)
    pages[0].remove(field)
    pages[0].insert(0, field)


def _control(pages):
    _field(pages[0], NONCOMPETE)["control"] = "radio"


def _extra_page(pages):
    moved = [_field(pages[0], i) for i in (AUTHORIZED, SPONSORSHIP)]
    for field in moved:
        pages[0].remove(field)
    pages.append(moved)


def _sponsorship(pages):
    # Same element, a different legal question: the old answer ("Yes") would be wrong.
    field = _field(pages[0], AUTHORIZED)
    field["label"] = "Will you need visa sponsorship to work in the country where the job is located?"
    field["options"] = ["Yes", "No"]


def _add_field(pages):
    pages[0].append({"id": "question_90000001", "label": "Are you at least 18 years of age?",
                     "control": "combobox", "required": True, "options": ["Yes", "No"]})


def _reword(pages):
    _field(pages[0], HEARD)["label"] = "What first put this opening in front of you?"


CHANGES = {
    "rename-id": _rename_id, "rename": _rename, "move": _move, "control": _control,
    "extra-page": _extra_page, "sponsorship": _sponsorship, "add-field": _add_field, "reword": _reword,
}


def build(changes=()) -> list[list[dict]]:
    """The fields of each page after applying ``changes`` in the order given."""
    data = json.loads((Path(__file__).with_name("form.json")).read_text(encoding="utf-8"))
    pages = [data["fields"]]
    for name in changes:
        CHANGES[name](pages)
    return pages


def _control_html(field: dict) -> str:
    ident, label = escape(field["id"]), escape(field["label"])
    star = "*" if field["required"] else ""
    required = ' aria-required="true"' if field["required"] else ""
    control = field["control"]
    if control == "radio":
        buttons = "".join(
            f'<label><input type="radio" name="{ident}" id="{ident}_{n}">{escape(o)}</label>'
            for n, o in enumerate(field["options"])
        )
        return f"<fieldset{required}><legend>{label}{star}</legend>{buttons}</fieldset>"
    head = f'<label id="{ident}-label" for="{ident}">{label}{star}</label>'
    if control == "file":
        return f'<div>{head}<input type="file" id="{ident}"{required}></div>'
    if control == "textarea":
        return f'<div>{head}<textarea id="{ident}"{required}></textarea></div>'
    if control == "text":
        return f'<div>{head}<input type="text" id="{ident}"{required}></div>'
    many = control == "multiselect"
    wrap = ' class="select__value-container--is-multi"' if many else ""
    options = escape(json.dumps(field["options"]))
    return (
        f'<div>{head}<div class="select__control"><div{wrap}><span class="chosen"></span>'
        f'<input id="{ident}" role="combobox" aria-expanded="false" aria-controls="{ident}-list" '
        f'aria-labelledby="{ident}-label" autocomplete="off" data-options="{options}"{required}></div></div>'
        f'<ul id="{ident}-list" role="listbox"></ul></div>'
    )


_SCRIPT = """
for (const box of document.querySelectorAll('[role=combobox]')) {
  const list = document.getElementById(box.getAttribute('aria-controls'));
  const chosen = box.parentElement.querySelector('.chosen');
  const many = !!box.closest('.select__value-container--is-multi');
  const close = () => { list.innerHTML = ''; box.value = ''; box.setAttribute('aria-expanded', 'false'); };
  const open = () => {
    list.innerHTML = '';
    box.setAttribute('aria-expanded', 'true');
    for (const label of JSON.parse(box.dataset.options)) {
      if (!label.toLowerCase().includes(box.value.toLowerCase())) continue;
      const item = document.createElement('li');
      item.setAttribute('role', 'option');
      item.textContent = label;
      item.onclick = () => {
        const value = document.createElement('span');
        value.className = many ? 'select__multi-value__label' : 'select__single-value';
        value.textContent = label;
        if (!many) chosen.innerHTML = '';
        chosen.append(value);
        close();
      };
      list.append(item);
    }
  };
  box.addEventListener('click', open);
  box.addEventListener('input', open);
  box.addEventListener('keydown', e => { if (e.key === 'Escape' || e.key === 'Tab') close(); });
}
const pages = [...document.querySelectorAll('section.page')];
for (const [n, button] of [...document.querySelectorAll('button.next')].entries())
  button.addEventListener('click', () => { pages[n].hidden = true; pages[n + 1].hidden = false; });
"""


def render(changes=()) -> str:
    """The whole page. It is the same for every request: state lives in the browser."""
    pages = build(changes)
    body = []
    for number, fields in enumerate(pages):
        last = number == len(pages) - 1
        button = '<button type="submit">Submit application</button>' if last else (
            '<button type="button" class="next">Next</button>')
        hidden = " hidden" if number else ""
        body.append(f'<section class="page" id="page-{number}"{hidden}>'
                    + "".join(map(_control_html, fields)) + button + "</section>")
    return (
        '<!doctype html><meta charset="utf-8"><title>LOCAL COPY - application form</title>'
        "<h1>LOCAL COPY of a Greenhouse application form (not the live site)</h1>"
        f'<form id="application-form" action="/submitted" method="post">{"".join(body)}</form>'
        f"<script>{_SCRIPT}</script>"
    )
