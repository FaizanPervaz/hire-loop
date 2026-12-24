# Experiments: which script made which number

Each script writes a new result file into `evidence/experiments/` with the commit and the hashes of its inputs.

| Script | What it shows | Start | Loads anything from outside |
|---|---|---|---|
| `bandit_compare.py` | how fast four rules find a way that works again after a field's id changed | `python -m experiments.bandit_compare` (about 10 minutes); `--scripted` for made-up ways | no |
| `record_replay.py` | what a recording of one job is worth on other forms | `python -m experiments.record_replay local` | `local`: no. `record`, `replay`: a real page, refused without `--live` |
| `second_job.py` | how many questions of a second job stood word for word on the first | `python -m experiments.second_job` | no |
| `reuse_count.py` | how many wordings repeat at another company | `python -m experiments.reuse_count tests/data/questions_tuning.jsonl` | no |
| `guard_replay.py` | what the do-not-reuse guard changes on recorded AI replies | `python -m experiments.guard_replay` | no |
| `sealed_readings.py` | the AI's own readings of a sealed file, judged with and without guard and stop rule; totals only | `python -m experiments.sealed_readings FILE --profile P --private DIR` | yes, once |
| `apprentice.py` (uses `patterns.py`) | a small model trained on questions the AI labelled | **cannot be started again as it was**: see below | `label` calls the AI and spends tokens; `test` downloads a language model |

**Run logs** are in `runs/experiments/`: `*-greenhouse-local-find-*` and `*-fill-*` for the best path, `*-experiment-record-replay-*` and `*-127-0-0-1-<company>-*` for record and replay.

`bandit_compare.py` is byte for byte the file that made its result: the result file holds its sha256 (with LF line endings, which `.gitattributes` keeps). `record_replay.py` made its result at the commit named there; since then only the explanation on top and `--live` were added. Both use the agent itself, so running them on a later version of the agent can give other numbers. `guard_replay.py` as well: at its measurement the guard refused 5 right answers, the present one refuses 4.

**Repeated on a later version** (`d1a042a`, `d4b5327`). Best path: every number the same. Record and replay: another form is recorded, because the agent can now finish an earlier one in the alphabet, so the four other companies are others too. The file `record_replay_local-20261224T080544213043Z.json` is **not to be used for "completed"**: the success check had learned to ask which labels were read, the replay did not say, and so no replay could pass. Its field counts are right. `-20261224T082126131386Z.json` is the same run with that repaired.

**What a reader cannot check.** `apprentice.py`: the questions it was trained on (`round2.jsonl`) were not kept, and the script had uncommitted changes when it ran. Its labels (`data/apprentice-labels-v1.json`, `data/tuning-ai-labels-v1.json`) and its result file are here. `record_replay.py local`: its run logs show every step and how each run ended, but not what the page held at the end, so "fields right" can be recounted from its result file only.
