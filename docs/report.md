# Learn a job form once, repeat it for almost nothing

**DRAFT.** `[PENDING: E2]` marks a number not yet measured and the experiment in `docs/experiments.md` that supplies it. Statements about the design say what it is built to do; they are not results.

**The idea.** Most of a job form is the same question in different words. We save what each question *means* and how each kind of site works. We never save the applicant's answers. AI is asked only about what is new.

| Greenhouse, 5 companies | AI every time (15 runs) | Our agent, first run (3) | Our agent, similar job (12) | Exact repeat (10) |
|---|---|---|---|---|
| Tokens per run | [PENDING: E2] | [PENDING: E2] | [PENDING: E2] | [PENDING: E3] |
| Cost per run, list price USD | [PENDING: E2] | [PENDING: E2] | [PENDING: E2] | [PENDING: E3] |
| Success rate | [PENDING: E2] | [PENDING: E2] | [PENDING: E2] | [PENDING: E3] |
| Seconds per run | [PENDING: E2] | [PENDING: E2] | [PENDING: E2] | [PENDING: E3] |
| Wrong answers | [PENDING: E2] | [PENDING: E2] | [PENDING: E2] | [PENDING: E3] |

*Similar job* means a company the agent has never seen; the 95% target is judged on that column only. *Success* means every required field filled and read back correctly, no visible error, and Submit reached but **not pressed**. Some errors only appear after Submit, so success does not mean the application would be accepted.

## 1. Where do the tokens go?

**In sending things again.** A browser agent sends the page, its instructions and its history to the model at every step. In our AI-on-every-step agent the split is: page [PENDING: E1], history [PENDING: E1], instructions [PENDING: E1], output [PENDING: E1].

**In the tool around the model.** We asked one yes/no question three times in each of two setups. The command-line tool's default setup used 33,522 tokens on average; the same tool with its extras switched off used 702. That is 48 times fewer tokens and 26 times lower list price ($0.147 against $0.0058), before any learning. Both our agents use the lean setup, so this saving is not counted as ours. *(Log: `runs/20261223T191221Z-experiment-cli-overhead-ba22.jsonl`)*

## 2. Learn once, replay free

The agent keeps four levels of knowledge, and none has a place for an answer:

| Level | What is saved | Who benefits |
|---|---|---|
| Kind of site | how to recognise it, move through it, fill each control, where Submit is | every company on it |
| Company | where its form is, small differences | every job there |
| Job | which questions it had | the same job |
| Question | what this wording means, what each option means | everyone, on any site |

On a new job it reads the form, looks up each question, works out the answer from the applicant's profile, fills it, and reads it back from the page. Saved wording and written rules cost nothing. Whatever is left goes to the AI in **one** call, and what it says is saved. Because answers are never saved, another applicant can use the same knowledge.

*Result:* similar jobs used [PENDING: E2] fewer tokens than the first run and [PENDING: E2] fewer than AI every time; [PENDING: E2] of 12 used no AI at all. On Lever: [PENDING: E11]. On Ashby: [PENDING: E11].

**A limit of the target itself.** Our smallest logged AI call was 701 tokens. If a first run costs less than about 14,000 tokens, even one such call on a similar job misses 95%. We report what happens and do not make first runs bigger to look better.

## 3. How similar is similar enough?

**Exact wording is not enough.** We collected 267 custom questions from 25 companies' Greenhouse forms. Only 57 (21%) had the same wording at another company, and 43 of those 57 were profile links or "how did you hear about us". Of the other 207 questions, 14 (7%) repeated. *(`evidence/experiments/reuse_count-20261223T191911781000Z.json`)*

**So we match meaning, in five parts:** what is asked, which country, now or future, whether "yes" is the positive answer, and which employer. "Are you authorized to work in the US?" and "Do you have the legal right to work in the United States?" are equal in all five. "Will you need sponsorship?" is not, although it looks alike. The AI may only choose from a fixed list of meanings, or say "unknown".

