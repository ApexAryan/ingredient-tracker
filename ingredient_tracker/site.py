"""Write the website's data files from the dbt tables: python -m ingredient_tracker.site

The site has no server, so the browser fetches what a page needs in small pieces:

summary.json            totals and settings, read by every page
products.json           every changed product, newest change first, plus the ingredient names: only for the lists
names.json              the most used ingredient names, for search
dyes.json, organic.json the ready-made lists
months.json             per month: label changes and the most added and removed ingredients
allergens.json          products whose newest label lists an allergen an older one did not
changes/<n>.json        full before and after labels, PER_FILE products per file
ingredients/<n>.json    which products added or removed each ingredient

catalog.py adds the files for search and product pages, which cover every product.
"""
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import duckdb

from .allergens import listed as allergens_in, new_allergens
from .catalog import export_catalog
from .config import DATA
from .photos import load as load_photos

OUT = Path("site/data")
PER_FILE = 80
INGREDIENT_FILES = 64
IN_SUMMARY = 3  # ingredients shown per side in a list row
EXAMPLE = "16000196131"  # shown on the home page when present, else the newest product that dropped its dyes
NOTABLE = ["RED 40", "YELLOW 5", "TITANIUM DIOXIDE", "HIGH FRUCTOSE CORN SYRUP", "PALM OIL", "SOYBEAN OIL",
           "SUNFLOWER OIL", "TBHQ", "BHT", "CARRAGEENAN", "SUCRALOSE", "NATURAL FLAVOR"]
IN_MONTH = 8  # ingredients shown per side on a month's page
SEARCHABLE_FROM = 5  # an ingredient needs this many changes to show up in search

# The same rules as dbt/macros/has_dye.sql, for SmartLabel labels, which do not go through dbt.
DYE = re.compile(r"\b(RED|YELLOW|BLUE|GREEN)\s*(LAKE)?\s*(NO\.?|NUMBER|#)?\s*(40|[1-6])\b")
MAYBE_DYE = re.compile(r"FD ?& ?C|ALLURA|TARTRAZINE|SUNSET YELLOW|BRILLIANT BLUE|ERYTHROSINE|\b(RED|YELLOW|BLUE|GREEN)\s*(LAKE)?\s*(NO?\.?|#)?\s*[0-9]")
UNNAMED_COLOR = re.compile(r"ARTIFICIAL COLOR|COLORS? ADDED|ADDED COLOR")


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


