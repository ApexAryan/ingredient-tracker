"""Each case is a real pattern seen in USDA labels."""
import pytest

from ingredient_tracker.parser import compare, parse


@pytest.mark.parametrize("old,new", [
    ("PEANUTS, SUGAR.", "Peanuts, Sugar"),
    ("INGREDIENTS: SUGAR, SALT", "Sugar, Salt."),
    ("MADE FROM PEANUTS, SUGAR, CONTAINS 2% OR LESS OF: SALT.", "Peanuts, Sugar, Contains 2% Or Less Of: Salt."),
    ("SUGAR, CONTAINS 2 PERCENT OR LESS OF: SALT", "SUGAR, LESS THAN 2% OF: SALT"),
    ("FLOUR (THIAMINE MONONITRATE, FOLIC ACID)", "FLOUR (THIAMIN MONONITRATE, FOLIC ACID)"),
    ("NONFAT MILK, VITAMIN D3", "FAT FREE MILK, VITAMIN D3"),
    ("RICE, BHA (TO HELP PROTECT FLAVOR)", "RICE, BHA (PRESERVES FRESHNESS)"),
    ("SUGAR, SODIUM BICARBONATE", "SUGAR, BAKING SODA"),
    ("OATS, SALT. MAY CONTAIN: SOY.", "OATS, SALT."),
    ("OATS, MILK. CONTAINS: MILK.", "OATS, MILK"),
    ("SUGAR, YELLOW 5.<br><b>&nbsp;", "SUGAR, YELLOW 5"),
    ("SUGAR, FD&C RED NO. 40", "SUGAR, RED 40"),
])
def test_formatting_is_not_a_change(old, new):
    assert compare(old, new).kind == "format"


def test_order_and_wording():
    assert compare("SUGAR, SALT, OATS", "OATS, SUGAR, SALT").kind == "order"
    assert compare("OATS, SUGAR, SALT", "OATS, SUGAR, SEA SALT").kind == "format"
    assert compare("OATS, WATER, HONEY", "OATS, SPRING WATER, HONEY").kind == "wording"
    assert compare("OATS, SUGAR, SOY LECITHIN", "OATS, SUGAR, SOY LECITIHN").kind == "wording"


@pytest.mark.parametrize("old,new,added,removed", [
    ("PLUMS, SUGAR, CITRIC ACID, SODIUM CITRATE", "Plums, Sugar, Citric Acid", [], ["SODIUM CITRATE"]),
    ("SUGAR, SALT, HONEY", "SUGAR, SALT, HONEY, VINEGAR", ["VINEGAR"], []),
    # Dyes listed after a sentence that starts "Contains 2% or less of" must still be read.
    ("Sugar, Oats, Corn Syrup. Contains 2% or less of: Salt, Color (yellow 5 & 6).",
     "Sugar, Oats, Corn Syrup. Contains 2% or less of: Salt, Color (beta-carotene).",
     ["BETA CAROTENE"], ["YELLOW 5", "YELLOW 6"]),
    ("SUGAR, OATS, RED 3", "SUGAR, OATS, RED 40", ["RED 40"], ["RED 3"]),
])
def test_real_changes(old, new, added, removed):
    c = compare(old, new)
    assert (c.kind, c.added, c.removed) == ("change", added, removed)


def test_allergen_statement_is_ignored_but_ingredient_change_is_found():
    c = compare("RICE, SUGAR, WHEY (MILK). CONTAINS: MILK.", "RICE, SUGAR. CONTAINS: SOY.")
    assert c.kind == "change" and c.removed == ["WHEY", "MILK"]


def test_blank_and_rewrite():
    assert compare("", "SUGAR").kind == "blank"
    assert compare("SUGAR, OATS, SALT", "BEEF, WATER, PEPPER").kind == "rewrite"
    assert parse(None) == []


@pytest.mark.parametrize("intro", ["Contains 2% or less of", "Contains: 2% or less of", "Contains less than 2% of", "Contains <2% of"])
def test_small_amount_section_is_never_cut_off(intro):
    assert parse(f"Sugar, Oats. {intro}: Salt, Red 40.") == ["SUGAR", "OAT", "SALT", "RED 40"]


