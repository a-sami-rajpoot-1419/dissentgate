from pathlib import Path

import pytest

from dissentgate import research_story, site_data
from dissentgate.card_model import RELEASED
from dissentgate.recorder import AppendOnlyLog

ROOT = Path(__file__).parents[1]


def test_the_site_shows_the_recorded_numbers() -> None:
    entries = AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()
    for page, text in site_data.files(entries).items():
        assert (ROOT / page).read_text() == text, f"{page}: run uv run dissentgate site-data"


def test_a_run_that_no_round_tells_about_is_refused() -> None:
    entries = AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()
    hidden = {**entries[-1], "stage": "a-quiet-failure"}
    with pytest.raises(research_story.StoryError, match="a-quiet-failure"):
        research_story.collect([*entries, hidden], site_data.COPIED)


def test_a_number_that_is_not_in_the_results_is_refused() -> None:
    pages = research_story.Pages(ROOT / research_story.RESULTS)
    assert pages.cell("final-exam", "headline", "No answers") == "86.9%"
    with pytest.raises(research_story.StoryError):
        pages.cell("final-exam", "headline", "Our dream")


def test_the_exam_shown_is_the_released_models() -> None:
    entries = AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()
    assert site_data._last(entries, "final-exam")["metrics"]["fingerprint"] == RELEASED
