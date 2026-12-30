# Repeat or check this work

Pick the level that fits your question. You need Linux or macOS and [uv](https://docs.astral.sh/uv/).

| Level | It answers | You need |
|---|---|---|
| [1. Check](#level-1-check-the-record-and-the-model) | Was anything changed after the fact? | Minutes, no dataset |
| [2. Rebuild](#level-2-rebuild-the-final-model) | Does the recipe give the same model? | A 302 MB download and 11 GB of free memory |
| [3. Rerun](#level-3-rerun-the-research) | Do the experiments give the same results? | All datasets and about a day of computer time |

Start with a copy of the project:

```bash
git clone https://github.com/a-sami-rajpoot-1419/dissentgate && cd dissentgate
```

```bash
uv sync --locked
```

## Level 1: check the record and the model

**The record.** Each line holds a fingerprint of the line before it, so a changed or missing line is found:

```bash
uv run dissentgate check-record experiments/registry.jsonl
```

**The published numbers.** This writes the website's numbers, [Methods](METHODS.md) and [Benchmarks](BENCHMARKS.md) again from the record. Nothing should change:

```bash
uv run dissentgate site-data && git diff --stat
```

**The model.** The build downloads the [released files](https://github.com/a-sami-rajpoot-1419/dissentgate/releases/tag/model-v1) and stops if a fingerprint differs. The service checks them again when it starts:

```bash
docker build -t dissentgate .
```

The [README](../README.md#try-it) shows how to run it.

**The program.** All tests use made-up data:

```bash
uv run pytest
```

## Level 2: rebuild the final model

1. Get the 13 files `part-00.parquet` to `part-12.parquet` from the [dataset's page](https://huggingface.co/datasets/toloka/CardHistory-Fraud/tree/main/data) and put them in `data/raw/cardhistory/`.
2. Put [`city_geo.json`](https://github.com/Toloka/CardHistory-Fraud/blob/main/generator/city_geo.json) in the same folder.
3. Check the files and prepare them. Payments from the sealed years are dropped here:

```bash
uv run dissentgate history-prepare
```

4. Train and save the model:

```bash
uv run dissentgate history-final-model train
```

5. Compare your two files with the released ones:

```bash
sha256sum artifacts/final-model/train/*
```

| File | SHA-256 of the released file |
|---|---|
| `trees.npz` | `ed9de778346c3b5807fd21e1906f7a2d49996bebe174dd37a0990a64596a9191` |
| `about.json` | `8686be80ee167b62a7c7714ed509e27dd7013fc434f487a79311653ef6df231f` |

**We did this ourselves** on 29 December 2026, from a fresh copy with a clean install. Both files came out identical, byte for byte. Steps 3 and 4 took under 6 minutes and at most 10.4 GB of memory. The run is `20261229T135526-a1683662` in the record.

It was the same laptop as the first time. On another kind of processor, tiny rounding differences may give a different fingerprint. Then compare the results on the last screen: 90.1% of 141 frauds caught in June 2018.

**The final exam.** The program allows one exam, and the record shows it was used. To judge the model on those years yourself, work in your own copy, empty `experiments/test_looks.jsonl` there and run:

```bash
uv run dissentgate history-final-exam exam --approved-by "your name"
```

It accepts only the released model, so use the released files in `artifacts/final-model/train/` if yours differ. It needs about 12 GB of memory and half an hour. We have not run it a second time, because our own rules forbid it. A repeat checks our arithmetic. It is not a new exam, because the result is already known.

## Level 3: rerun the research

| Dataset | How to get it | Prepare it with |
|---|---|---|
| BAF | Downloaded for you. [Non-commercial licence](data/baf.md) | `uv run dissentgate baf-prepare --accept-licence` |
| IEEE-CIS | Accept the [Kaggle rules](https://www.kaggle.com/competitions/ieee-fraud-detection/rules), then save all files as `data/raw/ieee/ieee-fraud-detection.zip` | `uv run dissentgate cards-prepare` |
| CardHistory-Fraud | See level 2 | `uv run dissentgate history-prepare` |

Each round in [Methods](METHODS.md) links to its results page. That page names the runs, and each run in the record holds its settings, seed and code version. To list all commands:

```bash
uv run dissentgate --help
```

**Before you start**

- New runs are added to the record in your copy. Commit your code first, or the run is marked as exploratory.
- Commits from 23 December 2026 or earlier have new names. [commit-map.txt](../experiments/commit-map.txt) links old to new.
- One network was trained on Kaggle's free graphics cards with [`kaggle/train_network.py`](../kaggle/train_network.py). The local commands only prepare its input and judge its output.
- Kaggle's scores were read from its website. No command here can repeat that step.

## What has been repeated so far

| Check | Result |
|---|---|
| Same seed, same numbers, on BAF | Passed. No difference in any measure. See [stage 2](results/stage-2.md) |
| Saved model against the training library | Passed. Scores differ by at most 4e-16. See [final model](results/final-model.md) |
| Clean install and all tests | Run on every change by GitHub |
| Rebuilding the final model from a fresh copy | Passed. Both files are identical. Same laptop, 29 December 2026 |
| Final exam, second time | Not run |
| Whole research, second time | Not run |
| Repeated by someone outside the project | Not yet. [Tell us](https://github.com/a-sami-rajpoot-1419/dissentgate/issues) if you do |

## Judge your own model on the same payments

Use the benchmark's own [evaluation script](https://github.com/Toloka/CardHistory-Fraud) and its published split. Train only on payments before the test period, and state whether your model gets fraud answers from the test years. That choice alone moved our result from 86.9% to 90.8%.
