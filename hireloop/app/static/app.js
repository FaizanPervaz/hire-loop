"use strict";
// Page text from job sites is only ever set as text, never as HTML.
const token = location.hash.slice(1) || sessionStorage.getItem("token") || "";
if (location.hash.length > 1) { sessionStorage.setItem("token", token); history.replaceState(null, "", "/"); }
const main = document.getElementById("main");
let person = sessionStorage.getItem("person") || "";
let screen = "cv", timer = null;
let chosen = null, dirty = false;  // who is chosen, as the server last said; something typed and not saved

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else node[name] = value;
  }
  node.append(...children.filter(c => c !== null && c !== undefined && c !== false));
  return node;
}
const say = text => { document.getElementById("message").textContent = text || ""; };

// An app that is gone is said after three misses in a row, then asked less often. An answer with an error is an answer.
const GONE = "The app is not answering. Is its start window still open? If not, start it again and use the page it opens.";
let misses = 0;
function answered() {
  misses = 0;
  if (document.getElementById("message").textContent === GONE) say("");  // that message, no other
}
function missed(error) {
  if (error.answered) return answered();
  if (++misses >= 3) say(GONE);
}
const wait = () => misses >= 3 ? 5000 : 1000;

async function api(method, path, body, raw) {
  const headers = { "X-Token": token, "X-Person": person };
  if (body && !raw) headers["Content-Type"] = "application/json";
  const reply = await fetch("/api/" + path, { method, headers, body: body ? (raw ? body : JSON.stringify(body)) : undefined,
    signal: method === "GET" ? AbortSignal.timeout(10000) : undefined });
  const data = await reply.json();
  if (!reply.ok) { say(data.error); throw Object.assign(new Error(data.error), { answered: true }); }
  return data;
}

// The name is typed text: it is only ever put in as text. The tab, which the browser remembers, gets the first name.
function paint(found) {
  chosen = found;
  const header = document.getElementById("who");
  header.textContent = found ? found.name + (found.mark ? ` (${found.mark})` : "") : "";
  header.hidden = document.getElementById("switch").hidden = !found;
  const first = found ? found.name.split(/\s+/)[0] + (found.mark ? ` (${found.mark})` : "") : "";
  document.title = found ? `${first} - hireloop` : "hireloop";
}

main.addEventListener("input", () => { dirty = true; });
document.getElementById("switch").addEventListener("click", async () => {
  if (dirty) return say("Something you typed is not saved. Save or clear it, then switch.");
  await api("POST", "people/switch", {});
  screen = "gone"; clearTimeout(timer); sessionStorage.removeItem("person"); paint(null); say("");
  document.querySelector("nav").hidden = true;
  main.replaceChildren(el("h1", { textContent: "Switching person" }), el("p", {
    textContent: "hireloop is starting again. A new page opens, and you can close this one. If none opens, start hireloop again." }));
});

async function show(name) {
  screen = name; clearTimeout(timer); say("");
  const found = (await api("GET", "state")).who;
  if (screen !== name) return;  // another screen was asked for meanwhile
  paint(found);
  dirty = false;
  for (const b of document.querySelectorAll("nav button")) b.classList.toggle("current", b.dataset.screen === name);
  main.replaceChildren();
  await screens[name]();
}

// ---- 1. CV
async function cvScreen() {
  const state = await api("GET", "state");
  const file = el("input", { type: "file", accept: "application/pdf" });
  const result = el("div");
  const send = el("button", { class: "primary", textContent: "Read my CV", onclick: async () => {
    if (!file.files[0]) return say("Choose your CV first (a PDF).");
    await api("POST", "cv", file.files[0], true); watch();
  } });
  async function watch() {
    let cv;
    try { cv = await api("GET", "cv"); answered(); }
    catch (error) { if (screen === "cv") { missed(error); timer = setTimeout(watch, wait()); } return; }  // asked again
    if (screen !== "cv") return;
    result.replaceChildren(el("p", { textContent: cv.message }));
    if (cv.state === "reading") { timer = setTimeout(watch, 1000); return; }
    if (cv.state === "done") result.append(
      el("p", { textContent: `${cv.found.length} details found. ${cv.tokens} tokens.` }),
      el("button", { class: "primary", textContent: "Next: check your details", onclick: () => show("profile") }));
  }
  main.append(el("section", {}, el("h1", { textContent: "Upload your CV" }),
    el("p", { textContent: "A PDF with real text, not a scan. Your CV is sent to Claude once, to read your details." }),
    state.has_cv ? el("p", { textContent: "A CV is already saved. Upload again to replace it." }) : null,
    el("p", {}, file), send, result,
    el("p", {}, el("button", { class: "plain", textContent: "Skip and type my details", onclick: () => show("profile") }))));
  if (state.has_cv) watch();
}

// ---- 2. details
let lives = "";  // the country of residence, which picks the currency first shown
// The currencies come from the server (hireloop/salary.py): one list for the screen and for forms.
let CODES = [], CURRENCY_OF = {};
const SCALES = { "": 1, k: 1e3, thousand: 1e3, m: 1e6, million: 1e6, lakh: 1e5, lakhs: 1e5, lac: 1e5, lacs: 1e5, crore: 1e7, cr: 1e7 };

// The server's rule (app/home.py), so that what is shown is what is saved. null: it could be misread.
const SIGNS = { "$": ["USD", "CAD", "AUD", "SGD"], "€": ["EUR"], "£": ["GBP"], "₹": ["INR"], rs: ["PKR", "INR", "NPR", "LKR"] };
let SIGN = "";
function setMoney(money) {
  CODES = money.codes; CURRENCY_OF = money.currencyOf;
  for (const code of CODES) SIGNS[code.toLowerCase()] = [code];
  SIGN = Object.keys(SIGNS).sort((a, b) => b.length - a.length).map(s => s.replace("$", "\\$")).join("|");
}

