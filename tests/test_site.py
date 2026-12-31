from pathlib import Path

import pytest

from ingredient_tracker.site import DYE, MAYBE_DYE, tidy, write_parts


@pytest.mark.parametrize("name, shown", [
    ("ORIGINAL DILL WHOLES, ORIGINAL DILL", "Original Dill Wholes"),
    ("M&M'S CANDY", "M&M's Candy"),
    ("Kellogg's Pop-Tarts, 12ct", "Kellogg's Pop-Tarts, 12ct"),
    ("SHARP CHEDDAR, MILD", "Sharp Cheddar, Mild"),
    ("", ""),
])
def test_product_names_are_tidied(name, shown):
    assert tidy(name) == shown


def test_old_parts_are_removed(tmp_path):
    write_parts(tmp_path, {0: {}, 1: {}, 2: {}})
    write_parts(tmp_path, {0: {}})
    assert [f.name for f in tmp_path.iterdir()] == ["0.json"]


def test_dye_rules_match_dbt():
    macro = Path("dbt/macros/has_dye.sql").read_text().replace("\\\\", "\\")
    assert DYE.pattern in macro and MAYBE_DYE.pattern in macro
