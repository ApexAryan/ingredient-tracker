import json
import re
from pathlib import Path

import pytest

from ingredient_tracker.basics import BASICS
from ingredient_tracker.catalog import SKIP, gaps, search_words, short, vocabulary, write_all
from ingredient_tracker.health import ADDITIVES


@pytest.mark.parametrize("text, words", [
    ("Lay's JALAPEÑO & Lime Chips", {"lays", "jalapeno", "lime", "chips"}), ("Lay’s 7-Up", {"lays", "7", "up"}), ("The Best of the West", {"best", "west"}), ("", set())])
def test_search_words(text, words):
    assert search_words(text) == words


def test_gaps_add_back_up():
    assert gaps([3, 4, 10]) == [3, 1, 6] and gaps([]) == []


def test_short_numbers():
    assert [short(x) for x in (None, 12.0, 3.14159, 0.0)] == [None, 12, 3.14, 0]


def test_files_from_an_earlier_export_are_removed(tmp_path):
    write_all(tmp_path, [("a", 1), ("b", 2)])
    assert write_all(tmp_path, [("b", 3)]) == 1
    assert {f.name: json.loads(f.read_text()) for f in tmp_path.iterdir()} == {"b.json": 3}


def test_every_additive_is_explained_on_the_site():
    page = Path("site/product.js").read_text(encoding="utf-8")
    notes = page[page.index("const NOTES"):page.index("const LEGEND")]
    assert all(re.search(rf'^  "?{re.escape(name)}"?: \[', notes, re.M) for name in ADDITIVES)


def test_basic_foods_are_unique_and_usable():
    assert len({b[0] for b in BASICS}) == len(BASICS) and all(grams >= daily / 2 > 0 for _, _, _, grams, _, daily in BASICS) and "the" in SKIP


def test_typos_in_product_names_are_not_suggested():
    counts = {"yogurt": 9000, "yougurt": 6, "penut": 2, "zevia": 3, "peanut": 8000, "granola": 900, "granolas": 7, "yogurts": 8, "40": 50, "oz": 900}
    assert vocabulary(counts, {"zevia"}) == {"yogurt": 9000, "zevia": 3, "peanut": 8000, "granola": 900, "granolas": 7, "yogurts": 8}