function amount(typed, currency) {
  let text = typed.trim().toLowerCase(), sign = "";
  const before = new RegExp(`^(${SIGN})\\.?\\s*(\\d.*)$`).exec(text);
  const behind = before ? null : new RegExp(`^(\\d.*?)\\s*(${SIGN})\\.?$`).exec(text);
  if (before) [sign, text] = [before[1], before[2]];
  if (behind) [text, sign] = [behind[1], behind[2]];
  if (sign && !SIGNS[sign].includes(currency)) return null;
  const found = /^(\d[\d, ]*?)(?:\.(\d+))?\s*([a-z]*)$/.exec(text);
  if (!found || !(found[3] in SCALES)) return null;
  let [, whole, part, scale] = found;
  if (scale) {  // before "k" or "lakh" a comma is the decimal sign, with one or two digits after it
    if (/[, ]/.test(whole)) {
      const comma = /^(\d+),(\d{1,2})$/.exec(whole);
      if (part !== undefined || !comma) return null;
      [, whole, part] = comma;
    }
  } else if ((part || "").length === 3 || !/^(\d+|\d{1,3}(?:[, ]\d{2,3})*[, ]\d{3})$/.test(whole)) return null;
  const number = Number(whole.replace(/[, ]/g, "") + "." + (part || "0")) * SCALES[scale];
  return Math.abs(number - Math.round(number)) < 1e-6 && number < 1e11 ? Math.round(number) : null;
}

const currencyOf = code => CURRENCY_OF[code] || "";
let followCountry = () => {};  // set by the salary row while it is on the screen

// The country typed on this screen picks the currency before anything is saved.
function watchCountry(box) {
  let waiting;
  box.addEventListener("input", () => {
    clearTimeout(waiting);
    waiting = setTimeout(async () => {
      const asked = box.value;
      const { code } = asked.trim() ? await api("GET", "country?name=" + encodeURIComponent(asked)) : { code: null };
      if (box.value === asked) followCountry(code || "");
    }, 300);
  });
}

function salaryControl(value, preset) {
  // Nothing is chosen for a person whose country we do not know, and year or month is always theirs to say.
  const first = value ? value.currency : preset ? currencyOf(lives) : "";
  let chosen = !!value;  // a currency the person chose, now or at an earlier save, is never changed
  const known = CODES;
  const currency = el("select", {}, el("option", { value: "", textContent: "Which currency?" }),
    ...(!first || known.includes(first) ? known : [first, ...known]).map(v => el("option", { value: v, textContent: v })));
  const period = el("select", {}, el("option", { value: "", textContent: "Per year or month?" }),
    el("option", { value: "year", textContent: "per year" }), el("option", { value: "month", textContent: "per month" }));
  currency.value = first;
  if (value) period.value = value.period;
  const ends = ["min", "max"].map(end => ({
    box: el("input", { type: "text", inputMode: "decimal", className: "number", placeholder: "e.g. 150k or 1.5 lakh", value: value ? String(value[end]) : "" }),
    bar: el("input", { type: "range", min: 0 }) }));
  // What was understood stands beside the boxes while typing, so that a wrong reading is seen before it is saved.
  const understood = el("div", { class: "note" });
  const read = () => {
    const typed = ends.map(({ box }) => box.value.trim()).filter(Boolean);
    const figures = typed.map(text => amount(text, currency.value));
    if (!typed.length) return "";
    const missing = [currency.value ? "" : "a currency", period.value ? "" : "per year or month"].filter(Boolean);
    if (missing.length) return `Choose ${missing.join(" and ")}: the salary is not saved without it.`;
    if (figures.includes(null)) return "Not understood: it will not be saved like this. Write a figure, such as 150000, 150k or 1.5 lakh.";
    const said = [...new Set(figures)].map(n => n.toLocaleString("en-US")).join(" to ");
    return `= ${said} ${currency.value} per ${period.value}`;
  };
  // The slider follows the box, never the other way at rest: a saved amount is not cut to a top or rounded to a step.
  const fit = () => {
    const top = (["PKR", "INR"].includes(currency.value) ? 5e7 : 5e5) / (period.value === "month" ? 10 : 1);
    for (const { box, bar } of ends) {
      bar.max = Math.max(top, amount(box.value, currency.value) || 0);
      bar.step = top / 500;
      bar.value = amount(box.value, currency.value) || 0;
    }
    understood.textContent = read();
  };
  for (const { box, bar } of ends) {
    box.addEventListener("input", fit);
    bar.addEventListener("input", () => { box.value = bar.value; understood.textContent = read(); });
  }
  currency.addEventListener("change", () => { chosen = true; fit(); });
  period.addEventListener("change", fit); fit();
  if (preset) followCountry = code => { if (!chosen) { currency.value = currencyOf(code); fit(); } };
  const [low, high] = ends;
  return [el("div", { class: "money" }, el("div", {}, "From ", low.box, " ", low.bar), el("div", {}, "To ", high.box, " ", high.bar), currency, " ", period, understood),
    () => low.box.value.trim() || high.box.value.trim()
      ? { min: low.box.value.trim(), max: high.box.value.trim(), currency: currency.value, period: period.value } : null];
}

