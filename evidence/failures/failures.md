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
