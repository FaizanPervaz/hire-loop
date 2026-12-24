# Learn a job form once, repeat it for much less

**DRAFT.** `[PENDING: A]` marks a number still to come from that part of the run plan in `docs/experiments.md` §3. Everything else is measured, and names its evidence.

**The idea.** Most of a job form is the same question in different words. We save what each question *means* and how each kind of site works. We never save the applicant's answers. AI is asked only about what is new.

**The result in one line.** [PENDING: A, one sentence: saving on completed similar jobs, how many of 4 completed alone, and whether 95% was reached.]

| 5 live Greenhouse jobs, 5 companies | AI every time (5 runs) | Our agent, first run (1) | Our agent, similar job (4) | Exact repeat (10) |
|---|---|---|---|---|
| Completed alone | [PENDING: C] | [PENDING: A] | [PENDING: A] | [PENDING: B] |
| Completed with a person's answers | [PENDING: A2] | [PENDING: A2] | [PENDING: A2] | not applicable |
| Tokens per run, completed alone | [PENDING: C] | [PENDING: A] | [PENDING: A] | [PENDING: B] |
| Cost per run, list price USD | [PENDING: C] | [PENDING: A] | [PENDING: A] | [PENDING: B] |
| Seconds per run | [PENDING: C] | [PENDING: A] | [PENDING: A] | [PENDING: B] |
| Wrong answers, all runs | [PENDING: C] | [PENDING: A] | [PENDING: A] | [PENDING: B] |

*Similar job* means a company the agent has never seen; the 95% target is judged on that column only. *Completed* means every required field filled and read back correctly, no visible error, and Submit reached but **not pressed**. Some errors only appear after Submit, so completed does not mean accepted. A run that stops early is cheap but has not done the work, so **we count no saving for it**. Where a person had to answer, the job ran again with those answers: [PENDING: A2, tokens summed over all runs of the job, answers used].

**Not done in this version:** self-repair of broken fields, record-and-replay, Lever, Ashby, Workday, and a test on links nobody had seen. We give no results for them.

## 1. Where do the tokens go?

**In sending things again.** A browser agent sends the page, its instructions and its history to the model at every step. In our AI-on-every-step agent the split is: page [PENDING: C], history [PENDING: C], instructions and profile [PENDING: C], output [PENDING: C].

**In the tool around the model.** We asked one yes/no question three times in each of two setups. The command-line tool's default setup used 33,522 tokens on average; the same tool with its extras switched off used 702. That is 48 times fewer tokens and 25 times lower list price ($0.147 against $0.0058), before any learning. Both our agents use the lean setup, so this saving is not counted as ours. *(`runs/20261223T191221Z-experiment-cli-overhead-ba22.jsonl`)*

## 2. Learn once, replay cheaply

The agent keeps four levels of knowledge, and none has a place for an answer:

| Level | What is saved | Who benefits |
|---|---|---|
| Kind of site | how to recognise it, its standard fields, where Submit is | every company on it |
| Company | where its form is, small differences | every job there |
| Job | which questions it had | the same job |
| Question | what this wording means, what each option means | everyone, on any site |

On a new job it reads the form, looks up each question, works out the answer from the applicant's profile, fills it, and reads it back from the page. Saved wording and written rules cost nothing. What is left goes to the AI in one call, and what it says is saved. Because answers are never saved, another applicant can use the same knowledge.

**Same job again:** [PENDING: B] of 10 exact repeats ended as the first visit did, with the AI switched off.

**Why 95% is so hard for a new company.** Two causes, both measured before the counted runs:

1. *Every call has a fixed price.* Our smallest call used 701 tokens. One trial first run used 3,473, so 95% less leaves 174 tokens, a quarter of the smallest possible call. A similar job must therefore make almost no calls at all.
2. *About half of the forms ask something of their own.* On 13 of 25 forms a required question was special to that employer or unclear, such as "Do you have experience working with BPOs?". No memory of other companies answers that.

**Forecast and result.** Before the runs we wrote down: 30 to 54% fewer tokens on similar jobs, 1 of 5 jobs completed alone, no AI on exact repeats. Measured: [PENDING: A, B].