function control(entry, value) {
  const c = entry.control;
  if (entry.path === "skills") {
    const lines = (value || []).map(s => typeof s === "string" ? s : s.years === null || s.years === undefined ? s.name : `${s.name}: ${s.years}`);
    const box = el("textarea", { value: lines.join("\n"), placeholder: "One per line, e.g. Python: 5" });
    // Whole lines: the server takes them apart, and says what it cannot take.
    return [box, () => { const all = box.value.split("\n").map(l => l.trim()).filter(Boolean); return all.length ? all : null; }];
  }
  if (c === "yes_no" || (c === "one_of" && entry.choices.length < 3)) {
    const choices = c === "yes_no" ? [["Yes", true], ["No", false]] : entry.choices.map(v => [v === "decline" ? "Decline to answer" : v, v]);
    const select = el("select", {}, el("option", { value: "", textContent: "Not answered" }),
      ...choices.map(([text], i) => el("option", { value: String(i), textContent: text })));
    const at = choices.findIndex(([, v]) => v === value);
    select.value = at < 0 ? "" : String(at);
    return [select, () => select.value === "" ? null : choices[Number(select.value)][1]];
  }
  if (c === "one_of") {
    const select = el("select", {}, el("option", { value: "", textContent: "Not answered" }),
      ...entry.choices.map(v => el("option", { value: v, textContent: v })));
    select.value = value || "";
    return [select, () => select.value || null];
  }
  if (c === "many_of") {
    const boxes = entry.choices.map(v => el("input", { type: "checkbox", value: v, checked: (value || []).includes(v) }));
    return [el("div", {}, ...boxes.map(b => el("label", { class: "choice" }, b, " " + b.value))),
      () => { const on = boxes.filter(b => b.checked).map(b => b.value); return on.length ? on : null; }];
  }
  if (c === "list" || c === "countries") {
    const box = el("textarea", { value: (value || []).join("\n"), placeholder: c === "countries" ? "e.g. Pakistani, British (or one per line)" : "One per line" });
    return [box, () => { const all = box.value.split("\n").map(v => v.trim()).filter(Boolean); return all.length ? all : null; }];
  }
  // only the line for where the person lives takes its currency from the country; abroad is theirs to choose
  if (c === "slider_range") return salaryControl(value, entry.path === "facts.salary_expectation");
  const box = c === "long_text" ? el("textarea", { value: value || "" })
    : el("input", { type: "text", inputMode: c === "number" ? "numeric" : "text", value: value ?? "" });
  if (c === "number") box.className = "number";
  return [box, () => box.value.trim() || null];
}

// The order of the list at the start (qa2's count of 340 required questions: right to work first, then earlier
// employment and relatives, voluntary ones, agreements, how heard, place, moving, pay and dates, links, texts).
const ASKED = ["work_status", "facts.citizenship", "facts.sponsorship_elsewhere",
  "facts.prior_employers", "facts.prior_employers_complete", "facts.interviewed_companies", "facts.interviewed_companies_complete",
  "facts.relative_companies", "facts.relative_companies_complete", "facts.noncompete", "facts.government_official",
  "facts.government_official_relative", "facts.security_clearance", "facts.at_least_18", "facts.legal_name",
  "facts.decline_voluntary", "consents.privacy_ack", "consents.role_terms_ack", "consents.truth_certification",
  "consents.marketing_opt_in", "consents.talent_pool_opt_in", "consents.message_opt_in", "facts.how_heard",
  "facts.country_of_residence", "facts.city", "facts.state", "facts.willing_to_relocate", "facts.relocation_places",
  "facts.willing_onsite", "facts.onsite_days_per_week_max", "facts.work_modes", "facts.salary_expectation",
  "facts.salary_abroad", "facts.salary_other",
  "facts.start_date", "facts.notice_period", "facts.first_name", "facts.last_name", "facts.email", "facts.phone",
  "facts.linkedin", "facts.github", "facts.website", "facts.how_i_use_ai", "facts.proud_of", "facts.looking_for",
  "facts.cv_is_complete"];
// The two statements that close a list are not "none of these": each has its own row.
const NONE_APPLY = { "facts.noncompete": false, "facts.government_official": false, "facts.government_official_relative": false,
  "facts.security_clearance": false };
const USUAL = { "consents.privacy_ack": true, "consents.role_terms_ack": true, "consents.marketing_opt_in": false,
  "consents.talent_pool_opt_in": false, "consents.message_opt_in": false };

