import pytest

from app import metrics


def test_mae_and_bias():
    assert metrics.mean_abs_error([1, 2], [2, 4]) == 1.5
    assert metrics.mean_bias([3, 3], [1, 2]) == 1.5
    assert metrics.mean_bias([1, 2], [3, 3]) == -1.5


def test_pearson():
    assert metrics.pearson([1, 2, 3], [2, 4, 6]) == pytest.approx(1.0)
    assert metrics.pearson([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    assert metrics.pearson([1, 1, 1], [1, 2, 3]) is None
    assert metrics.pearson([1], [1]) is None


def test_spearman_with_ties():
    assert metrics.spearman([1, 2, 2, 3], [10, 20, 20, 30]) == pytest.approx(1.0)
    assert metrics.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)


def test_within_tolerance():
    assert metrics.within_tolerance([0.5, 0.9], [0.55, 0.5], 0.1) == 0.5
