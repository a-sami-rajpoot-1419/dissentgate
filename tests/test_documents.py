"""The written documents may not hold broken links or numbers that nobody measured."""

import json
import re
from functools import cache
from pathlib import Path

import pytest

from dissentgate import benchmarks, site_data
from dissentgate.final_exam import PUBLISHED

ROOT = Path(__file__).parents[1]
DOCUMENTS = sorted(
    p
    for p in [*ROOT.glob("*.md"), *ROOT.glob("docs/**/*.md"), ROOT / "experiments/README.md"]
    if "archive" not in p.parts
)
SOURCES = [
    *ROOT.glob("docs/results/*.md"),
    *ROOT.glob("docs/data/*.md"),
    ROOT / site_data.SITE_FILE,
    ROOT / benchmarks.PAGE,
]
# Not results: the most payments we chose to ask about, and the published size of a dataset.
CHOSEN = {"0.5", "24.9"}


def without_code(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


@cache
def anchors(page: Path) -> set[str]:
    heads = re.findall(r"^#+ (.+)$", without_code(page.read_text()), re.MULTILINE)
    plain = (re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", head).lower() for head in heads)
    return {re.sub(r"[^\w\- ]", "", head).strip().replace(" ", "-") for head in plain}


@pytest.mark.parametrize("page", DOCUMENTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_links_between_documents_work(page: Path) -> None:
    for link in re.findall(r"\]\(([^)\s]+)\)", without_code(page.read_text())):
        if re.match(r"[a-z]+:", link):
            continue
        name, _, anchor = link.partition("#")
        target = (page.parent / name).resolve() if name else page
        assert target.exists(), f"{link} leads nowhere"
        if anchor and target.suffix == ".md":
            assert anchor in anchors(target), f"{link} names a missing section"


def numbers(text: str) -> set[str]:
    """Decimal numbers, without those in headings, links and references."""
    text = without_code(text).split("\n## References")[0]
    text = re.sub(r"^#.*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\]\([^)]*\)|https?://\S+|CC BY 4\.0|Apache-2\.0", "", text)
    return set(re.findall(r"(?<![\w.])\d+\.\d+(?![\w.]*\d)", text))


@pytest.mark.parametrize("name", ["README.md", "docs/REPORT.md"])
def test_every_measured_number_is_in_the_results(name: str) -> None:
    known = set[str]().union(*(numbers(p.read_text()) for p in SOURCES))
    known |= numbers((ROOT / "docs/MODEL_CARD.md").read_text())
    strange = numbers((ROOT / name).read_text()) - known - CHOSEN
    assert not strange, f"{name}: not found in any result: {sorted(strange)}"


def test_the_report_counts_every_run() -> None:
    runs = json.loads((ROOT / site_data.SITE_FILE).read_text())["runs"]
    assert f"All {runs} runs behind this report" in (ROOT / "docs/REPORT.md").read_text()


def test_an_invented_number_would_be_noticed() -> None:
    assert numbers("It caught 99.7% [here](a/1.23) under CC BY 4.0.") == {"99.7"}


def test_copied_scores_agree_with_the_ones_used_in_the_exam() -> None:
    rows = {name.split(",")[0]: values for name, *values in benchmarks.PUBLISHED}
    order = [
        *("headline", "two false alarms per catch"),
        *("with blocked-card attempts", "without test payments"),
    ]
    assert list(benchmarks.VIEWS) == order
    for column, row in enumerate(("Teacher 5M", "XGBoost with 46 hand-made facts")):
        wanted = [round(PUBLISHED[view][column] * 100, 1) for view in order]
        assert rows[row] == wanted


@pytest.mark.parametrize("name", ["README.md", "docs/REPORT.md", "docs/MODEL_CARD.md"])
def test_the_main_result_is_stated_as_recorded(name: str) -> None:
    """A wrong number can also be a right number from another table, so the headline is pinned."""
    exam = json.loads((ROOT / site_data.SITE_FILE).read_text())["exam"]
    text = (ROOT / name).read_text()
    low, high = exam["range"]
    assert f"| **{exam['caught']:.1%}** | {low:.1%} to {high:.1%} |" in text
    said = re.findall(r"caught (\d+\.\d%) of the fraud", text)
    assert set(said) <= {f"{exam['caught']:.1%}"}
