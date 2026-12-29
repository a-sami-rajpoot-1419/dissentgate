from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from dissentgate import (
    history,
    history_files,
    ideas,
    second_opinion,
    signal_check,
    signal_check_results,
)
from dissentgate.baf import DataError
from dissentgate.history import DAY, HOUR, LATE, Payments
from dissentgate.recorder import Registry


def made_up(people: int = 60, each: int = 150, seed: int = 0) -> Payments:
    """Honest cards at home, and some with a burst of far, larger payments near the end."""
    rng, n = np.random.default_rng(seed), people * each
    person = np.repeat(np.arange(people), each)
    minute = np.sort(rng.integers(0, 900 * DAY, (people, each)), axis=1).ravel()
    towns = np.array([[30.5, -110.5], [34.5, -98.5], [38.5, -90.5], [42.5, -82.5]])
    home = towns[np.arange(people) % 4] + rng.uniform(-0.4, 0.4, (people, 2))
    fraud = np.zeros(n, dtype=np.int64)
    for p in range(0, people, 2):
        at = p * each + int(rng.integers(each // 2, each - 5))
        minute[at : at + 4] = minute[at] + np.arange(4) * 5
        fraud[at : at + 4] = 1
    pay = Payments(
        card=person * 10,
        person=person,
        minute=minute,
        amount=np.where(fraud == 1, 250.0, rng.uniform(1, 60, n)),
        mode=np.where(fraud == 1, 1, rng.integers(0, 3, n)),
        trade=rng.integers(0, 8, n),
        shop=rng.integers(0, 40, n),
        place=person * 2 + fraud,
        abroad=np.zeros(n, dtype=bool),
        decline=rng.integers(0, 40, n) // 39,
        lat=home[person, 0] + 8 * fraud,
        lon=home[person, 1],
        fraud=fraud,
        pattern=np.where(fraud == 1, 4, np.where(np.arange(n) % 20 == 0, 2, 0)),
        row=np.arange(n),
    )
    return pay.sort()[0]


@pytest.fixture(autouse=True)
def few_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ideas, "THREADS", 2)


@pytest.fixture(scope="module")
def pay() -> Payments:
    return made_up()


@pytest.fixture(scope="module")
def case(pay: Payments) -> ideas.Case:
    x, names = history.facts(pay)
    rng = np.random.default_rng(0)
    train = (pay.minute < 700 * DAY) & ((pay.fraud == 1) | (rng.random(len(pay)) < 0.5))
    return ideas.Case(pay, x, names, train, pay.minute >= 700 * DAY, 0)


def test_window_sums_match_a_plain_loop(pay: Payments) -> None:
    value = pay.amount
    for window, until in ((30 * DAY, 0), (200 * DAY, LATE)):
        fast = history.before(pay.card, pay.minute, value, window, until)
        for i in range(0, len(pay), 37):
            age = pay.minute[i] - pay.minute
            old = (pay.card == pay.card[i]) & (age <= window) & (age >= until)
            old &= np.arange(len(pay)) < i
            assert fast[i] == pytest.approx(value[old].sum(), abs=1e-6)


def test_facts_and_memory_never_use_a_later_payment(pay: Payments) -> None:
    cut = pay.minute < 500 * DAY
    whole, names = history.facts(pay, block=2000)
    part, _ = history.facts(pay.take(cut))
    np.testing.assert_array_equal(whole[cut], part)
    assert "confirmed fraud" in names and not {"pattern", "fraud", "row"} & set(names)
    score = pay.amount
    np.testing.assert_array_equal(
        history.memory(pay, score)[cut], history.memory(pay.take(cut), score[cut])
    )


def test_fraud_is_known_only_after_the_delay(pay: Payments) -> None:
    x, names = history.facts(pay)
    known = x[:, names.index("confirmed fraud")]
    for i in np.flatnonzero(known)[:20]:
        old = (pay.card == pay.card[i]) & (pay.fraud == 1)
        assert pay.minute[i] - pay.minute[old].min() >= LATE
    burst = np.flatnonzero(pay.fraud)[1]
    assert known[burst] == 0


def test_the_sealed_years_are_refused() -> None:
    row = {
        "timestamp": pa.array([np.datetime64("2018-07-01T00:00", "us")]),
        "merchant_state": ["CA"],
        "merchant_city": ["X"],
    }
    with pytest.raises(DataError, match="sealed"):
        history_files.encode(pa.table(row), {})


def test_belief_rises_with_evidence_and_fades_with_time() -> None:
    card, minute = np.zeros(4, dtype=np.int64), np.array([0, 10, 20, 60 * DAY])
    b = ideas.belief(card, minute, np.array([2.0, 2.0, 0.0, 0.0]), 0.001)
    assert b[0] < b[1] and b[2] == pytest.approx(b[1], rel=0.02) and b[3] < 0.002
    other = ideas.belief(np.arange(4), minute, np.array([2.0, 2.0, 0.0, 0.0]), 0.001)
    assert other[0] == pytest.approx(other[1])  # another card starts afresh


def test_dissent_slows_the_step_only_when_members_contradict() -> None:
    log4, half = np.log(4), -np.log(2)
    steps = ideas.dissent(np.array([[log4, log4], [log4, half], [log4, 0.0]]))
    assert steps[0] == pytest.approx(2 * log4)
    assert steps[1] == pytest.approx((log4 + half) / 2)
    assert steps[2] == pytest.approx(log4)


def test_loss_counts_a_week_of_fraud_and_a_stop_ends_it(pay: Payments) -> None:
    target = ideas.loss_target(pay)
    burst = np.flatnonzero(pay.fraud)[:4]
    assert target[burst].tolist() == [4, 3, 2, 1] and target[pay.fraud == 0].sum() == 0
    nothing = np.zeros(len(pay), dtype=bool)
    stop = nothing.copy()
    stop[burst[1]] = True
    stop[np.flatnonzero(pay.fraud == 0)[0]] = True
    saved = ideas.replay_cost(pay, nothing).sum() - ideas.replay_cost(pay, stop).sum()
    assert saved == 100 * 3 - 10  # the second fraud and the two after it, minus one honest stop


def test_practice_cards_keep_the_owner_and_mark_the_stranger(pay: Payments) -> None:
    mixed, foreign = ideas.weave(pay, np.random.default_rng(0))
    assert foreign.any()
    np.testing.assert_array_equal(np.sort(mixed.row[~foreign]), pay.row)
    owner = dict(zip(pay.row.tolist(), pay.person.tolist(), strict=True))
    came_from = np.array([owner[r] for r in mixed.row[foreign].tolist()])
    assert (came_from != mixed.person[foreign]).all()
    fake, swapped = ideas.swap(pay, np.random.default_rng(0), 0.2)
    np.testing.assert_array_equal(fake.minute, pay.minute)
    assert swapped.any() and (fake.row[~swapped] == pay.row[~swapped]).all()


def test_practice_uses_no_fraud_answers(case: ideas.Case) -> None:
    first = ideas.practice(case, ideas.weave, case.judge)
    blind = replace(case, pay=history.hide_answers(case.pay))
    np.testing.assert_array_equal(first, ideas.practice(blind, ideas.weave, case.judge))


def test_every_number_finds_a_planted_theft(case: ideas.Case) -> None:
    pay = case.pay
    everything = np.ones(len(pay), dtype=bool)
    suspicion = ideas.kept_out(case, case.x, pay.fraud, everything, rounds=30)
    found = signal_check.numbers(case, suspicion, ideas.trace(pay))
    theft = case.judge & (pay.fraud == 1)
    honest = case.judge & (pay.fraud == 0)
    for name, number in found.items():
        score = signal_check.ranks(number[theft], number[honest])
        # Shops are random in this data, and its thieves look like no other honest person.
        if name in (signal_check.PLACEBO, "Trace the Leak", "Impostor School"):
            continue
        assert score > 0.7, (name, score)


def test_impostor_school_spots_strangers_on_people_it_never_saw(case: ideas.Case) -> None:
    mixed, fake = ideas.swap(case.pay, np.random.default_rng(9), 0.05)
    exam = ideas.Case(mixed, history.facts(mixed)[0], case.names, case.train, case.judge, 0)
    number = ideas.practice(exam, ideas.swap, case.judge)
    assert signal_check.ranks(number[case.judge & fake], number[case.judge & ~fake]) > 0.8


def test_second_look_never_uses_a_payment_that_has_not_happened(case: ideas.Case) -> None:
    pay = case.pay
    last = np.flatnonzero(np.r_[pay.card[1:] != pay.card[:-1], True] & ~case.train)
    x = case.x.copy()
    x[last, case.names.index("size")] = 99
    suspicion = pay.amount / 300
    before = ideas.second_look(case, suspicion, case.judge)
    after = ideas.second_look(replace(case, x=x), suspicion, case.judge)
    others = np.setdiff1d(np.arange(len(pay)), last)
    np.testing.assert_array_equal(before[others], after[others])


def test_trace_warns_about_other_cards_of_a_leaking_shop() -> None:
    n = 40  # cards 0 to 19 used shop 7, half of them went bad; everyone else shops elsewhere
    card = np.repeat(np.arange(n), 3)
    minute = np.tile([10 * DAY, 40 * DAY, 100 * DAY], n)
    shop = np.where((minute == 10 * DAY) & (card < 20), 7, 1000 + card)
    fraud = ((minute == 40 * DAY) & (card < 10)).astype(np.int64)
    zero = np.zeros(len(card), dtype=np.int64)
    pay = Payments(
        card, card, minute, zero + 1.0, zero, zero, shop, zero, zero > 0, zero,
        zero + 1.0, zero + 1.0, fraud, fraud * 5, zero,
    )  # fmt: skip
    risk = ideas.trace(pay)
    later = minute == 100 * DAY
    exposed = risk[later & (card >= 10) & (card < 20)]
    assert exposed.min() > risk[later & (card >= 20)].max()
    assert np.isnan(risk[minute == 10 * DAY]).all()


def test_caught_keeps_ties_together_and_the_promise() -> None:
    y = np.array([1, 0, 0, 0, 0, 0, 1, 0, 0])
    share, line = signal_check.caught(np.array([9, 8, 8, 8, 8, 8, 7, 1, 1.0]), y)
    assert share == 1.0 and line == 1  # seven false alarms for two frauds is still allowed
    share, line = signal_check.caught(np.array([9, 8, 8, 8, 8, 8, 8, 1, 1.0]), y * (y.cumsum() < 2))
    assert share == 1.0 and line == 9  # taking six tied payments would break the promise
    # Six honest payments share one score with the fraud, so no line keeps the promise.
    assert signal_check.caught(np.ones(7), np.array([1, 0, 0, 0, 0, 0, 0]))[0] == 0


def test_resampling_agrees_with_the_plain_measure() -> None:
    rng = np.random.default_rng(0)
    y, person = (rng.random(4000) < 0.05).astype(np.int64), rng.integers(0, 80, 4000)
    score = y + rng.normal(0, 0.8, 4000)
    times = signal_check.draws(person)[:5]
    values = signal_check.spread([score], y, person, times)
    for value, drawn in zip(values, times, strict=True):
        assert value == pytest.approx(signal_check.caught(score, y, drawn[person])[0])


def test_the_written_rule() -> None:
    zone = signal_check.zone
    assert zone([0.03, 0.02], [0.005, 0.04]) == "clear signal"
    assert zone([0.03, -0.001], [0.001, 0.04]) == "unclear"  # the halves disagree
    assert zone([0.01, 0.01], [-0.01, 0.03]) == "unclear"
    assert zone([0.001, 0.002], [0.0005, 0.004]) == "no signal"  # real, but too small to matter
    assert zone([-0.01, 0.0], [-0.02, 0.02]) == "no signal"
    assert HOUR * 24 == DAY


def test_a_whole_round_runs_and_gives_a_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pay = made_up(120, 200)
    hidden = np.random.default_rng(5).random(len(pay)) < 0.02  # not to be found
    pay = replace(
        pay,
        minute=pay.minute * 24 // 10,  # stretched over 2012 to 2017
        fraud=np.where(hidden, 1, pay.fraud),
        pattern=np.where(hidden, 4, pay.pattern),
    )
    prepared = tmp_path / "prepared.parquet"
    columns = {f.name: getattr(pay, f.name) for f in fields(Payments)}
    pq.write_table(pa.table({**columns, "held_out": np.zeros(len(pay), dtype=bool)}), prepared)
    monkeypatch.setattr(signal_check, "SEEDS", (0,))
    monkeypatch.setattr(signal_check, "RESAMPLES", 20)
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    with pytest.raises(DataError, match="fair rival"):
        signal_check.check(registry, prepared, 0)
    plan = signal_check.make_plan(signal_check.FAIR_STAGE, "Fair.", prepared, 1, {})
    with registry.run(plan) as outcome:
        outcome.metrics = {"fair": True}
    for half in (0, 1):
        signal_check.check(registry, prepared, half)
    monkeypatch.setattr(signal_check, "check_placebo", lambda gains: None)  # too few frauds here
    verdicts = signal_check.combined(registry.log.verify())
    assert {"Trip or Theft", "Loss Ahead", "Dissent sets the speed"} <= set(verdicts)
    assert {v["verdict"] for v in verdicts.values()} <= {"clear signal", "unclear", "no signal"}


def test_a_random_number_knows_nothing_about_the_training_choice() -> None:
    pay = made_up(200, 200)
    pay = replace(pay, minute=pay.minute + 700 * DAY)
    chosen = signal_check._sample(pay, "2012-01-01", "2018-07-01", 0) & (pay.fraud == 0)
    # With a shared stream every chosen honest payment had a number below 0.1.
    assert ideas.stream(0, 3).random(len(pay))[chosen].mean() == pytest.approx(0.5, abs=0.05)
    with pytest.raises(DataError, match="proves nothing"):
        signal_check.check_placebo([-0.25, -0.19])


def test_loss_ahead_stays_a_sensible_number(case: ideas.Case) -> None:
    pay, model = case.pay, ideas.loss_model(case, case.x, case.train, 0)
    score = ideas.chance(model, case.x[case.judge])
    y = pay.fraud[case.judge]
    assert (score[y == 0] > 10 / 110).mean() < 0.05 < (score[y == 1] > 10 / 110).mean()


def test_only_a_partner_with_other_eyes_helps() -> None:
    rng = np.random.default_rng(0)
    n = 6000
    y = (np.arange(n) % 20 == 0).astype(np.int64)
    person, pattern = rng.integers(0, 200, n), np.where(y == 1, 4, 0)
    first, second = y * (np.arange(n) % 40 == 0), y * (np.arange(n) % 40 == 20)

    def model(sees: np.ndarray, seed: int) -> np.ndarray:
        return 6.0 * sees + np.random.default_rng(seed).normal(size=n)

    ours = [model(first, s) for s in (1, 2)]
    partners = {
        second_opinion.NETWORK: [model(second, 3)],
        second_opinion.TWIN: [model(first, 4)],
    }
    result = second_opinion.compare(ours, partners, y, person, pattern)
    network, twin = result["partners"].values()
    assert network["gain"] > 0.1 > twin["gain"]
    assert network["repairs"] > 50 > twin["repairs"]
    assert second_opinion.verdict(result) == "clear signal"
    network["over the copies"] = [-0.01, 0.1]
    assert second_opinion.verdict(result) == "unclear"


def test_places_in_the_queue_keep_order_and_ties() -> None:
    placed = second_opinion.ranks(np.array([0.2, 0.9, 0.2, 0.1]))
    assert placed[1] > placed[0] == placed[2] > placed[3]


def test_the_pages_match_the_record() -> None:
    root = Path(__file__).parents[1]
    entries = Registry(root / "experiments/registry.jsonl", root).log.verify()
    pages = {"signal-check": signal_check_results, "second-opinion": second_opinion}
    for name, module in pages.items():
        page = (root / f"docs/results/{name}.md").read_text()
        assert module.write_report(entries) == page