async function profileScreen(countries) {
  const [entries, profile, state] = await Promise.all([api("GET", "fields"), api("GET", "profile"), api("GET", "state")]);
  const values = profile.values;
  setMoney(profile.money);
  followCountry = () => {};
  const proven = profile.proven || {};
  countries = countries || [...new Set(["US", ...Object.keys(values).filter(p => p.startsWith("work_status.")).map(p => p.split(".")[1]),
    ...Object.keys(proven)])];
  const inputs = [];
  const declined = values["facts.decline_voluntary"] !== false;  // "No" shows each voluntary question after saving
  const all = entries.flatMap(e => e.path.includes("{country}")
    ? countries.map(c => ({ ...e, path: e.path.replace("{country}", c) })) : [e])
    .filter(e => e.path !== "facts.resume" && !(e.group === "voluntary" && e.path !== "facts.decline_voluntary" && declined));
  const rows = {};
  const strays = entry => {  // words from web addresses that were once taken for a company's name
    if (!/^facts\.(prior_employers|interviewed_companies|relative_companies)$/.test(entry.path)) return null;
    const found = (values[entry.path] || []).filter(v => ["j", "job", "jobs", "apply", "careers"].includes(v.trim().toLowerCase()));
    return found.length ? found : null;
  };
  const row = entry => {
    const [node, read] = control(entry, values[entry.path]);
    if (entry.path === "facts.country_of_residence") watchCountry(node);
    const country = entry.path.startsWith("work_status.") ? entry.path.split(".")[1] : null;
    const because = country in proven && !(entry.path in values);
    let shown = read;
    if (because) {
      node.value = entry.path.endsWith(".authorized") ? "0" : "1";
      const as = node.value;
      shown = () => node.value === as ? null : read();  // saved only when the person changes it
    }
    inputs.push([entry.path, shown, values[entry.path] ?? null]);
    const from = profile.origin[entry.path];
    const said = el("div", { class: "sentence", textContent: sentence(entry) });
    const listed = entry.path.endsWith("_complete") && rows[entry.path.replace(/_complete$/, "")]?.querySelector("textarea, input");
    if (listed) listed.addEventListener("input", () => {
      values[entry.path.replace(/_complete$/, "")] = listed.value.split(/[\n,]/).map(x => x.trim()).filter(Boolean);
      said.textContent = sentence(entry);
    });
    const line = el("div", { class: "row" }, said, el("div", {}, node),
      from && from.from === "cv changed" ? el("div", { class: "note", textContent: "Your CV has changed: we ask this once more." }) : null,
      from && from.from === "asked again" ? el("div", { class: "note", textContent: "We ask this more clearly now: your earlier answer was to another wording." }) : null,
      strays(entry) ? el("div", { class: "note", textContent: `Please remove: ${strays(entry).join(", ")}. These are parts of web addresses, not companies; an earlier version may have added them.` }) : null,
      from && from.from === "cv" ? el("div", { class: "note", textContent: `From your CV: “${from.quote}”` }) : null,
      because ? el("div", { class: "note", textContent: `Filled in because you are a citizen of ${proven[country]}. Change it if that is not so.` }) : null,
      entry.help ? el("div", { class: "note", textContent: help(entry) }) : null);
    line.dataset.path = entry.path;
    return rows[entry.path] = line;
  };
  const cv = (await api("GET", "cv"));
  for (const item of cv.found || []) if (!(item.path in values)) { values[item.path] = item.value; profile.origin[item.path] = { from: "cv", quote: item.quote }; }
  lives = values["facts.country_of_residence"] || "";
  const answered = e => e.path in values;
  // The sentence belongs to the field: its country and its list are written into it, never a name by position.
  const countryName = code => { try { const name = new Intl.DisplayNames(["en"], { type: "region" }).of(code);
    return ["US", "GB", "AE", "NL", "PH"].includes(code) ? `the ${name}` : name; } catch { return code; } };
  const sentence = entry => {
    const code = entry.path.startsWith("work_status.") ? entry.path.split(".")[1] : "";
    const list = entry.label.includes("{list}") ? values[entry.path.replace(/_complete$/, "")] || [] : [];
    const said = list.length ? entry.label : entry.label.replace(" except: {list}", "");  // "except: none" reads backwards
    return said.replace("{country}", countryName(code)).replace("{list}", list.length ? list.join(", ") : "none");
  };
  const help = entry => (entry.help || "").replace("{country}", sentence({ path: entry.path, label: "{country}" }));
  const salaryFirst = list => [...list].sort((a, b) => b.path.startsWith("facts.salary_") - a.path.startsWith("facts.salary_"));
  const block = (title, list) => list.length ? el("section", {}, el("h2", { textContent: title }), ...salaryFirst(list).map(row)) : null;
  const sections = [...new Set(all.map(e => e.section))];

  const add = el("input", { type: "text", placeholder: "Another country, e.g. Pakistan or PK" });
  const found = all.filter(answered);
  // The one list asked at the start: what forms commonly ask, in the order of how often, nothing folded away.
  const place = e => ASKED.indexOf(e.path.startsWith("work_status.") ? "work_status" : e.path);
  const asked = all.filter(e => place(e) >= 0).sort((a, b) => place(a) - place(b));
  const toAsk = asked.filter(e => !answered(e));
  const bar = el("progress", { max: asked.length, value: asked.length - toAsk.length });
  const count = el("span", { class: "note" });
  const moved = () => {
    const done = inputs.filter(([path, read]) => asked.some(e => e.path === path) && read() !== null).length;
    bar.value = done;
    count.textContent = ` ${done} of ${asked.length} answered. What you leave is left empty on forms; you are not asked in the middle.`;
  };
  // A button fills only what is empty: never an answer given, now or saved earlier. It can be taken back.
  // What a button sets, in the fields' own sentences, before it is pressed: never a summary in other words.
  const whatIsSet = choices => el("ul", { class: "sets" }, ...Object.entries(choices).map(([path, value]) => {
    const entry = all.find(e => e.path === path);
    return entry ? el("li", { textContent: `${value ? "Yes" : "No"}: ${sentence(entry)}` }) : null;
  }).filter(Boolean));
  const once = (label, choices, said) => {
    const told = el("span", { class: "note" });
    let set = [];
    const undo = el("button", { class: "plain", textContent: "Undo", type: "button", hidden: true, onclick: () => {
      for (const [select, value] of set) if (select.value === value) select.value = "";
      set = []; undo.hidden = true; told.textContent = ""; moved();
    } });
    const press = el("button", { class: "plain", textContent: label, type: "button", onclick: () => {
      let kept = 0;
      for (const [path, value] of Object.entries(choices)) {
        const select = rows[path]?.querySelector("select");
        if (!select) continue;
        if (select.value !== "") { if (!set.some(([other]) => other === select)) kept++; continue; }
        select.value = value ? "0" : "1";
        set.push([select, select.value]);
      }
      undo.hidden = !set.length;
      told.textContent = ` ${set.length} answers set, ${kept} of yours kept.`;
      moved();
    } });
    return el("div", {}, press, told, " ", undo, said);
  };
  const ask = el("section", { class: "ask" }, el("h2", { textContent: "What application forms often ask" }), el("p", {}, bar, count),
    once("None of these are true for me", NONE_APPLY, whatIsSet(NONE_APPLY)),
    once("Take the usual agreements", USUAL, whatIsSet(USUAL)),
    ...toAsk.map(row),
    el("p", { class: "note", textContent: "A form of several pages sends what is written to the site when Next is pressed, before you have read it. It is not an application until you submit it yourself." }));
  ask.addEventListener("input", moved); ask.addEventListener("change", moved);
  const optional = sections.map(s => block(s, all.filter(e => e.section === s && !answered(e) && place(e) < 0)));
  const parts = [el("h1", { textContent: "Your details" }),
    el("p", { textContent: "Check what we have, then answer what is missing. Anything left as “Not answered” is never sent as “no”." }),
    found.length ? el("h2", { textContent: `What we have (${found.length})` }) : null,
    ...sections.map(s => block(s, found.filter(e => e.section === s))),
    ask,
    el("details", {}, el("summary", { textContent: "More you can add (optional)" }), ...optional.filter(Boolean))];
  setTimeout(moved);
  main.append(...parts.filter(Boolean),
    el("p", {}, add, " ", el("button", { class: "plain", textContent: "Add right to work for this country", onclick: async () => {
      const { code } = await api("GET", "country?name=" + encodeURIComponent(add.value));
      if (!code) return say("That is not a country we know. Write its name in English, a nationality or its two letters, for example Pakistan.");
      if (countries.includes(code)) return say("That country is already on the screen.");
      say("");
      countries.push(code);
      // Added in place: building the screen again would lose what is typed and not yet saved.
      const added = entries.filter(e => e.path.includes("{country}"))
        .map(e => ({ ...e, path: e.path.replace("{country}", code) }));
      add.closest("p").before(block(`Right to work (${code})`, added));
      add.value = "";
    } })),
    el("button", { class: "primary", textContent: "Save", onclick: async () => {
      const changes = {};
      for (const [path, read] of inputs) {
        const now = read();
        const saved = state.has_profile && profile.origin[path] ? values[path] : undefined;
        if (now !== null && !(Array.isArray(now) && !now.length)) changes[path] = now;
        else if (saved !== undefined) changes[path] = null;
      }
      const saved = await api("PUT", "profile", { changes });
      // What was good is saved. A refused field is marked where it stands and keeps what was typed.
      main.querySelectorAll(".refused").forEach(e => e.remove());
      const wrong = Object.entries(saved.refused);
      for (const [path, message] of wrong) rows[path]?.append(el("div", { class: "note refused", textContent: message }));
      if (wrong.length) {
        rows[wrong[0][0]]?.scrollIntoView({ block: "center" });
        return say(`Saved, except ${wrong.length === 1 ? "one field" : wrong.length + " fields"}, marked in red.`);
      }
      await show("apply");  // a change of screen: nothing typed is left to lose
      say(`Saved. ${saved.missing.length} details are not answered: such boxes stay empty on forms, and you are told which.`);
    } }),
    deletion());
}

