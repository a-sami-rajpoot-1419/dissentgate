# Experiment rules and record

Every training or evaluation run on real data is recorded, **including failures**. The recorder is `src/dissentgate/recorder.py`.

## What is recorded

One line per run in `registry.jsonl`. Lines are added, never edited or removed. A correction is a new line that names the old one.

| Group | Fields |
|---|---|
| Identity | `run_id`, `time_utc`, `stage`, `corrects`, `prev_hash` (links each line to the one before) |
| Reason | `hypothesis`, `change_from` (the run it is compared with) |
| Code | `git_commit`, `uncommitted_changes`, `lockfile_hash` |
| Data | `dataset`, `dataset_hash`, `split_id`, `rows`, `is_sample`, `simulated` (delay, blocking, reviewers) |
| Setup | `model`, `config`, `seed` |
| Results | `metrics` for train, tuning and, when allowed, test; `per_period` |
| Resources | `seconds`, `peak_memory_mb`, `threads`, `hardware` |
| Outcome | `status` (completed, failed, stopped), `error`, `finding`, `decision` (keep, reject, investigate) |

`test_looks.jsonl` separately records every use of a test period or the sealed dataset: who approved it, why, and which version.

## Commit IDs before the rename

On 23 December 2026 the git history was rewritten to replace the project's former name. Every commit got a new ID; dates and the rest of the content stayed the same. The record was not edited, so runs up to that day name the old IDs. [commit-map.txt](commit-map.txt) gives the new ID for each old one.

## Before a run

1. Write the hypothesis and the measure that will decide it.
2. Commit the code. Runs with uncommitted changes are exploratory and cannot be published.
3. Use the shared split. Never create a private one.

## During development

- Change one thing at a time and compare with the best earlier run on the same split and seeds.
- Fit every learned step on training data only.
- Tune on tuning data. Test data is for the final check of a decision already made.
- Test for leaks: shuffled labels must give chance-level results, and any feature that looks too good is investigated.
- Give baselines the same tuning effort as our method.
- Save failed runs with the reason.

## Before publishing a number

- [ ] It comes from a recorded run with committed code and the full dataset
- [ ] At least five seeds, with a range
- [ ] Compared with the best single model and stacking
- [ ] Simulated parts are labelled
- [ ] The number of experiments tried is stated
- [ ] A second clean run reproduced it within the stated tolerance

The final report follows the [REFORMS checklist](https://reforms.cs.princeton.edu/) for research that uses machine learning.
