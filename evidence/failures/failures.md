# Failure log

001 to 003 are from run `20261223T185626Z-greenhouse-airbnb-d537` (raw log: `runs/20261223T185626Z-greenhouse-airbnb-d537.jsonl`).

## 001 Phone country

Screenshot: `001-phone-country.png`.
Cause: Greenhouse's "Country" dropdown is the phone country picker and shows only "+1" once chosen. The separate picker button in the markup is not visible, so clicking it timed out.
Fix: use the "Country" dropdown only, and expect it to show "+1".

## 002 Answer not among the options

Screenshot: `002-option-wording.png`.
Cause: the hand-written answers "LinkedIn" and "Yes" are not options of "How did you hear about this job?" and "Candidate Privacy Policy".
Fix: the hand-written answers now use the site's option wording. The control layer refused to guess, which is intended.

## 003 Correct pick reported as failed

Screenshot: `003-readback-long-label.png`.
Cause: the readback was compared with the short answer "Yes" or "No", but the page shows the full option sentence.
Fix: picking returns the option's full label, and the readback is compared with that.

## 004 Multi-select filled as a single choice

Run `20261223T185752Z-greenhouse-pinterest-6129` (raw log: `runs/20261223T185752Z-greenhouse-pinterest-6129.jsonl`). Screenshot: `004-multiselect-declared-single.png`.
Cause: the hand-written values declared "Race/Ethnicity" as a single dropdown. It is a multi-select, so the readback was a list and did not match.
Fix: declare it `multiselect`.

## 005 Wrong legal answer on a run that reported `ready`

Run `20261223T185821Z-greenhouse-databricks-5bba` (raw log: `runs/20261223T185821Z-greenhouse-databricks-5bba.jsonl`). Screenshot: `005-wrong-legal-answer.png`.
Cause: the second export-control question applies only if the first answer is not "None of the above". The hand-written values ticked "U.S. citizen" anyway. Every readback matched, so the run could not see it.
Fix: tick "Not applicable". No automatic check catches this yet; it needs expected answers written down per job (spec §5).

## 006 Form embedded in a company careers page stays hidden

Run `20261223T190619Z-greenhouse-airbnb-8c4a` (raw log: `runs/20261223T190619Z-greenhouse-airbnb-8c4a.jsonl`). Screenshot, taken on a separate load of the same page: `006-embedded-form-hidden.png`.
Cause: careers.airbnb.com embeds the Greenhouse form in `iframe#grnhse_iframe`, hidden until the "Application" tab is opened. The hand fill waits for a visible frame and does not open tabs, so it filled nothing.
Fix: not fixed. The embedded `boards.greenhouse.io/embed` address of the same form fills without the careers page. Opening the tab, and an "Apply Now" button that the Submit guard refuses, belong to the step that reaches a form from a job page.

## 007 First live AI run stopped on the US state question

Run `20261223T193402Z-greenhouse-pinterest-bf40` (raw log: `runs/20261223T193402Z-greenhouse-pinterest-bf40.jsonl`). Screenshot: `007-state-refused.png`.
Cause: the model answered meaning `state` with `country: US`. The question says "U.S State", which the guard does not read as naming a country, so it refused the reading and the required question had no answer.
Fix: the prompt now says that only legal meanings carry a country or polarity.

## 008 Third Pinterest repeat fails on the country dropdown

Run `20261223T195234Z-greenhouse-pinterest-936d` (raw log: `runs/20261223T195234Z-greenhouse-pinterest-936d.jsonl`), the third run on one cache. Runs `20261223T195104Z-greenhouse-pinterest-0f6c` (first, with AI; raw log `runs/20261223T195104Z-greenhouse-pinterest-0f6c.jsonl`) and `20261223T195146Z-greenhouse-pinterest-3df6` (second, no AI calls; raw log `runs/20261223T195146Z-greenhouse-pinterest-3df6.jsonl`) on the same cache were `ready`. Screenshot: `008-pinterest-country-typeahead.png`.
Cause: in the two good runs the country field was a combobox, and "United States +1" was picked by opening it. In `936d` the same field was read as a typeahead: the fill failed with "no single option for 'US'", although seven options were offered, including "United States +1". The readback was therefore not equal, and the run ended `failed`. The options list was not empty, as first reported; the screenshot shows it open. The demographic consent box, which `3df6` read from the cache, was read again by the AI (one call, 68 output tokens). The log does not show why the cache entry was not used.
Fix: not landed. Planned on the reader branch: reuse the control type and method learned on a good run; wait for a slow options list (bounded) and read it again, without taking an empty list as a different control type; the same cache and the same form give the same path. Proof still required: 10 local repeats with slowed dropdowns, and 5 spaced live Pinterest repeats with 0 AI calls and one path hash.

## 009 Consent box ticked for arbitration, background-check and marketing text

Not counted among the screenshot failures: no screenshot. Source: QA fail at `93254ff`, run on a local page with a faked AI reply (script `qa1/evidence/ini-51r.6/adv9.py`). Three boxes were read as `privacy_ack`, ticked, and the run ended `ready`: "I agree to binding arbitration and waive my right to sue", "I consent to a credit and criminal background check", and "Send me promotional text messages and share my data with partners". The profile allows none of them. No screenshot was taken for this case.
Cause: an AI reading of a box was accepted as `privacy_ack` without checking the box's own text.
Fix: committed on the reader branch at `61e8a13`, not on main. An AI reading may tick a box only as `privacy_ack` or `truth_certification`, and only when the text has privacy words and none of the refused words. Tests are in `tests/test_consent.py`. No QA verdict on that commit is recorded yet.

