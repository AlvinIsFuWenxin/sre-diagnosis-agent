import pytest

from sre_agent.eval import separation


def test_perfectly_separated_scores_give_auc_one_and_a_clean_threshold():
    result = separation(answerable=[0.9, 0.8], unanswerable=[0.3, 0.2])

    assert result.auc == 1.0
    assert (result.true_positive_rate, result.true_negative_rate) == (1.0, 1.0)
    assert 0.3 < result.threshold <= 0.8


def test_overlapping_scores_are_measured_not_hidden():
    result = separation(answerable=[0.9, 0.8, 0.7], unanswerable=[0.5, 0.4, 0.75])

    assert result.auc == pytest.approx(
        8 / 9
    )  # 8 of the 9 answerable/unanswerable pairs ordered right
    assert result.balanced_accuracy == pytest.approx(5 / 6)


def test_identical_scores_are_a_coin_flip():
    result = separation(answerable=[0.5, 0.5], unanswerable=[0.5, 0.5])

    assert result.auc == 0.5


def test_empty_input_is_rejected():
    with pytest.raises(ValueError):
        separation(answerable=[], unanswerable=[0.1])
