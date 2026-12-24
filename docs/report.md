# Learn a job form once, repeat it for much less

**DRAFT.** `[P1]`, `[P2]`, `[A]`, `[B]`, `[C]`, `[D]`, `[G]` mark numbers still to come from that part of the run plan (`docs/experiments.md` §3). Everything else is measured and names its evidence.

**The idea.** Most of a job form is the same question in different words. We save what each question *means* and how each site works, never the applicant's answers. AI is asked only about what is new. It is an app on your own PC: upload a CV once, answer what it does not say, paste job links, watch the forms being filled. **It never presses Submit.**

**The result in one line.** [P1, one sentence: in how many of 6 pairs the second application was completed with 0 AI calls, and how many answers the person gave.]

| Live pairs, jobs chosen before the first run | First job | Second job, same company (6) | Second company, same system (3) | AI on every step |
|---|---|---|---|---|
| Completed alone / with a person's answers | [P1] | [P1] | [P2] | [C] |
| Completed with 0 AI calls | – | [P1] of 6 | [P2] of 3 | – |
| Tokens, completed jobs (lowest to highest) | [P1] | [P1] | [P2] | [C] |
| New answers by the person, per job | [P1] | [P1] | [P2] | given beforehand |
| Cost at list price, USD | [P1] | [P1] | [P2] | [C] |
| Seconds, waiting for the person left out | [P1] | [P1] | [P2] | [C] |
| Wrong answers, all jobs | [P1] | [P1] | [P2] | [C] |

*Completed* means: every required field filled and read back, the CV in, no visible error, the last page reached, Submit found and **not pressed**. Some errors only appear after Submit, so completed does not mean accepted. A saving is given only where both jobs were completed.

**Trials, not results.** While building, we ran 17 such pairs through the app at four companies on Workable, Lever, Ashby and Greenhouse. First jobs used 1,588 to 3,614 tokens. In all 17 the second job made no AI call. Both jobs were completed in 8 of the 17, with 0 to 10 answers by the test person for each job. We had tuned on these companies and repeated some until they worked, so this shows what is possible, not how often. **Completed does not mean correct:** in all 5 Lever pairs both jobs held the same wrong answer, among them 3 of the 8 completed pairs. "We require at least 3 days in the office, are you able to adhere to this?" was answered Yes, although the test person comes in at most 2 days a week. The agent did not compare the number in the question with the person's limit, and our testers overlooked it at first. At a second company we made 4 trials, at two companies, and completed none.

## 1. Where do the tokens go?

**In sending things again.** A browser agent sends the page, its instructions and its history at every step. In our AI-on-every-step agent: page [C], history [C], instructions and profile [C], output [C].

**In the tool around the model.** The same yes/no question, three times in each of two setups: the command-line tool as delivered used 33,522 tokens on average, with its extras switched off 702. That is 48 times fewer before any learning. Both our agents use the lean setup, so we do not count this as ours. *(`runs/20261223T191221Z-experiment-cli-overhead-ba22.jsonl`)*

## 2. Learn once, replay cheaply

| Level | What is saved | Who benefits |
|---|---|---|
| Kind of site | how to recognise it, its standard fields, where Apply, Next and Submit are | every company on it |
| Company, job | small differences; which questions it had | jobs there |
| Question | what this wording means, what each option means | everyone, on any site |

None of these has a place for an answer. The person's answers are kept apart, on their PC, and are used again only for the same company, and only if the page names it for certain.

On a new job the agent reads the form, looks up each question, works out the answer from the applicant's details, fills it and reads it back. What it does not know goes to the AI in one call: only the wording, never anything about the person. What is still open goes to the person, all at once.

**Why 95% means no call at all.** Our smallest call used 701 tokens. A first job costs only a few thousand, because our written rules already read much. One short call in the second job, about 860 tokens, would need a first job of 17,000 tokens to stay within 5%. So the number that decides is how many second jobs need no call. Before the runs we wrote down: 8 to 12 of 20 at the same company. Measured: [P1].

**What the AI does not do, somebody else does.** A second job without AI is not a job without work: questions special to one employer go to the person. That is why the answers stand beside every zero.

**Rules or learning?** With our written wording rules switched off, on saved copies of 3 pairs: [P1, rules off].

## 3. How similar is similar enough?

**Exact wording is not enough.** Of 267 custom questions from 25 companies, 57 (21%) had the same wording at another company, 43 of them profile links or "how did you hear about us". *(`experiments/reuse_count.py`, `evidence/experiments/reuse_count-20261223T191911781000Z.json`)* At the *same* company it is different: at 20 companies the agent was built on, 146 of 187 required questions (78%) of a second job had stood word for word on the first; name, e-mail, phone and CV, the same everywhere, are left out. This is a count on public question lists, not a run. *(`experiments/second_job.py`, `evidence/experiments/second_job-20261224T052526437448Z.json`)*

**So we match meaning, in five parts:** what is asked, which country, now or future, whether "yes" is the positive answer, and which employer. "Are you authorized to work in the US?" and "Do you have the legal right to work in the United States?" agree in all five. "Will you need sponsorship?" does not, although it looks alike.

