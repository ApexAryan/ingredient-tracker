import pytest

from ingredient_tracker.swaps import Shelf, food, name_words, stem, type_words


def item(barcode, name, grade, score, ingredients="CORN, OIL, SALT", brand="ACME", protein=5, carbs=60, fat=20, year=2022, kcal=440):
    return food((barcode, name, brand, grade, score, "food", year, ingredients, protein, carbs, fat, kcal))


def swaps(*foods):
    s = Shelf(list(foods))
    i = next(i for i, f in enumerate(s.foods) if f.barcode == "me")
    return [x[0] for x in s.swaps(s.foods[i], i)]


@pytest.mark.parametrize("a, b", [("COOKIES", "COOKIE"), ("BERRIES", "BERRY"), ("DOUGHNUTS", "DONUT"), ("GUMMI", "GUMMIES"), ("CHIPS", "CHIP")])
def test_same_word(a, b):
    assert stem(a) == stem(b)


def test_name_words_leave_out_the_brand():
    assert name_words("LAY'S CLASSIC POTATO CHIPS, CLASSIC", "Lay's") == ["POTATO", "CHIP"]


@pytest.mark.parametrize("name, brand, word", [
    ("TORTILLA CHIPS, LIME", "ACME", {"CHIP"}), ("ACME, HOT SAUCE", "ACME", {"SAUCE"}), ("MUENSTER CHEESE CHUNK", "ACME", {"CHEESE"}),
    ("LEMON CAKE ROLL WITH CREAM FILLING", "ACME", {"ROLL", "CREAM"}), ("", "", set())])
def test_type_words(name, brand, word):
    assert type_words(name, brand) == word


def test_closest_first_and_only_clearly_better():
    assert swaps(item("me", "LIME TORTILLA CHIPS", "D", 15), item("near", "LIME TORTILLA CHIPS", "B", 2, brand="OTHER"),
                 item("far", "PLAIN TORTILLA CHIPS", "B", 2, brand="OTHER"), item("little", "LIME TORTILLA CHIPS", "C", 13, brand="THIRD"),
                 item("worse", "LIME TORTILLA CHIPS", "E", 25)) == ["near", "far"]


def test_no_weak_matches():
    assert swaps(item("me", "LIME TORTILLA CHIPS", "D", 15), item("x", "SEAWEED SNACK", "A", -2, "SEAWEED")) == []


def test_never_adds_meat_or_drops_a_claim():
    assert swaps(item("me", "VEGAN SPICY JERKY", "E", 25, "SOY PROTEIN"), item("x", "SPICY BEEF JERKY", "B", 2, "BEEF"),
                 item("y", "SPICY JERKY", "B", 2, "SOY PROTEIN"), item("z", "VEGAN SPICY JERKY", "C", 5, "SOY PROTEIN, SALT", brand="OTHER")) == ["z"]


def test_the_same_product_is_listed_once():
    assert len(swaps(item("me", "LIME CHIPS", "D", 15), *[item(f"x{i}", "LIME CHIPS", "B", 2, brand="OTHER") for i in range(4)])) == 1


def test_the_same_single_ingredient_is_not_a_swap():
    oil = lambda barcode, grade, score, ingredients: item(barcode, "COCONUT OIL", grade, score, ingredients, brand=barcode)
    assert swaps(oil("me", "E", 25, "COCONUT OIL"), oil("x", "B", 2, "COCONUT OIL"), oil("y", "C", 5, "COCONUT OIL, OLIVE OIL")) == ["y"]
    assert swaps(item("me", "GROUND BEEF", "D", 15, "BEEF"), item("x", "LEAN GROUND BEEF", "A", -1, "BEEF")) == ["x"]


def test_a_dry_mix_is_not_a_swap_for_a_ready_food():
    soup = item("me", "CHICKEN TORTILLA SOUP", "C", 6, "CHICKEN", kcal=36)
    assert swaps(soup, item("mix", "CHICKEN TORTILLA SOUP", "A", -2, "CHICKEN", brand="OTHER", kcal=391),
                 item("can", "CHICKEN TORTILLA SOUP", "A", -1, "CHICKEN", brand="THIRD", kcal=60)) == ["can"]
