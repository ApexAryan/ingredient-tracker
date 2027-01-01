import json
from io import BytesIO
from urllib.error import HTTPError

import duckdb
import pytest

from ingredient_tracker import smartlabel as s
from ingredient_tracker.smartlabel import newest, read_date, read_list


def item(text, tag="div"):
    return f'<a><{tag} class="x list-title" tabindex="0"> {text} </{tag}></a>'


def test_nested_parts_become_brackets():
    html = f"<ul>{item('Broccoli')}{item('Sauce')}<ul>{item('Water')}</ul><ul>{item('Cheese')}<ul>{item('Milk')}</ul></ul>{item('Salt')}</ul>"
    assert read_list(html) == "Broccoli, Sauce (Water, Cheese (Milk)), Salt"


def test_clickable_ingredients_are_kept():
    # These use <span> instead of <div>. Skipping them would look like a removed ingredient.
    assert read_list(f"<ul>{item('Sugar')}{item('Red 40', 'span')}</ul>") == "Sugar, Red 40"


def test_group_headings_are_kept():
    html = f'<ul>{item("Sugar")}<span class="noDef itemList-fontFix" tabindex="0">Contains 2% or less of</span><ul>{item("Salt")}</ul></ul>'
    assert read_list(html) == "Sugar, Contains 2% or less of (Salt)"


def test_one_file_format():
    html = ("<ul class='ingredients__list'><li> <span class='linked-list__text'>Sugar</span> <hr> </li><li> <span class='linked-list__text'>"
            "2% or Less of:</span><ul><li><span class=\"linked-list__text\"> Salt </span></li></ul></li></ul>")
    assert read_list(html) == "Sugar, 2% or Less of: (Salt)"


@pytest.mark.parametrize("html", ["", "<ul></ul>", "<p>None</p>"])
def test_missing_list_is_empty(html):
    assert read_list(html) == ""


def test_dates():
    assert read_date("Information updated on 05-Apr-2025 by Mountain Dew") == "2025-04-05"
    assert read_date("no date") is None


def test_newest_page_wins_and_blank_ones_are_ignored():
    page = lambda date, html: {"barcode": "1", "date": date, "list": html, "url": date}
    pages = [page("2024-05-01", f"<ul>{item('A')}</ul>"), page("2025-05-01", f"<ul>{item('B')}</ul>"),
             page("2026-01-01", "<ul></ul>"), page("2026-02-01", None)]
    assert newest(pages)["1"]["text"] == "B"


def test_old_pages_are_not_opened_further(monkeypatch):
    asked = []
    monkeypatch.setattr(s, "fetch", lambda url: asked.append(url) or "updated on 24-May-2022")
    assert s.read_page("https://smartlabel.pepsico.info/1/index.html", "2021-01-01") == {"date": "2022-05-24", "list": None}
    assert len(asked) == 1


def test_a_refusal_stops_the_site(monkeypatch):
    asked = []

    def refuse(url):
        asked.append(url)
        if url.endswith("robots.txt"):
            return "User-agent: *\nDisallow: /private/"
        raise HTTPError(url, 403, "Forbidden", {}, BytesIO())

    monkeypatch.setattr(s, "fetch", refuse)
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    todo = [("1", "https://x.com/private/1", "2021-01-01"), ("2", "https://x.com/2", "2021-01-01"), ("3", "https://x.com/3", "2021-01-01")]
    assert "refused" in s.collect_site("x.com", todo, None)
    assert asked == ["https://x.com/robots.txt", "https://x.com/2"]