**The fair test: 370 questions from 36 companies the rule writer never saw,** labelled by a tester; a second tester agreed fully on 27 of 30.

| Rules, version 2, run once | Correct | Unknown | Wrong |
|---|---|---|---|
| All 370 questions | 101 (27%) | 269 | 0 |
| Only the 296 with new wording | 33 (11%) | 263 | 0 |
| Legal questions (72) | 21 (29%) | 51 | 0 |

The rules are careful and know little; that is what the AI and the person are for.

**Harder rules for what must not be wrong.** A reading of a work-permit question that comes only from the AI is never used. Consents are the person's. A fact about one employer ("have you worked here?") is stated only if the page names the employer for certain. A Yes to a question with a number, a place or a condition ("at least 3 days in the office") is given only if the person's own details prove it; otherwise the person is asked, never answered No by itself. We tested this rule with 42 sentences its writer had not seen: in the first 30 it still gave 2 false Yes, after the repair none in 12 new ones. We learned the last two rules from our own mistakes (section 9).

## 4. Self-healing

There is no separate repair step. The agent compares the form with what it knows; what is only moved, renamed or built differently is found again without AI, and only what is really new costs a call. Shown with real AI on a practice site of our own, because we cannot change a company's site:

| Change on the practice site (first visit: 4,072 tokens) | Changed run | Next run |
|---|---|---|
| Order reversed, ids and names renamed, buttons turned into a list, an extra page | 0 | 0 |
| One question in new words | 791 | 0 |
| The button that opens the form renamed | 839 | 0 |
| A legal question turned into another | 0, handed to the person | 0, handed to the person |