On the 25 companies used to write the rules, they gave 113 correct, 154 unknown and 0 wrong. These numbers are flattering, because the rules were written while looking at those questions. *(`evidence/experiments/meaning_eval-20261223T191912076085Z.json`)* The fair test is 370 questions from 36 other companies, labelled by a tester and not by the author of the rules: [PENDING: E4] correct, [PENDING: E4] unknown, [PENDING: E4] wrong, of which legal [PENDING: E4]. A second tester relabelled 30 of them blind and agreed fully on 27.

**Our own idea: a do-not-reuse guard.** A similarity cache asks "is this close enough to reuse?". Ours also asks "is there a reason not to?". Before any saved, rule-made or AI-made meaning is used, the guard looks for a different country, a different time, a reversed question, or sponsorship mixed with authorization. If it finds one, the meaning is refused. Wrong answers without the guard: [PENDING: E5]; with it: [PENDING: E5]; good matches it refused: [PENDING: E5]. On the tuning questions it removed no wrong answers, because the rules had made none, and refused 1 good match.

If the profile has no answer to a required legal question, the agent stops and asks a person. It never guesses.

## 4. Self-healing

Every fill is read back, so a broken step shows itself. The agent then repairs **that step only**: try the other saved ways to find the field, read the form again and match by meaning, and only then ask the AI about the broken part. A repair is saved as a new version only if the readback is right. The old version is kept and can be restored.

One change must *not* be healed: when a legal question is reworded into a different question, the agent has to understand it afresh.

We cannot change a company's live site, so this is tested on a local copy of a real form:

| Change | Tokens before | Tokens when broken | Tokens on the next run |
|---|---|---|---|
| Field renamed | [PENDING: E9] | [PENDING: E9] | [PENDING: E9] |
| Field moved | [PENDING: E9] | [PENDING: E9] | [PENDING: E9] |
| New control type | [PENDING: E9] | [PENDING: E9] | [PENDING: E9] |
| Extra page | [PENDING: E9] | [PENDING: E9] | [PENDING: E9] |
| Hidden change chosen by a tester | [PENDING: E9] | [PENDING: E9] | [PENDING: E9] |

New question on a known form: the AI was sent [PENDING: E8] of its questions and used [PENDING: E8] tokens, then [PENDING: E8] on the next run.

## 5. The best path every time

Real runs never experiment. For each step the agent takes the cheapest method whose success record is good enough, with ties settled in a fixed order. "Good enough" uses a cautious estimate (the Wilson lower bound), because small samples mislead: 5 successes out of 5 only supports "at least 57%", and 20 out of 20 about 84%. Other methods are tried only in training, on a local copy of a form, by a multi-armed bandit (the simplest form of reinforcement learning); a change of method takes effect only between runs. Against taking turns and always using the first method, the bandit needed [PENDING: E10] attempts to find the best one.

Each run records a fingerprint of the path it took. Ten exact repeats over five jobs gave [PENDING: E3] different paths per job; AI every time gave [PENDING: E3]. The record changed the chosen method in [PENDING: E10] cases.

## 6. What exists, what we reuse, what we build

*This section comes from reading, not from our runs. For papers we read abstracts only.*