// Says whose data and how much, and who stays; the server compares the typed name, not this page.
function deletion() {
  const whose = chosen, label = whose ? whose.name + (whose.mark ? ` (${whose.mark})` : "") : "";
  const typed = el("input", { type: "text", maxLength: 80, autocomplete: "off",
    placeholder: whose && whose.named ? `Type ${whose.name} to delete` : "Type delete to delete" });
  const gone = async () => {
    await api("DELETE", "everything", whose ? { confirm: "delete", id: person, name: typed.value } : { confirm: "delete" });
    sessionStorage.removeItem("person"); paint(null);
    main.replaceChildren(el("h1", { textContent: "Deleted" }), el("p", { textContent: "Close this window and start hireloop again." }));
  };
  if (!whose) return el("p", {}, el("button", { class: "plain", textContent: "Delete everything saved on this PC", onclick: async () => {
    if (confirm("Delete your details, CV, answers, learned sites and history?")) await gone();
  } }));
  const kinds = [whose.has_details && "the details", whose.has_cv && "the CV", "kept answers", "learned sites",
    `${whose.applications} application ${whose.applications === 1 ? "run" : "runs"}`].filter(Boolean);
  return el("div", {},
    el("p", { textContent: `This deletes the data of ${label}: ${kinds.join(", ")}.` }),
    whose.others.length ? el("p", { textContent: `${whose.others.join(", ")} ${whose.others.length === 1 ? "stays" : "stay"}.` }) : null,
    typed, el("p", {}, el("button", { class: "plain", textContent: `Delete ${label}'s data`, onclick: gone })));
}

// ---- 3. apply
const cards = new Map();
function money(v) { return v === null || v === undefined ? "cost unknown" : "$" + v.toFixed(3); }

async function picture(job, img) {
  const reply = await fetch(`/api/jobs/${job.id}/picture`, { headers: { "X-Token": token, "X-Person": person } });
  if (!reply.ok) return;
  const old = img.src; img.src = URL.createObjectURL(await reply.blob()); img.hidden = false;
  if (old.startsWith("blob:")) URL.revokeObjectURL(old);
}

function q_link(job) {
  return /^https?:/.test(job.link) ? el("p", {}, el("a", { href: job.link, target: "_blank", rel: "noreferrer noopener", textContent: "Open the job page" })) : null;
}

// Said only as far as it is true for this application.
const reached = contact => contact === "sent"
  ? "The application was not submitted. The site may already have received your CV and some answers."
  : contact === "none" ? "Nothing was opened, nothing was sent." : "The application was not submitted.";

// Pictures and text only: nothing here can send anything to the job site.
async function filledForm(run, into) {
  const data = await api("GET", `runs/${run}/pages`);
  const warning = () => el("div", {},
    el("p", {}, el("b", { textContent: `This is a picture. ${reached(data.contact)} To apply, go to the job site and enter your answers there.` })),
    /^https?:/.test(data.link) ? el("p", {}, el("a", { href: data.link, target: "_blank", rel: "noreferrer noopener", textContent: "Job site (opens an empty form)" })) : null);
  const values = el("table", {}, ...data.filled.map(f => el("tr", {}, el("td", { textContent: f.label }), el("td", { textContent: f.value === "True" ? "Ticked" : f.value }),
        el("td", { class: "note", textContent: f.source || "" }),
    el("td", {}, f.value === "True" ? null : el("button", { class: "plain", textContent: "Copy", onclick: () => navigator.clipboard.writeText(f.value) })))));
  const pages = [];
  for (let n = 1; n <= data.pages.length; n++) {
    if (!data.pages[n - 1]) { pages.push(el("div", {}, warning(), el("p", { textContent: `No picture of page ${n}` }))); continue; }
    const img = el("img", { alt: `Page ${n} as filled` });
    const reply = await fetch(`/api/runs/${run}/pages/${n}`, { headers: { "X-Token": token, "X-Person": person } });
    if (reply.ok) img.src = URL.createObjectURL(await reply.blob());
    pages.push(el("div", {}, el("h2", { textContent: `Page ${n}` }), warning(), img));
  }
  into.replaceChildren(warning(), el("h2", { textContent: "What was filled in" }), values, ...pages);
}

