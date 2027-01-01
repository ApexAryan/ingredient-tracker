"""Run the whole pipeline on a tiny made-up USDA release: python tests/smoke.py

Needs no download, so it can run on every push. It uses a temporary folder and never
touches the real data.
"""
import csv
import gzip
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from itertools import accumulate
from pathlib import Path

import duckdb

from ingredient_tracker.bronze import COLUMNS
from ingredient_tracker.config import RELEASES
from ingredient_tracker.nutrition import NUTRIENTS, SERVING
from ingredient_tracker.site import export

# fdc_id, barcode, name, ingredients, date, country
ROWS = [
    (1, "00000000111112", "Fruit Rings", "SUGAR, OATS, RED 40", "2021-01-01", "United States"),
    (2, "00000000111112", "Fruit Rings", "Sugar, Oats, Red 40.", "2022-01-01", "United States"),    # formatting
    (3, "111111", "Placeholder", "SUGAR", "2021-01-01", "New Zealand"),                             # not US
    (4, "00000000222222", "Candy", "SUGAR, CORN SYRUP, YELLOW 5", "2021-01-01", "United States"),
    (5, "00000000222222", "Candy", "SUGAR, CORN SYRUP, TURMERIC", "2023-01-01", "United States"),   # dropped dyes
    (6, "00000000333333", "Gummies", "SUGAR, PECTIN, BLUE 1", "2021-01-01", "United States"),
    (7, "00000000333333", "Gummies", "SUGAR, PECTIN", "2022-01-01", "United States"),
    (8, "00000000333333", "Gummies", "SUGAR, PECTIN, BLUE 1", "2023-01-01", "United States"),       # brought them back
    (9, "00000000444444", "Granola", "ORGANIC OATS, ORGANIC HONEY", "2021-01-01", "United States"),
    (10, "00000000444444", "Granola", "ORGANIC OATS, HONEY", "2022-01-01", "United States"),        # lost organic
    (11, "00000000555555", "Water", "", "2022-01-01", "United States"),                             # no list
    (12, "00000000666666", "Fruit Candy", "CORN SYRUP, SUGAR, PECTIN", "2022-01-01", "United States"),  # a swap for Candy
]

# Newest record of each product: kcal, protein, carbs, fat, saturated fat, sugar, sodium in mg, fiber. Gummies have none.
FACTS = {2: (380, 5, 85, 3, 0.5, 38, 400, 6), 5: (390, 0, 96, 0, 0, 70, 50, 0), 10: (400, 10, 70, 9, 1, 12, 20, 9), 11: (0,) * 8, 12: (200, 2, 45, 0, 0, 20, 50, 5)}


# What USDA's API adds later: a new label for Water and a product sold to schools. Record 10 is one we already have.
LATER = [
    (10, "00000000444444", "Granola", "ORGANIC OATS, HONEY", "2022-01-01", None),
    (13, "00000000555555", "Water", "WATER, RED 40", "2026-11-19", None),
    (14, "00000000777777", "Tray Candy", "SUGAR", "2026-11-19", ["CHILD_NUTRITION_FOOD_PROGRAMS"]),
]
STEPS = ("history", "changes", "nutrition", "health", "swaps")
TABLES = {"ingredient_versions": "barcode, version", "ingredient_changes": "barcode, version", "products": "barcode", "nutrition": "barcode",
          "health": "barcode", "swaps": "all"}


