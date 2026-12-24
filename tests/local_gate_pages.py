"""Local copies of what the trial portals did where it hurt. Each page: two jobs, served on 127.0.0.1.

They reproduce a behaviour, not a site: the real sites' own scripts, markup and timing are not here.
"""

PAY = "150,000 to 180,000 USD per year"
PAY_ELSEWHERE = "60,000 to 70,000 USD per year"  # the line for a job in another country, or in an unknown one


def field(label, ident, control="input", extra="", required=True):
    star = "*" if required else ""
    need = " required" if required else ""
    if control == "textarea":
        return f'<div><label for="{ident}">{label}{star}</label><textarea id="{ident}" name="{ident}"{need}></textarea></div>'
    return f'<div><label for="{ident}">{label}{star}</label><input id="{ident}" name="{ident}" {extra}{need}></div>'


def radios(question, name, options):
    """The question is plain text above the buttons: no legend, no group label (Lever, Workable, Ashby cards)."""
    boxes = "".join(f'<input type="radio" name="{name}" id="{name}{n}" value="{o}" required><label for="{name}{n}">{o}</label>'
                    for n, o in enumerate(options))
    return f"<div><div>{question}*</div>{boxes}</div>"


def select(label, ident, options, required=True):
    items = "".join(f"<option>{o}</option>" for o in options)
    need = " required" if required else ""
    return (f'<div><label for="{ident}">{label}{"*" if required else ""}</label>'
            f'<select id="{ident}"{need}><option value="">Select</option>{items}</select></div>')


CV = field("Resume/CV", "cv", extra='type="file" ')
NAME = field("Full name", "name")
MAIL = field("Email", "email", extra='type="email" ')
PHONE = field("Phone", "phone", extra='type="tel" ')


def page(body, script="", title="Apply for this job"):
    return (f"<!doctype html><meta charset=utf-8><title>{title}</title><form onsubmit='return false'><h2>Apply for this job</h2>{body}"
            f"<button type=submit id=send>Submit application</button></form><script>{script}</script>")


def placed(html, company):
    """The posting as real boards state it: without a job's country the salary of the person's own country is not used."""
    head = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting",'
            '"title":"Software Engineer","hiringOrganization":{"@type":"Organization","name":"%s"},'
            '"jobLocation":{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"San Francisco",'
            '"addressRegion":"California","addressCountry":"US"}}}</script><h1>Software Engineer</h1>') % company
    return html.replace("<form", head + "<form", 1)


# Lever: the location box writes its own suggestion when it is left, over the typed words.
LEVER_PLACE = field("Current location", "location") + '<div id="found"></div>'
LEVER_JS = """
const box = document.getElementById("location"), found = document.getElementById("found");
box.addEventListener("input", () => { found.innerHTML = '<div class="dropdown-location">San Francisco, CA, USA</div>';
  found.firstChild.onmousedown = () => { box.value = "San Francisco, CA, USA"; found.innerHTML = ""; }; });
box.addEventListener("blur", () => setTimeout(() => { if (box.value) box.value = "San Francisco, CA, USA"; found.innerHTML = ""; }, 150));
"""


def lever(job, place=True):
    extra = field("Current company", "company") if job == 2 else ""
    html = page(CV + NAME + MAIL + PHONE + LEVER_PLACE + extra
                + radios("Are you legally authorized to work in the United States?", "legal", ("Yes", "No"))
                + radios("We require at least 3 days in the office, are you able to adhere to this?", "office", ("Yes", "No"))
                + field("What are your compensation expectations for this role?", "pay", "textarea"), LEVER_JS)
    return placed(html, "Northwind") if place else html


def lever_no_place(job):
    return lever(job, place=False)


# Workable: address and phone country guessed by the site; the CV box renames itself; a textarea inside
# its label; a consent box drawn as a widget over a hidden input, its star outside any label text.
def workable(job):
    consent = ('<div><label><div role="checkbox" aria-checked="false" tabindex="0" style="display:inline-block;width:14px;height:14px;border:1px solid">'
               '<input type="checkbox" name="privacy_policy" id="privacy" style="position:absolute;opacity:0;width:1px;height:1px" tabindex="-1"></div>'
               '<span>*</span><span>I consent to the collection, processing and storage of my personal data for recruitment purposes, '
               'as described in the Privacy Notice.</span></label></div>')
    athens = '<div><label>*This is a hybrid role for our office in Athens. Are you currently based in this location?<textarea id="athens" required></textarea></label></div>'
    html = page(field("First name", "first") + field("Last name", "last") + MAIL
                + select("Country", "dial", ("+92", "United States +1"), False).replace("<option>+92", "<option selected>+92")
                + PHONE + field("Address", "address", extra='value="12 Guessed Road, Elsewhere" ', required=False)
                + '<div><label for="cv" id="cvlabel">Resume*</label><input type="file" id="cv" required><span id="pick">Choose file</span></div>'
                + field("What is your expected salary (Gross/year)?", "pay")
                + (athens + consent if job == 2 else ""),
                # As seen: a number typed with +1 moves the country picker to the United States.
                'document.getElementById("phone").addEventListener("change", e => { if (e.target.value.startsWith("+1")) document.getElementById("dial").value = "United States +1"; });'
                'document.getElementById("cv").onchange = () => { document.getElementById("cvlabel").textContent = "Resume Replace file*"; document.getElementById("pick").textContent = "Replace file"; };')
    return placed(html, "Fabrikam")


