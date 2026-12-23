# Question test set

Real custom questions from public Greenhouse job forms, one JSON object per line: `company`, `label`, `control`, `required`, `record` (the meaning record of `docs/systemdesign.md` §3). Labels are written by reading the question, never from rule output.

`questions_tuning.jsonl` is for tuning rules. A separate set of other companies, which engineers never see, measures the result.

## Labelling conventions

- A record matches only when all five parts are equal.
- `custom` is one understandable question that no listed meaning covers. `unknown` is two or more different asks, or a question that cannot be understood on its own. Both have the other four parts null. Listed meanings are not stretched.
- `country`: the ISO code if named; `SELECTED` for "the location(s) you selected"; `JOB` on work authorization, sponsorship and visa questions that name none; otherwise null.
- `when`: sponsorship without time words is `now_or_future`; authorization without them is `now`; prior employment and prior interview are `past`; otherwise null.
- `employer`: `this` for sponsorship, authorization without sponsorship, prior employment, prior interview and product use; `other` for non-compete and for employment at another named company; otherwise null.
- `polarity`: `positive` or `negative` for yes/no questions, including a single "I acknowledge" consent; otherwise null.
- "Based in X or willing to relocate to X" is `willing_to_relocate`.
- "Authorized to work for any employer" is `authorized_without_sponsorship`.
- Years of experience in a particular field is `custom`; `years_experience` is total experience.
