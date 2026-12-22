import json
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

from dissentgate.metrics import (
    calibration_error,
    describe_decisions,
    mistakes_fixed_and_added,
    recall_at_false_alarm_rate,
)
from dissentgate.models import (
    MODEL_NAMES,
    BundleError,
    ModelBundle,
    TrainingConfig,
    fit_models,
)
from dissentgate.pipeline import FRACTIONS
from dissentgate.policy import Action, Costs, Policy
from dissentgate.splits import PERIODS, time_split
from dissentgate.synthetic import make_payments

FAST = TrainingConfig(threads=2, trees=40, epochs=8)


def test_periods_are_in_order_with_the_full_gap() -> None:
    times = np.random.default_rng(0).permutation(np.repeat(np.arange(180), 20))
    parts = time_split(times, FRACTIONS, gap=5)
    for earlier, later in pairwise(PERIODS):
        assert times[parts[later]].min() - times[parts[earlier]].max() > 5
    used = np.concatenate(list(parts.values()))
    assert len(used) == len(set(used.tolist()))


def test_rows_from_the_same_moment_stay_together() -> None:
    times = np.repeat(np.arange(10), 100)
    parts = time_split(times, FRACTIONS, gap=0)
    days = [set(times[rows].tolist()) for rows in parts.values()]
    assert sum(len(day) for day in days) == len(set().union(*days))


def test_a_gap_that_empties_a_period_is_an_error() -> None:
    with pytest.raises(ValueError, match="empty"):
        time_split(np.arange(100), FRACTIONS, gap=40)


def test_training_never_sees_later_rows() -> None:
    table = make_payments(4000, 0)
    cut = 2500
    before = fit_models(table.features[:cut], table.labels[:cut], FAST)
    table.features[cut:] = 1e6
    after = fit_models(table.features[:cut], table.labels[:cut], FAST)
    for name, values in before.items():
        np.testing.assert_array_equal(values, after[name])


def test_shuffled_labels_give_chance_level_results() -> None:
    table = make_payments(12_000, 0, fraud_rate=0.2)
    labels = np.random.default_rng(3).permutation(table.labels)
    arrays = fit_models(table.features[:8000], labels[:8000], FAST)
    model = ModelBundle(arrays, Policy(0.5, 0.0))
    for column in model.scores(table.features[8000:]).T:
        caught = recall_at_false_alarm_rate(labels[8000:], column, 0.05)
        assert caught < 0.10  # chance is 0.05


def test_our_scoring_matches_the_training_library() -> None:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier

    table = make_payments(3000, 2)
    arrays = fit_models(table.features, table.labels, FAST)
    model = ModelBundle(arrays, Policy(0.5, 0.0))
    prepared = model._prepare(table.features)
    linear = LogisticRegression(alpha=FAST.logistic_alpha, max_iter=1000).fit(
        prepared, table.labels
    )
    with pytest.warns(UserWarning):
        net = MLPClassifier((FAST.hidden,), max_iter=FAST.epochs, random_state=FAST.seed)
        net.fit(prepared, table.labels)
    trees = HistGradientBoostingClassifier(
        max_iter=FAST.trees,
        max_leaf_nodes=FAST.leaves,
        learning_rate=FAST.learning_rate,
        early_stopping=False,
        random_state=FAST.seed,
    ).fit(table.features, table.labels)
    assert np.isnan(table.features).any()  # missing values must take the same path too
    for name, reference, x in (
        ("boosted_trees", trees, table.features),
        ("logistic", linear, prepared),
        ("neural_network", net, prepared),
    ):
        expected = reference.predict_proba(x)[:, 1]
        np.testing.assert_allclose(model.raw_scores(name, table.features), expected, atol=1e-7)


def test_saved_models_score_the_same_after_loading(
    trained: tuple[Path, str], bundle: ModelBundle, tmp_path: Path
) -> None:
    x = make_payments(500, 9).features
    fingerprint = bundle.save(tmp_path)
    np.testing.assert_allclose(ModelBundle.load(tmp_path, fingerprint).scores(x), bundle.scores(x))


def test_changed_model_files_are_refused(bundle: ModelBundle, tmp_path: Path) -> None:
    fingerprint = bundle.save(tmp_path)
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"block_at": 1.0, "review_at": 9.0}))
    with pytest.raises(BundleError, match="fingerprint"):
        ModelBundle.load(tmp_path, fingerprint)
    policy.unlink()
    with pytest.raises(BundleError, match="missing"):
        ModelBundle.load(tmp_path, fingerprint)


@pytest.mark.parametrize(
    ("field", "value"),
    [("left", 10**9), ("right", -5), ("left", 0), ("feature", 99), ("feature", -1), ("roots", -1)],
)
def test_trees_with_bad_links_are_refused(
    bundle: ModelBundle, tmp_path: Path, field: str, value: int
) -> None:
    changed = bundle.arrays[f"tree_{field}"].copy()
    changed[0] = value
    broken = ModelBundle({**bundle.arrays, f"tree_{field}": changed}, bundle.policy)
    # The fingerprint matches these files, so only the structure check can stop them.
    fingerprint = broken.save(tmp_path)
    with pytest.raises(BundleError, match="outside the tree"):
        ModelBundle.load(tmp_path, fingerprint)


def test_split_opinions_and_failed_models_go_to_a_person() -> None:
    scores = np.array([[0.01, 0.01, 0.01], [0.9, 0.9, 0.9], [0.0, 0.5, 1.0], [0.0, np.nan, 0.0]])
    actions = Policy(block_at=0.1, review_at=0.2).decide(scores)
    assert actions.tolist() == [Action.APPROVE, Action.BLOCK, Action.REVIEW, Action.REVIEW]


def test_a_crashing_model_gives_no_score(bundle: ModelBundle) -> None:
    arrays = {name: value for name, value in bundle.arrays.items() if name != "net_w1"}
    broken = ModelBundle(arrays, bundle.policy)
    scores = broken.scores(make_payments(5, 0).features)
    assert np.isnan(scores[:, MODEL_NAMES.index("neural_network")]).all()
    assert (broken.policy.decide(scores) == Action.REVIEW).all()


def test_review_capacity_is_respected_where_it_was_set() -> None:
    scores = np.random.default_rng(0).random((1000, 3))
    actions = Policy.fit(scores, 0.05, Costs()).decide(scores)
    assert (actions == Action.REVIEW).sum() <= 50


def test_cost_adds_up_by_hand() -> None:
    labels = np.array([1, 0, 0, 1])
    actions = np.array([Action.APPROVE, Action.BLOCK, Action.APPROVE, Action.REVIEW])
    result = describe_decisions(labels, actions, Costs())
    assert result["cost_per_1000"] == 1000 * (100 + 10 + 2) / 4
    assert result["automatic_error_rate"] == pytest.approx(2 / 3)


def test_measures_on_known_answers() -> None:
    labels = np.array([0] * 95 + [1] * 5)
    assert recall_at_false_alarm_rate(labels, labels.astype(float), 0.01) == 1.0
    assert calibration_error(labels, np.full(100, 0.5)) == pytest.approx(0.45)
    result = mistakes_fixed_and_added(
        np.array([1, 1, 0, 0]), np.array([0, 1, 1, 0]), np.array([1, 0, 0, 0])
    )
    assert (result.fixed, result.added) == (2, 1)
