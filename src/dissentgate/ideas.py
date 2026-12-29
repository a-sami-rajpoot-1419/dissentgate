"""Nine ideas, each in its simplest form: one number per payment.

These are cheap tests for signal, not finished models. Every number that learns from people is made
for people who were kept out of its training. Each uses only this payment and earlier ones.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from dissentgate import history
from dissentgate.history import DAY, HOUR, Floats, Ints, Marks, Payments, Small
from dissentgate.models import _log_odds
from dissentgate.trees import sigmoid

THREADS, FOLDS = 6, 3
KEEP = 0.1  # share of honest payments used in training; each then counts ten times
WEEK = 7 * DAY
MEMBERS = ("trees", "Trip or Theft", "Different Questions", "Thief's Script")
# Facts over many cards, and confirmed answers. Ideas that need no fraud labels do without them.
NOT_OWN = (*history.SHOP, "confirmed fraud")
PAST = (  # known before the payment itself, so a member can guess the payment from them
    "hour,weekday,minutes since last,last size,last mode,last refused,last km from home,usual size,"
    "payments 1h,payments 24h,payments 168h,payments 720h,online 24h,online 720h,swiped 72h,"
    "swiped 1440h,chip 72h,chip 1440h,far from home 24h,far from home 168h"
).split(",")


def stream(seed: int, purpose: int) -> np.random.Generator:
    """Separate random numbers for each purpose. Two steps that share a stream share a secret."""
    return np.random.default_rng([seed, purpose])


@dataclass(frozen=True)
class Case:
    """Everything one round needs. Rows are sorted by card and time."""

    pay: Payments
    x: Small
    names: list[str]
    train: Marks  # rows used for training: every fraud, and a share of honest payments
    judge: Marks
    seed: int

    @property
    def fold_of_person(self) -> Ints:
        rng = np.random.default_rng(self.seed)
        return np.asarray(rng.permutation(int(self.pay.person.max()) + 1) % FOLDS)

    @property
    def fold(self) -> Ints:
        return self.fold_of_person[self.pay.person]

    @property
    def weight(self) -> Floats:
        return np.where(self.pay.fraud == 1, 1.0, 1 / KEEP)

    def columns(self, wanted: Callable[[str], bool]) -> Ints:
        return np.array([i for i, name in enumerate(self.names) if wanted(name)])


def trees(
    x: Small, y: Ints, weight: Floats | None, seed: int, rounds: int = 250
) -> HistGradientBoostingClassifier:
    """The one setting used for every tree model here, so no idea gets extra tuning."""
    model = HistGradientBoostingClassifier(
        max_iter=rounds,
        max_leaf_nodes=31,
        learning_rate=0.06,
        min_samples_leaf=20,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=seed,
    )
    with threadpool_limits(THREADS):
        return model.fit(x, y, sample_weight=weight)


def chance(model: HistGradientBoostingClassifier, x: Small) -> Floats:
    with threadpool_limits(THREADS):
        return np.asarray(model.predict_proba(x)[:, 1], dtype=np.float64)


def kept_out(
    case: Case,
    x: Small,
    y: Ints,
    wanted: Marks,
    train: Marks | None = None,
    rounds: int = 250,
    fitted: list[HistGradientBoostingClassifier] | None = None,
) -> Floats:
    """Fraud chances from trees that never saw the person. Empty where not wanted.

    The trees are added to `fitted`, for a caller that wants to keep them.
    """
    result, fold = np.full(len(x), np.nan), case.fold
    train = case.train if train is None else train
    for k in range(FOLDS):
        inside, asked = train & (fold != k), wanted & (fold == k)
        model = trees(x[inside], y[inside], case.weight[inside], case.seed, rounds)
        result[asked] = chance(model, x[asked])
        if fitted is not None:
            fitted.append(model)
    return result


# --- Practice without fraud: Trip or Theft, and Impostor School -----------------------------------


def _states(pay: Payments) -> Ints:
    """Which area a card lives in: a rough square around its most used place."""
    home = history.homes(pay)
    lat, lon = history.pick(pay.lat, home), history.pick(pay.lon, home)
    return np.where(np.isnan(lat), -1, np.nan_to_num(lat // 4 * 1000 + lon // 4)).astype(np.int64)


def weave(pay: Payments, rng: np.random.Generator, per_card: int = 12) -> tuple[Payments, Marks]:
    """Slip one to six real payments of a stranger into a card, at their own real times.

    Half of the strangers live in the same area. Returns the new history and the foreign rows.
    """
    cards, first = np.unique(pay.card, return_index=True)
    last = np.r_[first[1:], len(pay)]
    area = _states(pay)[last - 1]
    rows, owners = [], []
    for i in range(len(cards)):
        near = np.flatnonzero((area == area[i]) & (pay.person[first] != pay.person[first[i]]))
        for _ in range(per_card):
            j = int(rng.choice(near)) if len(near) and rng.random() < 0.5 else 0
            j = j if j else int(rng.integers(len(cards)))
            if pay.person[first[j]] == pay.person[first[i]]:
                continue
            begin = int(rng.integers(pay.minute[first[i]], pay.minute[last[i] - 1] + 1))
            start = first[j] + np.searchsorted(pay.minute[first[j] : last[j]], begin)
            stop = min(int(start + rng.integers(1, 7)), int(last[j]))
            taken = np.arange(start, stop)
            taken = taken[pay.minute[taken] < begin + 3 * DAY]
            rows.append(taken)
            owners.append(np.full(len(taken), first[i]))
    guests, hosts = np.concatenate(rows), np.concatenate(owners)
    slipped = replace(pay.take(guests), card=pay.card[hosts], person=pay.person[hosts])
    mixed, order = history.join([pay, slipped]).sort()
    return mixed, order >= len(pay)


def swap(pay: Payments, rng: np.random.Generator, share: float = 0.02) -> tuple[Payments, Marks]:
    """Replace single payments by a stranger's payment from the same area, at the same moment."""
    area = _states(pay)
    by_area = np.lexsort([rng.random(len(pay)), area])
    partner = np.empty(len(pay), dtype=np.int64)
    partner[by_area] = np.roll(by_area, 1)
    fake = (rng.random(len(pay)) < share) & (pay.person[partner] != pay.person)
    source = np.where(fake, partner, np.arange(len(pay)))
    return replace(pay.take(source), card=pay.card, person=pay.person, minute=pay.minute), fake