**Read the saving with this in mind.** The first run also asks the AI about optional questions, because it is learning; similar runs leave unknown optional ones blank. That makes the first run larger and the saving look better. Optional questions sent in the first run: [PENDING: A]; left blank in the 4 similar runs: [PENDING: A].

**The most promising next step** is a much shorter call that sends only the open questions, each with 5 possible meanings chosen without AI. We built and measured it on the questions our rules did not know, and did not use it, because it failed the limit we had set beforehand (at most 1 in 100 worse):

| 59 questions sent to the AI | Right | Rightly "none of these" | No reading | Wrong | Tokens for a call with 4 questions |
|---|---|---|---|---|---|
| Our normal call | 32 | 6 | 3 | 18 | 2,023 |
| Short call | 23 | 15 | 19 | 2 | 1,203 |

It reads less, but it is wrong far less often, and what it cannot read goes to a person. ("Wrong" is strict: any of five parts differs, and neither call was shown the answer options.) With one question it used 864 tokens on average. We *forecast* about 82% fewer tokens with it, and about 93% over a direct API connection without the tool's fixed part. Neither is a result. *(`evidence/experiments/tiny_compare-20261223T221358980273Z.json`; script `experiments/tiny_compare.py` at commit 84d6322)*

## 3. How similar is similar enough?

**Exact wording is not enough.** We collected 267 custom questions from 25 companies' Greenhouse forms. Only 57 (21%) had the same wording at another company, and 43 of those 57 were profile links or "how did you hear about us". Of the other 207 questions, 14 (7%) repeated. *(`evidence/experiments/reuse_count-20261223T191911781000Z.json`)*

**So we match meaning, in five parts:** what is asked, which country, now or future, whether "yes" is the positive answer, and which employer. "Are you authorized to work in the US?" and "Do you have the legal right to work in the United States?" are equal in all five. "Will you need sponsorship?" is not, although it looks alike. The AI may only choose from a fixed list of meanings, or say "unknown".

**The fair test: 370 questions from 36 companies the rule writer never saw.** A tester labelled them; a second tester relabelled 30 blind and agreed fully on 27.

| Rules, version 2, run once | Correct | Unknown | Wrong |
|---|---|---|---|
| All 370 questions | 101 (27%) | 269 | 0 |
| Only the 296 with wording not seen before | 33 (11%) | 263 | 0 |
| Legal questions (72) | 21 (29%) | 51 | 0 |

The rules are careful and they know little: on new wording they understand one question in nine. We then widened them, on the first 25 companies only. On a second unseen set the final version gives [PENDING: second hidden set, if run].

**An idea of ours that did not work: a do-not-reuse guard.** A similarity cache asks "is this close enough to reuse?". Ours also asks "is there a reason not to?": a different country, a different time, a reversed question, or sponsorship mixed with authorization. We replayed 111 recorded AI readings with and without it:

| 111 questions | Right answers | Wrong answers | No answer |
|---|---|---|---|
| AI alone | 53 | 3 | 55 |
| With the guard | 48 | 3 | 60 |

It prevented no wrong answer and refused 5 right ones. On 370 unseen questions it also changed nothing for the better. *(`evidence/experiments/guard_replay-20261223T230824330437Z.json`)* It even let a real mistake through: at one company the page reader missed a question and kept only its answer, "Yes". What the AI said about it was saved, and at the next company it ticked "Yes" on a legal question. A label that is only an answer is now never understood, saved or used.

