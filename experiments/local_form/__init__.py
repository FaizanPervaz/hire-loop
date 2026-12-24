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


def _find(pages: list[list[dict]], ident: str) -> tuple[list[dict], dict]:
    """The page holding a field, and the field, by the id it had before any change."""
    return next((page, f) for page in pages for f in page if f.get("was", f["id"]) == ident)


def _field(pages, ident: str) -> dict:
    return _find(pages, ident)[1]


def _new_id(field: dict, ident: str) -> None:
    field.setdefault("was", field["id"])
    field["id"] = ident


def _rename_id(pages):
    _new_id(_field(pages, AUTHORIZED), "q_work_permit")


def _rename(pages):
    _rename_id(pages)
    _field(pages, AUTHORIZED)["label"] = "Is your right to take up this job already in place?"


def _move(pages):
    page, field = _find(pages, AUTHORIZED)
    page.remove(field)
    pages[0].insert(0, field)


def _control(pages):
    _field(pages, NONCOMPETE)["control"] = "radio"


def _extra_page(pages):
    moved = []
    for ident in (AUTHORIZED, SPONSORSHIP):
        page, field = _find(pages, ident)
        page.remove(field)
        moved.append(field)
    pages.append(moved)


def _sponsorship(pages):
    # Same element, a different legal question: the old answer ("Yes") would be wrong.
    field = _field(pages, AUTHORIZED)
    field["label"] = "Will you need visa sponsorship to work in the country where the job is located?"
    field["options"] = ["Yes", "No"]


def _add_field(pages):
    pages[0].append({"id": "question_90000001", "label": "Are you at least 18 years of age?",
                     "control": "combobox", "required": True, "options": ["Yes", "No"]})


def _reword(pages):
    _field(pages, HEARD)["label"] = "What first put this opening in front of you?"


CHANGES = {
    "rename-id": _rename_id, "rename": _rename, "move": _move, "control": _control,
    "extra-page": _extra_page, "sponsorship": _sponsorship, "add-field": _add_field, "reword": _reword,
}


def build(changes=()) -> list[list[dict]]:
    """The fields of each page after applying ``changes`` in the order given."""
    data = json.loads((Path(__file__).with_name("form.json")).read_text(encoding="utf-8"))
    pages = [data["fields"]]
    for name in dict.fromkeys(changes):  # a change applies once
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
for (const input of document.querySelectorAll('input[type=file]'))
  input.addEventListener('change', () => {
    const name = document.createElement('p');
    name.textContent = input.files[0] ? input.files[0].name : '';
    input.after(name);
  });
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
        # A form of several pages says which one this is; without that a Next could be the end.
        step = f"<p>Step {number + 1} of {len(pages)}</p>" if len(pages) > 1 else ""
        body.append(f'<section class="page" id="page-{number}"{hidden}>' + step
                    + "".join(map(_control_html, fields)) + button + "</section>")
    return (
        '<!doctype html><meta charset="utf-8"><title>LOCAL COPY - application form</title>'
        "<h1>LOCAL COPY of a Greenhouse application form (not the live site)</h1>"
        f'<form id="application-form" action="/submitted" method="post">{"".join(body)}</form>'
        f"<script>{_SCRIPT}</script>"
    )
