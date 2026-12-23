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
3. **The agent never presses Submit**, and no setting turns that off (section 9). In real mode the person can (section 13).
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

A consent box is read as `privacy_ack` or `truth_certification` only when its label has the words for it (privacy, personal data, collecting or processing data; true, accurate or complete information) and neither label nor help text asks for anything else: arbitration, a waiver, a background or credit check, a non-compete, marketing or promotions, messages or texts, sharing with partners or third parties, a talent community or future opportunities, an AI tool, recording.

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
  "answer_book": {"have you used {company}|acme": "No"}
}
```

- `skills` is a list of `{"name", "aliases", "years"}`. "Experience with X" and "years of X" are answered only when the whole question matches and X is a listed name or alias exactly; an unlisted X has no answer, never "no". `meanings.py` imports `skills.py` for these two meanings.
- `how_heard` is an ordered list of true answers: the first one offered word for word is used, else an exact "Other". `school` likewise falls back only to an exact "Other" or "Not listed".
- `answer_book` holds a person's own answers to `custom` and essay questions, keyed `<field key>|<company>`. It belongs to the applicant, so it lives with the profile and never in `cache/`.
- `Answer` is `{"canonical": "yes", "text": "Yes"}`. `canonical` is `yes`, `no`, `decline`, an ISO code, or the text itself; it is matched to an option through the option meanings in §5.
- `Job` is `{"url": "...", "site_type": "greenhouse", "company": "acme", "company_name": "Acme", "job_id": "123", "country": "US"}`. `country` is null when the page does not state exactly one; `JOB` then cannot be resolved.

**Work-status options.** Where the options of a status question add words to "yes" or "no", `meanings.work_status_option` picks only the one option that is wholly true: its first word is the answer, and what follows claims something the profile's status for that country confirms (no restriction, a need for sponsorship now or later, no need, authorized). Wording it does not understand, a missing status fact, or two true options give no pick, and the question stays open for the person.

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
- `meanings_id`: null, except on an entry whose meaning is `unknown` (the AI found none, the guard refused it, or it is a status question only the AI could read). It then holds `meanings.VERSION`, a sha256 of `meanings.py` read as text with `\n` line ends. Such an entry stops the same question being paid for on every run; it is ignored once the list, rules or guard change.
- `policy` and `next` name methods and locators that exist in `controls.py`. The cache holds no code.
- Methods for filling, by control: `set_value`; `select_option`; `type_then_pick`, `open_then_pick`; `check`; `set_file`.

**No place for a value.** Every object has a closed set of fields; an extra field is refused on save and on load. No field is meant for an answer, name, contact detail, essay, password, cookie or screenshot. The only page text stored is label and option wording, read before anything is filled. `form_url` and `hosts` keep no query beyond `{company}` and `{job_id}`. The marker test fills a form with unique marker data and finds none of it under `cache/`.

**Reading.** A run loads one version at the start and uses only that version to the end. A missing cache is an empty cache. Any failure to read or check the file (bad JSON, too deeply nested, an unknown `schema`, an extra field, a missing or wrongly typed one) refuses it: the run logs `cache_refused`, starts empty, and leaves the bad file in place.

**Saving.** Once, at the end of a run that reached `run_end`, whatever its outcome. A question entry is saved when the AI's meaning passed the guard, even if the field was left blank or its fill failed: readback proves the filling, not the meaning. Locators, methods and recipes are saved only when their step passed readback, and nothing is saved from a failed repair. Meanings found by a standard field or a rule are not saved, because they are free to find again. Under `cache/.lock` the writer loads `CURRENT`, applies its own entries on top, writes the next unused version number to a temporary file, renames it, then replaces `CURRENT`. Two runs at once therefore both keep their learning. If both learned different meanings for one key, neither is kept and the clash is logged. A lock that cannot be taken in 10 seconds means the run does not save, and says so. Nothing learned means no new version.

**Rollback** points `CURRENT` at an older version. No version file is deleted.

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
6. Fill and read back through `controls`, in page order.

- `context` is set by the reader when `text.refers_back(label)` is true ("if yes", "if so", "above", "previous response", "you selected"): the key of the field before it.
- One company name is used everywhere a key is made: `Job.company_name`, as displayed on the page, or `company` when none is shown. `Job.company` is the short name in addresses and cache keys.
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

A field becomes an open question when there is no answer, no single fitting option, a status question only the AI could read, a consent the AI's reading may not give, or a fill whose readback failed. With a person present, questions the AI could not be asked about (`--no-ai`, or AI not available) are open questions too. Without a person, a fill whose readback failed still ends the run as `failed`. A CAPTCHA or account wall still stops the run.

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

<<<<<<< HEAD
**Reviewing.** The log is closed with `run_end`, and the cache saved, before the closing list is shown. After that the agent does not touch the page. The window stays open until the person presses Enter or closes it. With a fictional profile the list ends with "Test profile: do not submit", and nothing can be sent: the page cancels form submission and every click, Enter or Space on a submit-like control, and before the window is handed over the browser goes offline for good. Cancelling form submission alone is not enough, because a button can also send by script.

## 13. Real mode: your own details, only you press Submit

```
python -m hireloop profile new                    make the private folder, enter your facts
python -m hireloop run <url> --assist --real      use them
```

It is a second road beside the fictional one. `profile.load` refuses every profile not marked fictional, as everywhere else; only `run --assist --real` calls `profile.load_real`. The baseline, experiments and training cannot reach real details.

**Starting.** All must hold, otherwise nothing is opened:
- `--real` is given and the profile says exactly `"fictional": false`. Any other pair of the two is refused.
- A person is at a terminal, and the variable `CLAUDECODE` is not set: inside an AI coding session the screen content goes into a transcript.
- Profile, CV, answers, logs, screenshots and cache are inside the private folder: `%LOCALAPPDATA%\hireloop`, or `~/.local/share/hireloop` with mode 700. Each path is resolved first. It may not lie in a git working tree, where `.git` is a folder or a file, nor under OneDrive. A path that cannot be checked is refused.
- The person has seen the company, the job, the host of the frame that holds the form, and the sentence "Your details and your CV go to this site while I fill the form, before you press Submit", and has typed yes. The address is https and the site type is a known one. If the form later sits on another host, the run stops.

**The profile** starts empty. Every fact is typed by the person, and Enter means missing, never "no". Work status is asked for each country. Nothing is read from the CV. National ID, date of birth, bank account and passwords are never asked for, and never saved when a form wants them.

**The AI** gets question, help text and options only. Before each call the prompt is searched for the person's name, e-mail, phone number, street address and links. A question that contains one, or that cannot be checked, is not sent and becomes an open question.

**Submitting.**

| Phase | Page | Agent |
|---|---|---|
| filling, asking | submission blocked | Submit guard on |
| `run_end` written, cache saved | blocked | `controls` closed: every later call raises |
| closing list shown; the person types `unlock` | the person can submit, also on the pages that follow | cannot act any more |
| the person presses Enter instead | window closes, nothing sent | |

- `unlock` is offered only after `ready` or `needs_person`, never after `failed`, an error or a CAPTCHA stop.
- The page block opens only with a random value made for the run, in every frame. A script on the page cannot open it.
- The browser cannot go offline here, because the person has to send. Instead the rules of the person's turn (section 12) stay on from the first question, through the closing list, until `unlock`; then they are all lifted together.
- The Submit guard in `controls.py` knows no real mode and has no switch.

**Staying private.** Nothing is copied from the private folder into the project. An error in real mode names the field and never its value. Logs and screenshots there hold everything that was filled in; deleting the folder removes them.

**Testing.** An invented person has a profile with `"fictional": false` and `"test_data": true`. Only with that mark may a script stand in for the terminal, and then only a local address is accepted: test data never reaches a company.
=======
**Reviewing.** The log is closed with `run_end`, and the cache saved, before the closing list is shown. After that the agent does not touch the page. The window stays open until the person presses Enter or closes it. With a fictional profile the list ends with "Test profile: do not submit", and before the window is handed over the browser goes offline for good.

**The person's turn.** While questions are open, or the person works in the browser, nothing may leave the page. The page script that cancels submission is not enough, because any control can send by script. The browser itself therefore refuses, for all frames, workers and popups:
- every request that is not GET or HEAD, and every web socket; service workers are switched off for the whole run;
- every navigation, also by GET: there is no reason to leave the form;
- every GET or HEAD whose address contains the applicant's name, e-mail, phone number or street address.

An address refused once stays refused when the agent's turn comes back, or a page that tries again would send then. A refused request is logged by host and method only. A search box that needs POST does not work during the person's turn, and the terminal says so.
>>>>>>> ini-51r.41-docs