def practice(case: Case, make: Callable[..., tuple[Payments, Marks]], wanted: Marks) -> Floats:
    """Train on made-up impostors, then ask the same question about real payments."""
    rng = stream(case.seed, 2)
    span = case.pay.minute[case.train]
    learn = case.pay.take(case.pay.minute <= span.max())
    mixed, foreign = make(history.hide_answers(learn), rng)
    x, names = history.facts(mixed)
    own = case.columns(lambda n: n not in NOT_OWN)
    if names != case.names:
        raise ValueError("the facts of practice cards and real cards differ")
    far = np.nan_to_num(x[:, names.index("km from home")]) > 100
    # Honest payments far from home count more, so that a journey is not mistaken for a stranger.
    chosen = foreign | (rng.random(len(mixed)) < np.where(far, 5, 1) * KEEP / 2)
    chosen &= mixed.minute >= span.min()
    fold = Case(mixed, x, names, chosen, chosen, case.seed).fold
    result = np.full(len(case.pay), np.nan)
    for k in range(FOLDS):
        inside, asked = chosen & (fold != k), wanted & (case.fold == k)
        model = trees(x[inside][:, own], foreign[inside].astype(np.int64), None, case.seed)
        result[asked] = chance(model, case.x[asked][:, own])
    return result


# --- Members with different questions ------------------------------------------------------------


