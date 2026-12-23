import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from dissentgate.cli import main
from dissentgate.recorder import (
    AppendOnlyLog,
    RecordError,
    Registry,
    RunPlan,
    TestLooks,
    publishable,
)


def plan(**changes: object) -> RunPlan:
    values = {
        "stage": "test", "hypothesis": "It works.", "dataset": "synthetic", "dataset_hash": "0",
        "split_id": "s", "rows": 1, "is_sample": False, "simulated": [], "model": "m",
        "config": {}, "seed": 0, "threads": 1,
    }  # fmt: skip
    return RunPlan(**{**values, **changes})  # type: ignore[arg-type]


def test_a_failed_run_is_recorded_and_still_raises(tmp_path: Path) -> None:
    registry = Registry(tmp_path / "r.jsonl", tmp_path)
    with pytest.raises(ValueError, match="broken"), registry.run(plan()) as outcome:
        outcome.metrics["partial"] = 1
        raise ValueError("broken")
    [entry] = registry.log.verify()
    assert entry["status"] == "failed"
    assert entry["error"] == "ValueError: broken"
    assert entry["metrics"] == {"partial": 1}


def test_an_interrupted_run_is_recorded(tmp_path: Path) -> None:
    registry = Registry(tmp_path / "r.jsonl", tmp_path)
    with pytest.raises(KeyboardInterrupt), registry.run(plan()):
        raise KeyboardInterrupt
    assert registry.log.verify()[0]["status"] == "stopped"


@pytest.mark.parametrize("damage", ["edit", "delete", "reorder", "truncate"])
def test_changes_to_the_record_are_detected(tmp_path: Path, damage: str) -> None:
    log = AppendOnlyLog(tmp_path / "r.jsonl")
    for number in range(3):
        log.append({"n": number})
    lines = log.path.read_text().splitlines()
    if damage == "edit":
        lines[1] = lines[1].replace('"n": 1', '"n": 9')
    elif damage == "delete":
        del lines[1]
    elif damage == "reorder":
        lines[1], lines[2] = lines[2], lines[1]
    text = "\n".join(lines) + "\n"
    log.path.write_text(text[:-5] if damage == "truncate" else text)
    with pytest.raises(RecordError):
        log.verify()
    with pytest.raises(RecordError):
        log.append({"n": 3})


def test_removing_the_last_line_needs_the_older_copy_to_be_caught(tmp_path: Path) -> None:
    log, older = AppendOnlyLog(tmp_path / "r.jsonl"), tmp_path / "older.jsonl"
    log.append({"n": 0})
    log.append({"n": 1})
    older.write_text(log.path.read_text())
    assert main(["check-record", str(log.path), "--older", str(older)]) == 0
    log.path.write_text(log.path.read_text().splitlines()[0] + "\n")
    assert main(["check-record", str(log.path)]) == 0
    assert main(["check-record", str(log.path), "--older", str(older)]) == 1


def test_deleting_the_whole_record_is_caught(tmp_path: Path) -> None:
    older = tmp_path / "older.jsonl"
    AppendOnlyLog(older).append({"n": 0})
    assert main(["check-record", str(tmp_path / "gone.jsonl"), "--older", str(older)]) == 1


def test_simultaneous_writers_do_not_lose_entries(tmp_path: Path) -> None:
    log = AppendOnlyLog(tmp_path / "r.jsonl")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: log.append({"n": n}), range(40)))
    assert sorted(entry["n"] for entry in log.verify()) == list(range(40))


def test_uncommitted_code_blocks_publishing(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        command = ["git", *identity, "-c", "core.hooksPath=/dev/null", *args]
        subprocess.run(command, cwd=tmp_path, check=True, capture_output=True)  # noqa: S603

    git("init")
    (tmp_path / ".gitignore").write_text("*.lock\n")
    git("add", ".")
    git("commit", "-m", "start")
    registry = Registry(tmp_path / "experiments/registry.jsonl", tmp_path)
    for _ in range(2):  # the second run sees a record that has already grown
        with registry.run(plan(dataset="real")):
            pass
    (tmp_path / "new.py").write_text("changed = True\n")
    with registry.run(plan(dataset="real")):
        pass
    first, second, dirty = registry.log.verify()
    assert publishable(first) == publishable(second) == []
    assert publishable(dirty) == ["the code was not committed"]


def test_a_run_needs_a_hypothesis() -> None:
    with pytest.raises(RecordError, match="hypothesis"):
        plan(hypothesis=" ")


@pytest.mark.parametrize(("sealed", "limit"), [(True, 1), (False, 3)])
def test_test_looks_run_out(tmp_path: Path, sealed: bool, limit: int) -> None:
    looks = TestLooks(tmp_path / "looks.jsonl")
    request = {"dataset": "d", "approved_by": "owner", "reason": "final", "version": "v1"}
    for remaining in reversed(range(limit)):
        assert looks.open(sealed=sealed, **request) == remaining
    with pytest.raises(RecordError, match="allowed test looks are used"):
        looks.open(sealed=sealed, **request)
    assert len(looks.log.verify()) == limit


def test_a_test_look_needs_an_approver(tmp_path: Path) -> None:
    with pytest.raises(RecordError, match="approver"):
        TestLooks(tmp_path / "l").open(
            dataset="d", sealed=True, approved_by="", reason="r", version="v"
        )


def test_invalid_numbers_are_refused(tmp_path: Path) -> None:
    log = AppendOnlyLog(tmp_path / "r.jsonl")
    with pytest.raises(ValueError, match="Out of range"):
        log.append({"score": float("nan")})
    assert log.verify() == []


def test_entries_hold_every_documented_field(trained: tuple[Path, str]) -> None:
    entry = json.loads((trained[0] / "registry.jsonl").read_text())
    documented = Path(__file__).parents[1] / "experiments" / "README.md"
    table = documented.read_text().split("## What is recorded")[1].split("`test_looks.jsonl`")[0]
    names = {
        name
        for row in table.splitlines()
        if row.startswith("| ") and not row.startswith("| Group")
        for name in row.split("|")[2].split("`")[1::2]
    }
    assert len(names) > 20
    assert names <= entry.keys()
