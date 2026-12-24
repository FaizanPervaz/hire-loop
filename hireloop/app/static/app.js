"use strict";
// Page text from job sites is only ever set as text, never as HTML.
const token = location.hash.slice(1) || sessionStorage.getItem("token") || "";
if (location.hash.length > 1) { sessionStorage.setItem("token", token); history.replaceState(null, "", "/"); }
const main = document.getElementById("main");
let person = sessionStorage.getItem("person") || "";
let screen = "cv", timer = null;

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

async function api(method, path, body, raw) {
  const headers = { "X-Token": token, "X-Person": person };
  if (body && !raw) headers["Content-Type"] = "application/json";
  const reply = await fetch("/api/" + path, { method, headers, body: body ? (raw ? body : JSON.stringify(body)) : undefined });
  const data = await reply.json();
  if (!reply.ok) { say(data.error); throw new Error(data.error); }
  return data;
}

async function show(name) {
  screen = name; clearTimeout(timer); say("");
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
    const cv = await api("GET", "cv");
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
function control(entry, value) {
  const c = entry.control;
  if (entry.path === "skills") {
    const lines = (value || []).map(s => typeof s === "string" ? s : s.years === null || s.years === undefined ? s.name : `${s.name}: ${s.years}`);
    const box = el("textarea", { value: lines.join("\n"), placeholder: "One per line, e.g. Python: 5" });
    return [box, () => box.value.split("\n").map(l => l.trim()).filter(Boolean).map(l => {
      const at = l.lastIndexOf(":"); const years = at < 0 ? NaN : parseInt(l.slice(at + 1), 10);
      return { name: (at < 0 ? l : l.slice(0, at)).trim(), years: Number.isNaN(years) ? null : years };
    })];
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
    const box = el("textarea", { value: (value || []).join("\n"), placeholder: c === "countries" ? "One per line, e.g. US" : "One per line" });
    return [box, () => { const all = box.value.split("\n").map(v => v.trim()).filter(Boolean); return all.length ? all : null; }];
  }
  if (c === "slider_range") {
    const range = v => el("input", { type: "range", min: 0, max: 500000, step: 5000, value: v });
    const low = range(value ? value.min : 0), high = range(value ? value.max : 0);
    const shown = el("span");
    const currency = el("select", {}, ...["USD", "EUR", "GBP", "CAD", "PKR", "INR", "AUD"].map(v => el("option", { value: v, textContent: v })));
    const period = el("select", {}, el("option", { value: "year", textContent: "per year" }), el("option", { value: "month", textContent: "per month" }));
    if (value) { currency.value = value.currency; period.value = value.period; }
    const draw = () => { shown.textContent = Number(high.value) ? ` ${Number(low.value).toLocaleString()} to ${Number(high.value).toLocaleString()}` : " Not answered"; };
    low.addEventListener("input", draw); high.addEventListener("input", draw); draw();
    return [el("div", {}, el("div", {}, "From ", low), el("div", {}, "To ", high, shown), currency, " ", period),
      () => Number(high.value) ? { min: Math.min(+low.value, +high.value), max: Math.max(+low.value, +high.value), currency: currency.value, period: period.value } : null];
  }
  const box = c === "long_text" ? el("textarea", { value: value || "" })
    : el("input", { type: c === "number" ? "number" : "text", value: value ?? "" });
  return [box, () => box.value.trim() || null];
}

async function profileScreen(countries) {
  const [entries, profile, state] = await Promise.all([api("GET", "fields"), api("GET", "profile"), api("GET", "state")]);
  const values = profile.values;
  countries = countries || [...new Set(["US", ...Object.keys(values).filter(p => p.startsWith("work_status.")).map(p => p.split(".")[1])])];
  const inputs = [];
  const declined = values["facts.decline_voluntary"] !== false;  // "No" shows each voluntary question after saving
  const all = entries.flatMap(e => e.path.includes("{country}")
    ? countries.map(c => ({ ...e, path: e.path.replace("{country}", c), label: `${e.label} (${c})` })) : [e])
    .filter(e => e.path !== "facts.resume" && !(e.group === "voluntary" && e.path !== "facts.decline_voluntary" && declined));
  const rows = {};
  const strays = entry => {  // words from web addresses that were once taken for a company's name
    if (!/^facts\.(prior_employers|interviewed_companies|relative_companies)$/.test(entry.path)) return null;
    const found = (values[entry.path] || []).filter(v => ["j", "job", "jobs", "apply", "careers"].includes(v.trim().toLowerCase()));
    return found.length ? found : null;
  };
  const row = entry => {
    const [node, read] = control(entry, values[entry.path]);
    inputs.push([entry.path, read, values[entry.path] ?? null]);
    const from = profile.origin[entry.path];
    return rows[entry.path] = el("div", { class: "row" }, el("div", { textContent: entry.label }), el("div", {}, node),
      strays(entry) ? el("div", { class: "note", textContent: `Please remove: ${strays(entry).join(", ")}. These are parts of web addresses, not companies; an earlier version may have added them.` }) : null,
      from && from.from === "cv" ? el("div", { class: "note", textContent: `From your CV: “${from.quote}”` }) : null,
      entry.help ? el("div", { class: "note", textContent: entry.help }) : null);
  };
  const cv = (await api("GET", "cv"));
  for (const item of cv.found || []) if (!(item.path in values)) { values[item.path] = item.value; profile.origin[item.path] = { from: "cv", quote: item.quote }; }
  const answered = e => e.path in values;
  all.forEach((e, i) => { if (e.path.endsWith("_complete") && i) e.label = `${all[i - 1].label}: that list is complete`; });
  const block = (title, list) => list.length ? el("section", {}, el("h2", { textContent: title }), ...list.map(row)) : null;
  const sections = [...new Set(all.map(e => e.section))];
  const needed = ["You", "Right to work", "Standing answers", "Agreements", "Voluntary questions"];
  const add = el("input", { type: "text", placeholder: "Another country, e.g. Pakistan or PK" });
  const found = all.filter(answered);
  const open = sections.filter(s => needed.includes(s)).map(s => block(s, all.filter(e => e.section === s && !answered(e))));
  const optional = sections.filter(s => !needed.includes(s)).map(s => block(s, all.filter(e => e.section === s && !answered(e))));
  const parts = [el("h1", { textContent: "Your details" }),
    el("p", { textContent: "Check what we have, then answer what is missing. Anything left as “Not answered” is never sent as “no”." }),
    found.length ? el("h2", { textContent: `What we have (${found.length})` }) : null,
    ...sections.map(s => block(s, found.filter(e => e.section === s))),
    el("h2", { textContent: "What application forms often ask" }), ...open,
    el("details", {}, el("summary", { textContent: "More you can add (optional)" }), ...optional.filter(Boolean))];
  main.append(...parts.filter(Boolean),
    el("p", {}, add, " ", el("button", { class: "plain", textContent: "Add right to work for this country", onclick: async () => {
      const { code } = await api("GET", "country?name=" + encodeURIComponent(add.value));
      if (!code) return say("That is not a country we know. Write its name in English, or its two letters.");
      if (countries.includes(code)) return say("That country is already on the screen.");
      say("");
      countries.push(code);
      // Added in place: building the screen again would lose what is typed and not yet saved.
      const added = entries.filter(e => e.path.includes("{country}"))
        .map(e => ({ ...e, path: e.path.replace("{country}", code), label: `${e.label} (${code})` }));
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
      await show("apply");
      say(`Saved. ${saved.missing.length} details are not answered; a form that needs one will ask you.`);
    } }),
    el("p", {}, el("button", { class: "plain", textContent: "Delete everything saved on this PC", onclick: async () => {
      if (!confirm("Delete your details, CV, answers, learned sites and history? Other people's stay.")) return;
      await api("DELETE", "everything", { confirm: "delete" });
      sessionStorage.removeItem("person");
      main.replaceChildren(el("h1", { textContent: "Deleted" }), el("p", { textContent: "Close this window and start hireloop again." }));
    } })));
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
  card.stamp = stamp;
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
  const parts = [
    el("h2", { textContent: job.company ? `${job.company} (${job.host})` : job.host || job.link }),
    job.site ? el("span", { class: "badge", textContent: job.site === "known_here" ? "Known on this PC: not a first run" : job.site === "known" ? "Known site: reusing" : "First time on this site: learning" }) : null,
    el("p", {}, el("b", { textContent: job.now })),
    el("p", { class: "numbers", textContent: `${job.rounds > 1 ? job.rounds + " rounds · " : ""}${job.tokens.toLocaleString()} tokens${job.tokens_known ? "" : " at least"} · ${money(job.cost_usd)} · ${job.ai_calls} AI calls · ${Math.round(job.seconds)} s` }),
    job.saving ? el("p", { textContent: job.saving.percent >= 0 ? `${job.saving.percent}% fewer tokens than the first time (${job.saving.first_tokens.toLocaleString()}).` : `${-job.saving.percent}% more tokens than the first time (${job.saving.first_tokens.toLocaleString()}).` })
      : done && job.first_unfinished ? el("p", { textContent: "The first application on this site was not finished, so no saving is counted." }) : null,
    job.filled.length ? el("details", { open: done }, el("summary", { textContent: `Filled: ${job.filled.length}` }),
      el("table", {}, ...job.filled.map(f => el("tr", {}, el("td", { textContent: f.label }), el("td", { textContent: f.value === "True" ? "Ticked" : f.value }),
        el("td", { textContent: f.check ? "please check: the AI read this question" : "" }))))) : null,
    done && job.other_site ? el("div", {}, el("p", { textContent: `The form is on ${job.other_site}, not the site of your link. Your details and your CV would go there. Go on?` }),
      el("button", { class: "primary", textContent: "Yes, go on", onclick: () => api("POST", `jobs/${job.id}/allow`) })) : null,
    ...(done ? job.notes : []).map(note => el("p", {}, el("b", { textContent: note }))),
    done && job.more_pages ? el("p", { textContent: "This form has several pages; there may be more questions after these." }) : null,
    done && open.length ? el("div", {}, el("h2", { textContent: "Still needed from you" }), ...open,
      q_link(job),
      el("button", { class: "primary", textContent: "Answer and carry on", onclick: async () => {
        const answers = inputs.map(([question, read]) => ({ question, value: read() })).filter(a => a.value);
        if (!answers.length) return say("Answer at least one question first.");
        await api("POST", `jobs/${job.id}/answers`, { answers }); say("");
      } })) : null,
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
}

async function applyScreen() {
  cards.clear();
  const links = el("textarea", { placeholder: "Paste job links, one per line" });
  const host = el("p", { class: "numbers" });
  links.addEventListener("input", () => {
    const hosts = links.value.split("\n").map(l => { try { return new URL(l.trim()).host; } catch { return ""; } }).filter(Boolean);
    host.textContent = hosts.length ? `Your details and your CV go to ${[...new Set(hosts)].join(", ")} while the form is filled. The application is never submitted. The portal can already receive the CV, and sometimes the answers, while the form is filled. This site may receive your details page by page.` : "";
  });
  const list = el("div");
  const before = el("div");
  const start = async all => {
    const reply = await api("POST", "jobs", { links: all }); links.value = ""; host.textContent = ""; before.replaceChildren();
    say(reply.jobs.filter(j => j.id === null).map(j => `${j.problem} (${j.link}) Use “Run again” on its card.`).join(" "));
  };
  // A site seen before: what it required that your details do not answer is asked once, before filling.
  const askFirst = (all, fields) => {
    const inputs = fields.map(entry => { const [node, read] = control(entry, undefined); return { entry, node, read }; });
    before.replaceChildren(el("h2", { textContent: "Asked here before, and not in your details yet" }),
      el("p", { textContent: "Answer what you can. It is saved to your details. Other questions may still come at the end." }),
      ...inputs.map(i => el("div", { class: "row" }, el("div", { textContent: i.entry.label }), el("div", {}, i.node))),
      el("button", { class: "primary", textContent: "Save and fill", onclick: async () => {
        const changes = {};
        for (const { entry, read } of inputs) { const value = read(); if (value !== null && !(Array.isArray(value) && !value.length)) changes[entry.path] = value; }
        if (Object.keys(changes).length) await api("PUT", "profile", { changes });
        await start(all);
      } }), " ",
      el("button", { class: "plain", textContent: "Fill without these", onclick: () => start(all) }));
  };
  main.append(el("section", {}, el("h1", { textContent: "Apply" }), links, host,
    el("button", { class: "primary", textContent: "Fill these applications", onclick: async () => {
      const all = links.value.split("\n").map(l => l.trim()).filter(Boolean);
      if (!all.length) return say("Paste at least one job link.");
      say("");
      // Asked on a click of the person's own; without a yes the card alone says it.
      if (window.Notification && Notification.permission === "default") Notification.requestPermission();
      const { fields } = await api("POST", "ahead", { links: all });
      if (fields.length) askFirst(all, fields); else await start(all);
    } }), before), list);
  async function poll() {
    if (screen !== "apply") return;
    for (const job of await api("GET", "jobs")) {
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
    }
    timer = setTimeout(poll, 1000);
  }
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