def different_questions(case: Case, wanted: Marks) -> Floats:
    """How surprising is the way of paying, the place and the size? Will more follow at once?"""
    pay, rng = case.pay, stream(case.seed, 1)
    size = np.log1p(np.abs(pay.amount))
    far = np.nan_to_num(case.x[:, case.names.index("km from home")]) > 100
    following = np.r_[(pay.card[1:] == pay.card[:-1]) & (np.diff(pay.minute) <= HOUR), False]
    past = case.columns(lambda n: n in PAST)
    with_trade = case.columns(lambda n: n in PAST or n == "trade")
    questions = (
        (past, pay.mode, True),
        (past, (far | pay.abroad).astype(np.int64), True),
        (with_trade, np.digitize(size, np.quantile(size[case.train], [0.2, 0.5, 0.8, 0.95])), True),
        (np.arange(len(case.names)), following.astype(np.int64), False),
    )
    fold, answers = case.fold, np.full((len(pay), len(questions)), np.nan)
    learn = (pay.minute >= pay.minute[case.train].min()) & (
        pay.minute <= pay.minute[case.train].max()
    )
    learn &= rng.random(len(pay)) < KEEP / 3
    for q, (columns, truth, surprise) in enumerate(questions):
        for k in range(FOLDS):
            inside, asked = learn & (fold != k), np.flatnonzero(wanted & (fold == k))
            model = trees(case.x[inside][:, columns], truth[inside], None, case.seed, 60)
            with threadpool_limits(THREADS):
                p = model.predict_proba(case.x[asked][:, columns])
            # An answer that never came up in training has no column, so it counts as chance zero.
            happened = model.classes_ == (truth[asked][:, None] if surprise else 1)
            picked = (p * happened).sum(axis=1)
            answers[asked, q] = -np.log(np.maximum(picked, 1e-6))
    return kept_out(case, answers.astype(np.float32), pay.fraud, wanted, rounds=60)


# --- Following a card over time -------------------------------------------------------------------


def _turns(card: Ints) -> list[Ints]:
    """Rows grouped by their position within the card, so all cards move forward together."""
    new = np.r_[True, card[1:] != card[:-1]]
    position = np.arange(len(card)) - np.maximum.accumulate(np.where(new, np.arange(len(card)), 0))
    order = np.argsort(position, kind="stable")
    return np.split(order, np.flatnonzero(np.diff(position[order])) + 1)


def belief(card: Ints, minute: Ints, evidence: Floats, hazard: float) -> Floats:
    """The chance that a thief has this card. It fades when time passes without news."""
    now = np.empty(len(card))
    for turn, rows in enumerate(_turns(card)):
        prior = np.full(len(rows), hazard)
        if turn:
            fade = np.exp(-(minute[rows] - minute[rows - 1]) / WEEK)
            prior = hazard + now[rows - 1] * fade * (1 - hazard)
        now[rows] = sigmoid(_log_odds(prior) + evidence[rows])
    return now


def follow(card: Ints, start: Floats, move: Floats, emit: Floats) -> Floats:
    """The chance of each hidden step, given all payments so far (the usual forward filter)."""
    now = np.empty_like(emit)
    for turn, rows in enumerate(_turns(card)):
        prior = now[rows - 1] @ move if turn else np.broadcast_to(start, (len(rows), len(start)))
        joint = prior * emit[rows]
        now[rows] = joint / joint.sum(axis=1, keepdims=True)
    return now


def script(case: Case) -> Floats:
    """Steps of a theft: 0 none, 1 small test, 2 a try, 3 emptying the card."""
    pay = case.pay
    col = {n: case.x[:, i] for i, n in enumerate(case.names)}
    band = np.digitize(pay.amount, [0, 3, 20, 100, 300])
    gap = np.digitize(np.nan_to_num(col["minutes since last"], nan=1e9), [10, 180])
    fresh = (col["shop seen"] == 0).astype(np.int64)
    far = (np.nan_to_num(col["km from home"]) > 100).astype(np.int64)
    shape = (6, 3, 3, 2, 2, 2)
    symbol = np.ravel_multi_index(
        (band, pay.mode, gap, fresh, far, (pay.decline > 0).astype(np.int64)), shape
    )
    size = int(np.prod(shape))
    level = np.where(pay.fraud == 1, np.digitize(pay.amount, [3, 100]) + 1, 0)
    step = level.copy()
    for lag in range(1, 21):  # the furthest step reached in the last seven days
        near = (pay.card[lag:] == pay.card[:-lag]) & (pay.minute[lag:] - pay.minute[:-lag] <= WEEK)
        step[lag:] = np.maximum(step[lag:], np.where(near, level[:-lag], 0))
    times, fold = pay.minute[case.train], case.fold
    result = np.empty(len(pay))
    linked = np.r_[False, pay.card[1:] == pay.card[:-1]]
    for k in range(FOLDS):
        learn = (pay.minute >= times.min()) & (pay.minute <= times.max()) & (fold != k)
        seen, base = np.zeros((4, size)), np.bincount(symbol[learn], minlength=size) + 1.0
        stolen = np.zeros((4, size))
        for s in range(4):
            here = learn & (step == s)
            seen[s] = np.bincount(symbol[here], minlength=size)
            stolen[s] = np.bincount(symbol[here], pay.fraud[here], minlength=size)
        emit = seen + 50 * base / base.sum()
        overall = stolen.sum(axis=0) / base
        rate = (stolen + 5 * overall) / (seen + 5)
        both = np.flatnonzero(learn & linked)
        move = np.bincount(step[both - 1] * 4 + step[both], minlength=16).reshape(4, 4) + 1.0
        asked = np.flatnonzero(fold == k)
        steps = follow(
            pay.card[asked],
            np.bincount(step[learn], minlength=4) / learn.sum(),
            move / move.sum(axis=1, keepdims=True),
            (emit / emit.sum(axis=1, keepdims=True))[:, symbol[asked]].T,
        )
        result[asked] = (steps * rate[:, symbol[asked]].T).sum(axis=1)
    return result


