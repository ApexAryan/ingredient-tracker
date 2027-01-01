"""Write every product to small files the browser can search without a server. Used by site.py.

Each product gets a number: products for shoppers first and ones for schools and restaurants last. Within both, labels
from 2024 or later come first, then shorter names. So the lowest numbers are the best results.

words/<first 3 letters>.json  which products have each word in their name or brand, as gaps between numbers
rows/<n>.json                 name, brand, grade and size for lists, PER_ROWS products per file
items/<n>.json                everything a product page shows, PER_ITEMS products per file
vocabulary.txt                every word worth suggesting for a typo, with its number of products
codes/<last 3 digits>.json    the number of each barcode
basics.json                   plain foods the grocery cart can suggest
brands.json, brands/<n>.json  brands with 20 or more products, see brands.py
grades.txt                    one letter per product, for filtering a search by grade
catalog.txt.gz                barcode and brand of every product, for the daily recall check
"""
import gzip
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

import duckdb

from .basics import basics
from .brands import export_brands
from .grades import COUNTED
from .health import ADDITIVES, ADDITIVE_LIMIT

PER_ROWS, PER_ITEMS = 64, 40
RECENT = date(2024, 1, 1)
BULK = 4500  # grams or milliliters, about 10 pounds
KNOWN = 5  # a word in fewer products than this may be a typo itself, unless it is part of a brand
RARE, TIMES = 20, 200  # so may one in fewer than 20 that is a letter away from a word used 200 times as often
SKIP = ["a", "and", "for", "in", "of", "the", "with"]  # too common to search for
NUTRITION = ["kcal", "protein", "carbs", "fat", "saturated_fat", "fiber", "sugar", "added_sugar", "sodium_mg"]


def search_words(text: str) -> set[str]:
    """The same rule as searchWords in site/text.js."""
    plain = unicodedata.normalize("NFKD", text.lower().replace("'", "").replace("’", ""))
    return set(re.findall(r"[a-z0-9]+", re.sub(r"[\u0300-\u036f]", "", plain))) - set(SKIP)


def gaps(numbers: list[int]) -> list[int]:
    return [b - a for a, b in zip([0, *numbers], numbers)]


def short(x: float | None) -> float | int | None:
    """12.0 -> 12 and 3.14159 -> 3.14, to keep the files small."""
    if x is None:
        return None
    x = round(x, 2)
    return int(x) if x == int(x) else x


def one_letter_off(word: str) -> set[str]:
    """Every string one added, dropped, changed or swapped letter away."""
    letters, cuts = "abcdefghijklmnopqrstuvwxyz", [(word[:i], word[i:]) for i in range(len(word) + 1)]
    return ({a + b[1:] for a, b in cuts if b} | {a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1}
            | {a + c + b[1:] for a, b in cuts if b for c in letters} | {a + c + b for a, b in cuts for c in letters})


def vocabulary(counts: dict[str, int], brands: set[str]) -> dict[str, int]:
    """Words that are safe to suggest for a typo. Product names have typos of their own, like "yougurt"."""
    plural = lambda a, b: a == b + "s" or b == a + "s"
    typo = lambda w, n: n < KNOWN or n < RARE and len(w) > 4 and any(counts.get(o, 0) >= n * TIMES and not plural(w, o) for o in one_letter_off(w))
    return {w: n for w, n in counts.items() if len(w) > 2 and not w.isdigit() and (w in brands or not typo(w, n))}


def write_all(folder: Path, files) -> int:
    """Write (name, data) pairs and remove files left from an earlier export."""
    folder.mkdir(parents=True, exist_ok=True)
    kept = set()
    for name, data in files:
        (folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str), encoding="utf-8")
        kept.add(f"{name}.json")
    for old in folder.glob("*.json"):
        if old.name not in kept:
            old.unlink()
    return len(kept)


