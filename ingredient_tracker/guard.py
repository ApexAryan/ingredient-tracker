"""Decide whether new tables are safe to publish without a person looking: python -m ingredient_tracker.guard

Compares the warehouse with the numbers of the last published version (data/published.json) and stops on anything odd.
"save" as an argument stores the current numbers once they are online.
"""
import json
import sys
from datetime import date

import duckdb

from .config import DATA

LAST = DATA / "published.json"
MOST_NEW = 12_000        # USDA's busiest month since 2024 had 5,400 records
REAL_SHARE = 0.2, 0.9    # of all label differences in a month, 37% to 79% were real changes
ENOUGH = 50              # too few differences say nothing about the share


def numbers(db: duckdb.DuckDBPyConnection, since: str = "9999-12-31") -> dict:
    """Counts of everything, and of the label differences USDA first showed after `since`."""
    one = lambda sql: db.sql(sql).fetchall()[0]
    compared, real = one(f"select count(*), count(*) filter (is_real) from stg_ingredient_changes where seen_on > '{since}'")
    records, products = one("select sum(record_count), count(*) from stg_products")
    return {"records": int(records), "products": products, "newest": str(one("select max(last_verified) from dim_products")[0]),
            "changes": one("select count(*) from fct_ingredient_changes")[0],
            "graded": one("select count(grade) from mart_health")[0],
            "swapped": one("select count(distinct barcode) from stg_swaps")[0],
            "new_compared": compared, "new_real": real}


def problems(now: dict, last: dict, full_load: bool, today: date) -> list[str]:
    """Reasons not to publish. A full load may bring far more records than a month does."""
    found = []
    for name, least in {"records": 1, "products": 1, "changes": 0.999, "graded": 0.99, "swapped": 0.95}.items():
        if now[name] < last[name] * least:
            found.append(f"{name} fell from {last[name]:,} to {now[name]:,}")
    if (new := now["records"] - last["records"]) > MOST_NEW and not full_load:
        found.append(f"{new:,} new records, far more than in any month so far")
    if now["newest"] < last["newest"] or now["newest"] > str(today):
        found.append(f"the newest record is from {now['newest']}, and it was {last['newest']} before")
    if now["new_compared"] >= ENOUGH:
        share = now["new_real"] / now["new_compared"]
        if not REAL_SHARE[0] <= share <= REAL_SHARE[1]:
            found.append(f"{share:.0%} of the new label differences count as real changes, outside the usual range")
    return found


def main(args: list[str]) -> None:
    from .releases import waiting
    last = json.loads(LAST.read_text()) if LAST.exists() else None
    with duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True) as db:
        now = numbers(db, last["newest"] if last else "9999-12-31")
    if args == ["save"]:
        LAST.write_text(json.dumps(now) + "\n")
        print(f"saved: {now}")
        return
    if not last:
        sys.exit(f"{LAST} is missing, so there is nothing to compare with")
    for name, n in now.items():
        print(f"{name:<14} {last[name] if name in last else '':>12} -> {n:>12}")
    if found := problems(now, last, waiting(), date.today()):
        sys.exit("not safe to publish:\n  " + "\n  ".join(found))
    print("safe to publish")


if __name__ == "__main__":
    main(sys.argv[1:])
