import pytest

from ingredient_tracker.health import IMPROVED, Rules, additives_in, between, grade, items, kind_of, letter, shares


def facts(kcal, sugar, saturated_fat, sodium_mg, protein, fiber=0, carbs=30, fat=10, unit="g"):
    return dict(status="ok", kcal=kcal, sugar=sugar, saturated_fat=saturated_fat, sodium_mg=sodium_mg, protein=protein,
                fiber=fiber, carbs=carbs, fat=fat, serving_unit=unit)


def test_shares_follow_label_order_and_add_up():
    s = shares(4)
    assert s == sorted(s, reverse=True) and sum(s) == pytest.approx(100)
    assert shares(1) == [100] and shares(2) == [75, 25]


def test_items_after_less_than_two_percent_stay_small():
    found = items("Tomatoes, onions, contains less than 2% of: salt, garlic, basil")
    assert [i.name for i in found][:2] == ["TOMATOE", "ONION"] or [i.name for i in found][:2] == ["TOMATO", "ONION"]
    assert all(i.share <= 2 for i in found[2:]) and sum(i.share for i in found) == pytest.approx(100)


def test_brackets_share_what_the_outer_ingredient_has():
    filling, crust = items("FILLING (APPLES, SUGAR), CRUST (FLOUR, BUTTER)")
    assert sum(c.share for c in filling.children) == pytest.approx(filling.share)
    assert filling.children[0].name == "APPLE"


# Point totals worked out by hand from the official tables.
@pytest.mark.parametrize("what, args, category, ingredients, kind, score, letter_", [
    # 1569 kJ is 4 points; fiber 10 g is 5; protein 12.5 g is 5; saturated 1.25 g is 1.
    ("rolled oats", facts(375, 2.5, 1.25, 0, 12.5, 10), "Cereal", "WHOLE GRAIN OATS", "food", -5, "A"),
    # 1590 kJ 4, sugar 37.5 g 11, salt 1.25 g 6 = 21. Protein is not counted at 11 or more. Fiber 3.1 g 1.
    ("frosted cereal", facts(380, 37.5, 0, 500, 5, 3.1), "Cereal", "CORN, SUGAR, SALT", "food", 20, "E"),
    # 180 kJ 3, sugar 10.8 g 9.
    ("cola", facts(43, 10.8, 0, 10, 0, unit="ml"), "Soda", "CARBONATED WATER, SUGAR, CARAMEL COLOR", "drink", 12, "E"),
    ("diet cola", facts(0, 0, 0, 10, 0, unit="ml"), "Soda", "CARBONATED WATER, ASPARTAME", "drink", 4, "C"),
    # Saturated 13.6 g is 503 kJ 4; 13.6% of the fat is 1; olive oil counts as produce 5.
    ("olive oil", facts(884, 0, 13.6, 0, 0, fat=100, unit="ml"), "Vegetable & Cooking Oils", "EXTRA VIRGIN OLIVE OIL", "fat", 0, "B"),
    # 51 g is 1887 kJ 10; 63% is 9; salt 1.43 g 7.
    ("butter", facts(714, 0, 51, 571, 0, fat=81), "Butter & Spread", "CREAM, SALT", "fat", 26, "E"),
    # 1687 kJ 5, saturated 18 g 10, salt 1.61 g 8 = 23; cheese keeps its 7 protein points.
    ("cheddar", facts(403, 0, 18, 643, 25, fat=33), "Cheese", "MILK, SALT", "cheese", 16, "D"),
    # 1063 kJ 3, saturated 8 g 7, salt 0.17 g 0; protein is held to 2.
    ("ground beef", facts(254, 0, 8, 66, 17.2, fat=20), "Other Meats", "BEEF", "meat", 8, "C"),
    # 134 kJ 2, sugar 4.8 g 3, salt 0.11 g 0; protein 3.4 g 7.
    ("skim milk", facts(35, 4.8, 0.1, 45, 3.4, fat=0.1, unit="ml"), "Milk", "SKIM MILK", "drink", -2, "B"),
    # 188 kJ 3, sugar 8.4 g 7; all juice 6.
    ("orange juice", facts(45, 8.4, 0, 0, 0.7, unit="ml"), "Fruit & Vegetable Juice, Nectars & Fruit Drinks", "ORANGE JUICE", "drink", 4, "C"),
])
def test_grades_match_the_official_tables(what, args, category, ingredients, kind, score, letter_):
    g = grade(args, what, category, ingredients)
    assert (g.kind, g.score, g.grade) == (kind, score, letter_), g


@pytest.mark.parametrize("score, kind, expected", [
    (0, "food", "A"), (1, "food", "B"), (3, "food", "C"), (11, "food", "D"), (19, "food", "E"),
    (-6, "fat", "A"), (-5, "fat", "B"), (3, "fat", "C"),
    (-9, "drink", "B"), (3, "drink", "C"), (7, "drink", "D"), (10, "drink", "E"),
])
def test_grade_cutoffs(score, kind, expected):
    assert letter(score, kind) == expected


def test_only_plain_water_gets_an_a_among_drinks():
    assert grade({"status": "missing"}, "Spring Water", "Water", "SPRING WATER").grade == "A"
    flavored = grade(facts(0, 0, 0, 0, 0, unit="ml"), "Lemon Water", "Water", "CARBONATED WATER, NATURAL FLAVOR")
    assert flavored.grade == "B"