def make_update(folder: Path) -> None:
    folder.mkdir()
    codes = {name: code for code, name in NUTRIENTS.items()}
    names = ["kcal", "protein", "carbs", "fat", "saturated_fat", "sugar", "sodium_mg", "fiber"]
    foods = [{"fdcId": i, "gtinUpc": gtin, "description": name, "brandOwner": "Acme", "ingredients": ingredients, "publishedDate": date,
              "modifiedDate": date, "marketCountry": "United States", "servingSize": 30, "servingSizeUnit": "g", "householdServingFullText": "1 cup",
              "foodCategory": "Candy" if "Candy" in name else "", "tradeChannels": channels,
              "foodNutrients": [{"nutrientId": codes[n], "value": v} for n, v in zip(names, FACTS.get(i, (300, 0, 75, 0, 0, 70, 10, 0)))]}
             for i, gtin, name, ingredients, date, channels in LATER]
    (folder / "2026-12-01.json.gz").write_bytes(gzip.compress(json.dumps(foods).encode()))


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def make_release(folder: Path) -> None:
    folder.mkdir(parents=True)
    rows = []
    for fdc_id, gtin, name, ingredients, date, country in ROWS:
        v = dict(fdc_id=fdc_id, gtin_upc=gtin, brand_owner="Acme", ingredients=ingredients,
                 modified_date=date, available_date=date, market_country=country, branded_food_category="Candy" if "Candy" in name else "")
        rows.append([v.get(c, "") for c in COLUMNS] + ["30", "g", "1 cup", "", ""])
    write_csv(folder / "branded_food.csv", [*COLUMNS, *SERVING], rows)
    write_csv(folder / "food.csv", ["fdc_id", "description"], [[r[0], r[2]] for r in ROWS])
    codes = {name: code for code, name in NUTRIENTS.items()}
    names = ["kcal", "protein", "carbs", "fat", "saturated_fat", "sugar", "sodium_mg", "fiber"]
    amounts = [[i, fdc_id, codes[n], v] for i, (fdc_id, n, v) in enumerate((f, n, v) for f, vs in FACTS.items() for n, v in zip(names, vs))]
    write_csv(folder / "food_nutrient.csv", ["id", "fdc_id", "nutrient_id", "amount"], amounts)
    with zipfile.ZipFile(folder.with_suffix(".zip"), "w") as z:
        z.write(folder / "food_nutrient.csv", "release/food_nutrient.csv")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        for release in RELEASES:
            make_release(Path(tmp) / "raw" / release)
        env = os.environ | {"DATA_DIR": tmp}
        def run(*steps):
            for step in steps:
                subprocess.run([sys.executable, "-m", "ingredient_tracker", step], env=env, check=True)

        run("bronze", "records", *STEPS)
        subprocess.run(["dbt", "build", "--target-path", f"{tmp}/target", "--log-path", f"{tmp}/logs"], env=env, check=True)

        db = duckdb.connect(f"{tmp}/warehouse.duckdb", read_only=True)
        got = {
            "products": db.sql("select count(*) from dim_products").fetchall()[0][0],
            "real changes": db.sql("select count(*) from fct_ingredient_changes").fetchall()[0][0],
            "dye-free now": [r[0] for r in db.sql("select product_name from mart_dye_removals").fetchall()],
            "grades": dict(db.sql("select product_name, coalesce(grade, grade_status) from mart_health").fetchall()),
            "swaps": db.sql("select product_name, swap_name from mart_swaps order by all").fetchall(),
            "lost organic": db.sql("select product_name, ingredient from fct_change_items join dim_products using (barcode) "
                                   "where direction = 'lost_organic'").fetchall(),
        }
        site = export(db, Path(tmp) / "site")
        got["on the site"] = [site["changed"], site["dyes"], site["organic"]]
        load = lambda path: json.loads((Path(tmp) / "site" / path).read_text(encoding="utf-8"))
        items, at = load("items/0.json"), list(accumulate(load("words/can.json")["candy"]))
        got["search for candy"] = sorted(items[i]["name"] for i in at)
        got["its swap"] = [items[s[0]]["name"] for i in at for s in items[i].get("swaps", [])]
        got["found by barcode"] = items[load("codes/222.json")["222222"]]["name"]
        got["by month"] = [m[:3] for m in load("months.json")]
        # A newer SmartLabel label that brings a dye back takes the product off the dye-free list.
        candy = db.sql("select barcode, current_ingredients from dim_products where product_name = 'Candy'").fetchall()[0]
        page = {"barcode": candy[0], "date": "2026-12-01", "url": "https://example.com", "kind": "change", "is_real": True, "added": ["RED 40"],
                "removed": [], "lost_organic": [], "old": candy[1], "new": candy[1] + ", RED 40"}
        site = export(db, Path(tmp) / "site2", [page])
        got["with SmartLabel"] = [site["changed"], site["dyes"], site["smartlabel"], site["latest"].isoformat()]
        db.close()

        # Merge in what the API added, then load everything from scratch. Both ways must give the same tables.
        run("finish")
        make_update(Path(tmp) / "updates")
        tables = lambda: {t: duckdb.sql(f"select * from read_parquet('{tmp}/silver/{t}/*.parquet') order by {by}").fetchall() for t, by in TABLES.items()}
        run("merge", *STEPS)
        merged = tables()
        got["after an update"] = duckdb.sql(f"select product_name, ingredient_versions, food_service from read_parquet('{tmp}/silver/products/*.parquet') "
                                            "where last_verified > '2026-01-01' order by 1").fetchall()
        run("records", *STEPS)
        loaded = tables()
        got["same as a full load"] = [t for t in TABLES if merged[t] == loaded[t]]
    want = {"products": 6, "real changes": 3, "dye-free now": ["Candy"], "lost organic": [("Granola", "HONEY")],
            "grades": {"Fruit Rings": "D", "Candy": "E", "Gummies": "missing", "Granola": "A", "Water": "A", "Fruit Candy": "C"}, "swaps": [("Candy", "Fruit Candy")],
            "on the site": [2, 1, 1], "search for candy": ["Candy", "Fruit Candy"], "its swap": ["Fruit Candy"], "found by barcode": "Candy",
            "with SmartLabel": [2, 0, 1, "2026-12-01"], "by month": [["2023-01", 2, 0], ["2022-01", 1, 0]],
            "after an update": [("Tray Candy", 1, True), ("Water", 1, False)], "same as a full load": list(TABLES)}
    if got != want:
        sys.exit(f"smoke test failed\n  want {want}\n  got  {got}")
    print("smoke test passed")


if __name__ == "__main__":
    main()
