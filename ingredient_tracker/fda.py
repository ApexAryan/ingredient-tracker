"""An independent check of the health grade against FDA's "healthy" rule (21 CFR 101.65(d), 2024).

python -m ingredient_tracker.fda {tune,test}

FDA lets a food be called healthy when a serving has enough of a food group and stays under limits for
added sugar, sodium and saturated fat. For each food group this measures how often a food that meets the
rule scores better than one that does not. 50% is guessing, 100% is perfect.

Approximations: the label's serving size stands in for FDA's reference amount, and the amount of whole
grain, fruit, vegetables or beans is estimated from ingredient order. Only labels that list added sugar are used.
"""
import multiprocessing as mp
import re
import sys
from zlib import crc32

import duckdb

from .config import DATA, SILVER
from .health import FACTS, VERSIONS, WHOLE_GRAIN, is_produce, items, share_of

# Food group: categories, grams of the group needed per serving, then limits: added sugar g, sodium mg, saturated fat g.
GROUPS = {
    "grain": (r"^(?:Cereal|Breads & Buns|Pasta by Shape & Type|Rice|Crackers & Biscotti|Processed Cereal Products|Other Grains & Seeds"
              r"|Flours & Corn Meal|All Noodles|Bread)$", 21, 5, 230, 1),
    "dairy": (r"^(?:Milk|Yogurt|Cheese)$", 0, 2.5, 230, 2),
    "vegetable": (r"^(?:Canned Vegetables|Frozen Vegetables|Tomatoes|Pre-Packaged Fruit & Vegetables)$", 40, 1, 230, 1),
    "fruit": (r"^(?:Canned Fruit|Frozen Fruit & Fruit Juice Concentrates|Wholesome Snacks)$", 40, 1, 230, 1),
    "beans": (r"^(?:Canned & Bottled Beans|Vegetable and Lentil Mixes)$", 28, 1, 230, 1),
    "seafood": (r"^(?:Frozen Fish & Seafood|Canned Tuna|Canned Seafood|Fish & Seafood)$", 0, 1, 230, 1),
    "eggs": (r"^Eggs & Egg Substitutes$", 0, 1, 230, 2),
    "mixed": (r"^(?:Frozen Dinners & Entrees|Canned Soup|Other Deli|Deli Salads|Prepared Soups|Chili & Stew|Pizza)$", 28, 5, 345, 2),
}


def group_of(category: str) -> str | None:
    return next((g for g, (pattern, *_) in GROUPS.items() if re.search(pattern, category or "")), None)


def meets_rule(facts: dict, category: str, ingredients: str) -> bool:
    _, needed, sugar, sodium, saturated = GROUPS[group_of(category)]
    serving = facts["serving_size"]
    amount = max(serving, 50) / 100  # servings of 50 g or less are judged per 50 g
    if facts["added_sugar"] * amount > sugar or facts["sodium_mg"] * amount > sodium or facts["saturated_fat"] * amount > saturated:
        return False
    if not needed:
        return True
    group = group_of(category)
    wanted = {"grain": lambda n: bool(WHOLE_GRAIN.search(n)),
              "mixed": lambda n: is_produce(n) or bool(WHOLE_GRAIN.search(n) or re.search(r"\b(?:FISH|SALMON|TUNA|SHRIMP|EGG|TOFU)\b", n))}
    return share_of(items(ingredients), wanted.get(group, lambda n: is_produce(n) or bool(re.search(r"\bCORN$", n)))) / 100 * serving >= needed


def judge(row: tuple):
    facts = dict(zip([*FACTS, "serving_size"], row[3:]))
    product = facts, row[0], row[1], row[2]
    scores = {name: grade(*product).score for name, grade in VERSIONS.items()}
    return group_of(row[1]), meets_rule(facts, row[1], row[2]), scores


def ranks_right(good: list[float], bad: list[float]) -> float:
    """How often a random good food scores better (lower) than a random bad one. Ties count half."""
    from bisect import bisect_left, bisect_right
    bad = sorted(bad)
    return sum(len(bad) - (bisect_left(bad, g) + bisect_right(bad, g)) / 2 for g in good) / (len(good) * len(bad))


def main() -> None:
    half = sys.argv[1] if len(sys.argv) > 1 else "tune"
    db = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    rows = db.sql(f"""select product_name, category, current_ingredients, {', '.join('n.' + f for f in FACTS)}, serving_size, barcode
        from dim_products join read_parquet('{SILVER}/nutrition/*.parquet') n using (barcode)
        where status = 'ok' and added_sugar is not null and serving_size > 0 and current_ingredients is not null""").fetchall()
    rows = [r[:-1] for r in rows if group_of(r[1]) and (crc32(r[-1].encode()) % 2 == 0) == (half == "tune")]
    with mp.Pool(4) as pool:
        judged = [j for j in pool.map(judge, rows, 500) if j[2]["baseline"] is not None]
    print(f"{half}: {len(judged):,} products, {sum(j[1] for j in judged):,} meet the rule")
    print(f"  {'':<22}" + "".join(f"{g:>10}" for g in GROUPS) + f"{'average':>10}")
    for name in VERSIONS:
        by_group = []
        for g in GROUPS:
            good = [j[2][name] for j in judged if j[0] == g and j[1]]
            bad = [j[2][name] for j in judged if j[0] == g and not j[1]]
            by_group.append(100 * ranks_right(good, bad) if good and bad else float("nan"))
        print(f"  {name:<22}" + "".join(f"{v:>10.1f}" for v in by_group) + f"{sum(by_group) / len(by_group):>10.1f}")


if __name__ == "__main__":
    main()
