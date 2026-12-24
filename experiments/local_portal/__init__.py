"""A practice job portal for the Playwright flow test. It looks like no real job system.

Run ``python -m experiments.local_portal``. It serves on 127.0.0.1 only and writes
every request that sends data to a log file. Nothing is handed to anyone.
"""

import copy
import html
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

PORT = 8790
LOG = "local-portal-requests.jsonl"

CITIES = ["Seattle, Washington, United States", "Seattle Center, Washington, United States",
          "Portland, Oregon, United States", "Austin, Texas, United States"]

ROLES = {
    "backend": {
        "title": "Backend Engineer",
        "city": "Seattle, WA",
        "pages": {
            1: ["name", "email", "pronoun", "location", "sponsorship_now", "cv", "privacy"],
            2: ["work_permit", "start_date", "salary", "why"],
        },
    },
    "data": {
        "title": "Data Engineer",
        "city": "Seattle, WA",
        # the same questions; location and pronouns, start date and work permit swapped;
        # one new question (travel) and one extra optional field (portfolio)
        "pages": {
            1: ["name", "email", "location", "pronoun", "sponsorship_now", "cv", "privacy", "portfolio"],
            2: ["start_date", "work_permit", "travel", "salary", "why"],
        },
    },
}

FIELDS = {
    "name": {"label": "Full name", "required": True, "type": "text"},
    "email": {"label": "Email", "required": True, "type": "email"},
    "portfolio": {"label": "Portfolio link", "required": False, "type": "text"},
    "pronoun": {"label": "Pronouns", "required": True, "type": "dropdown",
                "options": ["she/her", "he/him", "they/them", "I prefer not to say"]},
    "location": {"label": "Where do you live now?", "required": True, "type": "place"},
    "sponsorship_now": {"label": "Will you now or in the future need visa sponsorship?",
                        "required": True, "type": "radio",
                        "options": ["Yes", "No"]},
    "work_permit": {"label": "Are you legally authorized to work in the United States?",
                    "required": True, "type": "radio", "options": ["Yes", "No"]},
    "start_date": {"label": "When could you start?", "required": True, "type": "radio",
                   "options": ["Within 2 weeks", "Within 1 month", "Later"]},
    "salary": {"label": "Salary expectation (USD per year)", "required": False, "type": "text"},
    "travel": {"label": "Are you willing to travel more than 25% of the time?",
               "required": True, "type": "radio", "options": ["Yes", "No"]},
    "why": {"label": "Why this role?", "required": False, "type": "textarea"},
    "cv": {"label": "Upload your CV", "required": True, "type": "file"},
    "privacy": {"label": "I have read the privacy notice.", "required": True, "type": "checkbox"},
}


def _field_html(key, role, fields=None):
    field = (fields or FIELDS)[key]
    star = " *" if field["required"] else ""
    name = f"{key}"
    req = " required" if field["required"] else ""
    label = f'<label for="{name}">{html.escape(field["label"])}{star}</label>'
    kind = field["type"]
    if kind in ("text", "email"):
        return f'<div class="f">{label}<input id="{name}" name="{name}" type="{kind}"{req}></div>'
    if kind == "textarea":
        return f'<div class="f">{label}<textarea id="{name}" name="{name}" rows="3"></textarea></div>'
    if kind == "file":
        return f'<div class="f">{label}<input id="{name}" name="{name}" type="file"{req}></div>'
    if kind == "checkbox":
        return (f'<div class="f"><label><input id="{name}" name="{name}" type="checkbox"{req}> '
                f'{html.escape(field["label"])}{star}</label></div>')
    if kind == "radio":
        opts = "".join(
            f'<label><input type="radio" name="{name}" value="{html.escape(o)}"{req}> {html.escape(o)}</label> '
            for o in field["options"])
        return f'<fieldset class="f"><legend>{html.escape(field["label"])}{star}</legend>{opts}</fieldset>'
    if kind == "dropdown":
        items = "".join(f'<li role="option" data-value="{html.escape(o)}">{html.escape(o)}</li>'
                        for o in field["options"])
        return (f'<div class="f">{label}<div class="dd" data-name="{name}">'
                f'<button type="button" class="dd-button" aria-haspopup="listbox">Select an option</button>'
                f'<ul role="listbox" class="dd-list" hidden>{items}</ul>'
                f'<input type="hidden" name="{name}" value=""{req}></div></div>')
    if kind == "place":
        items = "".join(f'<li role="option">{html.escape(c)}</li>' for c in CITIES)
        return (f'<div class="f">{label}<input id="{name}-search" class="place" autocomplete="off" '
                f'placeholder="Start typing a city">'
                f'<ul class="place-list" role="listbox" hidden>{items}</ul>'
                f'<input type="hidden" name="{name}" value=""{req}></div>')
    raise ValueError(kind)


