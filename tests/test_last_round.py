"""The rule of the last round: beat the trees in both forms, on both periods."""

from dissentgate.last_round import passed


def test_a_method_must_beat_both_forms_of_the_trees_on_both_periods() -> None:
    costs = {
        "raw": {"2": [100.0, 102.0], "3": [90.0, 90.0]},
        "trees": {"2": [120.0, 120.0], "3": [80.0, 80.0]},
        "stacking": {"2": [95.0, 95.0], "3": [85.0, 85.0]},  # loses to the corrected trees
        "ours": {"2": [95.0, 106.0], "3": [79.0, 79.0]},  # wins on average over seeds
    }
    assert passed(costs) == ["ours"]
    costs["ours"]["2"] = [101.0, 101.0]  # a tie is not a win
    assert passed(costs) == []
