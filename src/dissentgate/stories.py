"""Example cards for the live demo, judged by the final model exactly as in the tests.

The cards are simulated and hand-picked, so they show how the model behaves and not how good it is.
A visitor may change the last payment, which is then judged as if it had arrived that way.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

import numpy as np

from dissentgate import history
from dissentgate.card_model import CardModel, decide, fingerprint, known_now
from dissentgate.history import Floats, Payments, Small
from dissentgate.policy import Action
from dissentgate.trees import BundleError

FILES = ("cards.npz", "stories.json")
RELEASED = "34905403242031282fd07ba630b8fa0f1a38774d896db4f2e6d93cfde3ff181a"
WAYS = ("chip", "swipe", "online")
ONLINE = WAYS.index("online")
NEW_SHOP = -1  # no card in the data has this shop, so it is new to everyone


class UnknownStory(ValueError):
    """The story, step or choice does not exist. The message is safe to show."""


@dataclass(frozen=True)
class Changes:
    """What a visitor changed about the payment. None keeps the original."""

    amount: float | None = None
    way: str | None = None
    shop_type: str | None = None
    place: str | None = None
    minutes_after_last: int | None = None

    def __bool__(self) -> bool:
        return any(getattr(self, f.name) is not None for f in fields(self))


@dataclass(frozen=True)
class Verdict:
    chance: float
    action: Action
    milliseconds: float


@dataclass(frozen=True)
class StoryBook:
    model: CardModel
    pay: Payments
    suspicion: Floats  # of every payment the memory may look back at
    shop: Small  # the three facts about the shop's last day, across all cards
    about: dict[str, Any]

    @classmethod
    def load(cls, folder: Path, model: CardModel, expected: str) -> StoryBook:
        if fingerprint(folder, FILES) != expected:
            raise BundleError(f"{folder}: example cards do not match the recorded fingerprint")
        with np.load(folder / FILES[0], allow_pickle=False) as stored:
            pay = Payments(**{f.name: stored[f.name] for f in fields(Payments)})
            suspicion, shop = stored["suspicion"], stored["shop_facts"]
        return cls(model, pay, suspicion, shop, json.loads((folder / FILES[1]).read_text()))

    def step(self, story: str, step: int) -> tuple[int, int]:
        """The rows of the card's first payment and of the payment asked about."""
        found = next((s for s in self.about["stories"] if s["id"] == story), None)
        if found is None:
            raise UnknownStory("That story does not exist.")
        if not 0 <= step < len(found["steps"]):
            raise UnknownStory(f"That story has {len(found['steps'])} payments, counted from 0.")
        row = int(found["first_row"]) + step
        return int(np.searchsorted(self.pay.card, self.pay.card[row])), row

    def judge(self, story: str, step: int, changes: Changes, *, memory: bool = True) -> Verdict:
        card, shop, earlier = self.asked(story, step, changes, memory=memory)
        began = time.perf_counter()
        chance, _ = self.model.judge(card, shop, earlier)
        spent = 1000 * (time.perf_counter() - began)
        return Verdict(chance, decide(chance), spent)

    def asked(
        self, story: str, step: int, changes: Changes, *, memory: bool = True
    ) -> tuple[Payments, Small, Floats]:
        """The card as the model gets it. Without memory the payment stands alone."""
        first, row = self.step(story, step)
        rows = np.arange(first if memory else row, row + 1)
        card, shop = self.change(self.pay.take(rows), self.shop[row], changes)
        return known_now(card), shop, self.suspicion[rows[:-1]]

    def clues(self, story: str, step: int, changes: Changes) -> dict[str, float | None]:
        """A few of the facts the model gets, in units people know. Not the reasons it used."""
        card, _, earlier = self.asked(story, step, changes)
        x, names = history.facts(card)
        seen = dict(zip(names, x[-1].tolist(), strict=True))
        worst = history.memory(card, np.r_[earlier, np.nan])[-1, 0]
        return {
            "usual_amount": _number(np.expm1(seen["usual size"])),
            "minutes_since_last": _number(seen["minutes since last"]),
            "payments_24h": _number(seen["payments 24h"]),
            "tiny_24h": _number(seen["tiny 24h"]),
            "km_from_home": _number(seen["km from home"]),
            "times_at_shop": _number(seen["shop seen"]),
            "worst_suspicion_24h": _number(worst),
        }

    def change(self, card: Payments, shop: Small, changes: Changes) -> tuple[Payments, Small]:
        """The same card, with its last payment made in another way."""
        new: dict[str, Any] = {}
        if changes.amount is not None:
            new["amount"] = changes.amount
        if changes.minutes_after_last is not None and len(card) > 1:
            new["minute"] = card.minute[-2] + changes.minutes_after_last
        if changes.shop_type is not None:
            kind = next((k for k in self.about["shop_types"] if k["id"] == changes.shop_type), None)
            if kind is None:
                raise UnknownStory("That type of shop is not on the list.")
            new |= {"trade": kind["trade"], "shop": NEW_SHOP}
            shop = np.zeros_like(shop)
        way = card.mode[-1] if changes.way is None else WAYS.index(changes.way)
        new["mode"] = way
        place = changes.place
        if place not in (None, "home", *(p["id"] for p in self.about["places"])):
            raise UnknownStory("That place is not on the list.")
        if way == ONLINE:
            place = "online" if card.mode[-1] != ONLINE else None
        elif place is None and np.isnan(card.lat[-1]):
            place = "home"
        if place is not None:
            new |= self.place(card, place)
        columns = {}
        for name, value in new.items():
            column = getattr(card, name).copy()
            column[-1] = value
            columns[name] = column
        return replace(card, **columns), shop

    def place(self, card: Payments, place: str) -> dict[str, Any]:
        columns = ("place", "lat", "lon", "abroad")
        if place == "home":
            row = history.homes(card)[-1]
            if row < 0:
                # A card without a past has no usual place yet, so the largest city stands in.
                return self.place(card, self.about["places"][0]["id"])
            return {name: getattr(card, name)[row] for name in columns}
        found = next(p for p in self.about["places"] if p["id"] == place)
        return {name: np.nan if found[name] is None else found[name] for name in columns}


def _number(value: float | Floats) -> float | None:
    """None where the model sees nothing, such as the distance of an online payment."""
    return None if np.isnan(value) else round(float(value), 4)