def evidence(case: Case, number: Floats) -> Floats:
    """A member's number as evidence: how much more likely it makes fraud, on a log scale."""
    y, t = case.pay.fraud, case.train & np.isfinite(number)
    odds = np.nan_to_num(_log_odds(number))[:, None]
    fitted = LogisticRegression(max_iter=1000).fit(odds[t], y[t], sample_weight=case.weight[t])
    usual = np.average(y[t], weights=case.weight[t])
    value = odds @ fitted.coef_[0] + fitted.intercept_[0] - np.log(usual / (1 - usual))
    return np.where(np.isfinite(number), np.clip(value, -5, 5), 0.0)


def hazard(case: Case) -> float:
    """How often a theft starts: frauds with none on the card in the week before, per payment."""
    recent = history.before(case.pay.card, case.pay.minute, case.pay.fraud * 1.0, WEEK)
    t = case.train
    starts = ((case.pay.fraud == 1) & (recent == 0))[t].sum()
    return float(starts / case.weight[t].sum())


def dissent(steps: Floats) -> Floats:
    """The full step when members agree, a shorter one the more they contradict each other."""
    total = steps.sum(axis=1)
    return np.asarray(total * np.minimum(1, np.abs(total) / np.abs(steps).max(axis=1).clip(1e-9)))


# --- Two stories, shared shops, second look, future loss -----------------------------------------


def owner_or_thief(case: Case) -> Floats:
    """Does the thief's usual behaviour explain this payment better than the owner's own past?"""
    pay, result = case.pay, np.zeros(len(case.pay))
    far = np.nan_to_num(case.x[:, case.names.index("km from home")]) > 100
    parts = (
        pay.mode,
        pay.trade,
        np.digitize(pay.amount, [0, 3, 10, 30, 100, 300]),
        far.astype(np.int64),
    )
    turn, _ = history.earlier(pay.card, np.zeros(len(pay), dtype=np.int64))
    fold = case.fold
    for part in parts:
        size, (count, _) = int(part.max()) + 1, history.earlier(pay.card, part)
        for k in range(FOLDS):
            learn, asked = case.train & (fold != k), fold == k
            usual = np.bincount(part[learn], case.weight[learn], minlength=size) + 1
            usual = usual / usual.sum()
            thief = np.bincount(part[learn & (pay.fraud == 1)], minlength=size) + 5 * usual
            own = (count[asked] + 5 * usual[part[asked]]) / (turn[asked] + 5)
            result[asked] += np.log((thief / thief.sum())[part[asked]] / own)
    return np.asarray(sigmoid(result + np.log(0.005)))


