import pytest

from nhai_review.values import parse_lhs_rhs, parse_number


@pytest.mark.parametrize(
    "text,expected",
    [
        ("550", 550.0),
        ("1,220", 1220.0),
        ("10.00", 10.0),
        ("(12.5)", -12.5),
        ("-3", -3.0),
        (5, 5.0),
        (".5", 0.5),
    ],
)
def test_parse_number(text, expected):
    assert parse_number(text) == pytest.approx(expected)


@pytest.mark.parametrize("text", [None, "", "-", "NA", "n/a", "TCS-1", "12 km", True])
def test_parse_number_rejects(text):
    assert parse_number(text) is None


def test_lhs_rhs_composite():
    assert parse_lhs_rhs("10.00 (LHS)/\n7.50 (RHS)") == {"lhs": 10.0, "rhs": 7.5}
    assert parse_lhs_rhs("10.00 LHS / 7.5 RHS") == {"lhs": 10.0, "rhs": 7.5}
    assert parse_lhs_rhs("5.50") == {"both": 5.5}
    assert parse_lhs_rhs("wide") is None
    assert parse_lhs_rhs(None) is None