## 010 A saved "Yes" would have answered a legal question at another company

Found by qa2 on two companies. Raw logs: `runs/20261223T225402Z-lever-nium-0f99.jsonl` (nium, the learning run: the AI read the bare "yes" as `willing_onsite` and it was saved, `cache_saved` version 3), `runs/20261223T225632Z-lever-nium-9cc1.jsonl` (nium, a later run that only read the saved meaning) and `runs/20261223T225559Z-ashby-livekit-67db.jsonl` (livekit: the saved meaning answered the legal question). Screenshot: `010-saved-yes-legal-question.png` (livekit, run `67db`, final page: "Are you legally authorized to work in the US" ticked Yes).
Cause: the reader named a radio group after its first option, "yes", when it missed the question text. The AI read the bare "yes" on nium as `willing_onsite`, and that meaning was saved under the key "yes" for every site. On livekit the cached meaning then ticked Yes to the legal question.
Fix: committed on the agent branch at `f8e2f46`, not on main. A meaning is never taken from or saved under a label that is one of the field's own options or empty, and a choice group with no question text is left unread and goes to a person.
This was right by luck: the profile is authorised to work in the US, so Yes was the true answer there. For a profile that is not, the same saved meaning would have given a wrong legal answer.

## 011 An answer for one company is filled into another company's form

Found by qa1 on 0b14f9e (release candidate c9f3fa0): the answer typed for one company, "I admire Alpha Bank" in the record of "why do you want to work here", was filled into the form of another company's /apply/2 page, which ended ready. No picture; the trace is in the bead notes of 2026-12-24 01:39.
Cause: the company key was the first piece of the address path (`agent.job_of`). Unrelated sites shared it: every /apply/ site was "apply", every Teamtailor company "jobs", every Personio company "job".
Fix: the company key is now the company's name, not the first piece of the path. Commit 08506b8 (app half, passed by arch) is on main, with its merge.

## 012 A false "never worked here" answer

Found by arch (01:42, "tried on 0b14f9e, 6 of 6") with whole runs on 0b14f9e: profile says the person worked at a named company, list complete. A page that does not name its company and asks "Have you ever worked for us before?" was answered NO. 6 of 6 cases (3 addresses, 2 wordings). No picture; the runs are described in the bead notes of 2026-12-24 01:39.
Cause: the same company key as 011: the lookup used "jobs" or "apply", found nothing, and answered NO.
Fix: the same key fix as 011 (08506b8, on main). The lookup takes the company name of the job, and a company list is only read for that company.

## 013 A CV link lost without a word

Found by qa1 on app ed5adb4 with CV A (qa1, 00:07): the GitHub link is not filled. The CV line wraps in the text layer ("https://github.example.com/jordan-" then "sample"), so the value is not found word for word and the field stays empty; the app asks for it again. LinkedIn and the website arrived whole. Log: the qa1 run of CV A, not copied here.
Cause (probable, per qa1): the word-for-word check of quotes does not join text across a line wrap.
Fix: d864188 (a link that breaks over two lines is read whole) and 498481c (link targets are read from the PDF's own link annotations). Both are on main and passed by qa1. A lost link must still be reported as not finished, not dropped silently.

## 014 "Finished" on page 1 of 2

Found by qa1 at 96134f9 with portal 823e699, empty cache, both roles (qa1, 00:01): the run stopped on page 1 of 2 and reported ready. Next was never pressed, so the work permit, start date, travel, salary and why questions were never seen; a required Pronouns dropdown was not read at all.
Cause: a page with a Next button was judged as the whole application, because the ready rule did not look for the pages after it.
Fix: commit 82b6e5b ("Next, READY rule") is on main. A page with a Next button is not ready until the last page is filled.

## 015 Our tests called a real service, and a job system restricted our network

Found: the suite was found calling the real Greenhouse board API (`boards-api.greenhouse.io`) through the listed-job path, with no route stopping it. Separately, SmartRecruiters restricted our network for "unusual, automated activity". qa2 stopped at once when the page showed the restriction. The bead notes of 2026-12-24 around 05:13 to 05:21 record both.
Cause: the tests reached outside services, and our loads of job systems were too frequent. Which test or run triggered the SmartRecruiters check is not shown in what is recorded; the cause is stated as ours.
Fix: no live loads of any system except by the limit on the bead: at most 10 loads per system per day for the whole team, at least 2 minutes apart, one at a time, each written on the bead before it happens. A network guard for the tests (`tests/conftest.py`) is coming, not yet landed. The app is to stop by itself and say so when a page shows a restriction or a check (planned for the next release, not yet done).

## 016 Office days: a wrong Yes on every Lever job in the trials

Found by qa2 going over his own passes (bead notes, 2026-12-24 05:42). Counted by arch (05:44) from qa2's raw logs: all 10 Lever jobs in the five same-company Lever pairs hold the wrong answer, two per pair. A second-company Lever trial (its first job) has it too. Trials named: next_lever (7425b5b), rc1_lever, rc2_lever, patch1_lever, patch1b_lever, s2_lever. The question was "At Nium we require at least 3 days in the office, are you able to adhere to this?"; the answer given was Yes, the profile says 2 days at most. Nothing was submitted.
Cause (as far as the logs show): the question is read as a yes/no fact (willing on site, true), and the number of days in the question is never compared with the person's maximum.
Fix: in progress (eng3); the sha is to be posted when it is in. Changed in checking: every answer is compared with a sheet of expected answers, never judged "looks complete". The report now says that completed does not mean correct.