# Ashby: Yes/No as two buttons over a hidden box; an autofill-from-resume box; a number box for salary;
# an option whose last word is "Required".
def pair(question, ident):
    return (f'<div><label>{question}*</label><div><button type="button" onclick="pick(\'{ident}\',1,this)">Yes</button>'
            f'<button type="button" onclick="pick(\'{ident}\',0,this)">No</button>'
            f'<input type="checkbox" id="{ident}" name="{ident}" style="position:absolute;opacity:0;width:1px;height:1px" tabindex="-1"></div></div>')


ASHBY_JS = """function pick(id, yes, button) { document.getElementById(id).checked = !!yes;
  document.getElementById(id).dataset.answer = yes ? "Yes" : "No";
  for (const b of button.parentElement.querySelectorAll("button")) b.setAttribute("aria-pressed", b === button); }"""


def ashby(job):
    autofill = '<div><p>Autofill from resume</p><p>Upload your resume here to autofill key application fields.</p><input type="file" id="autofill"></div>'
    uk = radios("Are you legally eligible to work in the UK?", "uk", ("British Citizen", "Visa Required", "Visa Holder")) if job == 2 else ""
    return page(autofill + NAME + MAIL + CV + uk
                + pair("Are you based in Europe?", "europe")
                + pair("Have you owned a website project end-to-end?", "owned")
                + field("Salary Expectations", "pay", extra='type="number" ') + "<small>Please specify in EUR</small>", ASHBY_JS)


# Greenhouse: options that arrive late; a preferred name; a state; "previously employed" answered in sentences;
# a Twitter box that no profile fact fills; pronouns.
LATE = """const s = document.getElementById("state");
setTimeout(() => { for (const t of ["Alabama", "California", "Colorado"]) s.add(new Option(t)); }, 1500);"""


# The job's own posting data. On the real board the name comes from the board's record; a local page can only say it here.
RECORD = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Software Engineer",'
          '"hiringOrganization":{"@type":"Organization","name":"Affirm"}}</script>')


def greenhouse(job):
    extra = field("Why this team?", "why", "textarea") if job == 2 else ""
    return page(RECORD + "<h1>Software Engineer</h1>" + field("First Name", "first") + field("Last Name", "last") + field("Preferred Name", "preferred") + MAIL + PHONE + CV
                + select("Which U.S. State or Canadian Province do you reside in?", "state", ())
                + field("Twitter", "twitter", required=False)
                + select("Pronouns", "pronouns", ("He/him", "She/her", "They/them", "I prefer not to say"))
                + select("Have you previously been employed at Affirm for any length of time?", "employed",
                         ("I have not previously been employed at Affirm", "I have been employed at Affirm as a full-time employee"))
                + select("Do you require immigration sponsorship to work in the United States?", "sponsor", ("Yes", "No"))
                + extra, LATE, "Job Application for Software Engineer at Affirm")


# Teamtailor: a cookie banner over the CV box; a "how did you hear" drawn as a button; an address list that
# writes the picked address into the box only a moment after the pick; a required gender question with a decline.
TT_JS = """
document.getElementById("decline").onclick = () => document.getElementById("banner").remove();
document.getElementById("accept").onclick = () => { window.accepted = true; document.getElementById("banner").remove(); };
const hear = document.getElementById("hear"), menu = document.getElementById("menu");
hear.onclick = () => { menu.innerHTML = ""; hear.setAttribute("aria-expanded", "true");
  for (const t of ["Search Engine", "Social Media (LinkedIn, Facebook etc)", "Other"]) { const li = document.createElement("li");
    li.setAttribute("role", "option"); li.textContent = t; li.onclick = () => { hear.textContent = t; menu.innerHTML = ""; hear.setAttribute("aria-expanded", "false"); };
    menu.append(li); } };
const a = document.getElementById("address"), list = document.getElementById("places");
a.addEventListener("input", () => { list.innerHTML = '<li role="option">100 Example Street, San Francisco CA 94105, United States</li>';
  list.firstChild.onclick = () => { list.innerHTML = ""; setTimeout(() => { a.value = "100 Example Street, San Francisco CA 94105, United States"; }, 900); }; });
"""


def teamtailor(job):
    banner = ('<div id="banner" style="position:fixed;bottom:0;left:0;right:0;height:60%;background:#ddd">This website uses cookies. '
              '<button type="button" id="accept">Accept all cookies</button><button type="button" id="decline">Decline all non-necessary cookies</button></div>')
    address = (field("Address", "address", extra='role="combobox" aria-controls="places" ') + '<ul id="places" role="listbox"></ul>') if job == 2 else ""
    return page('<div><p id="hl">How did you hear about us?*</p><button type="button" id="hear" role="combobox" aria-labelledby="hl" aria-controls="menu" aria-expanded="false">Select an option</button><ul id="menu" role="listbox"></ul></div>'
                + radios("Gender identity", "gender", ("Female", "Male", "Other", "Prefer not to say"))
                + field("First name", "first") + field("Last name", "last") + MAIL + PHONE + address + CV + banner, TT_JS)


PORTALS = {"lever": lever, "lever_no_place": lever_no_place, "workable": workable, "ashby": ashby, "greenhouse": greenhouse, "teamtailor": teamtailor}