Not shown: a change in the middle of a run, a renamed Next button, or any live site. *(`evidence/self_healing/`, 24 raw logs of the tester's check; [D], the same as a fixed series)*

## 5. The same path every time

Real runs never experiment: methods are tried in a fixed order, and knowledge changes only between runs. Each run records a fingerprint of its path. Same job again, AI switched off: [B] of 4 ended as before, [B] with the same fingerprint.

**Does a learning rule find the best way faster?** On a local form a field's id changes after 30 of 60 attempts. Failed attempts: always the first way 15.0; taking turns 15.0; **switch after a failure 0.5**; multi-armed bandit, the simplest form of reinforcement learning, 3.5. The bandit loses to the simplest sensible rule, so the agent uses that rule. This is about finding a field: the ways of filling one never failed here, so they show no difference. A repeat on a later version gave the same numbers. *(`experiments/bandit_compare.py`, `evidence/experiments/bandit_local-20261224T000704924212Z.json`, logs in `runs/experiments/`)*

## 6. What exists, what we reuse, what we build

*From reading, not from our runs; of papers we read the abstracts.*

| Work | What it does | What we took from it |
|---|---|---|
| [Stagehand](https://docs.stagehand.dev/v3/best-practices/caching) | Caches actions; page address and content are in the key | A hit at company A does not carry to B, so our key is the meaning |
| [Skyvern](https://www.skyvern.com/docs/developers/features/code-caching.md), [workflow-use](https://github.com/browser-use/workflow-use) | Record once, replay; ask AI when it breaks | We tested this idea ourselves (section 9) |
| [JobApplyAgent](https://github.com/shankswhite/JobApplyAgent) | Job forms with a fuzzy-match answer cache | Closest to ours; it stores answers, we store meanings |
| [Verified semantic caching](https://arxiv.org/abs/2611.40702) | 11 to 34% wrong answers with a loose threshold | A score alone may not accept a match |
| [Are skill and memory modules worth their tokens?](https://arxiv.org/abs/2606.15017) | Memory put into the prompt often does not pay | We replay outside the model |

**Reused:** Playwright, pypdf, and Claude (Opus 5.6). **Built:** the form reader, the meanings, the memory, the app, the raw logs, the scoring.

**Our own idea: ask once.** The app asks one list of questions at the start and nothing after that. What neither the list nor the CV says is worked out by the AI, checked by a second call against its sources, and marked; what is still open stays empty and is named with the reason. [P1: jobs with every required box filled and right; boxes worked out; boxes left empty; questions during a run: 0.]

## 7. Cost per application

| List price, USD | 1 application | 5 | 100 (projected) |
|---|---|---|---|
| AI on every step | [C] | [C] | [C] |
| Our agent, pairs at one company | [P1] | [P1] | [P1] |

Completed jobs only. The person's time is shown in seconds, not priced. Calls went through a Claude subscription: these are list-price equivalents, not a bill. Reading the CV, once, is a cost of its own: [P1]. The coding agents that wrote the software are not counted.

## 8. Roadmap

| When | What | The weakness it answers |
|---|---|---|
| Week 1 | Fewer visits: work from saved pages, slow down, stop at the first sign of a limit | One system restricted our network |
| Week 1 | A pause for sign-ins, e-mail codes and human checks, done by the person, then the form is filled | These end a run today |
| Week 1 | Finish jobs at a second company on a known system | 0 of 4 trials completed, at two companies |
| Month 1 | Portals that send each page as you go, tested with real applicants | Our invented applicant may not send a page to a company |
| Month 1 | Learned knowledge shared between users, answers never | One PC, one person |
| Month 3 | A direct API connection | 701 tokens for the smallest call |
| Month 3 | Find jobs and suggest them; the person decides | Links are pasted by hand |

## 9. What failed

**Dropped 1: accept a match by similarity score.** On the 370 unseen questions shared words gave 122 right and 4 wrong, one of them legal; our rules 101 right and 0 wrong. More matches, but our limit was no wrong legal one. *(`experiments/similarity.py`, `evidence/experiments/similarity-20261223T192021268378Z.json`)*

**Dropped 2: record and replay.** Recorded once and played back without AI, it completes the *same* job and no other. Two measurements on copies of public forms, required fields right:

| | Four other companies | All 23 others | Completed among the 23 |
|---|---|---|---|
| First: replay / our agent without AI | 26 / 45 of 64 | 136 / 235 of 347 | 0 / 0 |
| Later version, another form recorded | 24 / 36 of 60 | 137 / 247 of 351 | 0 / 1 |

Our agent had one wrong answer in the first, none in the second. *(`experiments/record_replay.py`, `evidence/experiments/record_replay_local-20261223T233146640332Z.json` and `-20261224T082126131386Z.json`)*

**Dropped 3: a small trained model.** The AI labelled 760 wordings from 100 other companies; a free model on our PC learned from them. Of 156 questions the rules did not know it answered 13, 2 of them wrongly. *(`experiments/apprentice.py`, `evidence/experiments/apprentice-20261223T195233661499Z.json`; its training questions were not kept, so it cannot be repeated exactly)*

**An idea of ours that failed twice: a do-not-reuse guard.** It was to refuse an AI reading of a legal question when country, time or direction look different. On 111 recorded readings it prevented none of 3 wrong answers and refused 5 right ones. Then came the fair test, once, on 100 tricky wordings no builder had seen, with the scoring fixed before: the AI alone answered 63 and all were right; the guard let 24 through. It prevented no wrong answer and cost 39 right ones. 0 wrong of 63 fits a true error rate of up to about 6 in 100, not zero. As shipped, the product answers none of the 63: it leaves questions about the right to work that only the AI could read to the person. That is a choice, not a finding, because a false one stands in their name. *(`experiments/guard_replay.py`, `evidence/experiments/guard_replay-20261223T230824330437Z.json`; `experiments/sealed_readings.py`, `evidence/experiments/sealed_readings-20261224T203002274041Z.json`)*

**Four real failures** (screenshots or traces, causes and fixes: `evidence/failures/failures.md`)
1. **A false "No, I never worked here"** (012). The page did not name its company, so we took "jobs" from the web address, did not find it among the former employers and ticked No, 6 of 6 times. Now such a question goes to the person.
2. **An answer for one bank in another company's form** (011). Same cause. Found by a tester in the first release candidate, which we stopped.
3. **"Finished" on page 1 of 2** (014). A form counts as finished only on its last page.
4. **A wrong Yes about office days** (016), in every Lever trial. The number in the question was never compared with the person's. The tester had passed these runs by eye and found it when going over the pictures again.

## Limits and disclosure

- **Small samples.** 6 of 6 pairs would only support "about 61% or more"; three second companies are examples, not a rate. One run for each job.
- **Forms of several pages** are not completed live: with an invented applicant we never send a page to a company. They count as not completed: [P1] of 12 jobs.
- **It will not always succeed.** CAPTCHAs, sign-ups and e-mail codes are never bypassed.
- **We tested too often.** On the day of building, one job system, SmartRecruiters, restricted our network for unusual, automated activity. We stopped at once, did not try to get round it, left the system out, and set a limit for all others: at most 10 page loads per system and day. We also found that part of our automatic tests had reached Greenhouse's public job board, mostly asking for boards that do not exist, and closed that. The counted runs were cut from 72 to 33, mostly for this reason: they show what happens, not how often it happens everywhere.
- **What leaves the PC:** the CV text once, to the AI; the wording of unknown questions, to the AI; the details and the CV, to the job site while its form is filled, on some sites before Submit.
- **Links nobody prepared for:** [G].
- **Where the jobs came from:** by a rule fixed beforehand, from companies nobody had tuned on, not at random from LinkedIn. None was swapped for an easier one.
- **How it was tested:** by AI agents acting as testers, on one Windows PC. The CV and the list at the start were written by one tester who had not seen the jobs; a second one, alone, marked the answer sheets. That CV was also used while building, so the app may do better with it than with a stranger's.
- **Written by us, not learned:** the form reader, the list of meanings, the rules, all safety checks. **Learned:** sites, wordings, option meanings.
- **AI help:** AI coding agents (Claude Code) wrote most of the code, tests and this text, directed by the author. The applicant is invented, and no application was submitted.