def trace(pay: Payments, months: int = 30) -> Floats:
    """The worst shop this card used in the last half year, judged by other cards gone bad there.

    Renewed every 30 days, with frauds confirmed by then. Needs all cards, as shops link them.
    """
    result = np.full(len(pay), np.nan)
    month, cards = pay.minute // (months * DAY), int(pay.card.max()) + 1
    for m in range(1, int(month.max()) + 1):
        today = m * months * DAY
        recent = (pay.minute < today) & (pay.minute >= today - 180 * DAY)
        told = (pay.fraud == 1) & (pay.minute < today - history.LATE)
        told &= pay.minute >= today - history.LATE - 90 * DAY
        bad = np.bincount(pay.card[told], minlength=cards) > 0
        pairs = np.unique(pay.card[recent] * WIDE_SHOPS + pay.shop[recent])
        card, shop = pairs // WIDE_SHOPS, pairs % WIDE_SHOPS
        others = np.bincount(shop)[shop] - 1
        hit = np.bincount(shop, bad[card])[shop] - bad[card]
        expected = others * bad[np.unique(card)].mean()
        worst = np.full(cards, -np.inf)
        np.maximum.at(worst, card, (hit - expected) / np.sqrt(expected + 1))
        now = month == m
        result[now] = worst[pay.card[now]]
    return np.where(np.isfinite(result), result, np.nan)


WIDE_SHOPS = 1_000_000


def second_look(case: Case, suspicion: Floats, wanted: Marks) -> Floats:
    """Judge the last two payments again, now knowing what followed. No confirmation is needed."""
    pay, n = case.pay, len(case.pay)
    names = "size,mode,minutes since last,km from last in person,shop seen".split(",")
    news = np.column_stack(
        [case.x[:, case.columns(lambda c: c in names)], pay.decline > 0, suspicion]
    ).astype(np.float32)
    result, number = np.full(n, np.nan), np.arange(n)
    for later in (1, 2):
        # Row i is the old payment; what followed sits in the next one or two rows.
        ok = np.zeros(n, dtype=bool)
        ok[:-later] = (pay.card[later:] == pay.card[:-later]) & (
            pay.minute[later:] - pay.minute[:-later] <= WEEK
        )
        asked = np.zeros(n, dtype=bool)
        targets = number[wanted]
        targets = targets[targets >= later]
        asked[targets - later] = True
        asked &= ok
        rows = np.flatnonzero(asked | (case.train & ok))
        follow_up = [news[rows + i] for i in range(1, later + 1)]
        x = np.column_stack([case.x[rows], news[rows][:, -1:], *follow_up])
        small = Case(pay.take(rows), x, [], (case.train & ok)[rows], asked[rows], case.seed)
        again = kept_out(small, x, small.pay.fraud, asked[rows])
        old = rows[asked[rows]]
        result[old + later] = np.fmax(result[old + later], again[asked[rows]])
    return result


def loss_target(pay: Payments) -> Floats:
    """If this payment is a fraud and we let it pass: frauds on the card from now to a week on.

    Attempts on a card that the bank already blocked cost nothing, so they do not count.
    """
    costly = ((pay.fraud == 1) & (pay.pattern != 13)) * 1.0
    # The same window sum, with time running backwards.
    back = history.before(
        (pay.card.max() - pay.card)[::-1], (pay.minute.max() - pay.minute)[::-1], costly[::-1], WEEK
    )[::-1]
    return np.asarray(costly * (1 + back), dtype=np.float64)


def loss_model(case: Case, x: Small, rows: Marks, seed: int) -> HistGradientBoostingClassifier:
    """Trees where a fraud weighs as much as the frauds that would follow it within a week.

    Their odds are then expected frauds ahead against the chance of an honest owner, so the same
    trees and the same loss as the rival can be used. A model of the count itself was tried first
    and broke down: its forecasts grew without limit.
    """
    weight = np.where(case.pay.fraud == 1, loss_target(case.pay), case.weight)
    return trees(x[rows], case.pay.fraud[rows], weight[rows], seed)


def replay_cost(pay: Payments, stop: Marks) -> NDArray[np.float64]:
    """Cost of each payment when a stopped fraud ends the theft for a week.

    Assumption: we ask the owner about a stopped payment. If it was theirs, that costs 10 and the
    card goes on. If not, the card is replaced, so the thief's payments of the next week fail.
    """
    costly = (pay.fraud == 1) & (pay.pattern != 13)
    ended = history.before(pay.card, pay.minute, (stop & costly) * 1.0, WEEK) > 0
    return np.asarray(100.0 * (costly & ~stop & ~ended) + 10.0 * (stop & (pay.fraud == 0)))
