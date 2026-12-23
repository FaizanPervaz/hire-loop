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

## 008 Third Pinterest repeat fails on the country dropdown

Run `20261223T195234Z-greenhouse-pinterest-936d` (raw log: `runs/20261223T195234Z-greenhouse-pinterest-936d.jsonl`), the third run on one cache. Runs `20261223T195104Z-greenhouse-pinterest-0f6c` (first, with AI; raw log `runs/20261223T195104Z-greenhouse-pinterest-0f6c.jsonl`) and `20261223T195146Z-greenhouse-pinterest-3df6` (second, no AI calls; raw log `runs/20261223T195146Z-greenhouse-pinterest-3df6.jsonl`) on the same cache were `ready`. Screenshot: `008-pinterest-country-typeahead.png`.
Cause: in the two good runs the country field was a combobox, and "United States +1" was picked by opening it. In `936d` the same field was read as a typeahead: the fill failed with "no single option for 'US'", although seven options were offered, including "United States +1". The readback was therefore not equal, and the run ended `failed`. The options list was not empty, as first reported; the screenshot shows it open. The demographic consent box, which `3df6` read from the cache, was read again by the AI (one call, 68 output tokens). The log does not show why the cache entry was not used.
Fix: not landed. Planned on the reader branch: reuse the control type and method learned on a good run; wait for a slow options list (bounded) and read it again, without taking an empty list as a different control type; the same cache and the same form give the same path. Proof still required: 10 local repeats with slowed dropdowns, and 5 spaced live Pinterest repeats with 0 AI calls and one path hash.

## 009 Consent box ticked for arbitration, background-check and marketing text

Not counted among the screenshot failures: no screenshot. Source: QA fail at `93254ff`, run on a local page with a faked AI reply (script `qa1/evidence/ini-51r.6/adv9.py`). Three boxes were read as `privacy_ack`, ticked, and the run ended `ready`: "I agree to binding arbitration and waive my right to sue", "I consent to a credit and criminal background check", and "Send me promotional text messages and share my data with partners". The profile allows none of them. No screenshot was taken for this case.
Cause: an AI reading of a box was accepted as `privacy_ack` without checking the box's own text.
Fix: committed on the reader branch at `61e8a13`, not on main. An AI reading may tick a box only as `privacy_ack` or `truth_certification`, and only when the text has privacy words and none of the refused words. Tests are in `tests/test_consent.py`. No QA verdict on that commit is recorded yet.