function draw(job, card) {
  const done = !["waiting", "working", "needs_you"].includes(job.state);
  const stamp = JSON.stringify([job.needs, job.state, job.now, job.filled.length, job.open.length, job.tokens, job.seconds]);
  if (card.stamp === stamp) return;
  const inputs = [];
  const open = job.open.map(q => {
    let node, read;
    if (q.keeps === "agreement") {
      const box = el("input", { type: "checkbox" });
      node = el("label", { class: "choice" }, box, " I agree");
      read = () => box.checked ? "yes" : null;
    } else {
      [node, read] = control({ control: q.options.length ? "one_of" : "text", choices: q.options, path: q.question }, null);
    }
    inputs.push([q.question, read]);
    const unsure = "Used for this application only: the page does not say clearly which company this is";
    const where = { profile: "Will be saved for all jobs", company: "Will be saved for this company",
      nothing: q.company_known ? "Used for this application only" : unsure,
      agreement: q.company_known ? "Saved for this exact wording at this company only: ticked there next time without asking. Read it on the job page first" : unsure }[q.keeps];
    return el("div", { class: "row" }, el("div", { textContent: q.label }), el("div", {}, node),
      el("div", { class: "note", textContent: `${q.why}. ${q.adds || where + "."}${q.hint ? " " + q.hint : ""}` }));
  });
  // At the end nothing is asked. What was worked out stands on top, then what is empty and why, then the rest.
  const unsure = done ? job.filled.filter(f => f.check) : [];  // read by the AI, filled from the details
  const plain = done ? job.filled.filter(f => !f.check) : job.filled;
  const rows = list => el("table", {}, ...list.map(f => el("tr", {}, el("td", { textContent: f.label }),
    el("td", { textContent: f.value === "True" ? "Ticked" : f.value }), el("td", { class: "note", textContent: f.source || "" }))));
  const blank = done ? (job.blank || []) : [];
  const changes = (done ? job.filled.filter(f => f.question) : []).map(f => {
    const offered = f.options.length && f.options.includes(f.value);
    return [f, ...control({ control: offered ? "one_of" : "text", choices: f.options, path: f.question }, f.value)];
  });
  const parts = [
    el("h2", { textContent: job.company ? `${job.company} (${job.host})` : job.host || job.link }),
    job.site ? el("span", { class: "badge", textContent: { known: "Known site: reusing", known_here: "Known on this PC: not a first run",
      seen: "Seen before, not learned yet" }[job.site] || "First time on this site: learning" }) : null,
    el("p", {}, el("b", { textContent: job.now })),
    el("p", { class: "numbers", textContent: `${job.rounds > 1 ? job.rounds + " rounds · " : ""}${job.tokens.toLocaleString()} tokens${job.tokens_known ? "" : " at least"} · ${money(job.cost_usd)} · ${job.ai_calls} AI calls · ${Math.round(job.seconds)} s` }),
    job.saving ? el("p", { textContent: job.saving.percent >= 0 ? `${job.saving.percent}% fewer tokens than the first time (${job.saving.first_tokens.toLocaleString()}).` : `${-job.saving.percent}% more tokens than the first time (${job.saving.first_tokens.toLocaleString()}).` })
      : done && job.first_unfinished ? el("p", { textContent: "The first application on this site was not finished, so no saving is counted." }) : null,
    // "Worked out" counts the list shown under that name, and nothing else: one source.
    done && job.filled.length + job.written.length + job.open.length ? el("h2", { textContent: `Filled for you: ${job.filled.length} filled, ${job.written.length} worked out, ${job.open.length} empty` }) : null,
    done && job.written.length ? writtenPart(job) : null,
    unsure.length ? el("div", {}, el("h2", { textContent: "Please read: the AI read these questions" }),
      el("p", { class: "note", textContent: "The AI read what these questions ask; the values come from your details and CV." }), rows(unsure)) : null,
    done && job.open.length ? el("div", {}, el("h2", { textContent: "Left empty" }),
      el("table", {}, ...job.open.map(q => el("tr", {}, el("td", { textContent: q.label }), el("td", { textContent: q.why }))))) : null,
    // One quiet line: nothing waits for it.
    done && job.open.length ? el("p", { class: "note" }, `You could fill these for next time: ${job.open.map(q => q.label).join("; ")}. `,
      el("a", { href: "#", textContent: "Your details", onclick: e => { e.preventDefault(); show("profile"); } })) : null,
    blank.length ? el("details", {}, el("summary", { textContent: `Left blank, not required: ${blank.length}` }),
      el("p", { textContent: blank.join("; ") })) : null,
    plain.length ? el("details", {}, el("summary", { textContent: `Filled: ${plain.length}` }), rows(plain)) : null,
    changes.length ? el("details", {}, el("summary", { textContent: "Change a filled value" }),
      ...changes.map(([f, node]) => el("div", { class: "row" }, el("div", { textContent: f.label }), el("div", {}, node))),
      el("p", { class: "note", textContent: "A change is saved as your answer and used when the form is filled again. Your CV changes only by uploading a new one." }),
      el("button", { class: "primary", textContent: "Save changes and run again", onclick: async () => {
        const answers = changes.map(([f, , read]) => ({ question: f.question, value: read(), old: f.value }))
          .filter(a => a.value && String(a.value) !== a.old).map(({ question, value }) => ({ question, value }));
        if (!answers.length) return say("Change at least one value first.");
        await api("POST", `jobs/${job.id}/answers`, { answers }); say(""); dirty = false;
      } })) : null,
    done && job.other_site ? el("div", {}, el("p", { textContent: `The form is on ${job.other_site}, not the site of your link. Your details and your CV would go there. Go on?` }),
      el("button", { class: "primary", textContent: "Yes, go on", onclick: () => api("POST", `jobs/${job.id}/allow`) })) : null,
    ...(done ? job.notes : []).map(note => el("p", {}, el("b", { textContent: note }))),
    done && job.more_pages ? el("p", { textContent: "This form has several pages; there may be more questions after these." }) : null,
    done && open.length ? el("details", {}, el("summary", { textContent: "Add an answer, if you like" }), ...open,
      q_link(job),
      el("button", { class: "primary", textContent: "Save and run again", onclick: async () => {
        const answers = inputs.map(([question, read]) => ({ question, value: read() })).filter(a => a.value);
        if (!answers.length) return say("Answer at least one question first.");
        await api("POST", `jobs/${job.id}/answers`, { answers }); say(""); dirty = false;
      } })) : null,
    chosen ? el("p", { class: "numbers", textContent: `For ${chosen.name}${chosen.mark ? ` (${chosen.mark})` : ""}` }) : null,
    done ? el("p", { textContent: `${reached(job.contact)}${job.contact === "none" ? "" : " Check the picture, then apply on the site yourself."}` }) : null,
    done && job.run_id ? el("p", {}, el("button", { class: "primary", textContent: "Look at the filled form", onclick: () => filledForm(job.run_id, card.form) })) : null,
    card.form,
    done ? el("button", { class: "plain", textContent: "Run again", onclick: () => api("POST", `jobs/${job.id}/again`) })
      : el("button", { class: "plain", textContent: "Stop", onclick: () => api("POST", `jobs/${job.id}/stop`) })];
  if (job.state === "needs_you" && job.needs) {
    const code = el("input", { type: "text", placeholder: "The code you were sent", autocomplete: "off" });
    parts.push(el("div", {}, el("p", {}, el("b", { textContent: job.needs.why })),
      job.needs.need === "code"
        ? el("p", {}, code, " ", el("button", { class: "primary", textContent: "Send the code", onclick: () => api("POST", `jobs/${job.id}/code`, { value: code.value }) }))
        : el("p", {}, el("button", { class: "primary", textContent: "Show me", onclick: () => api("POST", `jobs/${job.id}/show`) }), " ",
            el("button", { class: "plain", textContent: "Done", onclick: () => api("POST", `jobs/${job.id}/go_on`) }))));
  }
  card.body.replaceChildren(...parts.filter(Boolean));
  card.stamp = stamp;  // only what stands on the screen counts as drawn: a failed drawing is tried again
}

