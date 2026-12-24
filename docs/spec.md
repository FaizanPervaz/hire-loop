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
7. Ask the person all open questions at once, if someone is there (`--assist`). Fill the replies and go back to step 6.
8. Go to the next page, or stop when Submit is reached. A page with required questions still open is not left.
9. Judge success, save what was learned, write the end of the log.
10. With `--assist`: show the closing list and leave the form open for the person to check.

Each step takes the cheapest method first and moves on only when there is no match, more than one match, a missing detail, no fitting option, or a readback that differs.

## 3. When the profile has no answer

| Kind of question | Required | Optional |
|---|---|---|
| legal, consent, demographic | open question | leave blank |
| contact, document, work, logistics | open question | leave blank |
| essay | open question; the person writes it | leave blank |
| custom | open question, unless a rule answers it from a profile fact | leave blank |
| unknown after the AI call | open question | leave blank |

The agent goes on filling everything else, so that one run shows **all** open questions and not only the first.

- **Someone is there** (`--assist` in a terminal): all open questions are asked together. Each shows its text, help and options. The person gives a number or a text, does it in the browser, or leaves it open.
- **Nobody is there:** nothing waits. The run ends as `needs_person` and lists every open question.
- A question left open also ends the run as `needs_person`. The rest of the form stays filled.

The person's choice is filled exactly as given. For a question about work status they see the profile's facts and not the AI's reading. Answers about work status, law, consent, personal characteristics or the use of AI are never saved and are asked every time; answers special to one company may be saved for that applicant and that company only (`systemdesign.md` §12). In terminal and counted runs the AI never writes an answer. The agent never guesses a legal answer, never infers one from another fact, and never picks "decline" unless the profile says so.

**In the app nobody is asked during a run.** The person answers one list of questions at the start. For a required question that the details, the CV and earlier answers do not settle, the AI works out an answer from the CV and the details, a second call checks it against its sources, and it stands on top of the end screen as worked out (`systemdesign.md`, "Worked out for the person"). Work status, law, consent, personal characteristics and salary are never worked out. What stays empty is named at the end, each with a reason that is true.

A fact that is present is used for optional questions too.

A question about work status (`systemdesign.md` §3) that only the AI could read counts as unknown.

## 4. Edge cases

- **Fields that appear after an answer:** after each filling pass the page is read again; only new or emptied fields are handled, and fields that vanished are dropped from the success check. At most 5 passes per page, then the run fails.
- **Several pages:** each page is read, filled and checked before "next". An error shown after "next" belongs to that page. A page the site recipe does not list is handled like any new page, then added to the recipe. At most 12 pages.
- **Iframes:** fields inside iframes are treated like any other. An iframe that cannot be read, and that holds the form, fails the run with that reason.
- **Required essays:** in a terminal run the person writes them; in the app they are worked out (section 3). A saved one is offered again only for the same wording at the same company.
- **The person closes the window or the terminal:** the run still gets its end line. If questions were open, it ends as `needs_person`.
- **Assist and AI not available, or `--no-ai`:** what the AI would have been asked goes to the person.
- **"The locations you selected":** the country comes from the answer to that earlier question. If it has several countries whose answers differ, stop.
- **Job country unknown:** a legal question about "the country of this job" is an open question.
- **Prefilled fields:** a value already in the field is not trusted; it is filled and read back.
- **Autofill from resume:** never used. The resume goes only in the resume field.
- **CAPTCHA:** never solved or avoided. The person does it in a help window, then the form is filled from its first page; the run logs `human_help`. If nobody helps, or the check comes back, the run ends as `needs_person`.
- **Account, e-mail code:** only after the person's yes for that portal, otherwise as `needs_person`. The application itself is never submitted.
- **AI not available, nobody there:** a run that needs no AI still completes. When a call that should read questions gets no usable reply:
  - **On a known site** everything that needs no new reading is filled as always. The required questions of that call stay empty and are named as not read, never as "not in your profile", and nothing is guessed for them. The run ends as `needs_person`. The wordings are not saved as understood, so the next run reads them.
  - **On a new site** there is nothing to fill from without the reading: the run ends as `failed` and says that the AI did not answer.

## 5. Success

`success.evaluate()` judges the learning agent and the baseline the same way, from the page itself. A run succeeds only when all of these are true at the end, on the last page:

| Check | True when |
|---|---|
| `required_filled` | every visible required field, on every page visited, has a value |
| `nothing_unread` | every label the page marks as required belongs to a field the agent knows; a mark without such a field means something was not read |
| `last_page` | no Next or Continue is left on the page |
| `readback_equal` | every field that was filled reads back as what was meant |
| `no_visible_errors` | the page shows no validation error |
| `submit_reached` | a final button is really there; a Next button is not one |
| `submit_not_pressed` | no submit happened |

A check that cannot be made is false. Success says the form is complete, not that it was accepted: some errors only show after Submit, which is never pressed.

Wrong answers are counted separately, against expected answers a person wrote down for that job, never against the agent's own understanding. A job without them reports "not checked". A run that is complete but has a wrong legal answer is reported as both.

Outcomes: `ready` (success), `needs_person`, `failed`. Success rate is runs that ended `ready` without a person's help, over all runs started; runs completed after a person helped are counted in their own column. Seconds per run leave out the time spent waiting for the person.

## 6. Command line

```
python -m hireloop app                             the app: your CV once, then paste job links (`systemdesign.md` §14)
python -m hireloop run <url> --cache cache-demo     first run, when cache-demo is empty or absent
python -m hireloop run <url> --cache cache-demo     repeat: the same command, now with something learned
python -m hireloop run <url> --assist               fills what it can, asks you the rest once, leaves the form open
python -m hireloop baseline <url>                   AI on every step, no cache
python -m hireloop report runs/                     table from raw logs
python -m hireloop cache show | rollback <version>
```

| Option | Applies to | Meaning |
|---|---|---|
| `--cache DIR` | run, cache | default `cache/` |
| `--no-ai` | run | any need for AI fails the run; proves a free repeat. With `--assist` those questions go to the person |
| `--assist` | run | shows the browser, asks open questions in the terminal, then a closing list, and keeps the window open until Enter. Without a terminal it has no effect |
| `--home DIR` | app, run, baseline | the private folder; not in git, not under OneDrive |
| `--person ID` | app, run, baseline | whose folder, when `--home` holds several people; required then, and unknown ids are refused |
| `--profile FILE` | run, baseline | default `profiles/test.json`; refused unless `fictional` is true |
| `--headed` | run, baseline | show the browser |
| `--runs DIR` | run, baseline | default `runs/` |

`run` and `baseline` show a live counter: tokens, list-price cost, AI calls, seconds. Exit codes: 0 `ready`, 1 `failed`, 2 `needs_person`, 3 bad usage.

`report` prints, for baseline and agent: runs, tokens per run, list-price cost per run, success rate, seconds per run, wrong answers, human help, and distinct path hashes per job. It gives the saving on repeats against the first run and against the baseline, and never leaves out a failed run.
