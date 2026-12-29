from pathlib import Path

from dissentgate import site_data
from dissentgate.card_model import RELEASED
from dissentgate.recorder import AppendOnlyLog

ROOT = Path(__file__).parents[1]


def test_the_site_shows_the_recorded_numbers() -> None:
    entries = AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()
    shown = (ROOT / site_data.SITE_FILE).read_text()
    assert shown == site_data.write(entries), "run: uv run dissentgate site-data"


def test_the_exam_shown_is_the_released_models() -> None:
    entries = AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()
    assert site_data._last(entries, "final-exam")["metrics"]["fingerprint"] == RELEASED