| Work | What it does | What we took from it |
|---|---|---|
| [Stagehand](https://docs.stagehand.dev/v3/best-practices/caching) | Caches actions; the page address and content are part of the key | A hit at company A does not carry to B, so our key is the question's meaning |
| [Skyvern](https://www.skyvern.com/docs/developers/features/code-caching.md) | Records actions as code, asks AI again when the code fails | Same fallback idea, but for one step, not the script |
| [workflow-use](https://github.com/browser-use/workflow-use) | Record once, replay with variables; its authors call it early | We measure this approach in section 9 |
| [JobApplyAgent](https://github.com/shankswhite/JobApplyAgent) | Job forms with a fuzzy-match answer cache | Closest to ours. Its README gives no token figures; it stores answers, we store meanings |
| [Verified semantic caching](https://arxiv.org/abs/2611.40702) | Reports 11-34% wrong answers with a loose fixed similarity threshold | A score alone may not accept a match |
| [Are skill and memory modules worth their tokens?](https://arxiv.org/abs/2606.15017) | Memory put back into the prompt often does not beat a plain agent on equal tokens | We replay outside the model, not inside the prompt |

**Reused:** Playwright to drive the browser, and Claude (Opus 5.6) for the AI calls. **Built:** the form reader, question meanings, the guard, the four-level cache, step repair, raw logs.

## 7. Cost per application

| List price, USD | 1 application | 5 | 100 (projected) |
|---|---|---|---|
| AI every time | [PENDING: E13] | [PENDING: E13] | [PENDING: E13] |
| Our agent | [PENDING: E13] | [PENDING: E13] | [PENDING: E13] |

Learning pays for itself after [PENDING: E13] applications on one kind of site. Calls went through a Claude subscription, so these are list-price equivalents; the amount billed for API use was [PENDING: E13]. Essay questions such as "Why us?" must be written for each company. They cost [PENDING: E2] tokens per run, are included above, and will not reach zero.

## 8. Roadmap

| When | What | The weakness it answers |
|---|---|---|
| Week 1 | Reach forms hidden behind a tab or button on the company's own page | One such page left the form hidden and nothing was filled (failure 006) |
| Week 1 | Widen the meaning rules from new companies, tested on unseen ones | 154 of 267 tuning questions were still unknown to the rules |
| Month 1 | Many users: profiles and learned knowledge in a relational database, kept strictly apart | The cache is files on one machine, for one profile at a time (design limit) |
| Month 1 | Workday beyond the sign-in page, with the person signing in | [PENDING: E11] |
| Month 3 | Fetch new jobs automatically; match people to jobs by keyword and vector search; recognise one company under several names. Apply only when the person approves | Jobs are found by hand today: a logged-out LinkedIn page did not show us the company's link |
| Month 3 | A vision model as the last resort for unreadable pages | [PENDING: E12] |

## 9. What failed

Whether each of these two approaches is dropped is decided by its pending number, on a rule fixed beforehand in `docs/experiments.md`.

**Tried 1: accept a match by similarity score.** Each of the 267 tuning questions was matched to its nearest neighbour at another company, by word overlap:

| Threshold | Correct | Wrong | Wrong on legal questions |
|---|---|---|---|
| 0.30 | 125 | 48 | 18 |
| 0.48 | 103 | 6 | 4 |
| 0.60, the best with no wrong legal match | 88 | 2 | 0 |

A loose threshold gives false legal answers; a safe one finds fewer matches than the rules (88 against 113). Both were tuned on these questions, so the deciding test is the unseen set: [PENDING: E7]. We tested word and character overlap, not meaning vectors. *(`evidence/experiments/similarity-20261223T192021268378Z.json`)*

**Tried 2: record and replay.** The first job's steps, replayed on the four other companies, filled [PENDING: E6] of the required fields and completed [PENDING: E6] of 4 forms, against [PENDING: E2] for our agent.

**Three real failures** (screenshots, causes and fixes in `evidence/failures/failures.md`). Before adding AI we filled three live forms with hand-written answers. None was right the first time.

1. **A wrong legal answer on a run that reported "ready"** (005). A follow-up export-control question was ticked when it did not apply. Every readback matched. That is why answers are now also checked against a sheet a tester writes beforehand.
2. **Correct answers reported as failures** (003). We compared "Yes" with the page's full sentence. We now compare with the option actually offered.
3. **A form that never appeared** (006). It sat behind a tab on the company's careers page. Not fixed yet.

## Limits and disclosure

- **Unseen links:** of [PENDING: E12] links hidden from the builders, [PENDING: E12] were completed, [PENDING: E12] stopped for a person and [PENDING: E12] failed.
- **This will not always succeed.** CAPTCHAs, account sign-ups and email codes are passed to a person, never bypassed. Workday asks for an account before its form: [PENDING: E11].
- **Small samples:** 12 similar runs over 5 jobs. Even 12 out of 12 would only support "about 76% or better".
- **Where the jobs came from:** the measured Greenhouse jobs were chosen from company career pages by a rule fixed beforehand, not at random from LinkedIn. On LinkedIn, a person clicks Apply.
- **Written by us, not learned by the agent:** the form reader, the list of meanings, the rules and the guard. **Learned:** site recipes, question wordings, option meanings, repairs.
- **AI help:** AI coding agents (Claude Code) wrote most of the code, tests and this text, directed by the author. The applicant is fictional, and no application was submitted.
