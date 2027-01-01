from datetime import date

import pytest

from ingredient_tracker.guard import problems

LAST = {"records": 2_000_000, "products": 442_131, "newest": "2026-10-22", "changes": 54_164, "graded": 409_937, "swapped": 327_126,
        "new_compared": 0, "new_real": 0}
NOW = LAST | {"records": 2_002_500, "products": 442_900, "newest": "2026-11-19", "changes": 54_400, "graded": 410_300, "new_compared": 340, "new_real": 235}
TODAY = date(2026, 12, 7)


def test_a_normal_month_is_safe():
    assert problems(NOW, LAST, False, TODAY) == []
    assert problems(LAST, LAST, False, TODAY) == []


@pytest.mark.parametrize("change, reason", [
    ({"products": 442_130}, "products fell"), ({"records": 1_999_999}, "records fell"), ({"graded": 400_000}, "graded fell"),
    ({"swapped": 200_000}, "swapped fell"), ({"records": 2_050_000}, "far more than in any month"), ({"newest": "2027-03-01"}, "newest record"),
    ({"newest": "2026-09-24"}, "newest record"), ({"new_real": 20}, "6% of the new"), ({"new_real": 335}, "99% of the new")])
def test_odd_numbers_are_not_published(change, reason):
    found = problems(NOW | change, LAST, False, TODAY)
    assert len(found) == 1 and reason in found[0]


def test_a_full_load_may_bring_many_records_and_few_changes_say_nothing():
    assert problems(NOW | {"records": 2_050_000}, LAST, True, TODAY) == []
    assert problems(NOW | {"new_compared": 10, "new_real": 10}, LAST, False, TODAY) == []
