"""Command line for the synthetic run, the experiment record and the research datasets."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dissentgate import (
    attention,
    attention_results,
    baf,
    baf_report,
    bottleneck,
    card_memory,
    card_memory_results,
    cards,
    cards_report,
    cards_results,
    demo_cards,
    final_exam,
    final_model,
    final_try,
    first_frauds,
    first_frauds_results,
    health,
    health_results,
    history_files,
    kaggle_entry,
    last_round,
    last_round_results,
    members,
    memory_cause,
    review_line,
    rolling,
    second_opinion,
    signal_check,
    signal_check_results,
    site_data,
    stage2,
    stage2_report,
    stage3,
    stage3_report,
    witness_gate,
    witnesses,
    witnesses_results,
)
from dissentgate.datasets import BAF, CARDS, Dataset
from dissentgate.models import TrainingConfig
from dissentgate.pipeline import run_synthetic
from dissentgate.recorder import AppendOnlyLog, RecordError, Registry, TestLooks, check_extends

REGISTRY = Path("experiments/registry.jsonl")
LOOKS = Path("experiments/test_looks.jsonl")
RAW = {
    "baf": Path("data/raw/baf/Base.zip"),
    "cards": Path("data/raw/ieee/ieee-fraud-detection.zip"),
}
PREPARED = {
    "baf": Path("data/prepared/baf-base.parquet"),
    "cards": Path("data/prepared/cards.parquet"),
}
HISTORY = Path("data/raw/cardhistory"), Path("data/prepared/cardhistory.parquet")
SCORES = {"baf": Path("artifacts/stage3"), "cards": Path("artifacts/stage3-cards")}


def _prepare(data: str, accepted: bool) -> int:
    raw, prepared = RAW[data], PREPARED[data]
    if data == "cards":
        if not raw.exists():
            print(f"Accept the rules at {cards.PAGE}, download all files and save them as {raw}")
            return 1
        cards.prepare(raw, prepared)
    else:
        if not raw.exists():
            if not accepted:
                print(f"Read the terms at {baf.PAGE}\n{baf.LICENCE}\nThen add --accept-licence.")
                return 1
            print("Downloading about 86 MB from Kaggle.")
            baf.download(raw)
        baf.prepare(raw, prepared)
    print(f"Checked and saved {prepared}")
    return 0


def _write(page: Path, text: str) -> int:
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(text)
    print(f"Wrote {page}")
    return 0


def _research(options: argparse.Namespace) -> int:
    """Commands named after a dataset: `baf-...` or `cards-...`."""
    data, step = options.command.split("-", 1)
    if step == "prepare":
        return _prepare(data, getattr(options, "accept_licence", False))
    registry = Registry(REGISTRY, Path.cwd())
    entries = registry.log.verify()
    if step == "models-report":
        return _write(Path("docs/results/stage-2.md"), stage2_report.write_report(entries))
    if step == "consensus-report":
        if data == "cards":
            return _write(
                Path("docs/results/stage-3-cards.md"), cards_results.write_report(entries)
            )
        return _write(Path("docs/results/stage-3.md"), stage3_report.write_report(entries))

    if step == "last-report":
        page = Path("docs/results/stage-3-last-round.md")
        return _write(page, last_round_results.write_report(entries))

    source: Dataset = {"baf": BAF, "cards": CARDS}[data]
    prepared, folder = PREPARED[data], SCORES[data]
    parts = (baf if data == "baf" else cards).load_development(prepared)
    if step == "report":
        text = (
            baf_report.write_report(parts, baf.month_sizes(prepared), baf.BASE)
            if data == "baf"
            else cards_report.write_report(parts, cards.period_sizes(prepared), cards.BASE)
        )
        return _write(Path(f"docs/data/{data}.md"), text)
    if step == "tune":
        stage2.tune(registry, parts, source=source)
    elif step == "rounds":
        stage2.more_rounds(registry, parts, source)
    elif step == "train":
        stage2.train(registry, parts, options.version)
    elif step in ("scores", "last-scores"):
        tuned = stage2.tuned_config(entries, source=source)
        # On cards, period 4 is scored only once a method has earned its confirmation.
        months = {"last-scores": (4,), "scores": (1, 2, 3) if data == "cards" else None}[step]
        rolling.make_all(registry, parts, tuned, folder, source, months)
    elif step == "unseen-scores":
        last_round.make_unseen(
            registry, parts, stage2.tuned_config(entries, source=source), folder, source
        )
    elif step in ("health-fits", "health-rounds", "health-limit", "health-saved"):
        tuned = stage2.tuned_config(entries, source=source)
        if step == "health-fits":
            health.fits(registry, parts, tuned, folder, source)
        elif step == "health-rounds":
            health.rounds(registry, parts, tuned, source)
        elif step == "health-limit":
            health.input_limit(registry, parts, tuned, folder, source)
        else:
            health.saved_scores(registry, parts, folder, tuned)
    elif step == "repair":
        bottleneck.repair(registry, parts, stage2.tuned_config(entries, source=source), folder)
    elif step in ("cost-split", "cost-split-repaired"):
        bottleneck.cost_split(registry, parts, folder, source, step.endswith("repaired"))
    elif step == "cause":
        card_memory.cause(registry, parts, stage2.tuned_config(entries, source=source), folder)
    elif step == "memory":
        tuned = stage2.tuned_config(entries, source=source)
        card_memory.memory_scores(registry, parts, tuned, folder)
    elif step == "memory-cost":
        card_memory.costs(registry, parts, folder)
    elif step == "memory-cause":
        memory_cause.run(registry, parts, stage2.tuned_config(entries, source=source), folder)
    elif step == "witnesses":
        witnesses.make_scores(registry, parts, stage2.tuned_config(entries, source=source), folder)
    elif step == "witnesses-compare":
        witnesses.compare(registry, parts, folder)
    elif step == "witnesses-last":
        witness_gate.compare(registry, parts, folder)
    elif step == "first-frauds":
        tuned = stage2.tuned_config(entries, source=source)
        first_frauds.make_scores(registry, parts, tuned, folder)
        first_frauds.study(registry, parts, folder)
    elif step == "attention":
        tuned = stage2.tuned_config(entries, source=source)
        attention.make_scores(registry, parts, tuned, folder)
        attention.compare(registry, parts, folder)
    elif step == "last-combine":
        last_round.search(registry, parts, folder, source)
    elif step == "members":
        last = max(stage3.CHOICE_MONTHS)
        scores = stage3.load_months(entries, parts, folder, last, source)
        tuned = stage2.tuned_config(entries, source=source)
        members.try_members(registry, parts, scores, tuned, source)
    else:
        steps = {
            "combine": stage3.search,
            "ceiling": stage3.ceiling,
            "scaling": stage3.scaling,
            "confirm": stage3.confirm,
        }
        steps[step](registry, parts, folder, source)
    return 0


def _history(options: argparse.Namespace) -> int:
    """Commands on the card history data."""
    raw, prepared = HISTORY
    step = options.command.removeprefix("history-")
    if step == "prepare":
        history_files.prepare(raw, prepared)
        print(f"Checked and saved {prepared}, without the sealed test years")
        return 0
    if step == "final-export":
        final_try.export(prepared, Path("artifacts/final-try"))
        return 0
    if step == "demo-cards":
        models = Path("artifacts/final-model/train")
        print(demo_cards.export(prepared, raw, models, Path("artifacts/demo-cards")))
        return 0
    registry = Registry(REGISTRY, Path.cwd())
    if step == "report":
        text = signal_check_results.write_report(registry.log.verify())
        done = _write(Path("docs/results/signal-check.md"), text)
        pages = (
            ("second-opinion", second_opinion),
            ("final-try", final_try),
            ("final-model", final_model),
        )
        for name, module in pages:
            page = module.write_report(registry.log.verify())
            done = _write(Path(f"docs/results/{name}.md"), page) or done
        entries = registry.log.verify()
        if any(
            e["stage"] == final_exam.STAGE and e["metrics"].get("step") == "exam" for e in entries
        ):
            done = (
                _write(Path("docs/results/final-exam.md"), final_exam.write_report(entries)) or done
            )
        return done
    if step == "fair-rival":
        signal_check.fair_rival(registry, prepared, raw / "scores")
    elif step == "final-model":
        final_model.run(registry, prepared, raw, Path("artifacts/final-model"), options.step)
    elif step == "final-exam":
        final_exam.run(
            registry,
            TestLooks(LOOKS),
            prepared,
            raw,
            Path("artifacts/final-model"),
            Path("artifacts/final-exam"),
            options.step,
            options.approved_by,
        )
    elif step == "review-line":
        review_line.run(registry, prepared, Path("artifacts/final-exam/practice.npz"))
    elif step == "final-try":
        final_try.run(registry, prepared, Path("artifacts/final-try/returned"))
    elif step == "second-opinion":
        second_opinion.run(registry, prepared, raw / "scores")
    elif step == "why-better":
        signal_check.why_better(registry, prepared)
    else:
        signal_check.check(registry, prepared, options.half)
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
    commands.add_parser("baf-report", help="write the BAF data report")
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
    for data in ("baf", "cards"):
        commands.add_parser(f"{data}-health-fits", help="overfitting, and whether more rows help")
        commands.add_parser(f"{data}-health-rounds", help="trees on seen and later rows by size")
        commands.add_parser(f"{data}-health-limit", help="effect of capping extreme inputs")
        commands.add_parser(
            f"{data}-cost-split", help="how much cost the models and consensus cause"
        )
    commands.add_parser("cards-repair", help="score again with capped inputs")
    commands.add_parser("cards-cost-split-repaired", help="the same split with repaired models")
    commands.add_parser("health-report", help="write the health check from the record")
    commands.add_parser("memory-report", help="write the card memory results from the record")
    commands.add_parser("attention-report", help="write the page on reviews and attention")
    commands.add_parser("first-frauds-report", help="write the first fraud study from the record")
    commands.add_parser("witnesses-report", help="write the witness results from the record")
    commands.add_parser("cards-witnesses", help="train one model and three separate witnesses")
    commands.add_parser("cards-witnesses-compare", help="compare all ways of combining them")
    commands.add_parser(
        "cards-witnesses-last", help="the card witness speaks only on cards with confirmed fraud"
    )
    commands.add_parser(
        "cards-attention", help="reviewers with mistakes, and trees that attend to first frauds"
    )
    commands.add_parser("cards-first-frauds", help="study why first frauds are missed")
    commands.add_parser("cards-health-saved", help="error per day and per kind of payment")
    for step, what in {
        "prepare": "check and convert the card payment data",
        "report": "write the card data report",
        "tune": "choose settings on period 3 and record every try",
        "rounds": "give the best trees more rounds, judged on period 3",
        "scores": "make the base scores for periods 1 to 3",
        "last-scores": "make the base scores for period 4, only before confirming",
        "combine": "compare ways of combining, on periods 2 and 3",
        "ceiling": "most that weighting the models could ever save",
        "scaling": "check that a saving is not only a badly scaled baseline",
        "members": "test whether other kinds of model add something",
        "consensus-report": "write the card results from the record",
        "unseen-scores": "score training rows with models that had not seen them",
        "last-combine": "compare every method again, corrected with those scores",
        "last-report": "write the results of the last round from the record",
        "confirm": "judge the chosen settings on period 4, once",
        "cause": "test whether the trees recognise cards, with whole cards kept out",
        "memory": "train the trees on clean facts and on a memory of each card",
        "memory-cost": "what clean facts and card memory cost against the best trees",
        "memory-cause": "find out why card memory won here and lost on Kaggle",
    }.items():
        commands.add_parser(f"cards-{step}", help=what)
    commands.add_parser("history-prepare", help="check the card histories, drop the test years")
    commands.add_parser("history-fair-rival", help="compare our trees with the published ones")
    commands.add_parser("history-why-better", help="look for a leak behind our trees' lead")
    commands.add_parser("history-second-opinion", help="join our trees with the published network")
    commands.add_parser("history-final-export", help="write the data and notebook for Kaggle")
    commands.add_parser("history-final-try", help="join our trees with our own network")
    final = commands.add_parser("history-final-model", help="rehearse, or train and save the model")
    final.add_argument("step", choices=tuple(final_model.ENDS))
    exam = commands.add_parser("history-final-exam", help="the one test on the sealed years")
    exam.add_argument("step", choices=tuple(final_exam.PAPERS))
    exam.add_argument("--approved-by", default="", help="needed to open the sealed years, once")
    commands.add_parser("site-data", help="write the website's numbers from the record")
    commands.add_parser("history-demo-cards", help="save the example cards of the live demo")
    commands.add_parser("history-review-line", help="set when the live model asks a person")
    entry = commands.add_parser("kaggle-entry", help="rehearse, or write the file for Kaggle")
    entry.add_argument("step", choices=("rehearse", "enter"))
    entry.add_argument("--approved-by", required=True, help="who opened the reserved periods")
    ideas = commands.add_parser("history-check", help="test every idea on one half of the people")
    ideas.add_argument("half", type=int, choices=(0, 1))
    commands.add_parser("history-report", help="write the pages on card histories from the record")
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

    if options.command == "health-report":
        entries = AppendOnlyLog(REGISTRY).verify()
        return _write(Path("docs/results/health-check.md"), health_results.write_report(entries))
    if options.command == "memory-report":
        entries = AppendOnlyLog(REGISTRY).verify()
        return _write(
            Path("docs/results/card-memory.md"), card_memory_results.write_report(entries)
        )

    if options.command == "attention-report":
        entries = AppendOnlyLog(REGISTRY).verify()
        return _write(
            Path("docs/results/reviews-and-attention.md"), attention_results.write_report(entries)
        )
    if options.command == "first-frauds-report":
        entries = AppendOnlyLog(REGISTRY).verify()
        return _write(
            Path("docs/results/first-frauds.md"), first_frauds_results.write_report(entries)
        )
    if options.command == "witnesses-report":
        entries = AppendOnlyLog(REGISTRY).verify()
        return _write(Path("docs/results/witnesses.md"), witnesses_results.write_report(entries))

    if options.command == "kaggle-entry":
        try:
            kaggle_entry.run(
                Registry(REGISTRY, Path.cwd()),
                TestLooks(LOOKS),
                PREPARED["cards"],
                RAW["cards"],
                Path("artifacts/kaggle-entry"),
                options.step,
                options.approved_by,
            )
        except baf.DataError as error:
            print(f"Data problem: {error}", file=sys.stderr)
            return 1
        return 0

    if options.command == "site-data":
        entries = AppendOnlyLog(REGISTRY).verify()
        done = [_write(page, text) for page, text in site_data.files(entries).items()]
        return max(done)
    if options.command.startswith(("baf-", "cards-", "history-")):
        try:
            return (_history if options.command.startswith("history-") else _research)(options)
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
    print(f"Model files: {options.output}, fingerprint {fingerprint}")
    return 0