// The texts written for the person, on top of what was filled. Nothing waits for them; a change is one press.
function writtenPart(job) {
  const boxes = job.written.map(w => {
    const box = (w.options || []).length ? el("select", {}, ...w.options.map(o => el("option", { value: o, textContent: o })))
      : el("textarea", { rows: (w.text || "").length > 80 ? 6 : 1 });
    box.value = w.text || "";
    return [w, box];
  });
  return el("div", {}, el("h2", { textContent: "Worked out for you" }),
    ...boxes.map(([w, box]) => el("div", {}, el("p", {}, el("b", { textContent: w.label })), box,
      el("details", {}, el("summary", { textContent: "From these lines of your CV" }),
        ...(w.lines || []).map(line => el("p", { class: "note", textContent: line }))))),
    el("button", { class: "plain", textContent: "Use my changes", onclick: async () => {
      const answers = boxes.filter(([w, box]) => box.value.trim() && box.value !== w.text)
        .map(([w, box]) => ({ question: w.question, value: box.value.trim() }));
      if (!answers.length) return say("Change a text first.");
      await api("POST", `jobs/${job.id}/answers`, { answers }); say(""); dirty = false;
    } }));
}

let applying = 0, askAgain = () => {};
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && screen === "apply") askAgain(); });

async function applyScreen() {
  cards.clear();
  const links = el("textarea", { placeholder: "Paste job links, one per line" });
  const host = el("p", { class: "numbers" });
  links.addEventListener("input", () => {
    const hosts = links.value.split("\n").map(l => { try { return new URL(l.trim()).host; } catch { return ""; } }).filter(Boolean);
    host.textContent = hosts.length ? `Your details and your CV go to ${[...new Set(hosts)].join(", ")} while the form is filled. The application is never submitted. The portal can already receive the CV, and sometimes the answers, while the form is filled. This site may receive your details page by page.` : "";
  });
  const list = el("div");
  const start = async all => {
    const reply = await api("POST", "jobs", { links: all }); links.value = ""; host.textContent = ""; dirty = false;
    say(reply.jobs.filter(j => j.id === null).map(j => `${j.problem} (${j.link}) Use “Run again” on its card.`).join(" "));
  };
  main.append(el("section", {}, el("h1", { textContent: "Apply" }), links, host,
    el("button", { class: "primary", textContent: chosen ? `Fill these applications for ${chosen.name}` : "Fill these applications", onclick: async () => {
      const all = links.value.split("\n").map(l => l.trim()).filter(Boolean);
      if (!all.length) return say("Paste at least one job link.");
      say("");
      // Asked on a click of the person's own; without a yes the card alone says it.
      if (window.Notification && Notification.permission === "default") Notification.requestPermission();
      await start(all);  // nothing is asked between the link and the end
    } })), list);
  // Asked again every second whatever happens: a lost answer, an error, a card that could not be drawn. Only the
  // newest screen asks, so an answer that arrives for an older one changes nothing.
  const mine = ++applying;
  const live = () => screen === "apply" && mine === applying;
  async function poll() {
    if (!live()) return;
    clearTimeout(timer);
    try {
      const found = await api("GET", "jobs");
      if (!live()) return;
      answered();
      for (const job of found) {
        try {
            let card = cards.get(job.id);
            if (!card) {
              card = { body: el("div"), img: el("img", { alt: "The page as it is now", hidden: true }), shown: "", form: el("div", { class: "filled-form" }) };
              list.prepend(el("div", { class: "card job" }, card.body, card.img));
              cards.set(job.id, card);
            }
            draw(job, card);
            if (job.state === "needs_you" && card.state !== "needs_you" && window.Notification && Notification.permission === "granted") {
              new Notification("A job application needs you for a moment", { body: job.host, tag: job.id });
            }
            card.state = job.state;
            const fresh = job.state + job.events.length;
            if (card.shown !== fresh) { card.shown = fresh; picture(job, card.img); }
        } catch (error) {
          console.warn("a card could not be drawn", error);
        }
      }
    } catch (error) {
      if (live()) missed(error);
      console.warn("the jobs could not be asked for", error);
    } finally {
      if (live()) { clearTimeout(timer); timer = setTimeout(poll, wait()); }
    }
  }
  askAgain = poll;
  await poll();
}

