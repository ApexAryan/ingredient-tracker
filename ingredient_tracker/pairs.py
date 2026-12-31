"""Draw pairs of similar products to test the health grade: python -m ingredient_tracker.pairs

Grades are neither used nor shown here, so whoever judges the pairs cannot be swayed by them.
"""
import csv
import random
import re
from pathlib import Path

import duckdb

from .config import DATA, SILVER
from .parser import parse

PAIRS = Path("labels/health/pairs.csv")
SEED, TUNE, TEST = 20261230, 100, 200
FACTS = ["kcal", "sugar", "added_sugar", "saturated_fat", "trans_fat", "sodium_mg", "fiber", "protein"]
HEADER = ["pair", "set", "category", *[f"{s}_{c}" for s in "ab" for c in ("barcode", "name", "ingredients", *FACTS)]]


def words(name: str) -> set[str]:
    return set(re.findall(r"[A-Z]{3,}", name.upper()))


# The rubric's idea of a meaningful difference. Near-identical products cannot show which grade is better.
MEANINGFUL = {"sugar": 3, "saturated_fat": 2, "sodium_mg": 120, "fiber": 2, "protein": 4}


def differ(a: tuple, b: tuple) -> bool:
    if any(abs((a[4 + FACTS.index(f)] or 0) - (b[4 + FACTS.index(f)] or 0)) >= gap for f, gap in MEANINGFUL.items()):
        return True
    x, y = set(parse(a[3])), set(parse(b[3]))
    return len(x & y) < 0.6 * len(x | y)


def draw(rows: list[tuple], size: int, seed: int) -> list[list]:
    """For a random product, the closest name that differs from it, among 150 random others in its category."""
    rng, by_category = random.Random(seed), {}
    for r in sorted(rows):
        by_category.setdefault(r[2], []).append(r)
    order, used, out = sorted(rows), set(), []
    rng.shuffle(order)
    for a in order:
        others = by_category[a[2]]
        if a[0] in used or len(others) < 30:
            continue
        pool = [b for b in rng.sample(others, min(150, len(others)))
                if b[0] not in used and b[0] != a[0] and b[3] != a[3] and b[4:] != a[4:]]
        close = lambda b: len(words(a[1]) & words(b[1])) / len(words(a[1]) | words(b[1]) or {1})
        b = next((b for b in sorted(pool, key=close, reverse=True) if close(b) and differ(a, b)), None)
        if not b:
            continue
        used |= {a[0], b[0]}
        first, second = (a, b) if rng.random() < 0.5 else (b, a)
        out.append([a[2], *first[:2], *first[3:], *second[:2], *second[3:]])
        if len(out) == size:
            return out
    raise ValueError(f"only {len(out)} pairs")


def main() -> None:
    db = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    rows = db.sql(f"""
        select barcode, product_name, category, current_ingredients, {', '.join('n.' + f for f in FACTS)}
        from dim_products join read_parquet('{SILVER}/nutrition/*.parquet') n using (barcode)
        where n.status = 'ok' and current_ingredients is not null and category is not null
          and not regexp_matches(category, '(?i)alcohol|supplement|vitamin|infant|weight|health care|gum')""").fetchall()
    PAIRS.parent.mkdir(parents=True, exist_ok=True)
    with PAIRS.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        for i, p in enumerate(draw(rows, TUNE + TEST, SEED), 1):
            w.writerow([i, "tune" if i <= TUNE else "test", *p])
    print(f"wrote {TUNE + TEST} pairs to {PAIRS}")


if __name__ == "__main__":
    main()