@pytest.mark.parametrize("old,new", [
    ("SUGAR, YELLOW 5, BLUE 1 AND CARNAUBA WAX", "SUGAR, CARNAUBA WAX, YELLOW 5, BLUE 1"),         # "and" separates
    ("OATS, BLUEBERRY PUREE, BLACKBERRY PUREE", "OATS, BLUEBERRY PUREE BLACKBERRY PUREE"),         # missing comma
    ("OATS, ONION GARLIC SEA SALT, HONEY", "OATS, ONION, GARLIC, SEA SALT, HONEY"),
    ("TOMATO CONCENTRATE, SUGAR", "TOMATO CONCENTRATE (WATER, TOMATO PASTE), SUGAR"),             # more detail
    ("CORN SYRUP, CREAM, SUGAR", "CARAMEL (CORN SYRUP, CREAM, SUGAR)"),                           # new group name
    ("TOMATOES, CALCIUM CHLORIDE (FIRMING AID)", "TOMATOES, CALCIUM CHLORIDE"),                   # job, not food
    ("MILK, SUGAR. 6 LIVE AND ACTIVE CULTURES: S. THERMOPHILUS, L. CASEI.", "MILK, SUGAR"),
    ("SUGAR, BHT", "SUGAR, BHT._x000D_CONTAINS: SOY."),
    ("DOUGH: FLOUR, WATER", "FLOUR, WATER"),
    ("CHOCOLATE LIQUOR, SUGAR", "COCOA MASS, SUGAR"),
    ("MILK, SALT, HAM", "MILK, SALT, HAM. OUR CHEESE IS MADE FROM MILK THAT IS RBST FREE."),
    ("APPLE JUICE (FILTERED WATER, APPLE JUICE CONCENTRATE), SALT", "WATER SUFFICIENT TO RECONSTITUTE APPLE JUICE CONCENTRATE, SALT"),
    ("OATS, CARAMEL COLOR. VITAMINS AND MINERALS: IRON", "OATS, CARAMEL COLOR VITAMINS AND MINERALS: IRON"),
])
def test_label_style_is_not_a_change(old, new):
    assert not compare(old, new).is_real
    assert not compare(new, old).is_real


@pytest.mark.parametrize("old,new", [
    ("MILK, SUGAR, KOSHER GELATIN", "MILK, SUGAR, GELATIN"),
    ("MILK, SUGAR, WHEY (MILK)", "MILK, SUGAR"),
    ("WATER, HIGH FRUCTOSE CORN SYRUP, SALT", "WATER, CORN SYRUP, SALT"),
    ("OLIVES, CREAM CHEESE (MILK, LACTIC ACID CULTURE)", "OLIVES, CREAM CHEESE (MILK, LACTIC ACID CULTURE), LACTIC ACID"),
    ("WATER, POTASSIUM BENZOATE AND POTASSIUM SORBATE, SUCRALOSE", "WATER, SODIUM BENZOATE AND POTASSIUM SORBATE, SUCRALOSE"),
    ("PEPPERS, SALT, SPICES AND GARLIC", "PEPPERS, SALT, SPICES"),
    ("SUGAR, OATS, NATURAL AND ARTIFICIAL FLAVOR", "SUGAR, OATS, NATURAL FLAVOR"),
    ("SUGAR, OATS, COLOR (RED 40, BLUE 1)", "SUGAR, OATS, COLOR (BEET JUICE)"),
])
def test_small_but_real_changes_are_found(old, new):
    assert compare(old, new).is_real
    assert compare(new, old).is_real


def test_label_cut_off_mid_name_is_not_a_change():
    full = "WHOLE GRAIN OATS, SUGAR, CORN STARCH, HONEY, BROWN SUGAR SYRUP, SALT, TRIPOTASSIUM PHOSPHATE, XANTHAN GUM, SOY FLOUR"
    assert compare(full[:full.index(" GUM")], full).kind == "cut_off"
    assert compare(full[:full.index(", SOY")], full).kind == "change"       # stops cleanly, so soy flour is new


def test_lost_organic_is_its_own_type():
    c = compare("ORGANIC OATS, ORGANIC HONEY, SALT", "ORGANIC OATS, HONEY, SALT")
    assert (c.kind, c.is_real, c.lost_organic) == ("format", False, ["HONEY"])
    assert compare("ORGANIC OATS, SALT", "OATS, SALT, SUGAR").lost_organic == ["OAT"]
    assert compare("ORGANIC HONEY, SALT", "SALT").lost_organic == []                            # removed, not downgraded
    assert compare("ORGANIC OATS, ORGANIC HONEY", "OATS*, HONEY*. *ORGANIC").lost_organic == []   # written as a footnote
    assert compare("ORGANIC ORANGE, ORGANIC MANGO, SALT", "ORGANIC JUICES (ORANGE, MANGO), SALT").lost_organic == []
    assert compare("OATS, HONEY", "ORGANIC OATS, HONEY").lost_organic == []