def test_kinds():
    assert kind_of("Popcorn, Peanuts, Seeds & Related Snacks", items("ALMONDS, SALT"), "g", 600) == "fat"
    assert kind_of("Popcorn, Peanuts, Seeds & Related Snacks", items("POPCORN, OIL"), "g", 500) == "food"
    assert kind_of("Powdered Drinks", items("SUGAR, COCOA"), "g", 380) == "food"
    assert kind_of("Pepperoni, Salami & Cold Cuts", items("TURKEY BREAST, WATER"), "g", 100) == "food"


@pytest.mark.parametrize("ingredients, low, high", [
    ("TOMATOES, TOMATO JUICE, SALT", 80, 100),
    ("APPLE FLAVOR, SUGAR", 0, 0),
    ("WHEAT FLOUR, SUGAR, OLIVE OIL, RAISINS", 1, 20),
    ("BLACK BEANS, WATER, SALT", 55, 70),
    ("CORN, WATER, SALT", 55, 70),
    ("SUGAR SNAP PEAS", 100, 100),
    ("POTATOES", 0, 0),
])
def test_produce_share(ingredients, low, high):
    assert low <= grade(facts(100, 1, 0, 0, 1), "x", "Canned Vegetables", ingredients).produce <= high


def test_no_grade_without_trustworthy_facts():
    assert grade({"status": "missing"}, "x", "Cereal", "OATS").status == "missing"
    assert grade(facts(357, 0, 0, 0, 0, carbs=93, fat=0), "x", "Syrups & Molasses", "MOLASSES").status == "implausible"
    assert grade(facts(0, 0, 0, 0, 0), "x", "Vitamins", "ZINC").status == "not_graded"


def test_corn_counts_as_a_vegetable_only_in_the_vegetable_aisle():
    assert grade(facts(500, 1, 2, 400, 7), "Corn Chips", "Chips, Pretzels & Snacks", "CORN, SUNFLOWER OIL, SALT").produce == 0


def test_fresh_produce_without_an_ingredient_list():
    assert grade(facts(52, 10, 0, 0, 0.3), "GALA APPLES", "Pre-Packaged Fruit & Vegetables", None).produce == 100
    assert grade(facts(77, 1, 0, 0, 2), "RUSSET POTATOES", "Pre-Packaged Fruit & Vegetables", None).produce == 0


OATS = facts(375, 2.5, 1.25, 0, 12.5, 10)


def test_whole_grains_help_only_the_improved_grade():
    whole, refined = "WHOLE GRAIN OATS", "ENRICHED WHEAT FLOUR"
    assert grade(OATS, "x", "Cereal", whole).score == grade(OATS, "x", "Cereal", refined).score
    assert grade(OATS, "x", "Cereal", whole, IMPROVED).score == grade(OATS, "x", "Cereal", refined, IMPROVED).score - 3


def test_natural_sugar_counts_half():
    fruit = facts(57, 10, 0, 0, 0) | {"added_sugar": 0}
    sweetened = facts(57, 10, 0, 0, 0) | {"added_sugar": 10}
    a, b = (grade(f, "x", "Wholesome Snacks", "APPLES, WATER", IMPROVED).score for f in (fruit, sweetened))
    assert a < b


def test_juice_gets_no_natural_sugar_discount():
    juice = facts(45, 8.4, 0, 0, 0.7, unit="ml")
    category = "Fruit & Vegetable Juice, Nectars & Fruit Drinks"
    assert grade(juice, "x", category, "ORANGE JUICE", Rules(natural=True)).score == grade(juice, "x", category, "ORANGE JUICE").score


@pytest.mark.parametrize("ingredients, found", [
    ("SUGAR, PARTIALLY HYDROGENATED SOYBEAN OIL, RED 40", {"partially hydrogenated oil", "artificial dye"}),
    ("PORK, SODIUM NITRITE", {"nitrite or nitrate"}),
    ("RED PEPPER, FULLY HYDROGENATED OIL, NATURAL FLAVOR", set()),
    ("SUGAR, NATURAL AND ARTIFICIAL FLAVORS, TBHQ", {"artificial flavor", "preservative"}),
])
def test_additives(ingredients, found):
    assert set(additives_in(ingredients)) == found


def test_points_rise_smoothly():
    assert between(1, [2, 4]) == 0 and between(3, [2, 4]) == 1.5 and between(4, [2, 4], 0.25) == pytest.approx(2)
    assert between(6, [2, 4], 0.25) == pytest.approx(2.25)


def test_the_points_add_up_to_the_score():
    for rules in (Rules(), IMPROVED):
        g = grade(facts(380, 37.5, 5, 500, 5, 3.1), "x", "Cereal", "WHOLE GRAIN CORN, SUGAR, SALT, BHT", rules)
        assert sum(g.points.values()) == pytest.approx(g.score, abs=0.02)


def test_soft_drinks_are_not_mistaken_for_alcohol():
    soda = facts(42, 0, 11.8, 0, 0)
    assert grade(soda, "Cola", "Non Alcoholic Beverages - Ready to Drink", "WATER, SUGAR").status != "not_graded"
    assert grade(soda, "Lager", "Alcoholic Beverages", "WATER, MALT").status == "not_graded"
