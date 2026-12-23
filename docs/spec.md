# Spec

What hire-loop does. Formats and modules are in `systemdesign.md`.

## 1. Core behaviour

Given a link to a job application, the agent opens it in its own browser, fills the form from a fictional profile, checks every field, and stops at Submit. What it learns about the site and the questions is saved, so a similar form at another company needs little or no AI.

First run and repeat are the same code. A run is a "first run" when the cache does not know the site type at its start (`site_known: false`); nothing else labels it.

## 2. One run

1. Open the link and recognise the site type. An unknown site is read by the generic reader, and the AI is asked only for what that cannot settle.
2. Read the visible fields, in the main page and in iframes.
3. Understand each question with the first method that gives exactly one meaning: standard field, saved wording, rule, then one batched AI call for all that are left.
4. Compute each answer from the profile.
5. Fill, then read back from the page. Different means the step failed, and goes to repair.
6. Read the page again. New fields go back to step 3.
7. Go to the next page, or stop when Submit is reached.
8. Judge success, save what was learned, write the end of the log.

Each step takes the cheapest method first and moves on only when there is no match, more than one match, a missing detail, no fitting option, or a readback that differs.

## 3. When the profile has no answer

| Kind of question | Required | Optional |
|---|---|---|
| legal, consent, demographic | stop | leave blank |
| contact, document, work, logistics | stop | leave blank |
| essay | AI writes it from profile facts, saved in the answer book | leave blank |
| custom | AI may answer only if the profile facts settle it; otherwise stop | leave blank |
| unknown after the AI call | stop | leave blank |

"Stop" ends the run as `needs_person` and names the question. A person may answer; the answer goes to the answer book, not the cache. The agent never guesses a legal answer, never infers one from another fact, and never picks "decline" unless the profile says so.

A fact that is present is used for optional questions too.

A question about work status (`systemdesign.md` §3) that only the AI could read counts as unknown.

## 4. Edge cases

- **Fields that appear after an answer:** after each filling pass the page is read again; only new or emptied fields are handled, and fields that vanished are dropped from the success check. At most 5 passes per page, then the run fails.
- **Several pages:** each page is read, filled and checked before "next". An error shown after "next" belongs to that page. A page the site recipe does not list is handled like any new page, then added to the recipe. At most 12 pages.
- **Iframes:** fields inside iframes are treated like any other. An iframe that cannot be read, and that holds the form, fails the run with that reason.
- **Required essays:** written for each company, so they cost tokens the first time at each company. The report shows these tokens separately and also counts them in the total.
- **"The locations you selected":** the country comes from the answer to that earlier question. If it has several countries whose answers differ, stop.
- **Job country unknown:** a legal question about "the country of this job" stops the run.
- **Prefilled fields:** a value already in the field is not trusted; it is filled and read back.
- **Autofill from resume:** never used. The resume goes only in the resume field.
- **CAPTCHA, account wall, email code:** pause for a person, log `human_help`, never bypass. If nobody helps, the run ends as `needs_person`.
- **AI not available:** a run that needs no AI still completes. One that does fails and says why.

## 5. Success

`success.evaluate()` judges the learning agent and the baseline the same way, from the page itself. A run succeeds only when all five are true at the end:

| Check | True when |
|---|---|
| `required_filled` | every visible required field, on every page visited, has a value |
| `readback_equal` | every field that was filled reads back as what was meant |
| `no_visible_errors` | the page shows no validation error |
| `submit_reached` | the final Submit button is visible |
| `submit_not_pressed` | no submit happened |

A check that cannot be made is false. Success says the form is complete, not that it was accepted: some errors only show after Submit, which is never pressed.

Wrong answers are counted separately, against expected answers a person wrote down for that job, never against the agent's own understanding. A job without them reports "not checked". A run that is complete but has a wrong legal answer is reported as both.

Outcomes: `ready` (success), `needs_person`, `failed`. Success rate is runs that ended `ready` without a person's help, over all runs started; runs completed after a person helped are counted in their own column.

## 6. Command line

```
python -m hireloop run <url> --cache cache-demo     first run, when cache-demo is empty or absent
python -m hireloop run <url> --cache cache-demo     repeat: the same command, now with something learned
python -m hireloop baseline <url>                   AI on every step, no cache
python -m hireloop report runs/                     table from raw logs
python -m hireloop cache show | rollback <version>
```

| Option | Applies to | Meaning |
|---|---|---|
| `--cache DIR` | run, cache | default `cache/` |
| `--no-ai` | run | any need for AI fails the run; proves a free repeat |
| `--profile FILE` | run, baseline | default `profiles/test.json`; refused unless `fictional` is true |
| `--headed` | run, baseline | show the browser |
| `--runs DIR` | run, baseline | default `runs/` |

`run` and `baseline` show a live counter: tokens, list-price cost, AI calls, seconds. Exit codes: 0 `ready`, 1 `failed`, 2 `needs_person`, 3 bad usage.

`report` prints, for baseline and agent: runs, tokens per run, list-price cost per run, success rate, seconds per run, wrong answers, human help, and distinct path hashes per job. It gives the saving on repeats against the first run and against the baseline, and never leaves out a failed run.