**Our own idea that we keep: ask once.** The agent fills everything it can, collects what only the person can answer, asks it all together, and goes on in the same browser. Measured in the runs: [PENDING: A, jobs completed alone and with help, answers per job, seconds of the person's time, extra tokens].

For work permits we have a harder rule: **a reading of a work-status question that comes only from the AI is never used.** The agent stops and a person answers. The same goes for statements about using AI, since an agent is filling in the form.

## 4. Self-healing

**Not built in this version.** What exists: every fill is read back from the page, so a broken step shows itself; each field is saved with several ways to find it, tried in order; and learned knowledge is saved in versions that can be rolled back. What is missing is the repair: finding the new way, saving it, and showing that the next run is free. We make no claim about it.

What we did test is a **new wording** on a known form, on a local copy, because we cannot change a company's site:

| Local copy | Before | Question reworded | Next run |
|---|---|---|---|
| Tokens | [PENDING: D] | [PENDING: D] | [PENDING: D] |
| Questions sent to the AI | [PENDING: D] | [PENDING: D] | [PENDING: D] |

## 5. The same path every time

Real runs never experiment. Methods are tried in a fixed order, and learned knowledge changes only between runs. Each run records a fingerprint of the path it took: which fields, in which order, understood and filled by which method. The two repeats of each job had the same fingerprint in [PENDING: B] of 5 jobs.

We ran the AI-on-every-step agent once per job, so we cannot say whether its path changes from run to run. 

**We tested whether a learning rule finds the best way faster.** On a local form, a field's id changes after 30 of 60 attempts:

| Rule for choosing a way | Failed attempts of 60 |
|---|---|
| Always the first | 15.0 |
| Taking turns | 15.0 |
| Switch to the next after a failure | **0.5** |
| Multi-armed bandit, the simplest form of reinforcement learning | 3.5 |

The bandit loses to the simplest sensible rule, so it is not in the product. The agent does what the winner does: a fixed order, the next way when one fails, and the way that worked is kept. In 55 trial runs, 661 of 668 fields were filled at the first way; the other 7 were misread, which no choice of method would have cured. *(`evidence/experiments/bandit_local-20261224T000704924212Z.json`)*

## 6. What exists, what we reuse, what we build

*This section comes from reading, not from our runs. For papers we read abstracts only.*

| Work | What it does | What we took from it |
|---|---|---|
| [Stagehand](https://docs.stagehand.dev/v3/best-practices/caching) | Caches actions; the page address and content are part of the key | A hit at company A does not carry to B, so our key is the question's meaning |
| [Skyvern](https://www.skyvern.com/docs/developers/features/code-caching.md) | Records actions as code, asks AI again when the code fails | Same fallback idea, but for one step, not the script |
| [workflow-use](https://github.com/browser-use/workflow-use) | Record once, replay with variables; its authors call it early | Not compared: our own replay test was not run |
| [JobApplyAgent](https://github.com/shankswhite/JobApplyAgent) | Job forms with a fuzzy-match answer cache | Closest to ours. Its README gives no token figures; it stores answers, we store meanings |
| [Verified semantic caching](https://arxiv.org/abs/2611.40702) | Reports 11-34% wrong answers with a loose fixed similarity threshold | A score alone may not accept a match |
| [Are skill and memory modules worth their tokens?](https://arxiv.org/abs/2606.15017) | Memory put back into the prompt often does not beat a plain agent on equal tokens | We replay outside the model, not inside the prompt |

**Reused:** Playwright to drive the browser, and Claude (Opus 5.6) for the AI calls. **Built:** the form reader, question meanings, the guard, the four-level memory, raw logs, and scoring against answer sheets.

## 7. Cost per application

| List price, USD | 1 application | 5 | 100 (projected) |
|---|---|---|---|
| AI every time | [PENDING: C] | [PENDING: C] | [PENDING: C] |
| Our agent | [PENDING: A] | [PENDING: A] | [PENDING: A] |

Only completed runs enter this table; jobs that needed a person are priced over all their runs and shown apart. The person's time is not priced. Calls went through a Claude subscription, so these are list-price equivalents, and no API bill was paid. Building the agent cost tokens too: the largest experiment, described in section 9, used 101,229, without counting the coding agents that wrote the software.

## 8. Roadmap

| When | What | The weakness it answers |
|---|---|---|
| Week 1 | Repair one broken step and prove the next run is free | Not built (section 4) |
| Week 1 | Let a person answer inside the run, without starting again | After a stop, the job has to run again from the beginning |
| Week 1 | Improve the short AI call until it passes its limit | Too few right readings, 23 against 32 (section 2) |
| Week 1 | Reach forms hidden behind a tab or button on the company's own page | One such page left the form hidden and nothing was filled (failure 006) |
| Month 1 | Widen the meaning rules from new companies, each time tested on unseen ones | 11% of new wording understood |
| Month 1 | Lever, Ashby, then Workday with the person signing in | Everything measured live is Greenhouse |
| Month 1 | Many users: profiles and learned knowledge in a database, kept strictly apart | Files on one machine, one profile at a time |
| Month 3 | A direct API connection, to remove the fixed part of each call | 701 tokens for the smallest call |
| Month 3 | Find jobs automatically and match people to them. Apply only when the person approves | Jobs are found by hand today |

## 9. What failed

**Dropped 1: accept a match by similarity score.** Each question was matched to its nearest known one by shared words or letters. The threshold was fixed on the first 25 companies; then came one run on the 370 unseen questions:

| Method | Correct | Unknown | Wrong | Wrong on legal questions |
|---|---|---|---|---|
| Shared words | 122 | 244 | 4 | 1 |
| Shared letters | 117 | 250 | 3 | 0 |
| Our rules | 101 | 269 | 0 | 0 |

Similarity finds *more* matches than our rules. We dropped it because it also answers wrongly, once on a legal question, and our rule fixed beforehand was "no wrong legal match". *(Threshold: `evidence/experiments/similarity-20261223T192021268378Z.json`; unseen questions and raw output: [PENDING: published by the tester after the runs].)*

**Dropped 2: an apprentice.** The AI labelled 760 question wordings from 100 other companies once, and a small free model on our own machine learned from those labels. The labels were good: on our 267 questions the AI agreed with our own on 253. The small model was not. At its best it answered 13 of the 156 questions the rules did not know, 11 correctly and 2 wrongly, far from our limit of 1 wrong in 100, and only 1 of 25 forms no longer needed AI. Learning cost for this and a related trial: 101,229 tokens. *(`evidence/experiments/apprentice-20261223T195233661499Z.json`; script `experiments/apprentice.py` at commit ede2f03)*

**Three real failures.** Screenshots, causes and fixes for these and others are in `evidence/failures/failures.md`:

1. **A wrong legal answer on a run that reported "ready"** (005). A follow-up export-control question was ticked when it did not apply. Every readback matched. That is why answers are now also checked against a sheet a tester writes beforehand.
2. **Correct answers reported as failures** (003). We compared "Yes" with the page's full sentence. We now compare with the option actually offered.
3. **A form that never appeared** (006). It sat behind a tab on the company's careers page. Not fixed yet.

**And one found in time.** If the only "Yes" on offer was "Yes, but I will need sponsorship in the future", the agent picked it, although our applicant needs none. We found this by reading the code, not in a run. An option about work status is now chosen only if all of it is true.

## Limits and disclosure

- **Trial runs before the final version:** 13 live runs at 13 companies, one AI call each (2,455 to 5,515 tokens). All 13 stopped for a person. At a 14th company, a tester ran the same job three times: the first two runs completed, the second without AI, and the third failed because a dropdown was read as another kind of control (failure 008). We used all of these to find causes, not as results.
- **Small samples:** 5 jobs, one first run, one round. Which company came first decides much of the saving. Even 5 of 5 would only support "about 57% or better", so we do not claim a higher success rate than the baseline.
- **This will not always succeed.** CAPTCHAs, account sign-ups and email codes are passed to a person, never bypassed.
- **Where the jobs came from:** picked by a rule fixed beforehand, from companies nobody had tuned on; not at random from LinkedIn. No form was swapped for an easier one. Fingerprints of the job list and of the person's answers were published before the first run (`docs/experiments.md` §3).
- **Where it ran:** [PENDING: A, `host` in the raw logs.] The agent uses its own browser, never a personal one. The brief asks for a server or a container; [PENDING: container job, what was shown there].
- **The helping person was a tester,** with answers written before the runs. [PENDING: A2, whether baseline help rounds were dropped.]
- **Written by us, not learned by the agent:** the form reader, the list of meanings, the rules and the guard. **Learned:** site details, question wordings, option meanings.
- **AI help:** AI coding agents (Claude Code) wrote most of the code, tests and this text, directed by the author. The applicant is fictional, and no application was submitted.
