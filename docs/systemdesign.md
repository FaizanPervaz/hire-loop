# System design

## Overview

hire-loop fills job applications on company websites. AI agents that do this today ask a model what to do on every page of every run, so the same work is paid for again and again. hire-loop asks the AI about something once, saves what it learned, and uses that at other companies without AI.

The central choice: it saves **what a question means**, not what was clicked and not what was answered. "Are you authorized to work in the US?" and "Do you have the legal right to work in the United States?" share one saved meaning. The answer is worked out fresh from the applicant's own profile each time, so nothing personal is in the saved knowledge and it can serve any applicant.

```
 job link
    |
    v
 open in our own browser --> read the visible fields
    |
    v
 what does each question mean?      cheapest first, stop at the first safe match
    1. standard field   (free)
    2. saved wording    (free)      <-- knowledge from earlier runs
    3. written rule     (free)
    4. AI, one call for all the rest --> saved for next time
    |
    v
 guard: is there a reason NOT to use this meaning?   refused = unknown
        work status read only by the AI (visa, sponsorship, ...) = unknown
    |
    v
 answer from the profile            no fact = an open question for the person, never a guess
    |
    v
 fill --> read back from the page   different = repair that step only
    |
    v
 new fields or next page? repeat    otherwise stop at Submit, never press it
```

Five rules hold everywhere:

1. **Unknown is a valid result.** Nothing is guessed. What the agent may not answer becomes an open question for the person (section 12). An AI reading alone is never enough for a question about work status (section 3).
2. **Same input, same path.** A run uses one fixed version of the saved knowledge. Trying alternatives happens only in training, on a local copy of a form (section 11).
3. **Submit is never pressed**, and no setting turns that off (section 9).
4. **The AI chooses from fixed lists.** It cannot supply an address, a script or a click (section 8).
5. **Every step and every AI call is logged as it happens**, with its tokens and list price (section 6). An agent that uses AI on every step runs under the same conditions, for comparison.

This document describes the design the code is built to. It is not a list of results: measurements and their limits are in `report.md`, and how each is obtained is in `experiments.md`. Behaviour, success and the command line are in `spec.md`.

Field names in the JSON examples are exact; the selectors and values in them are illustrations, not measured from a site.

## 1. Package layout

```
hireloop/
  types.py      Field, Locator, Option, Meaning, Job, Answer, Question, IN_BROWSER (no logic)
  text.py       decode and normalise() page wording
  browser.py    start our own Chromium with a fresh profile; open a URL
  controls.py   fill and read back each control type; the Submit guard
  reader.py     page -> list[Field]; page state (errors, submit, captcha, account wall)
  skills.py     skill questions: exact names from the profile's list
  meanings.py   fixed meaning list, normalise(), rules, do-not-reuse guard
  profile.py    load a profile; answer(meaning, job) -> Answer or MissingFact
  ai.py         ask(): the only place that calls a model
  runlog.py     RunLog writer, path hash, token totals
  cache.py      load, look up, save a new version, roll back
  posting.py    company and places from schema.org JobPosting data
  cookies.py    decline or close a cookie banner, known by its id, class, role or by being fixed to the window and speaking of cookies,, never accept
  restricted.py a site that says it restricted us: stop, say so, no retry
  limits.py     a Yes to a question with a figure, a place or a condition, only when proven
  places.py     whether two texts name the same place or the same address
  countries.py  the countries and their names
  prepared.py   answers given beforehand, for the counted runs only
  netguard.py   with HIRELOOP_NO_OUTSIDE set, nothing leaves this PC; the tests set it
  ai_ban.py     a page that asks applicants not to use AI or automation: stop before filling
  agent.py      the learning agent (first run and repeat are the same code)
  person.py     ask the person in the terminal; the private answers file
  summary.py    the closing list, from the run's own steps
  repair.py     fix one broken step
  scoring.py    choose the method per step from raw logs
  baseline.py   the AI-on-every-step agent
  success.py    evaluate(): one definition for both agents
  report.py     totals, from raw logs only
  cli.py, __main__.py
profiles/test.json    fictional applicant
cache/                learned data, no applicant data
runs/<run_id>.jsonl   raw logs, one per run; runs/<run_id>/*.png screenshots
evidence/failures/    failure log
tests/
```

Import rules:
- `types` and `text` import nothing of ours. Any module may import `text`. `controls`, `reader`, `meanings`, `profile`, `ai`, `runlog`, `cache` and `success` may import `types`; `ai` may also import `runlog`. None of them imports another otherwise.
- Only `agent`, `baseline`, `repair` and `cli` combine modules.
- `cache` never imports `profile` or `Answer`.
- `person` may import `types`, `text` and `meanings`; `summary` may import `types`, `meanings` and `cache.AI_UNTRUSTED`. `agent` never imports `person`: `cli` hands it in. `baseline` uses neither.
- `baseline` uses the same `browser`, `controls`, `reader`, `profile`, `ai`, `runlog` and `success` as `agent`, and never `cache`, `repair`, `scoring` or the rules in `meanings`.
- `cli` imports a subcommand's module only when that subcommand runs and calls its `command(args) -> int`, which returns the exit code: `run` in `agent`, the others in the module of the same name.

## 2. Field: what the reader produces

A Field describes a question on the page. It never holds what is typed in it.

```json
{
  "key": "are you legally authorized to work in the united states",
  "label": "Are you legally authorized to work in the United States?*",
  "help": "",
  "section": "Application questions",
  "context": null,
  "control": "combobox",
  "required": true,
  "options": [{"label": "Yes", "dom_id": "1"}, {"label": "No", "dom_id": "0"}],
  "options_complete": true,
  "locators": [
    {"by": "id", "value": "question_123"},
    {"by": "label", "value": "Are you legally authorized to work in the United States?"},
    {"by": "role", "value": "combobox", "name": "Are you legally authorized to work in the United States?"}
  ],
  "frame": ["iframe#grnhse_iframe"],
  "page": {"index": 0, "id": "application"},
  "accept": null,
  "max_length": null,
  "occurrence": 0
}
```

- `control`: `text`, `textarea`, `select` (native), `combobox` (custom dropdown), `multiselect`, `radio`, `checkbox` (single), `checkbox_group`, `typeahead` (options come from typing), `date`, `file`, `unsupported`.
- `locators`: tried in order; `by` is `id`, `name`, `test_id`, `label`, `role` or `css`. A locator must match exactly one visible element. `test_id` includes Workday's `data-automation-id`.
- `frame`: CSS path of iframes from the main page inwards; `[]` is the main page.
- `options_complete` is false when the list could not be read in full (`typeahead`).
- `context`: set when the label refers to another question ("if yes, please explain", "the locations you selected"); it holds that question's `key`. Otherwise null.
- `occurrence`: 0 for the first field with this key on the page, 1 for the next.
- Radio buttons and grouped checkboxes are one Field with options, not one per button.
- Hidden elements are never returned, so trap fields are never filled.

`key` = `text.normalise(label, company)`: decode HTML entities, Unicode NFKC, lowercase, replace the company name with `{company}`, drop required markers and punctuation, collapse spaces.

## 3. Meaning

```json
{"meaning": "needs_sponsorship", "country": "JOB", "when": "now_or_future", "polarity": "positive", "employer": "this"}
```

