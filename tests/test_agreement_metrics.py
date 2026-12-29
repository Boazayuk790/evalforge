import pytest

from app import metrics


def test_cohens_kappa_matches_textbook_example():
    a = ["y"] * 25 + ["n"] * 25
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert metrics.cohens_kappa(a, b) == pytest.approx(0.4)


def test_cohens_kappa_perfect_and_undefined():
    assert metrics.cohens_kappa([1, 2, 3, 1], [1, 2, 3, 1]) == pytest.approx(1.0)
    assert metrics.cohens_kappa([1, 1, 1], [1, 1, 1]) is None


def test_weighted_kappa_penalizes_near_misses_less():
    cats = list(range(11))
    human = [2, 5, 9, 3, 7]
    near = metrics.cohens_kappa([3, 5, 8, 3, 7], human, cats, "quadratic")
    far = metrics.cohens_kappa([8, 5, 2, 3, 7], human, cats, "quadratic")
    assert near > 0.9 and far < 0 and near > far


def test_kappa_input_validation():
    with pytest.raises(ValueError):
        metrics.cohens_kappa([1, 2], [1])
    with pytest.raises(ValueError):
        metrics.cohens_kappa([1], [1], weighting="cubic")


def test_percent_agreement():
    assert metrics.percent_agreement([1, 2, 3, 4], [1, 2, 0, 0]) == 0.5


N = None
CODERS = [  # Krippendorff's published example: 4 coders, 12 units, some missing
    [1, 2, 3, 3, 2, 1, 4, 1, 2, N, N, N],
    [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, N, 3],
    [N, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, N],
    [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, N],
]
UNITS = [[c[i] for c in CODERS if c[i] is not None] for i in range(12)]


def test_krippendorff_alpha_matches_published_values():
    assert metrics.krippendorff_alpha(UNITS, "nominal") == pytest.approx(0.743, abs=1e-3)
    assert metrics.krippendorff_alpha(UNITS, "interval") == pytest.approx(0.849, abs=1e-3)


def test_krippendorff_alpha_edge_cases():
    assert metrics.krippendorff_alpha([[1, 1], [5, 5], [3, 3]]) == pytest.approx(1.0)
    assert metrics.krippendorff_alpha([[2, 2], [2, 2]]) is None  # no variation: undefined
    assert metrics.krippendorff_alpha([[1], [2], [3]]) is None  # nothing pairable
    assert metrics.krippendorff_alpha([[1, 2], [2, 1], [1, 2], [2, 1]], "nominal") < 0  # systematic disagreement
    with pytest.raises(ValueError):
        metrics.krippendorff_alpha([[1, 2]], "ordinal")
