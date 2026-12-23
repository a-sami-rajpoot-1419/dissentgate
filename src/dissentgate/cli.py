"""Command line for the synthetic run, the experiment record and the BAF data."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dissentgate import baf, members, rolling, stage2, stage2_report, stage3, stage3_report
from dissentgate.baf_report import write_report
from dissentgate.models import TrainingConfig
from dissentgate.pipeline import run_synthetic
from dissentgate.recorder import AppendOnlyLog, RecordError, Registry, check_extends

RAW = Path("data/raw/baf/Base.zip")
PREPARED = Path("data/prepared/baf-base.parquet")
REGISTRY = Path("experiments/registry.jsonl")
SCORES = Path("artifacts/stage3")


def _baf(options: argparse.Namespace) -> int:
    if options.command == "baf-report":
        parts = baf.load_development(PREPARED)
        options.output.parent.mkdir(parents=True, exist_ok=True)
        options.output.write_text(write_report(parts, baf.month_sizes(PREPARED), baf.BASE))
        print(f"Wrote {options.output}")
        return 0
    if options.command in ("baf-models-report", "baf-consensus-report"):
        page, write = {
            "baf-models-report": (Path("docs/results/stage-2.md"), stage2_report.write_report),
            "baf-consensus-report": (Path("docs/results/stage-3.md"), stage3_report.write_report),
        }[options.command]
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(write(Registry(REGISTRY, Path.cwd()).log.verify()))
        print(f"Wrote {page}")
        return 0
    if options.command == "baf-scores":
        registry = Registry(REGISTRY, Path.cwd())
        tuned = stage2.tuned_config(registry.log.verify())
        rolling.make_all(registry, baf.load_development(PREPARED), tuned, SCORES)
        return 0
    if options.command in ("baf-combine", "baf-ceiling", "baf-confirm"):
        steps = {
            "baf-combine": stage3.search,
            "baf-ceiling": stage3.ceiling,
            "baf-confirm": stage3.confirm,
        }
        step = steps[options.command]
        step(Registry(REGISTRY, Path.cwd()), baf.load_development(PREPARED), SCORES)
        return 0
    if options.command == "baf-members":
        registry, parts = Registry(REGISTRY, Path.cwd()), baf.load_development(PREPARED)
        entries = registry.log.verify()
        data = stage3.load_months(entries, parts, SCORES, last=max(stage3.CHOICE_MONTHS))
        members.try_members(registry, parts, data, stage2.tuned_config(entries))
        return 0
    if options.command in ("baf-tune", "baf-train"):
        registry, parts = Registry(REGISTRY, Path.cwd()), baf.load_development(PREPARED)
        if options.command == "baf-tune":
            stage2.tune(registry, parts)
        else:
            stage2.train(registry, parts, options.version)
        return 0
    if not RAW.exists():
        if not options.accept_licence:
            print(f"Read the terms at {baf.PAGE}\n{baf.LICENCE}\nThen add --accept-licence.")
            return 1
        print("Downloading about 86 MB from Kaggle.")
        baf.download(RAW)
    baf.prepare(RAW, PREPARED)
    print(f"Checked and saved {PREPARED}")
    return 0


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dissentgate")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("synthetic-run", help="train and evaluate on made-up data")
    run.add_argument("--output", type=Path, default=Path("artifacts/synthetic"))
    run.add_argument("--rows", type=int, default=20_000)
    run.add_argument("--seed", type=int, default=0)
    check = commands.add_parser("check-record", help="verify that no recorded run was altered")
    check.add_argument("path", type=Path)
    check.add_argument("--older", type=Path, help="earlier copy that must be unchanged")
    prepare = commands.add_parser("baf-prepare", help="download, check and convert the BAF data")
    prepare.add_argument("--accept-licence", action="store_true", help=baf.LICENCE)
    report = commands.add_parser("baf-report", help="write the BAF data report")
    report.add_argument("--output", type=Path, default=Path("docs/data/baf.md"))
    commands.add_parser("baf-tune", help="choose settings on month 3 and record every try")
    train = commands.add_parser("baf-train", help="train and record one version of the models")
    train.add_argument("version", choices=list(stage2.VARIANTS))
    commands.add_parser("baf-models-report", help="write the stage 2 results from the record")
    commands.add_parser("baf-scores", help="make the month by month base scores for stage 3")
    commands.add_parser("baf-combine", help="compare ways of combining, on months 2 and 3")
    commands.add_parser("baf-ceiling", help="most that weighting the models could ever save")
    commands.add_parser("baf-members", help="test whether other kinds of model add something")
    commands.add_parser("baf-consensus-report", help="write the stage 3 results from the record")
    commands.add_parser("baf-confirm", help="judge the chosen settings on month 4, once")
    options = parser.parse_args(arguments)

    if options.command == "check-record":
        try:
            entries = AppendOnlyLog(options.path).verify()
            if options.older:
                newer = options.path.read_text() if options.path.exists() else ""
                check_extends(options.older.read_text(), newer)
        except RecordError as error:
            print(f"Record check failed: {error}", file=sys.stderr)
            return 1
        print(f"{options.path}: {len(entries)} entries, unaltered")
        return 0

    if options.command.startswith("baf-"):
        try:
            return _baf(options)
        except baf.DataError as error:
            print(f"Data problem: {error}", file=sys.stderr)
            return 1

    # Made-up runs stay out of experiments/, which holds real results only.
    registry = Registry(options.output / "registry.jsonl", Path.cwd())
    config = TrainingConfig(seed=options.seed)
    fingerprint = run_synthetic(registry, options.output, options.rows, config)
    last = registry.log.verify()[-1]
    print("Made-up data. These numbers only show that the pipeline works.")
    print(json.dumps(last["metrics"]["test"], indent=2))
    print(f"{last['seconds']} s, peak memory {last['peak_memory_mb']} MB")
    print(f"DISSENTGATE_BUNDLE_DIR={options.output}")
    print(f"DISSENTGATE_BUNDLE_HASH={fingerprint}")
    return 0