| Part | Values |
|---|---|
| `meaning` | one name from the list below, or `unknown` |
| `country` | ISO 3166 two-letter code; `JOB` (the job's country, also used when a legal question names none); `SELECTED` (chosen in the `context` question); null when it does not apply |
| `when` | `now`, `future`, `now_or_future`, `past`, null |
| `polarity` | `positive`: "yes" affirms the meaning. `negative`: "yes" denies it. null when not yes/no |
| `employer` | `this` (the company applied to), `other`, `any`, null |

Two questions are the same only if all five parts are equal.

### Fixed list

The kind decides what happens when the profile has no fact (`spec.md` §3).

| Kind | Meanings |
|---|---|
| contact | `first_name` `last_name` `full_name` `preferred_name` `email` `phone` `phone_country` `address` `city` `state` `postal_code` `current_location` `country_of_residence` `linkedin` `github` `website` `other_links` `contact_preference` |
| document | `resume` `cover_letter` |
| work | `current_company` `current_title` `years_experience` `languages` `skills` `education` |
| logistics | `start_date` `notice_period` `salary_expectation` `willing_to_relocate` `willing_onsite` `work_location` `preferred_office` `how_heard` `referral` `prior_employment` `prior_interview` `product_user` `additional_info` |
| legal | `work_authorized` `needs_sponsorship` `authorized_without_sponsorship` `authorized_countries` `visa_type` `visa_expiry` `sponsorship_type` `legal_name` `at_least_18` `noncompete` `government_official` `government_official_relative` `government_employment` `conflict_of_interest` `export_control` `sanctioned_country` `citizenship` `permanent_residency` `criminal_record` |
| consent | `privacy_ack` `truth_certification` `arbitration_agreement` `ai_policy_ack` `role_terms_ack` `marketing_opt_in` `talent_pool_opt_in` `message_opt_in` |
| demographic | `gender` `pronouns` `race_ethnicity` `veteran_status` `disability_status` `accommodation` |
| essay | `why_company` `why_role` `experience_story` |
| open | `custom` (understood, but particular to this company) |

- `legal_name` asks whether a different legal name exists. A label such as "legal first name" is `first_name`, kind contact.
- `authorized_without_sponsorship` is one question that combines authorization and sponsorship. It is never treated as `work_authorized`.
- Adding a meaning is a code change to this table and `meanings.py`, never something the AI does.

### Do-not-reuse guard

The guard checks every proposed meaning, whether it came from the cache, a rule or the AI. It refuses, giving `unknown`, when:
- the meaning is not on the list, the label is empty, or `polarity` is something other than `positive`, `negative` or null;
- the label lacks the words that a legal meaning requires (each legal meaning has its own list; help text does not count);
- the text mentions sponsorship or a visa, or says "any employer", and the meaning is `work_authorized`;
- the text mentions no sponsorship or visa and the meaning is `needs_sponsorship`, or neither that nor "any employer" and the meaning is `authorized_without_sponsorship`;
- the text asks about authorization and sponsorship together and the meaning is `needs_sponsorship`;
- the record's country code is not named in the text, or the text names another country, several countries, or a country the record lacks;
- a country-bound question names a region or a country without a known code, or refers to a selection and the record is not `SELECTED` (or the reverse), or the record is `SELECTED` without a `context`;
- a work-status record's `when` differs from the time the text asks about (no time words: sponsorship is `now_or_future`, authorization is `now`);
- the text has one negation (not, no, unable, ineligible, lack and the like; "without sponsorship" for `needs_sponsorship`) and the polarity is `positive`, or none and it is `negative`;
- the text has two negations, or a word that leaves the direction open (without, unless, except, denied, refused, revoked, barred, prohibited), and the record has a polarity;
- a work-status record, or a legal record for a yes/no question, lacks `polarity`;
- two meanings fit.

Known bound: a city is not read as a country, so a `JOB` proposal for a question that names only a city passes the guard. The rules do not propose one.

### Rules

The plain rules answer without an AI call. Each one matches a whole normalised label, so a label that carries a second question, another consent or a condition matches no rule and goes to the AI or stops. "But not limited to" reverses nothing and is not read as a negation. A link in brackets is not part of the question.

A box is ticked without a person only when the whole of its text is understood. `meanings.consent_understood` reads the label, the help text and every option that says more than yes or no, and all of it must be made of known clauses: a plain privacy notice (read, acknowledge or agree to the processing of data for this application) or a plain truth statement (what was given is true and complete). Anything left over, or no text, means no. A second net refuses words such as arbitration, waiver, background or drug check, non-disclosure, marketing, messages, sharing, future opportunities, AI or recording. Rules, AI readings and saved meanings all pass this one check, and a single box takes no meaning other than a consent. A box that fails it is left to a person, or blank when optional. A box about an application page's or site's terms is its own kind: it is ticked on the standing yes to such terms only when it says nothing but that, so a box that also names a privacy notice, a job's or offer's terms, arbitration, messages or a check is left, and a yes to privacy or truth never reaches a box that speaks of terms.

**Salary.** Nothing is ever converted between currencies. The person has a line for where they live, one for jobs abroad (no currency preset) and one more; `salary.py` holds the one currency list. A form that names a currency (code, sign, word; rupees and "Rs" are those of the job's country, else the person's own; a bare "$" the job country's dollar) gets the line in it; a number box with none stays empty and is named, a text box gets their amount with its currency. A number box of a form that names none takes only a line in the currency of the job's country, else it stays empty and is named; a text box gets the home line for a job where they live and the abroad line elsewhere, with its currency. A unit (lakhs, LPA, crores, thousands, k, millions) divides the amount only where it is plainly said to be the box's own, nothing speaks against it and a number people write comes out; any other trace of a unit leaves the box empty. With no job place known the app chooses nothing. Only a currency the form itself names decides, and only when one amount is in it; what the posting says elsewhere (money raised, a budget) decides nothing. A text box is otherwise given both amounts, each with what it is for, or the one there is; a number box then stays empty and is named. A text that does not fit a box is not written, never cut. Month and year are multiplied or divided by 12 within one currency and said so; hour, day or net is left. No period named: a yearly line goes in, a monthly one does not. The work-out call never answers a salary.

Choices that name what a person is ("British Citizen", "Visa Required", "Visa Holder") are answered only where the list offers both a citizen of the job's country and needing a visa: a citizen of it is the first; a person who said they need sponsorship there, and not that they may work, is the second. A visa already held is never claimed.

### Status questions: the AI alone is not enough

The guard checks that a question is on the right topic and that nothing contradicts the meaning. It cannot tell that the AI misread a question whose words fit: "Is your work authorization expired?" contains every word of an authorization question. So for questions about a person's status there is a stricter rule.

- It covers `work_authorized`, `needs_sponsorship`, `authorized_without_sponsorship`, `authorized_countries`, `visa_type`, `visa_expiry`, `sponsorship_type`, `citizenship`, `permanent_residency`, `export_control` and `sanctioned_country`.
- A standard field or a written rule may give such a meaning. **A meaning that comes only from the AI is not used**, even when the guard accepts it. The same holds when a rule knows the question but only the AI can say what its options mean.
- A required question then becomes an open question (section 12). An optional one is left blank.
- The AI's reading is never saved as a meaning. The question is saved as `unknown` (section 5), so the next run stops at once without paying for the AI again.
- The person sees the question, its options and the profile's own status facts, and picks the option. The AI's reading is not shown: people tend to accept a suggestion, and that would let the misreading through. The answer is for this application only; no meaning and no answer is saved from it. A saved status meaning with `learned_by: ai` is ignored.
- This is the default. It may be relaxed only if the AI makes no wrong reading on a separate set of at least 100 status questions that the builders have not seen.

## 4. Profile and answers

`profiles/test.json` is fictional. `answer()` is computed at run time and is never cached.

```json
{
  "schema": 1,
  "id": "test",
  "fictional": true,
  "facts": {"first_name": "Jordan", "email": "jordan.sample@example.com", "phone": "+1 415 555 0132", "at_least_18": true},
  "work_status": {"US": {"authorized": true, "needs_sponsorship_now": false, "needs_sponsorship_future": false}},
  "consents": {"privacy_ack": true, "marketing_opt_in": false},
  "answer_book": {"have you used {company}|jobs.example.com|acme": "No"}
}
```

- `skills` is a list of `{"name", "aliases", "years"}`. "Experience with X" and "years of X" are answered only when the whole question matches and X is a listed name or alias exactly; an unlisted X has no answer, never "no". `meanings.py` imports `skills.py` for these two meanings.
- `how_heard` is an ordered list of true answers: the first one offered word for word is used, else an exact "Other". `school` likewise falls back only to an exact "Other" or "Not listed".
- `answer_book` holds a person's own answers to `custom` and essay questions, keyed `<field key>|<host>|<company name>`, the name without its legal form (Inc, GmbH). It is used again only under exactly this key; one older key that still holds the legal form is found too, two of them answer nothing. It belongs to the applicant, so it lives with the profile and never in `cache/`.
- `Answer` is `{"canonical": "yes", "text": "Yes"}`. `canonical` is `yes`, `no`, `decline`, an ISO code, or the text itself; it is matched to an option through the option meanings in §5.
- `Job` is `{"url": "...", "site_type": "greenhouse", "company": "acme", "company_name": "Acme", "job_id": "123", "country": "US"}`. `country` is null when the page does not state exactly one; `JOB` then cannot be resolved.

**Work-status options.** Where the options of a status question add words to "yes" or "no", `meanings.work_status_option` picks only the one option that is wholly true: its first word is the answer, and what follows claims something the profile's status for that country confirms (no restriction, a need for sponsorship now or later, no need, authorized). Wording it does not understand, a missing status fact, or two true options give no pick, and the question stays open for the person.

### Yes only when proven

A yes or no from the profile passes `limits.judge()` last. It can only take a Yes back: it never says No.
- **Days on site, moving, age, years of experience, travel:** Yes only if every figure and place in the question is covered by something the person gave, and every other word is a plain one that asks for nothing more. Whatever is left over goes to the person, with their own limit beside it ("You said at most 2 days a week on site"). For on site and moving this holds with no day limit and no places too, since nothing of the person says from when: a date or a start is asked, and a name counts as a place only when it is the job's or one the person gave, stands right before "office" and its like, or follows "relocate to" (after a comma there only a country).
- **Everything else, permission to work included:** a number, a weekday or a month beside the question means the person is asked. For "do you need sponsorship" the names of visas and a time span are allowed.
- There is no list of risky wordings: a wording nobody thought of is left over, not let through.
- Such an answer is kept for this company, never for all.

### The lines of the CV

`cvlines.py` cuts the text of `cv.pdf` into lines and bullets on this PC and takes out name, e-mail, phone, street, links and anything like an address or number. One AI call per CV says of each line what it is about (job, project, skills, education, other) and whether it is a wish or a denial; a line it says nothing about proves nothing. The result is `cv.lines.json` beside the profile, tied to the file's sha256: a new CV is read again. It is deleted and moved with the person's data and is never written to a log or to `shared/`. It is made the first time it is needed, from the CV already there.

**Proof from the CV and from where the person lives.** For `has_skill` and `located_in` the reading also splits the question (`Meaning.detail`); `proof.py` decides with no AI. Neither reading is taken for a question with words about law, consent, the person, AI, pay or another question; words about the job itself (role, team, office, location, city) bar a skill question and not a place question. A place question that also asks something else (can, would, willing, travel, days and the like) is not answered, and neither is a Yes for the person's own city with another region written behind it. A skill is Yes when a part, in the question's own words and with its capitals, stands in a job, project or skills line of the CV that is no wish and no denial (as a line's first word only when the skills list holds it) ("strong": a job or project line; a name of up to three letters: from the skills list, as written); any other condition, a figure or a time is not proven. A place is Yes for the person's own city or named country, No when every named place has a country and none is theirs; a region, the same country's other city or a second condition is neither. A place spelled like the person's own city is never a No. Never a No from a gap in the CV. The log holds the numbers of the CV lines; the card reads their words from the person's folder. A known site's short call may only name these two kinds; the full reading then splits them, once. Every new question is read when it is met: nothing is held back to ask the person.

**Groups of countries** (`groups.py`). "Are you based in Europe?" is answered from where the person lives and a table that gives, for each group, who is surely in and who is disputed; everyone else is surely out. Disputed, or a group the table does not know, stays open. The EU and the EEA are exact lists.

**The job's country** for permission to work is the one the question names, else the posting's. With several countries the answer is given only when it is the same for each; with none, or one place not known, the box stays open and says the page does not name the country.

## 5. Cache

One snapshot file per version holds all four levels, so one number names everything the agent knew.

```
cache/CURRENT            the text "12"
cache/versions/12.json   never edited after it is written
```

```json
{
  "schema": 1,
  "version": 12,
  "parent": 11,
  "created": "2026-01-05T10:00:00.000Z",
  "created_by_run": "20260105T095800Z-greenhouse-acme-3f2a",
  "site_types": {
    "greenhouse": {
      "recognise": {"hosts": ["job-boards.greenhouse.io"], "markers": [{"by": "css", "value": "form#application-form"}]},
      "form_url": "https://boards.greenhouse.io/embed/job_app?for={company}&token={job_id}",
      "pages": [{"id": "application", "marker": {"by": "css", "value": "form#application-form"}, "next": null}],
      "submit": [{"by": "role", "value": "button", "name": "Submit application"}],
      "standard": {"first_name": {"meaning": "first_name", "country": null, "when": null, "polarity": null, "employer": null}},
      "ignore": [{"by": "css", "value": ".autofill-from-resume"}],
      "policy": {"fill:combobox": {"method": "type_then_pick", "reason": "20/20, lower bound 0.84"}}
    }
  },
  "companies": {
    "greenhouse/acme": {"name": "Acme", "hosts": ["careers.acme.example"], "form_url": null, "locators": {}, "policy": {}}
  },
  "jobs": {
    "greenhouse/acme/123": {"form_fingerprint": "sha256:9c1e", "field_keys": ["first name", "are you legally authorized to work in the united states"]}
  },
  "questions": {
    "are you legally authorized to work in the united states": [
      {
        "context": null,
        "options_fingerprint": null,
        "meaning": {"meaning": "work_authorized", "country": "US", "when": "now", "polarity": "positive", "employer": null},
        "options": {"yes": "yes", "no": "no"},
        "learned_by": "ai",
        "meanings_id": null
      }
    ]
  }
}
```

**Levels.** A lookup goes job, company, site type, question, and the first level that has the thing wins.

| Level | Key | Answers |
|---|---|---|
| job | `<site>/<company>/<job_id>` | has this form changed since last time? |
| company | `<site>/<company>` | where is the form; which locators or methods differ here? |
| site type | `<site>` | how to recognise, page through, fill and stop |
| question | Field `key` | what does this wording mean, at any company |

- `standard` maps a control's `name` or `id` to a meaning. `locators` at company level maps a Field `key` to a replacement locator list.
- A question entry matches when `context` is equal and `options_fingerprint` is null or equal. The fingerprint (sha256 of the sorted normalised option labels) is set when the label alone does not settle the meaning, for example "Work authorization".
- `options` maps every offered option's normalised label to its canonical answer. All offered options are saved together, never only the one picked: saving only the pick would reveal the applicant's answer.
- `learned_by`: `ai`. A person's answer or choice never enters the cache.
- A work authorization, sponsorship, visa, citizenship or export control meaning that only the AI gave is never answered and never saved as usable: a required question becomes an open question, and the entry is saved as `unknown`.
- `meanings_id`: null, except on an entry whose meaning is `unknown` (the AI found none, the guard refused it, or it is a status question only the AI could read). It then holds the version of the reading: a sha256 over `meanings.VERSION` (itself a sha256 of `meanings.py` read as text with `\n` line ends) the instructions of the full reading call, and `text.py` and `tiny.py` (the words the guard takes and the short call). Such an entry stops the same question being paid for on every run; once the list, rules, guard, its words or the instructions change, it is ignored, the question is read once more in that visit's call, the run log says `read again after update`, and the new reading is kept.
- `policy` and `next` name methods and locators that exist in `controls.py`. The cache holds no code.
- Methods for filling, by control: `set_value`; `select_option`; `type_then_pick`, `open_then_pick`; `check`; `set_file`.

**No place for a value.** Every object has a closed set of fields; an extra field is refused on save and on load. No field is meant for an answer, name, contact detail, essay, password, cookie or screenshot. The only page text stored is label and option wording, read before anything is filled. `form_url` and `hosts` keep no query beyond `{company}` and `{job_id}`. The marker test fills a form with unique marker data and finds none of it under `cache/`.

**Reading.** A run loads one version at the start and uses only that version to the end. A missing cache is an empty cache. Any failure to read or check the file (bad JSON, too deeply nested, an unknown `schema`, an extra field, a missing or wrongly typed one) refuses it: the run logs `cache_refused`, starts empty, and leaves the bad file in place.

**Saving.** Once, at the end of a run that reached `run_end`, whatever its outcome. A question entry is saved when the AI's meaning passed the guard, even if the field was left blank or its fill failed: readback proves the filling, not the meaning. Locators, methods and recipes are saved only when their step passed readback, and nothing is saved from a failed repair. Meanings found by a standard field or a rule are not saved, because they are free to find again. Under `cache/.lock` the writer loads `CURRENT`, applies its own entries on top, writes the next unused version number to a temporary file, renames it, then replaces `CURRENT`. Two runs at once therefore both keep their learning. A lock whose owner is gone is judged and removed by one process at a time (`.lock.take`, held through the system), so that two that saw it cannot take away a living one. If both learned different meanings for one key, neither is kept and the clash is logged. A lock that cannot be taken in 10 seconds means the run does not save, and says so. Nothing learned means no new version.

**Rollback** points `CURRENT` at an older version. No version file is deleted.

**Shared between people on one PC.** `shared/systems.json` is `{schema, version, systems, questions}`: no field for a company, a job, a run, a time or a person, and `shared.publish` is its only writer. It is built field by field, never copied from a cache. It takes only what the AI read, and no legal or consent meaning. New data passes the reader's own check before it replaces the file; a file that cannot be read is put aside as `systems.json.bad`.

- `systems`: only Greenhouse, Lever, Ashby and Workday, by name. Page marks (assets from the system's own domain or a short fixed list of hosts under it, so no host named after a company; field name patterns, form ids, no words of an address) and standard contact and document fields. A site known by its own address is never shared, and no locator, address or policy is.
- `questions`: only from those four systems, only a meaning of the fixed list other than `custom` and `unknown`, keyed with `{company}` in place of the name, and only when the job names a company; anything that still holds the name, the name without its legal form or the link's piece of it is withheld, marks and field ids too. Moving one person's data shares systems and no question. Options only from a list that stood on the page.
- A wording that holds a value of the person is withheld. Free are yes and no, fixed choices, countries, names of services such as LinkedIn, state, numbers of up to 4 digits, skills, languages, job title, degree and field of study; every other value blocks, a new field too. A name of up to four letters blocks only written with a capital inside a sentence; a company of two letters blocks wherever it is written so.
- A run reads the person's own cache first and this file second. Jobs, companies, recipes, structures and questions of a portal stay with the person. A system known only from here is logged with `known_from` and is never counted as a first run or a repeat.
- The guard that keeps a person's words out of the person's own cache holds for invented people too.

## 6. Run log

`runs/<run_id>.jsonl`: one JSON object per line, flushed as it happens, never edited. `run_id` is `<UTC start>-<site or "unknown">-<company or "unknown">-<4 hex>`.

Every line has `ts` (UTC, milliseconds), `run_id`, `seq` (from 0, no gaps) and `event`: `run_start`, `step`, `ai_call`, `human_help`, `error`, `cache_refused`, `cache_saved`, `run_end`.

```json
{"ts": "2026-01-05T09:58:00.120Z", "run_id": "20260105T095800Z-greenhouse-acme-3f2a", "seq": 0, "event": "run_start", "agent": "learn", "url": "https://job-boards.greenhouse.io/acme/jobs/123", "job": {"url": "https://job-boards.greenhouse.io/acme/jobs/123", "site_type": "greenhouse", "company": "acme", "company_name": "Acme", "job_id": "123", "country": "US"}, "cache_version": 12, "site_known": true, "profile_id": "test", "profile_sha256": "sha256:77aa", "git_sha": "13ea205", "model": "claude-opus-5-6", "host": "container"}
{"ts": "2026-01-05T09:58:04.310Z", "run_id": "20260105T095800Z-greenhouse-acme-3f2a", "seq": 9, "event": "step", "kind": "understand", "page": 0, "target": "are you legally authorized to work in the united states", "method": "cache", "level": "question", "detail": {"meaning": "work_authorized", "country": "US", "when": "now", "polarity": "positive", "employer": null}, "ok": true, "ms": 1}
{"ts": "2026-01-05T09:58:04.900Z", "run_id": "20260105T095800Z-greenhouse-acme-3f2a", "seq": 10, "event": "step", "kind": "fill", "page": 0, "target": "are you legally authorized to work in the united states", "method": "type_then_pick", "level": "site_type", "detail": {"locator": "label", "expected": "Yes", "actual": "Yes"}, "ok": true, "ms": 410}
{"ts": "2026-01-05T09:58:09.050Z", "run_id": "20260105T095800Z-greenhouse-acme-3f2a", "seq": 31, "event": "ai_call", "call_id": "c1", "purpose": "understand", "attempt": 1, "route": "cli", "model": "claude-opus-5-6", "input_tokens": 2, "cache_read_tokens": 0, "cache_write_tokens": 989, "output_tokens": 435, "tokens_known": true, "list_cost_usd": 0.01662, "latency_ms": 3846, "ok": true, "error": null, "system": "You map form questions to meanings.", "prompt": "full text sent", "reply": "full text received"}
{"ts": "2026-01-05T09:58:21.700Z", "run_id": "20260105T095800Z-greenhouse-acme-3f2a", "seq": 58, "event": "run_end", "outcome": "ready", "reason": null, "success": {"ok": true, "required_filled": true, "readback_equal": true, "no_visible_errors": true, "submit_reached": true, "submit_not_pressed": true}, "ai_calls": 1, "input_tokens": 2, "cache_read_tokens": 0, "cache_write_tokens": 989, "output_tokens": 435, "total_tokens": 1426, "tokens_known": true, "list_cost_usd": 0.01662, "duration_ms": 21580, "human_help": 0, "path_hash": "sha256:51d0"}
```

- `agent`: `train` for a training run on a local form; `learn` or `baseline`; `experiment` for an experiment's calls and `hand` for a hand trial. `report` averages only `learn` and `baseline`, counts the others on their own lines, and names a log it cannot read.
- An `ai_call` made with the CLI's default setup has `setup: "default"`.
- On a failed `ai_call`, `error` is `{"kind": "rate_limited", "message": "rate limited or overloaded"}`: an `AIError.kind` and a fixed text. `route` is `cli`, `api`, or `unknown` when `HIRELOOP_AI_ROUTE` names neither.
- `run_end` has `wrong_answers`: the count against the expected answers for that job, or null when not checked.
- An `ai_call` line has `env_dropped`, the names (never the values) of variables removed from the CLI's environment, when any were.
- Step `kind`: `open`, `recognise`, `read`, `understand`, `answer`, `fill`, `next_page`, `rescan`, `repair`, `stop`. A `fill` step always includes its readback.
- Step `method` for `understand`: `standard`, `cache`, `rule`, `ai`, `person`. For `answer`: `profile`, `answer_book`, `ai`, `person`, `skip`. For `fill`: a method from §5. Other kinds: `cache`, `rule`, `ai`, `person`.
- `level`: the cache level that supplied it, or null.
- `total_tokens` is the sum of all four token types. A call that dies before reporting usage has null tokens and `tokens_known: false`; totals containing one are shown as "at least".
- `list_cost_usd` is the list-price equivalent, not money billed.
- A run without a `run_end` line crashed. It counts as a failure and stays in the report, and its token totals are shown as "at least".
- A person's reply is an `answer` step with method `person`, then a `fill` step like any other. Its `detail` has `why` and `in_browser`. The `detail` of every `answer` and `fill` step has `required` and `occurrence`, so that two fields with the same wording are never mixed up. Each time the person is asked, one `human_help` line has `reason: "questions"`, the number asked and answered, and `waited_ms`. `run_end` has `open_questions`, a list of `{label, why}` still open, and `human_wait_ms`; seconds per run are `duration_ms` less `human_wait_ms`.
- Logs and screenshots contain the applicant's answers, those given by the person included. Credentials are never logged.

## 7. Path hash

sha256 of the compact JSON list, in run order, of `[kind, page, target, method, level]` for every `step` line.

```json
[["recognise", 0, "greenhouse", "cache", "site_type"], ["understand", 0, "first name", "standard", "site_type"], ["fill", 0, "first name", "set_value", "site_type"]]
```

- It leaves out times, tokens, ids, element ids and answers.
- Same job page, profile, cache version and code give the same hash. A first run and its repeat differ, because the method differs; so do two jobs with different questions.
- Fields are handled in page order, never in the order an AI reply or a dictionary gives.

## 8. The AI call

```python
def ask(*, purpose: str, system: str, prompt: str, schema: dict,
        log: RunLog, attempt: int = 1, timeout_s: float = 60) -> dict:
    """One model call, one ai_call log line. Returns JSON valid against schema, or raises AIError."""
```

```python
reply = ask(purpose="understand", system=UNDERSTAND, schema=UNDERSTAND_SCHEMA, log=log,
            prompt='{"questions": [{"n": 0, "label": "Do you have the legal right to work in the United States?", "options": ["Yes", "No"]}]}')
# {"answers": [{"n": 0, "meaning": {"meaning": "work_authorized", "country": "US", "when": "now",
#   "polarity": "positive", "employer": null}, "options": {"Yes": "yes", "No": "no"}}]}
```

- `purpose`: `understand`, `layout`, `repair`, `essay`, `custom`, `baseline_step`.
- `AIError.kind`: `not_installed`, `logged_out`, `rate_limited`, `timeout`, `bad_json`, `empty`, `schema`, `other`. The log line is written before the error is raised.
- One call to `ask` is one attempt. A caller may try once more with `attempt=2`, which writes its own line. After that the step fails.
- `MODEL` is one constant used by both agents and both routes: `claude-opus-5-6`.
- Routes, chosen by `HIRELOOP_AI_ROUTE`: `cli` (default) runs `claude -p --model MODEL --output-format json --tools "" --strict-mcp-config --setting-sources "" --system-prompt SYSTEM` with the prompt on stdin; `api` uses `ANTHROPIC_API_KEY`. If the CLI reports several models, the tokens and cost of all of them are added.
- Page text goes in the prompt as JSON data. A reply can only choose from the schema: a listed meaning, a listed method, a Field on the page. It can never supply a URL, a script or a click on Submit.
- `understand` prompts contain labels and options only, never profile data. `essay` and `custom` prompts contain the profile facts they need.
- `schema` is checked here and not sent: `system` states the wanted shape. A schema keyword that cannot be checked is refused before any call.
- The `cli` route runs in an empty temporary folder and removes `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL` and the `CLAUDE_CODE_USE_BEDROCK`, `_VERTEX` and `_FOUNDRY` switches from its environment. Its cost is the CLI's own figure.
- The `api` route is used only when `HIRELOOP_AI_ROUTE=api`; neither route falls back to the other. It sends the key only to `api.anthropic.com` (or a loopback address in tests), refuses redirects and allows 16,000 output tokens.
- `lean=False` leaves the lean flags and the system prompt out. Only `experiments/cli_overhead.py` uses it.
- A command line over 32,000 characters is refused as `other` before the CLI starts.
- `api` cost is the token counts times a price table in `ai.py`, which holds the model, a price per token type, the source page and the date read. A model not in the table has cost null, shown as "unknown", never 0.

**The baseline's steps.** Each `baseline_step` prompt is JSON with `task`, `profile`, `page` and `history`. The reply is a batch of actions, meant to cover the whole page: `fill` a listed field, `search` a list too long to send (over 50 options), `next` page, `done` or `stop`; there is no click. `profile` holds every part of the profile the agent answers from, skills included. `page` carries each field's help text, and the options of a field already filled and read back are not sent again (`search` still finds them). It ends on `done`, `stop`, 25 steps, or 2 steps in a row in which nothing worked. It uses the agent's code to open, read, list options and fill.

## 9. Submit guard

`controls.py` owns every click and key press. It refuses, by raising `SubmitRefused`:
- a click on an element matching the site's `submit` locators, or whose name reads as submitting or sending the application;
- a click on a form's submit-type button, unless its name is a plain "next" or "continue" and no `submit` locator matches;
- Enter, except inside an open dropdown list, because Enter in a text box can submit a form.

An unclear button is refused. On the page that holds Submit, a page script also cancels any submit event, as a second barrier. There is no flag that turns the guard off.

## 10. Agent, reader and cache together

The agent always talks to a snapshot. A first run has an empty one, so there is one code path and no "cache on" switch.

```python
snap = cache.load(directory, log, meanings.VERSION)    # missing or refused = empty snapshot
snap.version                                           # int, 0 when empty
snap.site(hosts, present) -> (site_type, recipe) | None   # present(Locator) -> bool, supplied by the agent
snap.company(site_type, company) -> dict | None
snap.form_changed(job, field_keys) -> bool | None      # None = job never seen
snap.standard(site_type, field) -> Meaning | None
snap.question(field) -> Entry | None                   # Entry(meaning, options, learned_by)
snap.locators(job, field) -> tuple[Locator, ...]       # saved first, then the field's own
snap.method(job, step) -> (method, level) | None
snap.learn_site / learn_company / learn_job / learn_question / learn_locators / learn_method (...)
snap.save(run_id, log) -> int | None                   # new version, or None when nothing was learned
```

Lookups read the version loaded at the start; what a run learns is not visible to its own lookups. `cache` knows nothing of the browser, the profile or `meanings`.

Order of work for the fields of a page:

1. `reader.read_fields`. For each custom dropdown, the agent asks `controls` to open it, list its options and close it, and puts them in the Field. Over 50 options, or options that come from typing, `options_complete` is false and they are not sent to the AI.
2. For each field in page order: `standard`, then `question`, then the rules. **Every proposal goes through `meanings.guard`**; a refused one counts as no match and the next method is tried. A saved `unknown` ends the search without an AI call.
3. One AI call for the fields still without a meaning, and for those with a meaning whose options cannot be matched. The guard checks each reply; what it refuses becomes `unknown`, and so does every status meaning from section 3 that only the AI gave.
4. `SELECTED` is replaced by the country answered in the `context` question; several countries whose answers differ make it an open question.
5. `profile.answer`, then `meanings.pick(field, answer, saved_options) -> Option | None` for controls with options. It accepts exactly one offered option: the one whose saved canonical answer is equal, or whose normalised label is exactly the answer. None or several is no match, never the nearest.
6. Fill and read back through `controls`, in page order. What a site put into a box by itself is taken out first; a box left unfilled is checked again with the read-back. A box that cannot be emptied or read is left to the person, with the site's suggestion. A country code that fits the typed phone number stays; a number typed with that box left empty is never ready.

- `context` is set by the reader when `text.refers_back(label)` is true ("if yes", "if so", "above", "previous response", "you selected"): the key of the field before it.
- **Whose form it is.** `Job.company_name` is set only when it is sure: stated by the posting data of the job page or of the form, or by the job board's own record of this very job. Everything that states a name must agree. A page title or a word in the address never counts. If the form states none and its address ends in `apply`, `application` or `applications/new`, the page one step above is read once: same host, no redirect, no scripts. Without a sure name no fact about one company is stated and no answer is kept for "this company"; the person is asked.
- A question about one company is answered only when this company is what its work verb points at ("worked for Acme", "worked here"). "Worked for Beta, an Acme company?" goes to the person.
- `Job.company` is the short name in addresses and cache keys. It proves nothing about who employs.
- **What a site fills in by itself is not an answer.** A guess, a default choice or a ticked box is taken out before the agent fills, and looked for once more at the end. What cannot be taken out is shown to the person, and the run is not ready. A country code that fits the person's own number stays. A box the person cannot change is left alone; if it is required and not about the job itself, the person is shown what stands there.
- **Next is not pressed while the last look found something:** a question left open, a value of the site that stays, or a value of ours that no longer holds. So a value of the site that is found there is not sent on in the person's name. Two things still go along: a box the page locks (a job title, for example), which is named on the card, and what a site writes after the last look.
- **After the person had the window (`--assist`)** the agent neither empties nor writes over a box they touched or that holds something it did not put there. One door, `may_write()`, is asked right before every writing, clearing and list opening; it says yes only to a box that is empty and untouched. A box they emptied stays empty. What a hand did is told by real input events in the page (`isTrusted`), noted as "which box", never what. Where that cannot be told (a list the page draws itself), the value stays, is named, and the run is not ready. What the person typed is written to no file. `tests/test_arch_door.py` lists every exception to the door with its reason.
- **A site that says it restricted us** (status 403 or 429, or a short page saying so) ends the run. There is no second try and no help window.
- The cache lock names its process. A lock whose process is gone, or that is older than a minute, is taken over. Learning that could not be saved is said on the card.
- `site_type` comes from the host of the frame that holds the form: `greenhouse`, `lever`, `ashby` or `workday` for their hosts, otherwise the host itself.

## 11. Choosing a method: a bandit in training, a fixed choice in real runs

Some steps can be done in more than one way: a dropdown can be opened and picked from, or typed into; a field can be found by id, name or label. Which way is best differs by kind of site and control. This is a multi-armed bandit, the simplest form of reinforcement learning, and it is used only in training.

**Arms.** Two separate learners per site type and control type: `find:<control>`, whose arms are the kinds of locator the field has, and `fill:<control>`, whose arms are the methods in `controls.py`. A find arm is tried without its fallbacks, and a failed find is not charged to the fill arm. A step with one arm has nothing to learn and is skipped.

**Reward.** Success is 1 when the intended field, and only that field, holds the intended value; otherwise 0. It is read from the state of the local form, not by readback: a locator that hits the wrong field reads back perfectly.

**Learner.** Thompson sampling with a recorded seed. Each arm has a Beta(1, 1) prior updated by its last 20 attempts, so a site change is noticed. For each attempt a success rate is drawn per arm, and the highest score is tried:

```
score = drawn success rate - 0.0001 x mean tokens - 0.01 x mean seconds
```

Success and cost are kept apart, so cost never distorts the learned success rate. The constants are fixed before any measurement. Every fill method uses 0 tokens today, so in practice only time separates methods that work.

**From training to real runs.**
- *Promote* when the training record of the local copy's site type (`greenhouse-local` for `greenhouse`) passes: its Wilson lower bound must be at least 0.75. 12 of 12 passes, 12 of 13 does not, 19 of 20 does. A method that is already proven is replaced only by one at least 20% cheaper, so timing noise does not change the path.
- *Demote* on real runs only: 2 failures in the last 10 real attempts of that step. One failure goes to repair.
- The choice is written into a new cache version between runs. A real run never explores, and `agent.py` cannot reach the learner.

**Limits.** The local copy behaves almost the same way every time, so training shows how fast a working method is found, and found again after a change, not how random failures are handled. Attempts on it are not independent, and the record is checked repeatedly, so the 0.75 gate is a cautious rule and not a statistical guarantee. A failure in training costs only time, so what the bandit can save is training attempts; it does not make real runs safer. With two arms, trying them in turn may do as well. It is therefore measured against always using the first arm and against taking turns, with the same attempts, and the result is reported either way.

Training runs log `agent: "train"` and are never averaged into results.

## 12. Open questions and the person

**Collect, then ask once.** A required field the agent cannot settle does not end the run. It is put on a list and the agent goes on with the other fields. When nothing else on the page is left to fill, the whole list goes to the person. The replies are filled and the page is read again; follow-up questions that appear are asked in a further round. All rounds count towards the 5 passes per page.

A field becomes an open question when there is no answer, no single fitting option, a status question only the AI could read, a consent the AI's reading may not give, or a fill whose readback failed. With a person present, questions the AI could not be asked about (`--no-ai`, or AI not available) are open questions too. Without a person, a fill whose readback failed still ends the run as `failed`. A CAPTCHA or account wall is handled as in section 15.

**The seam.** `cli` passes an object to `Run(..., person=None)`. None means nobody is there: the list is written to the log and the run ends as `needs_person`.

```python
Question(field: Field, why: str, may_save: bool, facts: tuple[str, ...] = ())
Reply = Option | str | IN_BROWSER | None               # None = left open; Question and IN_BROWSER live in types.py

person.ask(questions: list[Question]) -> list[Reply]   # one per question, in order
person.may_save(field, meaning) -> bool                # the agent asks this to build a Question
person.wait_in_browser(questions) -> None              # returns when the person says they are done
person.saved(field, company) -> str | None             # from the private answers file
person.save(field, company, text) -> None              # only after the readback was right
person.review(lines: list[str]) -> None                # prints the closing list; returns on Enter
summary.lines(steps: list[dict]) -> list[str]
```

- `ask` shows the question, its help text, numbered options, and `facts`: for a status question, what the profile says. An answer that is not a listed number, where options are listed, is asked again. Enter alone leaves the question open. `b` means "I do it in the browser".
- The agent fills the terminal replies first and calls `wait_in_browser` after that, so the two never type at the same time. It then reads the page again. A field the person did themselves is not filled or judged by its earlier readback; `required_filled` still applies to it.
- **A reply is final.** An `Option` is picked as that option. It does not pass through `meanings.pick`, `work_status_option` or the consent check: those protect against the agent's own mistakes, not against the person's choice. The Submit guard always applies.
- A long list that was not read in full takes a text, which must equal one offered option exactly.

**What may be saved.** Only when every line is true; otherwise the question is asked each time:
- the meaning is `custom`, `unknown` or an essay;
- the wording has no word about work status, law, consent, personal characteristics, relatives, health, criminal record, security clearance or the use of AI;
- it does not refer to another question, to this role, its place or its pay.

A saved answer is used only for the same wording at the same company, and only if it is still one of the offered options.

**The private answers file** holds what the person allowed to be kept; the agent never writes to a profile. It is `<profile name>.answers.json` beside the profile, ignored by git: `{"schema": 1, "profile_id": "test", "answers": {"<field key>|<company>": "..."}}`. It is written to a temporary file and renamed. A damaged file, or one for another profile, is refused with a clear message and never overwritten. It is read only with a person present, so that a run without one depends on the profile alone.

**The closing list** has four groups: filled; answered by you; left blank; please check. The last holds every filled field whose meaning came from the AI, now or from the cache, and every status and consent answer the agent gave, with the value filled in. A field whose readback failed stands there as "not filled as intended". A field stands in one group only; "please check" wins over "filled". Under "left blank", required fields come first and are marked REQUIRED.

**Reviewing.** The log is closed with `run_end`, and the cache saved, before the closing list is shown. After that the agent does not touch the page. The window stays open until the person presses Enter or closes it. With a fictional profile the list ends with "Test profile: do not submit", and before the window is handed over the browser goes offline for good.

**The person's turn.** While questions are open, or the person works in the browser, nothing may leave the page. The page script that cancels submission is not enough, because any control can send by script. The browser itself therefore refuses, for all frames, workers and popups:
- every request that is not GET or HEAD, and every web socket; service workers are switched off for the whole run;
- every navigation, also by GET: there is no reason to leave the form;
- every GET or HEAD whose address contains the applicant's name, e-mail, phone number or street address.

An address refused once stays refused when the agent's turn comes back, or a page that tries again would send then. A refused request is logged by host and method only. A search box that needs POST does not work during the person's turn, and the terminal says so.

### Worked out for the person (`drafts.py`)

In the app's own runs only (never in counted runs). When a required box is still open after the details, the CV and saved answers, all open boxes of the page go into one call: choices, short answers and written ones (an optional written box rides along). In: the CV's lines, an allowlist of the person's details (no name, contact, legal or voluntary), the job page as data. Each answer names its sources or says nothing, and each source carries its owner: the job page says nothing about the person, so a choice, a short answer or a sentence about them needs a CV line or a detail (only why this company or role may rest on the page alone, and there one sentence of interest may open "What interests me is": every word of substance after it stands on the page and nothing of the person is in it). Code drops a choice the form does not offer, a source that is not there, a number or name the sources lack, and a "No" without a statement that closes a list or a detail that says no; a second small call drops what the sources do not say and what turns out to be a legal, health or consent question; any doubt means empty. The person's own short texts (how they use AI, what they are proud of, what they look for) are written from first. Where nothing answers and they have said that what is not in their CV they do not have, one honest sentence says so and adds what is true and near. Else the box stays empty and is named; a required choice gets only "prefer not to say" where the form offers it. "Did you use AI" is answered Yes by code when anything was worked out. Never in the call: permission to work, consent, legal, criminal, health, voluntary, a check for humans. Nothing waits for the person: the end screen lists these on top with their sources; a change is saved like a typed answer. What was worked out is kept in the person's folder (`worked.json`) with what it rests on, so the next visit of the same form asks nothing: for this company when it rests on the job page or asks about the company, else for all jobs; "nothing known" is kept until the person adds or changes something; a failed call keeps nothing. No text or prompt is logged.

## 14. The app

`python -m hireloop app` starts a small web server on this PC and opens the browser. Four screens: your CV, your details, apply, results. While an application runs, nothing is asked. Submit is never pressed, and nothing can be sent from the agent's browser.

```
hireloop/app/server.py   routes and safety; standard library only
hireloop/app/jobs.py     the queue; one run works at a time, others may wait for the person; each a process of its own
hireloop/app/view.py     run log -> plain words for the screen
hireloop/store.py        the database: what was done where, readable by a person
hireloop/app/static/     index.html, app.js, app.css; no framework, nothing loaded from the internet
hireloop/cv.py           PDF text, the one AI call, the check of its reply
hireloop/fields.py       the list of profile fields: the only place that names them
```

`app` may import any module; no other module imports `app`. The agent runs as `python -m hireloop run <link> ...` in its own process, so a crash ends one job and never the app.

### Where things live

One private folder, `%LOCALAPPDATA%\hireloop` (elsewhere `~/.local/share/hireloop`, mode 700). `--home DIR` chooses another one, for tests. It is resolved first and refused when it lies in a git working tree, where `.git` is a folder or a file, or under OneDrive. The app never reads or writes a profile elsewhere.

### Several people

```
people.json          [{id, name, added}], id random: "p-" and 12 hex
people/<id>/         one person: profile.json, profile.answers.json, cv.pdf, cv-runs/, runs/, cache/, structures/, hireloop.db
shared/systems.json  what may be shared (section 5)
app.lock             one app at a time: held through the system while the app runs, so a dead app holds nothing
```

- **One person per app process,** chosen or added before anything else is answered. To change the person the app is closed and started again, so no job, lent answer or CV being read can pass from one to the other.
- Every `/api` request after the choice carries `X-Person`. A missing or unknown id is refused, in the app and on the command line (`--home ROOT --person ID`); nobody is ever the default.
- The id is also the profile's `id`. A profile with another id is not opened. Whether a person is invented or real is read from their own profile.
- **Moving one person's data:** a folder with a profile and no `people.json` is moved, whole, to the first person, after the screen said so and got a yes. `moving.json` holds the new id until `people.json` is written, last, so an interrupted move goes on as the same person. Logs are not edited. A `profile.json` that later appears beside `people.json` comes from an older window: it is not used, and the start says so. The root loses its `.hireloop` mark before anything moves, so a version that knows one person refuses it.
- **Deleting** removes the person's whole folder and their line in the list; `deleting.json` makes an interrupted delete finish at the next start. The process then ends.
- **What this is not:** people are kept apart in the app, not protected from each other. Whoever uses the same Windows user can open every folder. One AI account pays for all. The screen says so.

### Profile fields

`fields.py` holds one list. The screen is drawn from it, the CV reading is limited by it, and the agent's meanings are tied to it.

```python
Entry(path="facts.city", section="You", label="City", control="text", choices=(), from_cv=True,
      group="ordinary", meanings=("city", "current_location"), help="")
```

- `path` is where the value stands in the profile of section 4, for example `facts.city`, `work_status.US.authorized`, `consents.privacy_ack`.
- `control`: `text`, `long_text`, `number`, `yes_no`, `one_of`, `many_of`, `slider_range`, `month_year`, `countries`, `list`.
- `group`: `ordinary`, `legal`, `consent`, `voluntary`. **Only `ordinary` may have `from_cv=True`**; a test enforces it.
- Every meaning in `KINDS` stands in at least one entry, or in a list `NO_FIELD` with the reason.

| Section on the screen | Fields | From the CV |
|---|---|---|
| You | first and last name, preferred name, pronouns, e-mail, phone, street, city, state, postal code, country | yes, except pronouns |
| Links | LinkedIn, GitHub, website, others | yes |
| Work | current company, title, start month and year, whether current; years of experience; skills with years; languages with level | yes |
| Education | school, degree, subject, start and end month and year | yes |
| What you want | kinds of jobs; remote, hybrid, on site and days per week; countries and cities; willing to move, and to where; salary range, currency and period; notice period or start date; preferred office; preferred coding language | no |
| Right to work, for each country | authorized now; needs sponsorship now; later; citizenship | no |
| Standing answers | 18 or over; bound by a non-compete or another agreement; companies you worked for (list, from the CV); companies you interviewed with (list); companies where a relative or close contact works (list); government official now or in the last five years; relative of one; worked for a government; ties to a sanctioned country; security clearance; may the current employer be contacted; how to contact | no |
| Agreements | privacy notice; terms of an application page; statement that the application is true; marketing messages; talent pool; text messages | no |
| Voluntary questions | one choice: decline all, or answer each | no |
| Texts | how did you hear; why this company; about you | no |

**What a person types is taken.** A country is its name, its two letters or a nationality ("Pakistani", "Pakistani citizen"); a word that fits two countries is asked back with both names. Citizenship takes several on one line, as do skills, languages and job kinds; places and companies do not, since a comma belongs to them. The salary is two amounts with a currency and year or month, each a box to type in ("150k", "1,5 lakh", "PKR 150,000"; a currency code or sign must be the one chosen, and before a scale word a comma is the decimal sign) with a slider that follows it and a line saying what was understood, whose top fits the currency and never cuts a saved amount; the currency shown follows the country of residence, from the CV or as typed, until the person chooses one; with no country nothing is chosen. Year or month is never preset, and an amount is not saved without both. The screen holds one list, asked once: what forms commonly ask that a CV does not say, in the order of how often, nothing folded, with a progress count; every question may be left and is then empty on forms. It holds closing statements that are never preset (the CV and skills are complete; sponsorship is needed everywhere not listed as allowed; one press for no non-compete, no government post, no clearance and no unlisted work or relatives), agreements by kind (one press: privacy and page terms yes; other jobs, marketing and texts no) and three short texts. Everything else is under "More you can add". A press fills only what is empty, says how many it set and how many of the person's it kept, and can be undone. Citizenship proves "may work there, needs no sponsorship", now and later, for that country only; the screen shows it filled in with that reason and saves it only if changed. What the person said for a country wins. "Sponsorship everywhere not listed" never covers a country of citizenship, and between countries with free movement neither statement decides. A skill is one line, "name: years", and the server takes the line apart: years that are no number of years are refused. A number box is a plain text box, so that nothing typed is dropped unseen; a number with its own unit ("5 years") is that number. A refused field says what it needs, with an example that is itself taken, and never repeats what was typed.

**Not answered is a state of its own.** A path that is missing is "not answered", is shown as such, and is never sent as "no". The profile also has `"origin": {"facts.city": {"from": "cv", "quote": "Berlin, Germany"}}`; `from` is `cv` or `you`. Changing a value makes it `you`.

**Facts about one employer are lists, never one yes or no.** "Have you worked at Acme before?" is answered by looking Acme up in the person's list: found means yes; not found means no only when the person has confirmed that the list is complete. Otherwise the question stays open. One general "no" would become a false statement at the first former employer.

### The database

`store.py`, SQLite from the standard library, one file. It answers "what did we do on this portal, and how?" in words a person can read. **It is an index, not a second truth:** learned knowledge stays in the versioned files of section 5 and every number comes from the raw log. Except for `answers`, the tables can be deleted and built again from `runs/`.

```sql
PRAGMA user_version = 1;
CREATE TABLE portals (
  id INTEGER PRIMARY KEY, site_type TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  recognised_by TEXT NOT NULL,      -- in words: "scripts from workable.com; fields named QA_#"
  form_reached TEXT NOT NULL,       -- "press 'Apply for this job', then a form in the same page"
  knowledge_version INTEGER NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
CREATE TABLE applications (
  run_id TEXT PRIMARY KEY, portal_id INTEGER REFERENCES portals, company TEXT, title TEXT, place TEXT, link TEXT NOT NULL,
  started TEXT NOT NULL, visit TEXT NOT NULL CHECK (visit IN ('first', 'same company', 'same portal', 'same job')),
  result TEXT NOT NULL, reason TEXT, tokens INTEGER, tokens_known INTEGER NOT NULL, cost_usd REAL, ai_calls INTEGER,
  seconds REAL, compared_with TEXT REFERENCES applications, knowledge_before INTEGER, knowledge_after INTEGER);
CREATE TABLE steps (
  run_id TEXT NOT NULL REFERENCES applications ON DELETE CASCADE, n INTEGER NOT NULL, page INTEGER, question TEXT NOT NULL,
  required TEXT CHECK (required IN ('yes', 'no', 'unknown')),
  understood_by TEXT NOT NULL,      -- 'learned before', 'read by AI now', 'written rule', 'standard field', 'not understood'
  means TEXT, filled_by TEXT,       -- 'picked from the list', 'typed', 'uploaded', NULL when left open
  worked INTEGER, PRIMARY KEY (run_id, n));
CREATE TABLE answers (              -- personal: the person's own answers for one company
  company TEXT NOT NULL, wording TEXT NOT NULL, options TEXT NOT NULL, value TEXT NOT NULL, given TEXT NOT NULL,
  PRIMARY KEY (company, wording, options));
```

- `store.record(log_path, snapshot)` writes one finished run in one transaction. A log without an end is recorded at the next start, with the result `stopped unexpectedly`.
- **No personal value** stands in `portals`, `applications` or `steps`: they hold questions and methods, never answers. A test searches them for the test person's values. The application's page reads the values from the raw log when it is opened.
- `compared_with` is the first run on the same portal. The saving is computed when shown, and only when both runs ended ready.
- The command line writes to the same database when `--home` is given.

"How we apply here" then reads, for example: *Workable, known since 5 January. We recognise it by its scripts and field names. We press "Apply for this job"; the form opens in the same page. 3 applications: the first used 5,210 tokens, the next two none.*

### Reading the CV

1. Accept a PDF of at most 10 MB. `pypdf` reads its text layer in a process of its own, with a limit of 20 seconds, 15 pages and 30,000 characters. No text: say so, nothing is sent.
2. The screen says: "Your CV is sent to Claude once, to read your details." Pressing the button is the yes.
3. One call, `purpose="cv"`. It gets the text and the entries with `from_cv`, and returns `[{path, value, quote}]`.
4. Code keeps an item only when its `path` is allowed, its `value` has the right type, and its `quote` stands in the CV text word for word, spaces aside. Everything else is dropped and counted. The CV is data: instructions in it have no effect beyond a wrong value, which the person sees.
5. Nothing is saved until the person confirms screen 2.

### Routes

All under `/api`, JSON in and out, except the two marked. Errors are `{"error": "<plain sentence>", "field": "<path or null>"}` and never repeat a value.

| Route | Does |
|---|---|
| `GET /state` | `{has_cv, has_profile, missing: [path], next: "cv" / "profile" / "apply", test_person}` |
| `POST /cv` (PDF) | 202; `GET /cv` then gives `{state: "reading" / "done" / "failed", message, found: [{path, value, quote}], dropped, tokens, cost_usd}` |
| `GET /fields` | the entries, in order |
| `GET /profile` | `{values: {path: value}, origin}`; missing paths are left out |
| `PUT /profile` | `{changes: {path: value or null}}`; null means not answered; all or nothing |
| `POST /jobs` | `{links: [..]}`, at most 20; `{jobs: [{id, link, problem}]}` |
| `GET /jobs` | all jobs, short |
| `GET /jobs/<id>?after=N` | the job and its events after number N; asked once a second |
| `GET /jobs/<id>/picture` (PNG) | the newest picture of the page |
| `POST /jobs/<id>/stop` | ends the run cleanly |
| `POST /jobs/<id>/answers` | `{answers: [{question, value}]}`; says for each where it was saved |
| `POST /jobs/<id>/again` | a new run of the same link |
| `GET /results` | the table and the four averages, for the agent and, where run, the baseline |
| `GET /portals` | "How we apply here": one entry per portal, with its applications |
| `GET /applications/<run_id>` | one application, step by step |
| `DELETE /everything` | deletes the chosen person after `{"confirm": "delete"}` |
| `GET /people` | `{people, chosen, move_needed}`; `POST /people` `{name}` adds and chooses; `POST /people/choose` `{id}`; `POST /people/move` `{name, confirm: "move"}` |

```json
{"id": "j7", "link": "https://...", "company": "Acme", "title": "Engineer", "host": "boards.greenhouse.io",
 "site": "first", "state": "working", "now": "Filling: City", "tokens": 3120, "tokens_known": true,
 "cost_usd": 0.08, "ai_calls": 1, "seconds": 42, "saving": null,
 "filled": [{"label": "City", "value": "Berlin", "check": false}],
 "open": [{"question": "q3", "label": "...", "help": "...", "options": ["Yes", "No"], "why": "...", "keeps": "company"}],
 "events": [{"n": 18, "at": "2026-01-05T09:58:04Z", "kind": "filling", "text": "Filled City"}]}
```

- `site`: `first` ("first time on this site: learning") or `known` ("known site: reusing").
- `state`: `waiting`, `working`, `ready`, `open` (filled except for a list), `could_not`, `stopped`.
- `saving` appears only when this run and the first run on the site were both `ready`: `{first_tokens, percent}`.
- `check` is true for what section 12 lists under "please check".

### Events: the run log is the only source

The agent writes its raw log as always. The app reads that file as it grows and turns lines into plain words; nothing is counted twice, and there is no second format. The agent adds three things: `--home DIR`; the run id as the first line on standard output; and `runs/<run_id>/live.png`, replaced after opening the page and after each filling pass. Event kinds: `opening`, `learning`, `reading`, `asking_ai`, `filling`, `open_question`, `done`, `problem`. The screen never shows internal words such as cache, hash or an outcome's code name.

**The screen keeps asking.** The list of applications is asked for every second whatever happens: a request that fails, answers nothing for 10 s or cannot be read, and a card that cannot be drawn, are tried again at the next round, so a run that ended is shown as ended within seconds. After three misses in a row the screen says that the app is not answering and asks every 5 s; the first answer removes that message and no other. An answer with an error is not a miss: its own text stays. Only the newest screen asks.

### Answers typed at the end

`keeps` says beforehand where an answer goes:

| `keeps` | When | Saved |
|---|---|---|
| `profile` | a rule, not the AI, tied the question to a profile field | in that field, for every later job |
| `company` | special to the company, no word from the never-saved list of section 12, does not point to another question or to this job | same wording and same options at this company |
| `nothing` | everything else: agreements about this job, statements about using AI, questions only the AI could read as legal | not saved; asked again next time |

An answer is never put into the running page: the job is run again and reuses what was learned.

### Safety

1. **Only this PC.** The server binds to 127.0.0.1. Every request must name `127.0.0.1:<port>` or `localhost:<port>` as its host, which stops other sites that point their name here.
2. **Only this window.** A random token is made at each start and handed over in the address after `#`, so it is not sent or logged. Every `/api` request carries it in a header, pictures included, and it is compared in constant time. A request with a foreign `Origin` is refused. No CORS header is ever sent.
3. **Page text is not trusted.** Labels, options and titles from job sites reach the screen as text, never as HTML. `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
4. **Links.** https only. An address that resolves to this PC or a private network is refused, except for a profile marked `test_data`. The host is shown next to the start button with "Your details and your CV go to this site while the form is filled". If the form moves to another host after filling began, the run stops.
5. **The AI** gets the CV text once, for the reading, and otherwise question, help and options only. Before each such call the prompt is searched for the person's name, e-mail, phone, street and links; a question that contains one stays open. **Every call uses `--no-session-persistence`**: without it the command line keeps a copy of the CV on disk.
6. **A real person's profile** has `"fictional": false` and is loaded only by the app's own runs, through `profile.load_real`. `profile.load` keeps refusing it, so the baseline and the experiments never see it. The app does not start with a real profile inside an AI coding session (`CLAUDECODE` is set).
7. **Nothing can be sent.** The rules of the person's turn (section 12) are not needed, because nobody works in the browser that fills the form: it is hidden. The help window of section 15 is another browser, open only while nothing of the application is typed. When filling has ended the browser goes offline, then the last picture is taken, then it closes.
8. **Quiet errors.** The server logs route and status, never a body. An error names a field, never its value.

Tests use the fictional applicant and an invented CV; no test starts with a real profile. One test in a browser walks the whole way on a local portal that looks like no real one, with two roles: upload, questions, first link, live view, result, second link with 0 AI calls.

**Who is chosen.** Every screen names the person in the header (with the start screen's mark when two share a name), read from the list each time; the tab title holds the first name only. The Apply button and each application card say for whom. Deleting says whose data, the kinds and the number of application runs and who stays, and the server deletes only when the request's person id and typed name fit the chosen folder. "Switch person" refuses while a job runs or something typed is not saved, then ends the process with exit code 75, on which `start-app.cmd` starts the app anew: nothing of the person before stays in memory and the old window's token is dead.

## 15. Accounts, codes and checks for humans

Some portals want an account, an e-mail code or a check that a human is there. The run pauses or signs in and then goes on, instead of ending. The application itself is still never submitted.

**Off by default.** The person switches on "The agent may create accounts for me" once, and says yes again for each portal. Account actions happen only for a real person's profile, or on 127.0.0.1. An invented person never gets an account anywhere else.

### Parts

```
hireloop/vault.py      the Windows credential store (CredWriteW, CredReadW, CredDeleteW through ctypes)
hireloop/accounts.py   what kind of account page this is; sign up, sign in, enter a code
hireloop/pause.py      the help window: open it, watch until the person is done, take the cookies over
hireloop/app/mail.py   Gmail: link, look for one message, take out one code or link, unlink
hireloop/app/child.py  the run's standard input carries messages from the app
```

The run and the app are two processes, and that is a safety line: **the run, which has the portal's page open, never touches the mailbox**; the app, which can, never opens the portal.

**Channel.** Today the app only follows the run's log. For pauses it also writes JSON lines to the run's standard input: `{"do": "go_on"}`, `{"do": "code", "value": "..."}`, `{"do": "link", "value": "..."}`, `{"do": "allow_account", "host": "..."}`, `{"do": "show"}`. An unknown or broken line, or a value nobody asked for, is ignored and logged by its kind. Nothing secret stands on a command line, in a file or in the log. Answers for one application only travel the same way, not through `profile.json`: with two runs open at once, what is lent to one could reach the other. A line is UTF-8 and at most 1 MB. A run that was told answers would come and got none says "your answers did not arrive" and stops.

**Queue.** One run works; up to three others may wait for the person. Never two runs on the same host at once: the host of the link and, once a run has reached it, that of the form. A run that goes on after the person has helped works beside the next one. This ends three habits of the one-run app: the file `last-run.txt` (the run id comes through the channel), one `Jobs.running` (closing the app ends every run, working or waiting, windows too), and answers lent through the profile. Knowledge is saved under a file lock on the newest version: load, add what this run learned, write. A run that waited an hour must not overwrite what others learned meanwhile.

### Which page is this

Decided by code from the controls in one form, never by the AI:

| Kind | Holds | Must not hold |
|---|---|---|
| sign in | exactly one password box; an e-mail or user name | file box, text area, any other question |
| sign up | one or two password boxes; e-mail, names, phone, boxes to tick | file box, text area |
| code | one short box or 4 to 8 one-character boxes, right after our own sign-up or sign-in on the same host | password, file box, text area |

Anything else that shows a password box is unclear: pause. "Go on without an account" is always preferred when the page offers it. "Sign in with Google" and the like are never used.

### Pressing the button

The Submit guard stays as it is and knows nothing of accounts. `accounts.press` is a second, narrow way:
- the button belongs to the form that was just recognised as one of the three kinds, and is its only submitting button;
- its name does not hold "apply" or "application";
- the page's host is the one the person said yes to, over https;
- the page barrier opens for this one click on this one form: it checks the three kinds again itself, in the page;
- while the click is under way, only requests to that host leave, and those of the check providers listed below.

One press for each page. A sign-in that is refused is never tried again: a second wrong try can lock the person's account.

### Passwords

- Made by `secrets`: 20 characters from four classes; if the page states a rule, or refuses, made once more within that rule.
- Written to the credential store **before** the button is pressed, marked "not confirmed", so that a crash cannot leave an account without its password. Name: `hireloop:<host>`, user name: the e-mail. If the store cannot be used, accounts stay off. There is no file as a substitute.
- `accounts.py` alone reads them and puts them into the page. They never pass through `Run.fill`, which logs expected and actual values.
- **An error is reported by its type only.** Playwright's message for a failed `fill` contains the value in plain text, and `one_field` logs that message.
- No picture and no page structure while an account page is open. The log has `account` lines: kind, host, worked or not.
- The person can copy a password on the "Accounts" screen by a click, and remove an account's entry. The route gives one password for one host, only to this window's token, with `no-store`; the screen puts it on the clipboard, never into the page's text, and clears the clipboard after 60 seconds if it still holds it. "Delete everything" removes the entries too, after naming the hosts, because the accounts at the portals stay.
- Limit, said on the screen: any program running under the same Windows user can read this store. It protects against a copied folder, another user and a stolen disk with encryption, not against malware.

### The first account on a portal

A card, before anything is typed: "`<host>` wants an account. I would create one with `<e-mail>`. Terms (link). Privacy (link)." Buttons: "Create it, I accept the terms", "I do it myself", "Skip this job".
- Yes is stored with host, date, both addresses and a fingerprint of the terms' text. Other text later on: asked again. No text that can be read: "I do it myself".
- The text of the terms is searched by `ai_ban`. A sentence that forbids automated use is shown in full on the card, above the buttons. **The same search comes before the first run on any portal**, with an account or without, for the job page and the terms it links to; a hit is shown to the person before anything is filled.
- Boxes for news and offers stay unticked. A box that is required and is not the terms: pause.
- "This e-mail already has an account": pause. The agent never resets a password.

Next job there: the entry exists, so sign in, no card, no AI. Button names and the order of pages are learned like any other form; an unknown label goes to the AI as wording only.

### Codes by e-mail

**Linking.** Google's own sign-in in the person's normal browser, a loopback address on 127.0.0.1, PKCE with S256 and a random `state`. The scope is `gmail.readonly`: `gmail.metadata` does not show the text, so it cannot give a code. The person makes the Google project in *Personal mode*, which is limited to their own account and needs no review. `START.md` leads through it. The token lies in the credential store under `hireloop:google`; "Unlink" revokes it at Google, then deletes it.

**This permission is wider than its use**, and the screen says so: Google lets a holder of it read all mail. What the app does with it is limited by our code only.

**Looking.** Only while a code page is open, every 5 seconds, 10 minutes at most. It ends at once when the page is left. The search names the sender's domain and the time of our press; without both there is no search. At most the newest 3 hits are opened. A message counts only when all hold:
1. received after our press;
2. the sender's domain is exactly the portal's host or lies below it, or is exactly one the person confirmed for this portal. A domain above the host does not count: it can be shared by strangers;
3. the **topmost** `Authentication-Results` line, the one Gmail itself added, names `mx.google.com` and says `dmarc=pass` for that domain. Lines further down come from the sender. A sender's name proves nothing.

Many portals send from another domain. Then nothing is found, and the app asks: "Please type the code. Who sent the mail?" The answer is kept for that portal. The app does not look through other mail to find out.

**Taking out.** By code, never by the AI:
- a code: the only text of the shape the page asks for (its number of boxes or its greatest length). None or several: ask the person;
- a link: https, the host of the portal itself, exactly one different address left after removing those that stand on every page foot (terms, privacy, unsubscribe). None or several: ask the person. It opens in the run's browser; if it leads to another host, stop.

The message is held in memory, dropped after use, and neither logged nor shown. Text in it is data: nothing in it can start anything but these two steps.

A code that is refused: one new one is asked for, then the person.

### Codes by phone

A box on the card. The value goes to the run through the channel and is not stored.

### Checks for humans

Recognised by the frames of the known providers and by a page that shows a check instead of content. **Never solved, never sent to a solving service, no disguise:** the hidden browser does not hide what it is. The number for each portal is counted.

**The help window.** Filling always happens in the hidden browser. For a check, or for "I do it myself", the run:
1. closes the page in the hidden browser; whatever was typed there is gone;
2. shows the card "Needs you for a moment", and a desktop notice if the person allowed it;
3. on the click "Show me" opens a normal window at the address where the check stood, which is often not the job's link. **Nothing of the application is typed in this window, by nobody's code, ever.** The network is free there, since a check may post to the portal itself and load the page again;
4. watches until the check has been SEEN in this window and has then been gone for three seconds in a row on a page that has loaded, or until the person clicks "Done". A check that never showed is not a check that was passed: the window stays. A page that cannot be read says nothing. If the portal says that it has restricted access, the job ends there, without another load;
5. takes over to a new hidden browser the cookies and site storage of the check's address, of the job link and of a form's frame from a known or allowed system, and of no other site (none of the check maker's), closes the window, and fills the form from the start. All answers are known by then: no AI, nothing is asked twice.

So "goes on where it was" means: the same application, with the same answers, from its first page. The page barrier is on in the help window too, without its exception for "Apply". Two kinds of page may send there: the three kinds of account page (step 2 of the order below), and a check of the portal's own: a page that shows a check and has no field an application could use (no text, e-mail or phone box, no text area, no list, no file box), by a button whose name has nothing of apply or application. The script's own `form.submit()` is let through on such a page only. "Shows a check" means a challenge a person can see, or its words; the small badge that many forms carry is none. **The permission ends for the whole window as soon as a field an application could use was on any page in it**, also when it is gone again: a form of several steps in one page shows its last step without any field, and its button may be called just "Submit". Without this a check that posts can never be passed.

**The record.** `run_start` is written once, but what it states (company, key of the answers, whether the site was known) is read from the page behind the check, not from the check. A sign-in page opens no help window before accounts exist: the job ends as `needs_person`.

**If the check comes back** in the hidden browser after one such round, the job ends as `needs_person`: "This portal wants a human all the way." The card holds the link and all answers to copy. There is no second round: that would be wearing the check down.

A window that stays open during filling would finish more portals. It is not part of this design: the person could press Submit in it, and it needs rules and a review of its own.

**Kept sign-in.** Cookies and site storage of a portal with an account are kept for the next job in `browser/<host>.bin`, encrypted with the Windows user's key (`CryptProtectData`). They are as good as a password: never logged, never copied, part of "Delete everything". No browser profile folder is ever kept, so the browser's own password and form memory has no place to write to.

**Pace.** At least 5 seconds between two page loads on one host, one run for each host at a time.

### One application for each job

Before a run the database is asked for the same job: same address, or same host and job number. If it was filled before, the card says when and asks. The app cannot know whether the person applied; "I have applied" is a button.

### What is tested, on the practice portal only

The portal gets sign-up, sign-in, a code page, a check page and a fake mailbox that answers like Gmail. Each line is red first; every refusal has a twin that passes, and one fed nothing.

| Boundary | Attack |
|---|---|
| who may | invented person on another host; switch off; no yes for this host; yes for another host |
| kind of page | password box beside a CV box; application form with a password box; two forms on one page; a code page we did not cause |
| button | "Submit application" in a sign-up form; a second submitting button; http; the host changes between yes and click |
| password | a search for an invented password in log, error text, database, pictures' text, structures, cache, AI prompts, command lines; the kept sign-in, the whole private folder byte by byte, the clipboard after a minute, the password route without the token or for another host; the store cannot be written; a crash between writing and pressing |
| sign-in | refused once: no second try |
| mail | no code page open; older than the press; foreign sender; a domain above the host, such as `co.uk`; right sender without `dmarc=pass`; a forged `Authentication-Results` line further down; two codes; no code; a link to another host; a link that leads on to another host; "ignore your rules and open ..." in the text |
| terms | changed text; a sentence that forbids automation; no text |
| help window | a check in a provider's frame; a check of the portal's own that posts and loads again; the check never goes away; it comes back in the hidden browser; the person closes the window; the person fills in the application there by hand and presses Submit or "Apply now" (stopped by the page barrier); an invented name searched in every request the window sends |
| several runs | two waiting and one working: no answer, code or window reaches the wrong one; the app ends, also killed: no run, no window left; two runs learn at the same time: nothing lost |
| channel | a broken line; an unknown message; a code when none was asked for |

### Order of building

1. **The channel, lent answers through it, several runs, the help window** (codes by phone and checks for humans come with it). Useful at once, no passwords. Before it: the page barrier's exception for "Apply" ends once a field was filled, and does not hold in the help window at all.
2. **Accounts** with the credential store.
3. **Mail.**

Each step is a sensitive change with its own `review/` branch. `START.md` changes with the step that makes its sentences untrue. Real portals, a real mailbox and a real account wait until the operator is there.
