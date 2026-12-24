# Running one pair

All runs of a pair are made from one commit. The person is invented; the sheets and the answers file are written and
hashed before the first run (experiments.md 3).

## The answers file

One JSON object, question text as the form words it -> answer text:

    {"Where do you live now?": "Seattle, Washington, United States",
     "companies": {"Acme": {"Why do you want to work here?": "..."}}}

`companies` is optional; its answers win at that company. "Yes" to a box or a Yes/No statement is the person's
agreement to that text. It holds every answer the person gives, also those the app keeps "for this application only".

## The sheet

A question that may stay empty or hold a value lists both: `"check": "one_of", "expected": ["https://...", ""]`.

## Steps

1. `python -m experiments.pair_folder DIR --profile P.json --cv CV.pdf --answers A.json --sheets S1.json S2.json`
2. `python -m hireloop app --test-person --home DIR/app --person ID` (step 1 prints it): apply to job 1, answer from the file, then job 2.
3. `python -m experiments.pair_folder DIR --repeat`
4. `python -m hireloop run URL2 --home DIR/repeat --answers DIR/answers.json --lent --no-ai`
5. For each job: `python -m hireloop baseline URL --home DIR/repeat --answers DIR/answers.json --lent`
6. `python -m experiments.pair_row DIR/app/people/ID --repeat ... --baseline1 ... --baseline2 ... --sheets DIR/sheets`

The repeat and both baselines write into `DIR/repeat/runs`. Each command prints its run id: note it as you go. In a
log's `run_start`, `agent` says `learn` (the repeat) or `baseline`, and `url` says which job.

A baseline that was given answers and finishes reads "completed with the answers given".