def export(db: duckdb.DuckDBPyConnection, out: Path = OUT, smartlabel: list[dict] = (), photos: dict[str, str] | None = None) -> dict:
    """smartlabel holds newer labels from brands' own pages, each compared with USDA's newest one."""
    q = lambda sql: db.sql(sql).fetchall()

    # Losing "organic" is shown too, even when nothing else on the label changed.
    changes = defaultdict(list)
    for barcode, *change in q("""
        select barcode, seen_on, kind, is_real, added, removed, lost_organic, old_ingredients, new_ingredients
        from stg_ingredient_changes
        where is_real or len(lost_organic) > 0
        order by barcode, version desc"""):
        changes[barcode].append([*change, None])
    newer = {x["barcode"]: x for x in smartlabel}
    for x in smartlabel:
        if x["is_real"] or x["lost_organic"]:
            changes[x["barcode"]].insert(0, [date.fromisoformat(x["date"]), x["kind"], x["is_real"], x["added"], x["removed"],
                                             x["lost_organic"], x["old"], x["new"], x["url"]])

    products = q("""
        select barcode, product_name, brand, category, last_verified from dim_products""")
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

    categories = sorted({p[3] or "Other" for p in products})
    category_id = {c: i for i, c in enumerate(categories)}
    rows, labels, allergens = [], defaultdict(dict), []
    months = defaultdict(lambda: {"usda": 0, "brands": 0, "added": Counter(), "removed": Counter()})
    uses = defaultdict(lambda: {"removed": [], "added": [], "organic": []})
    for i, (barcode, name, brand, category, verified) in enumerate(products):
        history = []
        for seen_on, kind, is_real, added, removed, organic, old, new, url in changes[barcode]:
            added, removed = (added, removed) if is_real else ([], [])
            if is_real:
                month = months[str(seen_on)[:7]]
                month["brands" if url else "usda"] += 1
                if kind != "rewrite":  # that may be a different product
                    month["added"].update(set(added))
                    month["removed"].update(set(removed))
            for side, found in (("removed", removed), ("added", added), ("organic", organic)):
                for x in dict.fromkeys(found):
                    entries = uses[ingredient(x)][side]
                    if not entries or entries[-1][0] != i:  # once per product, at its latest change
                        entries.append([i, seen_on])
            history.append({"seen": seen_on, "rewrite": kind == "rewrite", "added": added, "removed": removed,
                            "organic": organic, "old": old, "new": new} | ({"url": url} if url else {}))
            found = new_allergens(old, new, added) if is_real and kind == "change" else []
            if found:
                history[-1]["allergens"] = found
        latest = history[0]
        alert = next((c for c in history if "allergens" in c), None)
        still = [a for a in alert["allergens"] if a in allergens_in(latest["new"])[0]] if alert else []
        if still:  # the newest label still lists it
            alert["now"] = still
            allergens.append([i, alert["seen"], still])
        page = newer.get(barcode)
        newest_label = page["date"] if page else verified
        side = lambda found: [[ingredient(x) for x in found[:IN_SUMMARY]], max(0, len(found) - IN_SUMMARY)]
        rows.append([barcode, tidy(name), tidy(brand), category_id[category or "Other"], latest["seen"], newest_label,
                     side(latest["removed"]), side(latest["added"]), len(history), int("url" in latest)])
        labels[i // PER_FILE][barcode] = history

    dyes_removed = defaultdict(list)
    for barcode, seen_on, name in q("""
        select barcode, seen_on, ingredient from fct_change_items where direction = 'removed' and is_dye
        order by ingredient"""):
        dyes_removed[barcode, seen_on].append(ingredient(name))
    dyes = [[position[b], seen, unnamed, dyes_removed[b, seen]] for b, seen, unnamed in q("""
        select barcode, dye_free_label_seen, unnamed_color_remains from mart_dye_removals
        order by dye_free_label_seen desc, barcode""")
        if not (b in newer and MAYBE_DYE.search(newer[b]["new"].upper()))]
    listed = {products[d[0]][0] for d in dyes}
    for b, x in newer.items():
        old, new = x["old"].upper(), x["new"].upper()
        if x["is_real"] and b not in listed and DYE.search(old) and not (DYE.search(new) or MAYBE_DYE.search(new)):
            dyes.append([position[b], x["date"], bool(UNNAMED_COLOR.search(new)),
                         [ingredient(r) for r in sorted(x["removed"]) if DYE.search(r)]])
    dyes.sort(key=lambda d: str(d[1]), reverse=True)
    organic = [[position[b], seen, [ingredient(x) for x in found]] for b, seen, found in q("""
        select barcode, max(seen_on), list(distinct ingredient order by ingredient) from fct_change_items
        where direction = 'lost_organic' group by barcode order by 2 desc, 1""")
        if not newer.get(b, {}).get("lost_organic")]
    organic += [[position[b], x["date"], [ingredient(n) for n in sorted(set(x["lost_organic"]))]]
                for b, x in newer.items() if x["lost_organic"]]
    organic.sort(key=lambda o: str(o[1]), reverse=True)

    use_files = defaultdict(dict)
    for i, found in uses.items():
        use_files[i % INGREDIENT_FILES][i] = {s: sorted(e, key=lambda x: str(x[1]), reverse=True) for s, e in found.items()}
    summary = {
        "tracked": q("select count(*) from dim_products")[0][0],
        "changes": q("select count(*) from fct_ingredient_changes")[0][0],
        "changed": sum(any(c[2] for c in changes[p[0]]) for p in products),
        "smartlabel": len(newer), "smartlabelChanged": sum(x["is_real"] for x in smartlabel),
        "updated": q("select max(last_verified) from dim_products")[0][0],  # USDA's newest record
        "latest": max(changes[p[0]][0][0] for p in products),
        "dyes": len(dyes), "organic": len(organic), "allergens": len(allergens),
    }
    used = lambda i: [len(uses[i][s]) if i in uses else 0 for s in ("removed", "added")]
    write(out / "products.json", {"ingredientFiles": INGREDIENT_FILES, "categories": categories, "ingredients": names, "products": rows})
    write(out / "names.json", sorted(([n, sum(used(i))] for i, n in enumerate(names) if sum(used(i)) >= SEARCHABLE_FROM), key=lambda x: -x[1]))
    example = next((d for d in dyes if products[d[0]][0] == EXAMPLE), dyes[0] if dyes else None)
    catalog = export_catalog(db, out, tidy, {b: i // PER_FILE for b, i in position.items()},
                             {b: [x["date"], x["url"]] for b, x in newer.items()}, photos or {})
    write(out / "summary.json", summary | catalog | {
        "example": example and [products[example[0]][0], example[1]],
        "notable": [[n, *used(ids[n])] for n in NOTABLE if n in ids]})
    top = lambda counts: sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:IN_MONTH]
    write(out / "months.json", [[m, x["usda"], x["brands"], top(x["added"]), top(x["removed"])] for m, x in sorted(months.items(), reverse=True)])
    write(out / "dyes.json", dyes)
    write(out / "organic.json", organic)
    write(out / "allergens.json", sorted(allergens, key=lambda a: str(a[1]), reverse=True))
    write_parts(out / "changes", labels)
    write_parts(out / "ingredients", use_files)
    return summary


if __name__ == "__main__":
    pages = DATA / "smartlabel" / "changes.json"  # optional: see smartlabel.py
    with duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True) as db:
        names = dict(db.sql("select barcode, product_name from dim_products").fetchall())
        print(export(db, smartlabel=json.loads(pages.read_text(encoding="utf-8")) if pages.exists() else [], photos=load_photos(names)))
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"wrote {size / 1e6:.0f} MB to {OUT}")
