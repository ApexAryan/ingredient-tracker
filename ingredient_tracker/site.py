"""Write the website's data files from the dbt tables: python -m ingredient_tracker.site

The site has no server. The browser loads products.json once and fetches the rest in small pieces:

products.json           every product shown, newest change first, plus the list of ingredient names
dyes.json, organic.json the two ready-made lists
changes/<n>.json        full before and after labels, PER_FILE products per file
ingredients/<n>.json    which products added or removed each ingredient
"""
import json
import re
from collections import defaultdict
from pathlib import Path

import duckdb

from .config import DATA

OUT = Path("site/data")
PER_FILE = 80
INGREDIENT_FILES = 64
IN_SUMMARY = 3  # ingredients shown per side in a list row


def tidy(name: str) -> str:
    """USDA names are often capitals with the start repeated: "DILL WHOLES, DILL" -> "Dill Wholes"."""
    name = " ".join((name or "").split())
    head, _, tail = name.rpartition(", ")
    if head and head.lower().startswith(tail.lower()):
        name = head
    if name.isupper():
        name = re.sub(r"[A-Z]+('[A-Z]+)?", lambda m: m.group().capitalize(), name)
    return name


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str), encoding="utf-8")


def write_parts(folder: Path, parts: dict) -> None:
    for key, data in parts.items():
        write(folder / f"{key}.json", data)
    for old in folder.glob("*.json"):  # parts left from an earlier, larger export
        if int(old.stem) not in parts:
            old.unlink()


def export(db: duckdb.DuckDBPyConnection, out: Path = OUT) -> dict:
    q = lambda sql: db.sql(sql).fetchall()

    # Losing "organic" is shown too, even when nothing else on the label changed.
    changes = defaultdict(list)
    for barcode, *change in q("""
        select barcode, seen_on, kind, is_real, added, removed, lost_organic, old_ingredients, new_ingredients
        from stg_ingredient_changes
        where is_real or len(lost_organic) > 0
        order by barcode, version desc"""):
        changes[barcode].append(change)

    products = q("""
        select barcode, product_name, brand, brand_owner, category, package_weight, last_verified, latest_fdc_id
        from dim_products""")
    products = [p for p in products if p[0] in changes]
    products.sort(key=lambda p: p[0])
    products.sort(key=lambda p: changes[p[0]][0][0], reverse=True)
    position = {p[0]: i for i, p in enumerate(products)}

    names, ids = [], {}

    def ingredient(name: str) -> int:
        if name not in ids:
            ids[name] = len(names)
            names.append(name)
        return ids[name]

    categories = sorted({p[4] or "Other" for p in products})
    category_id = {c: i for i, c in enumerate(categories)}
    rows, labels = [], defaultdict(dict)
    uses = defaultdict(lambda: {"removed": [], "added": [], "organic": []})
    for i, (barcode, name, brand, owner, category, weight, verified, fdc_id) in enumerate(products):
        history = []
        for seen_on, kind, is_real, added, removed, organic, old, new in changes[barcode]:
            added, removed = (added, removed) if is_real else ([], [])
            for side, found in (("removed", removed), ("added", added), ("organic", organic)):
                for x in dict.fromkeys(found):
                    entries = uses[ingredient(x)][side]
                    if not entries or entries[-1][0] != i:  # once per product, at its latest change
                        entries.append([i, seen_on])
            history.append({"seen": seen_on, "rewrite": kind == "rewrite", "added": added, "removed": removed,
                            "organic": organic, "old": old, "new": new})
        latest = history[0]
        side = lambda found: [[ingredient(x) for x in found[:IN_SUMMARY]], max(0, len(found) - IN_SUMMARY)]
        rows.append([barcode, tidy(name), tidy(brand), category_id[category or "Other"], latest["seen"], verified,
                     side(latest["removed"]), side(latest["added"]), len(history)])
        labels[i // PER_FILE][barcode] = {"owner": owner, "weight": weight, "fdc": fdc_id, "changes": history}

    dyes_removed = defaultdict(list)
    for barcode, seen_on, name in q("""
        select barcode, seen_on, ingredient from fct_change_items where direction = 'removed' and is_dye
        order by ingredient"""):
        dyes_removed[barcode, seen_on].append(ingredient(name))
    dyes = [[position[b], seen, unnamed, dyes_removed[b, seen]] for b, seen, unnamed in q("""
        select barcode, dye_free_label_seen, unnamed_color_remains from mart_dye_removals
        order by dye_free_label_seen desc, barcode""")]
    organic = [[position[b], seen, [ingredient(x) for x in found]] for b, seen, found in q("""
        select barcode, max(seen_on), list(distinct ingredient order by ingredient) from fct_change_items
        where direction = 'lost_organic' group by barcode order by 2 desc, 1""")]

    use_files = defaultdict(dict)
    for i, found in uses.items():
        use_files[i % INGREDIENT_FILES][i] = {s: sorted(e, key=lambda x: x[1], reverse=True) for s, e in found.items()}
    summary = {
        "tracked": q("select count(*) from dim_products")[0][0],
        "changes": q("select count(*) from fct_ingredient_changes")[0][0],
        "changed": q("select count(*) from dim_products where real_changes > 0")[0][0],
        "latest": max(changes[p[0]][0][0] for p in products),
        "dyes": len(dyes), "organic": len(organic),
    }
    write(out / "products.json", {"summary": summary, "perFile": PER_FILE, "ingredientFiles": INGREDIENT_FILES,
                                  "categories": categories, "ingredients": names,
                                  "uses": [[len(uses[i][s]) if i in uses else 0 for s in ("removed", "added")] for i in range(len(names))],
                                  "products": rows})
    write(out / "dyes.json", dyes)
    write(out / "organic.json", organic)
    write_parts(out / "changes", labels)
    write_parts(out / "ingredients", use_files)
    return summary


if __name__ == "__main__":
    with duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True) as db:
        print(export(db))
    size = sum(f.stat().st_size for f in OUT.rglob("*.json"))
    print(f"wrote {size / 1e6:.0f} MB to {OUT}")
