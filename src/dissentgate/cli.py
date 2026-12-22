"""Command line: `dissentgate synthetic-run` and `dissentgate check-record`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dissentgate.models import TrainingConfig
from dissentgate.pipeline import run_synthetic
from dissentgate.recorder import AppendOnlyLog, RecordError, Registry, check_extends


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