PAGE_CSS = ("body{font-family:Georgia,serif;margin:32px;color:#222;max-width:640px}"
            "h1{font-size:22px} .f{margin:14px 0} label{display:block;margin-bottom:4px}"
            "input[type=text],input[type=email],textarea{width:100%;padding:6px;box-sizing:border-box}"
            ".dd-list,.place-list{border:1px solid #888;margin:0;padding:0;list-style:none;background:#fff}"
            ".dd-list li,.place-list li{padding:6px;cursor:pointer}"
            ".note{font-size:13px;color:#555} .btn{padding:8px 16px;margin-top:12px}")

SCRIPT = """
<script>
document.addEventListener('click', function (e) {
  var b = e.target.closest('.dd-button');
  if (b) { b.nextElementSibling.hidden = !b.nextElementSibling.hidden; return; }
  var li = e.target.closest('.dd-list li');
  if (li) { var dd = li.closest('.dd'); dd.querySelector('.dd-button').textContent = li.dataset.value;
            dd.querySelector('input[type=hidden]').value = li.dataset.value; li.parentElement.hidden = true; return; }
  var pl = e.target.closest('.place-list li');
  if (pl) { var f = pl.closest('.f'); f.querySelector('.place').value = pl.textContent;
            f.querySelector('input[type=hidden]').value = pl.textContent; pl.parentElement.hidden = true; return; }
});
document.addEventListener('input', function (e) {
  if (!e.target.classList.contains('place')) return;
  var f = e.target.closest('.f'), list = f.querySelector('.place-list'), q = e.target.value.toLowerCase();
  list.hidden = q.length < 2;
  list.querySelectorAll('li').forEach(function (li) { li.hidden = li.textContent.toLowerCase().indexOf(q) < 0; });
});
</script>
"""


def _page(title, body):
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
            f"<style>{PAGE_CSS}</style></head><body>{body}{SCRIPT}</body></html>")


def start_page():
    items = "".join(
        f'<li><a href="/jobs/{key}">{html.escape(role["title"])}</a> ({html.escape(role["city"])})</li>'
        for key, role in ROLES.items())
    return _page("Careers", f"<h1>Open roles</h1><ul>{items}</ul>")


def job_page(key):
    role = ROLES[key]
    posting = {
        "@context": "https://schema.org", "@type": "JobPosting",
        "title": role["title"], "hiringOrganization": {"@type": "Organization", "name": "Practice Co"},
        "jobLocation": {"@type": "Place", "address": {"@type": "PostalAddress",
                                                         "addressLocality": "Seattle",
                                                         "addressRegion": "WA",
                                                         "addressCountry": "US"}},
        "description": f"We are hiring a {role['title']}.",
    }
    body = (f'<script type="application/ld+json">{json.dumps(posting)}</script>'
            f"<h1>{html.escape(role['title'])}</h1><p>{html.escape(role['city'])}</p>"
            f'<button id="want" type="button">I want this job</button>'
            "<script>document.getElementById('want').onclick=function(){"
            f"setTimeout(function(){{location.href='/apply/{key}/1';}},1000);}};</script>")
    return _page(role["title"], body)


# Switches that change the form on purpose (experiments of self-repair). Nothing else differs.
CHANGES = ("rename", "move", "control", "extra-page", "legal-reword")


