import pytest

from ingredient_tracker.allergens import listed, new_allergens


@pytest.mark.parametrize("old, new, added, found", [
    ("SUGAR, OATS.", "SUGAR, OATS, NONFAT MILK.", ["NONFAT MILK"], ["milk"]),
    ("SUGAR, WHEY.", "SUGAR, WHEY (MILK).", ["WHEY (MILK)"], []),  # both mean milk
    ("SUGAR, OATS. MAY CONTAIN MILK.", "SUGAR, OATS, MILK.", ["MILK"], []),  # it was mentioned
    ("SUGAR, OATS.", "SUGAR, OATS. FREE OF MILK, FISH, AND SOY.", ["FISH", "SOY"], []),
    ("SUGAR, OATS.", "SUGAR, OATS, SOYBEAN OIL.", ["SOYBEAN OIL"], []),  # refined oil is not labeled as soy
    ("SUGAR, OIL (CANOLA).", "SUGAR, OIL (CANOLA AND/OR SOYBEAN).", ["SOYBEAN"], []),
    ("SUGAR, SOYLECITHIN.", "SUGAR, SOY LECITHIN.", ["SOY LECITHIN"], []),  # run together
    ("SUGAR, CANOLA OIL, SALT, BAKING SODA (SOD", "SUGAR, CANOLA OIL, SALT, BAKING SODA (SODIUM BICARBONATE), EGGS.", ["EGGS"], []),  # cut off
    ("SUGAR, OATS.", "SUGAR, OATS, VEGAN CHEDDAR FLAVOR.", ["VEGAN CHEDDAR FLAVOR"], []),
    ("TOMATOES, SALT.", "TOMATOES, SALT, MUSHROOMS (OYSTER, PORCINI).", ["OYSTER"], []),
    ("SEE PACKAGE", "MILK, SUGAR.", ["MILK"], []),
    (None, "MILK", ["MILK"], []),
    ("FLOUR, WATER.", "WHEAT FLOUR, WATER, SESAME SEEDS.", ["SESAME SEEDS", "WHEAT FLOUR"], ["sesame"]),  # flour was probably wheat
])
def test_new_allergens(old, new, added, found):
    assert new_allergens(old, new, added) == found


def test_a_note_in_brackets_does_not_hide_the_rest():
    sure, mentioned = listed("SUNFLOWER SEEDS (ROASTED IN SAME FACILITY AS PEANUTS), WHEAT GLUTEN, SALT")
    assert "wheat" in sure and "peanut" not in sure and "peanut" in listed("SEEDS (ROASTED IN A SHARED FACILITY WITH PEANUTS), SALT")[1]


def test_free_of_stops_before_real_ingredients():
    assert "milk" in listed("FREE OF PRESERVATIVES, MILK, SUGAR")[0]