def export_catalog(db: duckdb.DuckDBPyConnection, out: Path, tidy, change_file: dict[str, int], pages: dict[str, list], photos: dict[str, str]) -> dict:
    """change_file says which changes/<n>.json holds a product, pages its newer SmartLabel date and link, and photos its photo."""
    products = db.sql(f"""
        select h.barcode, h.product_name, h.brand, p.brand_owner, h.category, p.package_weight, h.last_verified, p.latest_fdc_id,
            p.current_ingredients, h.grade, h.grade_status, h.kind, h.score, h.produce_share, h.additives, h.serving_size, h.serving_unit,
            h.household_serving, h.package_amount, h.package_unit, n.as_prepared, coalesce(p.food_service, false), [{", ".join(f"h.{c}_points" for c in COUNTED)}], [{", ".join(f"h.{c}" for c in NUTRITION)}]
        from mart_health h join dim_products p using (barcode) join stg_nutrition n using (barcode)""").fetchall()
    kitchen = lambda p: p[21] or (p[18] or 0) > BULK
    products.sort(key=lambda p: (kitchen(p), p[6] < RECENT, len(p[1] or ""), p[0]))
    number = {p[0]: i for i, p in enumerate(products)}
    categories = sorted({p[4] or "Other" for p in products})
    category_id, additive_id = {c: i for i, c in enumerate(categories)}, {a: i for i, a in enumerate(ADDITIVES)}

    swaps = defaultdict(list)
    for barcode, swap, *match in db.sql("""select barcode, swap_barcode, closeness, name_match, type_match, ingredient_match, balance_match
            from stg_swaps order by barcode, place""").fetchall():
        swaps[barcode].append([number[swap], *match])

    words, codes, rows, items, in_brands = defaultdict(lambda: defaultdict(list)), defaultdict(dict), [], [], set()
    for i, (barcode, name, brand, owner, category, weight, verified, fdc, ingredients, grade, status, kind, score, produce, additives,
            serving, serving_unit, household, package, package_unit, prepared, food_service, points, nutrition) in enumerate(products):
        for w in search_words(f"{name or ''} {brand or ''}"):
            words[w[:3]][w].append(i)
        in_brands |= search_words(brand or "")
        codes[barcode[-3:]][barcode] = i
        name, brand = tidy(name), tidy(brand)
        rows.append([barcode, name, brand, grade, str(verified)[:4], int(barcode in change_file), weight, *([photos[barcode]] if barcode in photos else [])])
        item = {"code": barcode, "name": name, "brand": brand, "owner": owner if (owner or "").lower() != brand.lower() else None,
                "category": category_id[category or "Other"], "weight": weight, "verified": verified, "fdc": fdc, "label": ingredients,
                "grade": grade, "status": None if status == "ok" else status, "kind": None if kind == "food" else kind, "score": short(score),
                "points": [short(p) for p in points] if grade else None, "produce": short(produce),
                "additives": [additive_id[a] for a in additives or []], "facts": [short(x) for x in nutrition] if nutrition[0] is not None else None,
                "serving": [short(serving), serving_unit, household] if serving else None,
                "package": [short(package), package_unit] if package else None,
                "prepared": 1 if prepared else None, "kitchen": 1 if food_service else None,
                "swaps": swaps.get(barcode), "changes": change_file.get(barcode), "page": pages.get(barcode), "photo": photos.get(barcode)}
        items.append({k: v for k, v in item.items() if v not in (None, [], "")})

    chunks = lambda all, size: ((i // size, all[i:i + size]) for i in range(0, len(all), size))
    files = write_all(out / "words", ((k, {w: gaps(v) for w, v in found.items()}) for k, found in words.items()))
    known = vocabulary({w: len(v) for found in words.values() for w, v in found.items()}, in_brands)
    (out / "vocabulary.txt").write_text("\n".join(f"{w} {n}" for w, n in sorted(known.items())), encoding="ascii")
    files += write_all(out / "codes", codes.items())
    files += write_all(out / "rows", chunks(rows, PER_ROWS))
    files += write_all(out / "items", chunks(items, PER_ITEMS))
    brands = export_brands(db, out, tidy, number, category_id)
    (out / "basics.json").write_text(json.dumps(basics(db), separators=(",", ":")), encoding="utf-8")
    (out / "grades.txt").write_text("".join(p[9] or "-" for p in products), encoding="ascii")
    lines = "\n".join(f"{p[0]}\t{' '.join((p[2] or p[3] or '').split())}" for p in products)
    (out / "catalog.txt.gz").write_bytes(gzip.compress(lines.encode("utf-8"), mtime=0))
    shoppers = sum(not kitchen(p) for p in products)
    recent = lambda found: sum(p[6] >= RECENT for p in found)
    return {"perRows": PER_ROWS, "perItems": PER_ITEMS, "skip": SKIP,
            # Numbers below recent, and from shoppers up to kitchenRecent, have a label from 2024 or later.
            "recent": recent(products[:shoppers]), "shoppers": shoppers, "kitchenRecent": shoppers + recent(products[shoppers:]),
            "categories": categories, "points": COUNTED, "facts": NUTRITION, "additiveLimit": ADDITIVE_LIMIT,
            "additives": [{"name": a, "cost": cost, "pattern": p.pattern} for a, (cost, p) in ADDITIVES.items()],
            "photos": len(photos.keys() & number.keys()), "graded": sum(p[9] is not None for p in products), "swapped": len(swaps), "brands": brands, "files": files}
