"""Append-only record of experiments and of every look at a test period.

Each line stores the hash of the line before it, so an edited or deleted entry is detectable.
The rules this enforces are in experiments/README.md.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

GENESIS = "0" * 64
MAX_DEVELOPMENT_LOOKS = 3
MAX_SEALED_LOOKS = 1

Decision = Literal["keep", "reject", "investigate"]


class RecordError(RuntimeError):
    """The record is damaged, or a rule about it was about to be broken."""


def _digest(line: str) -> str:
    return hashlib.sha256(line.encode()).hexdigest()


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


class AppendOnlyLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def lines(self) -> list[str]:
        if not self.path.exists():
            return []
        text = self.path.read_text()
        if text and not text.endswith("\n"):
            raise RecordError(f"{self.path}: last line is incomplete")
        return text.splitlines()

    def verify(self) -> list[dict[str, Any]]:
        """Return all entries, or raise if any line was changed, removed or reordered."""
        return self._parse(self.lines())

    def _parse(self, lines: list[str]) -> list[dict[str, Any]]:
        previous, entries = GENESIS, []
        for number, line in enumerate(lines, start=1):
            try:
                entry = json.loads(line)
            except json.JSONDecodeError as error:
                raise RecordError(f"{self.path}:{number}: not valid JSON") from error
            if not isinstance(entry, dict) or entry.get("prev_hash") != previous:
                raise RecordError(f"{self.path}:{number}: the record was altered before this line")
            entries.append(entry)
            previous = _digest(line)
        return entries

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Hold the log so that reading it and adding to it is one step."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.with_suffix(".lock").open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    def append_locked(self, entry: dict[str, Any]) -> None:
        lines = self.lines()
        self._parse(lines)
        previous = _digest(lines[-1]) if lines else GENESIS
        line = json.dumps({**entry, "prev_hash": previous}, sort_keys=True, allow_nan=False)
        with self.path.open("a") as handle:
            handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def append(self, entry: dict[str, Any]) -> None:
        with self.locked():
            self.append_locked(entry)


def check_extends(older: str, newer: str) -> None:
    """Raise unless `newer` is `older` with lines added at the end."""
    if not newer.startswith(older):
        raise RecordError("recorded lines were edited or removed; add a correction instead")


def _git(root: Path, *args: str) -> str | None:
    result = subprocess.run(  # noqa: S603 - fixed program, arguments come from this module
        ["git", *args],  # noqa: S607
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


@dataclass(frozen=True)
class RunPlan:
    """Everything that must be known before a run starts."""

    stage: str
    hypothesis: str
    dataset: str
    dataset_hash: str
    split_id: str
    rows: int
    is_sample: bool
    simulated: list[str]
    model: str
    config: dict[str, Any]
    seed: int
    threads: int
    change_from: str | None = None
    corrects: str | None = None

    def __post_init__(self) -> None:
        if not self.hypothesis.strip():
            raise RecordError("write the hypothesis before the run")


@dataclass
class RunOutcome:
    """Filled in while the run is in progress."""

    metrics: dict[str, Any] = field(default_factory=dict)
    per_period: list[dict[str, Any]] = field(default_factory=list)
    finding: str = ""
    decision: Decision = "investigate"


class Registry:
    def __init__(self, path: Path, root: Path) -> None:
        self.log = AppendOnlyLog(path)
        self.root = root

    @contextmanager
    def run(self, plan: RunPlan) -> Iterator[RunOutcome]:
        """Record a run whether it finishes, fails or is interrupted."""
        # Checked first, so a damaged record stops us before hours of work, not after.
        self.log.verify()
        run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
        commit = _git(self.root, "rev-parse", "HEAD")
        # The record grows with every run, so it is not counted as a code change.
        changes = _git(
            self.root, "status", "--porcelain", "--", ".", ":(exclude)experiments/*.jsonl"
        )
        lockfile = self.root / "uv.lock"
        base = {
            "run_id": run_id,
            "time_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            **plan.__dict__,
            "git_commit": commit,
            # Unknown counts as changed: we cannot prove the code was committed.
            "uncommitted_changes": commit is None or changes is None or bool(changes),
            "lockfile_hash": file_hash(lockfile) if lockfile.exists() else None,
            "hardware": f"{platform.machine()}, {os.cpu_count()} threads, {platform.system()}",
            "python": platform.python_version(),
        }
        outcome, started, status, error = RunOutcome(), time.perf_counter(), "completed", None
        try:
            yield outcome
        except Exception as problem:
            status, error = "failed", f"{type(problem).__name__}: {problem}"[:500]
            raise
        except BaseException as problem:
            status, error = "stopped", type(problem).__name__
            raise
        finally:
            # Linux reports kilobytes, macOS bytes. This is the peak of the whole process.
            unit = 1024**2 if sys.platform == "darwin" else 1024
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / unit
            self.log.append(
                {
                    **base,
                    **outcome.__dict__,
                    "status": status,
                    "error": error,
                    "seconds": round(time.perf_counter() - started, 2),
                    "peak_memory_mb": round(peak, 1),
                }
            )


def publishable(entry: dict[str, Any]) -> list[str]:
    """Reasons why this run may not support a published number. Empty means none found."""
    reasons = []
    if entry["status"] != "completed":
        reasons.append("the run did not complete")
    if entry["uncommitted_changes"]:
        reasons.append("the code was not committed")
    if entry["is_sample"]:
        reasons.append("it used a sample of the data")
    if entry["dataset"] == "synthetic":
        reasons.append("the data is synthetic")
    return reasons


class TestLooks:
    """Budgeted access to test periods and to the sealed dataset."""

    __test__ = False  # not a pytest class

    def __init__(self, path: Path) -> None:
        self.log = AppendOnlyLog(path)

    def open(
        self, *, dataset: str, sealed: bool, approved_by: str, reason: str, version: str
    ) -> int:
        """Record one look and return how many remain. Raises when none are left."""
        if not (approved_by.strip() and reason.strip() and version.strip()):
            raise RecordError("a test look needs an approver, a reason and a version")
        limit = MAX_SEALED_LOOKS if sealed else MAX_DEVELOPMENT_LOOKS
        with self.log.locked():
            used = sum(entry["dataset"] == dataset for entry in self.log.verify())
            if used >= limit:
                raise RecordError(f"{dataset}: all {limit} allowed test looks are used")
            self.log.append_locked(
                {
                    "time_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                    "dataset": dataset,
                    "sealed": sealed,
                    "approved_by": approved_by,
                    "reason": reason,
                    "version": version,
                }
            )
        return limit - used - 1
