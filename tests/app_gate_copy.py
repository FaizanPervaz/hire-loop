"""A local copy of a Greenhouse form with the differences seen on the real page. Invented company.

Country: a required search list beside the phone ("Pakistan +92"), where the site has guessed "+1" and only the
dial code stands after a choice. City: finds a city by its own name, "City, Country" finds nothing. CV: the box
is emptied at once and the file name appears only 5 s later; uploads are counted. Served by test_app_gate.py.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

COUNTRIES = ["Pakistan +92", "United States +1", "United Kingdom +44", "India +91", "Canada +1"]
CITIES = ["Lahore, Punjab, Pakistan", "Lahore, Virginia, United States", "Karachi, Sindh, Pakistan",
          "Islamabad, Islamabad Capital Territory, Pakistan", "San Francisco, California, United States",
          "San Fernando, Trinidad"]
UPLOAD_MS = 4000
LATE_NAME_MS = 5000

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Job Application for Software Engineer at Acme</title>
<script type="application/ld+json">{"@type":"JobPosting","title":"Software Engineer",
"jobLocation":{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"San Francisco","addressRegion":"California","addressCountry":"US"}},
"hiringOrganization":{"name":"Acme"}}</script>
<style>.select__control{border:1px solid #999;padding:4px;display:flex;gap:4px}[role=option]{cursor:pointer}
.visually-hidden{position:absolute;opacity:0;width:1px;height:1px}</style>
<h1>Software Engineer</h1><div class="job__location">San Francisco, California, United States</div><p>LOCAL COPY, not a real job.</p>
<section class="job__description"><h2>About Acme</h2><p>Acme builds a scheduling service that clinics use to book and remind patients.</p><h2>The role</h2><p>We are hiring a Software Engineer in San Francisco, California, to write the booking API in Python and TypeScript.</p></section>
<form id="application-form">
<div><label for="first_name">First Name*</label><input id="first_name" aria-required="true" required></div>
<div><label for="last_name">Last Name*</label><input id="last_name" required></div>
<div><label for="email">Email*</label><input id="email" type="email" required></div>
<div><label id="country-label" for="country">Country*</label><div class="select__control"><div>
<span class="chosen"><span class="select__single-value">+1</span></span>
<input id="country" role="combobox" aria-expanded="false" aria-controls="country-list" aria-required="true"
 aria-labelledby="country-label" autocomplete="off"></div></div><ul id="country-list" role="listbox"></ul></div>
<div><label for="phone">Phone*</label><input id="phone" type="tel" required></div>
<div><label id="candidate-location-label" for="candidate-location">Location (City)*</label><div class="select__control"><div>
<span class="chosen"></span><input id="candidate-location" role="combobox" aria-expanded="false"
 aria-controls="candidate-location-list" aria-required="true" aria-labelledby="candidate-location-label"
 autocomplete="off"></div></div><ul id="candidate-location-list" role="listbox"></ul></div>
<div class="file-upload" role="group" aria-labelledby="upload-label-resume">
 <div id="upload-label-resume">Resume/CV<span>*</span></div>
 <div class="file-upload__wrapper" id="resume-wrap"><button type="button" onclick="document.getElementById('resume').click()">Attach</button>
 <label class="visually-hidden" for="resume">Attach</label>
 <input id="resume" class="visually-hidden" type="file" accept=".pdf,.doc,.docx,.txt,.rtf"></div></div>
<div class="file-upload" role="group" aria-labelledby="upload-label-cover"><div id="upload-label-cover">Cover Letter</div>
 <div><button type="button" onclick="document.getElementById('cover_letter').click()">Attach</button>
 <button type="button">Enter manually</button><label class="visually-hidden" for="cover_letter">Attach</label>
 <input id="cover_letter" class="visually-hidden" type="file"></div></div>
<div><label for="linkedin">LinkedIn Profile</label><input id="linkedin"></div>
<button type="submit">Submit application</button></form>
<script>
const COUNTRIES = %(countries)s, CITIES = %(cities)s, got = { country: "+1", "candidate-location": "", cv: "", uploads: 0 };
const tell = () => {
  for (const e of document.querySelectorAll('input:not([type=file]):not([role=combobox])')) got[e.id] = e.value;
  fetch('/got', { method: 'POST', body: JSON.stringify(got) });
};
document.getElementById('application-form').addEventListener('input', tell);
document.getElementById('application-form').addEventListener('change', tell);
document.getElementById('application-form').addEventListener('submit', e => e.preventDefault());
function combobox(id, options, find, shown) {
  const box = document.getElementById(id), list = document.getElementById(id + '-list');
  const chosen = box.parentElement.querySelector('.chosen');
  let timer;
  const close = () => { clearTimeout(timer); list.innerHTML = ''; box.value = ''; box.setAttribute('aria-expanded', 'false'); };
  const open = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      list.innerHTML = '';
      box.setAttribute('aria-expanded', 'true');
      for (const label of options.filter(o => find(o, box.value.trim().toLowerCase()))) {
        const item = document.createElement('li');
        item.setAttribute('role', 'option');
        item.textContent = label;
        item.onmousedown = e => e.preventDefault();
        item.onclick = () => {
          chosen.innerHTML = '<span class="select__single-value"></span>';
          chosen.firstChild.textContent = shown(label);
          got[id] = label; close(); tell();
        };
        list.append(item);
      }
      if (!list.children.length && box.value) list.innerHTML = '<div class="select__menu-notice">No options</div>';
    }, id === 'country' ? 0 : 600);
  };
  box.addEventListener('focus', open);
  box.addEventListener('click', open);
  box.addEventListener('input', open);
  box.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  box.addEventListener('blur', () => setTimeout(close, 100));
}
combobox('country', COUNTRIES, (o, t) => o.toLowerCase().includes(t), label => label.match(/\\+\\d+/)[0]);
// the city search: by the city's own name only; a comma or a country after it finds nothing
combobox('candidate-location', CITIES, (o, t) => t.length > 1 && o.split(',')[0].toLowerCase().startsWith(t), label => label);
const UPLOADING = new URLSearchParams(location.search).get('cv') === 'uploading';
document.getElementById('resume').addEventListener('change', e => {
  if (!e.target.files.length) return;
  const name = e.target.files[0].name, wrap = document.getElementById('resume-wrap');
  got.uploads += 1; tell();
  if (UPLOADING) wrap.innerHTML = '<div class="progress">Uploading...</div>';
  else e.target.value = '';  // emptied at once, nothing shown yet
  setTimeout(() => {
    wrap.innerHTML = '<div class="file-upload__filename"><p></p><button type="button" aria-label="Remove file">x</button></div>';
    wrap.querySelector('p').textContent = name;
    got.cv = name; tell();
  }, UPLOADING ? %(upload)d : %(late)d);
});
</script></html>"""

GOT: dict = {}


class Copy(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, body: str, kind: str):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/got"):
            return self._send(json.dumps(GOT), "application/json")
        self._send(PAGE % {"countries": json.dumps(COUNTRIES), "cities": json.dumps(CITIES), "upload": UPLOAD_MS,
                           "late": LATE_NAME_MS},
                   "text/html")

    def do_POST(self):
        GOT.clear()
        GOT.update(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}"))
        self._send("{}", "application/json")