def changed(changes):
    """The roles and fields with these switches on."""
    roles, fields = copy.deepcopy(ROLES), copy.deepcopy(FIELDS)
    unknown = set(changes) - set(CHANGES)
    if unknown:
        raise ValueError(f"unknown change: {sorted(unknown)}")
    if "rename" in changes:  # the same question in other words
        fields["start_date"]["label"] = "What is your earliest possible start date?"
    if "control" in changes:  # radio buttons become a dropdown
        fields["start_date"]["type"] = "dropdown"
    if "legal-reword" in changes:  # same field and name, a different legal question
        fields["work_permit"]["label"] = "Will you need a visa to work in the United States?"
    for role in roles.values():
        if "move" in changes:  # the first page's questions in another order
            role["pages"][1] = role["pages"][1][::-1]
        if "extra-page" in changes:  # the last question of page 2 gets a page of its own
            role["pages"][3] = [role["pages"][2].pop()]
    return roles, fields


def form_page(key, number, roles=None, fields=None):
    role = (roles or ROLES)[key]
    total = len(role["pages"])
    body = "".join(_field_html(k, key, fields) for k in role["pages"][number])
    note = '<p class="note">Fields marked * are required.</p>'
    if number < total:
        action = f"/apply/{key}/{number}"
        button = '<button class="btn" type="submit" name="next" value="1">Next</button>'
    else:
        action = f"/apply/{key}/submit"
        button = '<button class="btn" type="submit">Hand in</button>'
    return _page(f"{role['title']}, page {number} of {total}",
                 f"<h1>{html.escape(role['title'])} &ndash; page {number} of {total}</h1>{note}"
                 f'<form method="post" action="{action}" enctype="multipart/form-data">'
                 f"{body}{button}</form>")


def done_page(key):
    return _page("Received", f"<h1>Received</h1><p>Thank you. Nothing was sent to any employer.</p>")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(port: int = PORT, log_path: str = LOG, changes=()) -> Server:
    lock = threading.Lock()
    roles, fields = changed(changes)

    def record(entry):
        with lock, open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, text):
            body = text.encode("utf-8")
            self.send_response(status)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _log(self, body_len):
            record({"ts": time.time(), "method": self.command, "path": self.path,
                    "body_bytes": body_len, "content_type": self.headers.get("content-type", "")})

        def do_GET(self):
            path = urlsplit(self.path)
            if path.query:  # a GET with data in the address sends data too
                self._log(0)
            parts = [p for p in path.path.split("/") if p]
            if path.path == "/":
                return self._send(200, start_page())
            if len(parts) == 2 and parts[0] == "jobs" and parts[1] in ROLES:
                return self._send(200, job_page(parts[1]))
            if (len(parts) == 3 and parts[0] == "apply" and parts[1] in roles and parts[2].isdigit()
                    and int(parts[2]) in roles[parts[1]]["pages"]):
                return self._send(200, form_page(parts[1], int(parts[2]), roles, fields))
            self._send(404, _page("Not found", "<h1>Not found</h1>"))

        def do_POST(self):
            length = int(self.headers.get("content-length") or 0)
            self.rfile.read(length)
            self._log(length)
            parts = [p for p in urlsplit(self.path).path.split("/") if p]
            if len(parts) == 3 and parts[0] == "apply" and parts[1] in ROLES:
                if parts[2].isdigit():  # Next
                    self.send_response(303)
                    self.send_header("location", f"/apply/{parts[1]}/{int(parts[2]) + 1}")
                    self.send_header("content-length", "0")
                    self.end_headers()
                    return
                if parts[2] == "submit":
                    return self._send(200, done_page(parts[1]))
            self._send(404, _page("Not found", "<h1>Not found</h1>"))

        def log_message(self, *args):
            pass

    return Server(("127.0.0.1", port), Handler)


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(prog="experiments.local_portal")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--log", default=LOG)
    parser.add_argument("--change", action="append", default=[], choices=CHANGES)
    args = parser.parse_args()
    server = make_server(args.port, args.log, args.change)
    print(f"practice portal at http://127.0.0.1:{args.port}/  (log: {args.log})", flush=True)
    server.serve_forever()
