import pytest

from nhai_review.chainage import format_chainage, parse_chainage, same_chainage


@pytest.mark.parametrize(
    "text,expected",
    [
        ("14+040", 14040.0),
        ("27+295.16m", 27295.16),
        ("116 + 670", 116670.0),
        ("Ch. 12+500", 12500.0),
        ("12.5 km", 12500.0),
        ("0+000", 0.0),
    ],
)
def test_parse_km_plus_m(text, expected):
    assert parse_chainage(text) == pytest.approx(expected)


def test_bare_numbers_need_a_unit_hint():
    assert parse_chainage("117020") is None
    assert parse_chainage(117020) is None
    assert parse_chainage("117020", plain="metres") == 117020.0
    assert parse_chainage(117020, plain="metres") == 117020.0
    assert parse_chainage("117.02", plain="km") == pytest.approx(117020.0)


@pytest.mark.parametrize("text", ["", None, "TCS-1", "100 A", "12+5", "12+0400", "abc+123"])
def test_rejects_non_chainages(text):
    assert parse_chainage(text) is None


def test_format_round_trip():
    assert format_chainage(14040) == "14+040"
    assert format_chainage(27295.16, decimals=2) == "27+295.16"
    assert format_chainage(5.5, decimals=1) == "0+005.5"
    for m in (0, 999, 1000, 56230, 172900):
        assert parse_chainage(format_chainage(m)) == m


def test_same_chainage_tolerance():
    assert same_chainage(100.0, 100.4)
    assert not same_chainage(100.0, 101.0)
    assert not same_chainage(None, 1.0)
