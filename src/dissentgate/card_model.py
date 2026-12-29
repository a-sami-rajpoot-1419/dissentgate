"""The final model as it runs live: one payment, its card's past, one chance and one decision.

Three first trees give each payment a suspicion. Five second trees see the payment, the card's past
and the suspicion of its earlier payments. A person's cards are always asked with the first trees
that never saw that person. The log-odds of the five are averaged. Needs only numpy.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from dissentgate import history
from dissentgate.history import Floats, Ints, Payments, Small
from dissentgate.policy import Action, Costs, saved_by_review
from dissentgate.recorder import file_hash
from dissentgate.trees import Arrays, BundleError, check_trees, sigmoid, tree_totals

FILES = ("trees.npz", "about.json")
RELEASED = "0b542fc3aea5e931cf4606a45ea91cdae3cd6b93acfedec2fdee6c2a383d546a"
# A person is asked when a review is expected to save more than this many points. Set once on 2017
# by `dissentgate history-review-line`; a test compares it with the record.
REVIEW_OVER = 1.1014652859288674
BACK = 20  # earlier payments of a card whose suspicion the memory can use


def decide(chance: float) -> Action:
    """Approve, block or ask a person. A chance that could not be worked out goes to a person."""
    if not np.isfinite(chance) or saved_by_review(np.array(chance)) > REVIEW_OVER:
        return Action.REVIEW
    return Action.BLOCK if chance >= Costs().block_line else Action.APPROVE


def known_now(card: Payments) -> Payments:
    """What the bank knows when the last payment arrives: only fraud confirmed in time."""
    young = card.minute[-1] - card.minute < history.LATE
    return replace(card, fraud=np.where(young, 0, card.fraud))


@dataclass(frozen=True)
class CardModel:
    first: list[Arrays]
    second: list[Arrays]
    fold: Ints  # for each known person, the first trees that never saw them
    names: list[str]
    trades: list[int]  # the shop-type code behind each number the trees know

    def suspicion(self, x: Small, person: Ints) -> Floats:
        """First look. A new person was seen by none of the trees, so any of them will do."""
        known = person < len(self.fold)
        fold = np.where(known, self.fold[np.where(known, person, 0)], person % len(self.first))
        result = np.empty(len(x))
        for k, trees in enumerate(self.first):
            asked = fold == k
            result[asked] = sigmoid(tree_totals(trees, x[asked]))
        return result

    def chance(self, full: Small) -> Floats:
        """Chance of fraud, from facts and memory."""
        return sigmoid(np.stack([tree_totals(trees, full) for trees in self.second]).mean(axis=0))

    def judge(self, card: Payments, shop: Small, earlier: Floats) -> tuple[float, float]:
        """Judge the last payment of one card. Returns the chance of fraud and its suspicion.

        `card` holds the card's payments up to now, `shop` the three facts about the shop's last
        day, and `earlier` the suspicion of every payment before this one.
        """
        x, names = history.facts(card)
        if names != self.names:
            raise BundleError("the facts are not the ones the model was trained on")
        now = x[-1:].copy()
        now[0, -len(history.SHOP) :] = shop
        past = history.memory(card, np.r_[earlier, np.nan])[-1:]
        chance = self.chance(np.column_stack([now, past]))
        return float(chance[0]), float(self.suspicion(now, card.person[-1:])[0])

    def save(self, folder: Path) -> str:
        """Write plain numbers and return the fingerprint needed to load them."""
        folder.mkdir(parents=True, exist_ok=True)
        arrays = {
            f"{part}{i}/{name}": value
            for part, models in (("first", self.first), ("second", self.second))
            for i, model in enumerate(models)
            for name, value in model.items()
        }
        np.savez_compressed(folder / FILES[0], fold=self.fold, **arrays)  # type: ignore[arg-type]
        about = {"names": self.names, "trades": self.trades}
        (folder / FILES[1]).write_text(json.dumps(about, indent=1))
        return fingerprint(folder)

    @classmethod
    def load(cls, folder: Path, expected: str) -> CardModel:
        """Load the files only if they are exactly the recorded ones."""
        if fingerprint(folder) != expected:
            raise BundleError(f"{folder}: files do not match the recorded fingerprint")
        about = json.loads((folder / FILES[1]).read_text())
        with np.load(folder / FILES[0], allow_pickle=False) as stored:
            arrays = {name: stored[name] for name in stored.files}
        width = {"first": len(about["names"]), "second": len(about["names"]) + 3}
        parts: dict[str, list[Arrays]] = {}
        for part in width:
            parts[part] = []
            count = len({name.split("/")[0] for name in arrays if name.startswith(part)})
            for i in range(count):
                start = f"{part}{i}/"
                model = {k.removeprefix(start): v for k, v in arrays.items() if k.startswith(start)}
                check_trees({**model, "fill": np.zeros(width[part])})
                parts[part].append(model)
        return cls(parts["first"], parts["second"], arrays["fold"], **about)


def fingerprint(folder: Path, files: tuple[str, ...] = FILES) -> str:
    """One value for all the files together. Any change in any of them changes it."""
    missing = [name for name in files if not (folder / name).is_file()]
    if missing:
        raise BundleError(f"{folder}: missing {', '.join(missing)}")
    return hashlib.sha256("".join(file_hash(folder / name) for name in files).encode()).hexdigest()
