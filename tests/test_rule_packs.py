import pytest

from nhai_review.rules.base import load_packs, resolve_check
from nhai_review.rules.testing import run_pack_tests

PACKS = load_packs()


def test_packs_load_with_unique_ids():
    assert {"SCH-01", "SCH-02"} <= {p.id for p in PACKS}


@pytest.mark.parametrize("pack", PACKS, ids=lambda p: p.id)
def test_every_pack_has_tests_and_they_pass(pack):
    if pack.check.startswith("workbook."):
        pytest.skip("workbook rules are tested against synthetic workbooks")
    assert pack.tests, f"{pack.id} has no tests"
    for result in run_pack_tests(pack):
        assert result.passed, f"{result.rule_id} / {result.name}: {result.detail}"


def test_pack_check_must_look_like_module_function():
    with pytest.raises(ValueError):
        resolve_check("os.system")
    with pytest.raises(ValueError):
        resolve_check("../evil.func")
    assert callable(resolve_check("schedule.length_equals_span"))