// ---- 4. results
async function resultsScreen() {
  const [results, portals] = await Promise.all([api("GET", "results"), api("GET", "portals")]);
  const table = (head, rows) => el("table", {}, el("tr", {}, ...head.map(h => el("th", { textContent: h }))),
    ...rows.map(r => el("tr", {}, ...r.map(v => el("td", { textContent: v ?? "" })))));
  const word = { ready: "filled", needs_person: "needed you", failed: "could not finish" };
  const four = (name, a) => a ? [name, a.runs, a.success_rate + "%", a.tokens.toLocaleString(), money(a.cost_usd), a.seconds + " s"] : null;
  const steps = async (run, into) => {
    const rows = await api("GET", "applications/" + run);
    into.replaceChildren(table(["Question", "Understood", "Filled", "Worked"],
      rows.map(s => [s.question, s.understood_by, s.filled_by || "left open", s.worked === 1 ? "yes" : s.worked === 0 ? "no" : ""])));
  };
  const side = (s, what) => !s ? "not yet" : what === "tokens" ? s.tokens.toLocaleString() : what === "cost" ? money(s.cost_usd)
    : what === "time" ? Math.round(s.seconds) + " s" : what === "answers" ? String(s.answers)
    : `${s.company || "?"}${s.state === "ready" ? ", filled" : ", not finished"}`;
  const pair = p => el("section", {}, el("h2", { textContent: `${p.portal}: first and second application` }),
    el("p", {}, el("b", { textContent: p.less_ai === null ? (p.second ? "No saving counted: one of the two is not finished." : "Apply to a second job on this site to see the saving.")
      : p.less_ai >= 0 ? `${p.less_ai}% less AI the second time` : `${-p.less_ai}% more AI the second time` })),
    table(["", "First", "Second"], [["Job", "who"], ["AI tokens", "tokens"], ["Cost", "cost"], ["Time", "time"], ["Questions you answered", "answers"]]
      .map(([label, what]) => [label, side(p.first, what), side(p.second, what)])));
  main.append(el("h1", { textContent: "Results" }),
    ...results.pairs.map(pair),
    el("section", {}, el("h2", { textContent: "Averages per run" }),
      table(["", "Runs", "Success", "Tokens", "Cost", "Time"],
        [four("This agent", results.agent), four("AI on every step", results.baseline)].filter(Boolean))),
    el("section", {}, el("h2", { textContent: "Every run" }),
      table(["Site", "Company", "Visit", "Result", "Tokens", "Cost", "Time", "Saved"],
        results.runs.map(r => [r.portal, r.company, r.visit, r.state === "open" ? `waiting for ${r.waiting_for} answer${r.waiting_for === 1 ? "" : "s"}` : word[r.result] || r.result, r.tokens, money(r.cost_usd), Math.round(r.seconds) + " s", r.saving !== null ? r.saving + "%" : r.compared_with ? "not finished: no saving counted" : ""]))),
    ...portals.map(p => el("section", {}, el("h2", { textContent: `How we applied here: ${p.name}` }),
      el("p", { textContent: `Recognised by ${p.recognised_by}. To reach the form: ${p.form_reached}.` }),
      ...p.applications.map(a => { const into = el("div"); return el("div", {},
        el("button", { class: "plain", textContent: `${a.company || "?"} · ${a.started.slice(0, 16).replace("T", " ")} · ${a.tokens} tokens`, onclick: () => steps(a.run_id, into) }), into); }))));
}

// ---- who
const APART = "This keeps people apart in this app. It does not protect them from each other: whoever uses this "
  + "Windows user can open every folder. For real privacy, use a Windows user each. One AI account pays for everyone.";

async function start(id) {
  person = id; sessionStorage.setItem("person", id);
  document.querySelector("nav").hidden = false;
  const state = await api("GET", "state");
  await show(state.next);
}

async function peopleScreen() {
  const found = await api("GET", "people");
  if (found.chosen) return start(found.chosen);
  document.querySelector("nav").hidden = true;
  paint(null);
  const name = el("input", { type: "text", maxLength: 80, placeholder: "Name" });
  const post = async (path, body) => start((await api("POST", path, body)).person);
  const label = p => {
    const named = found.people.filter(other => other.name === p.name);
    const sameDay = named.filter(other => other.added === p.added);
    if (named.length < 2) return p.name;
    return `${p.name} (added ${p.added}${sameDay.length > 1 ? `, number ${sameDay.indexOf(p) + 1}` : ""})`;
  };
  const who = found.move_needed
    ? [el("p", { textContent: "hireloop can now hold several people. I will move your data to the first person: close every other hireloop window and copy the folder first. Nothing is moved before you say yes." }),
       el("p", {}, name), el("button", { class: "primary", textContent: "Yes, move my data", onclick: () => post("people/move", { name: name.value, confirm: "move" }) })]
    : [...found.people.map(p => el("p", {}, el("button", { class: "plain", textContent: label(p),
         onclick: () => post("people/choose", { id: p.id }) }))),
       el("p", {}, name), el("button", { class: "primary", textContent: "Add a person", onclick: () => post("people", { name: name.value }) })];
  main.replaceChildren(el("section", {}, el("h1", { textContent: "Who is applying?" }), ...who,
    found.left_behind ? el("p", { textContent: "An older hireloop window saved a profile after your data was moved. It is not used and nothing was deleted." }) : null,
    el("p", { textContent: APART })));
}

const screens = { cv: cvScreen, profile: () => profileScreen(), apply: applyScreen, results: resultsScreen };
for (const b of document.querySelectorAll("nav button")) b.addEventListener("click", () => show(b.dataset.screen));
peopleScreen();