def test_compare_uses_only_newer_labels(tmp_path, monkeypatch):
    with duckdb.connect(str(tmp_path / "warehouse.duckdb")) as db:
        db.sql("""create table dim_products as select * from (values
            ('001', date '2022-01-01', 'SUGAR, RED 40', 'Candy'), ('002', date '2025-01-01', 'SUGAR', 'Tea'), ('003', date '2022-01-01', 'SUGAR, SALT', 'Rub')
            ) t(barcode, last_verified, current_ingredients, product_name)""")
    page = lambda b, html: json.dumps({"barcode": b, "date": "2024-06-01", "list": html, "url": "u"}) + "\n"
    (tmp_path / "pages.jsonl").write_text(page("001", f"<ul>{item('Sugar')}{item('Beet Juice')}</ul>")
                                          + page("002", f"<ul>{item('Salt')}</ul>") + page("003", f"<ul>{item('Sugar')}{item('Salt')}</ul>"))
    monkeypatch.setattr(s, "DATA", tmp_path)
    monkeypatch.setattr(s, "PAGES", tmp_path / "pages.jsonl")
    monkeypatch.setattr(s, "CHANGES", tmp_path / "changes.json")
    assert s.compare_all(s.newest(s.read_lines(s.PAGES))) == {"newer labels": 2, "with a change": 1}
    changed = json.loads((tmp_path / "changes.json").read_text())[0]
    assert (changed["removed"], changed["added"]) == (["RED 40"], ["BEET JUICE"])
    # USDA then gets a newer label for one of the two. The other is compared again without the saved pages.
    (tmp_path / "pages.jsonl").unlink()
    with duckdb.connect(str(tmp_path / "warehouse.duckdb")) as db:
        db.sql("update dim_products set last_verified = date '2026-11-19' where barcode = '001'")
        db.sql("update dim_products set current_ingredients = 'SALT' where barcode = '003'")
    assert s.compare_all(s.saved()) == {"newer labels": 1, "with a change": 1}


@pytest.mark.parametrize("old, new", [
    ("CORN, VEGETABLE OIL (CORN, CANOLA, AND/OR SUNFLOWER OIL), SALT", "Corn, Whole Corn, Vegetable Oil (Corn Oil, And/Or Canola Oil, And/Or Sunflower Oil), Salt"),
    ("WATER, SODIUM HEXAMETAPHOSPHATE", "Water, Sodium Polyphosphate"),
    ("SUGAR, MODIFIED CORN STARCH", "Sugar, Modified Food Starch"),
    ("SUGAR, MALTODEXTRIN (MADE FROM CORN)", "Sugar, Corn Maltodextrin"),
    ("POTATOES, VEGETABLE OIL (SUNFLOWER, CORN AND/OR CANOLA OIL), JALAPENO PEPPERS", "Potatoes, Vegetable Oil (Corn Oil, And/Or Canola Oil, &/or Sunflower Oil), Jalapeño Peppers"),
    ("SUGAR, SALT, BHT", "Sugar, Salt, Butylated Hydroxytoluene"),
    ("SUGAR, POTASSIUM CHLORIDE", "Sugar, Potassium Salt"),
    ("PEACHES (ASCORBIC ACID AND CITRIC ACID ADDED TO PROMOTE COLOR RETENTION)", "Peaches, Ascorbic and Citric Acids to Promote Color Retention"),
    ("TEA*, SUGAR. *RAINFOREST ALLIANCE CERTIFIED", "Tea, Sugar"),
])
def test_smartlabel_wording_is_not_a_change(old, new):
    assert not s.real_change("Chips", old, new).is_real


def test_real_changes_survive():
    c = s.real_change("Chips", "CORN, VEGETABLE OIL (CORN AND/OR CANOLA OIL), RED 40", "Corn, Vegetable Oil (Corn Oil, And/Or Soybean Oil), Salt")
    assert "SOYBEAN OIL" in c.added and "RED 40" in c.removed
    assert not s.real_change("Chips Variety Pack", "CORN, SALT", "Corn, Sugar").is_real


def test_corn_before_an_oil_stays_corn():
    assert s.reword("CORN, CANOLA AND/OR SUNFLOWER OIL, SALT") == "CORN, CANOLA OIL AND/OR SUNFLOWER OIL, SALT"
    assert s.reword("OIL (PALM KERNEL, CORN), CORN SYRUP") == "OIL (PALM KERNEL OIL, CORN OIL), CORN SYRUP"


def test_additions_after_a_small_amount_heading_are_found():
    c = s.real_change("Nuts", "PEANUTS, SUGAR, LESS THAN 2% OF: SALT, RED 40", "Peanuts, Sugar, And Less Than 2% Of: (Salt, Vegetable Juice (Color), Cheese (Milk, Salt))")
    assert "VEGETABLE JUICE" in c.added and c.removed == ["RED 40"]
    assert s.open_headings("A, 2% OR LESS OF EACH OF THE FOLLOWING: (B (C, D), E), F") == "A, 2% OR LESS OF EACH OF THE FOLLOWING: B (C, D), E, F"
