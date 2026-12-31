"""Write the brand pages' data from the dbt tables. Used by catalog.py.

brands.json      every brand: [key, name, products, main category, percent graded A or B, percent of labels from 2024 or later]
brands/<n>.json  PER_FILE brands: {key: {categories: [[category, *COUNTS]], best: [product numbers], worst: [...]}}
"""
import json
from collections import defaultdict
from pathlib import Path

import duckdb

PER_FILE = 50
SHOWN = 5  # best and worst products per brand
MIN_GRADED = 5  # fewer graded products than this say too little about a brand
COUNTS = ["products", "recent_labels", "graded", "grade_a", "grade_b", "grade_c", "grade_d", "grade_e", "changed_products",
          "real_changes", "has_dye_now", "dropped_dyes"]


def export_brands(db: duckdb.DuckDBPyConnection, out: Path, tidy, number: dict[str, int], category_id: dict[str, int]) -> int:
    categories, ends = defaultdict(list), defaultdict(dict)
    for key, category, *counts in db.sql(f"select brand_key, category, {', '.join(COUNTS)} from mart_brand_categories order by products desc, category").fetchall():
        categories[key].append([category_id[category], *map(int, counts)])
    # Products with the same name differ only in size, so one is enough. Newer labels come first among equals.
    for key, side, barcodes in db.sql(f"""
            with graded as (
                select b.brand_key, h.barcode, h.score, h.last_verified,
                    row_number() over (partition by b.brand_key, upper(h.product_name) order by h.last_verified desc, h.barcode) as copy
                from mart_health h
                join (select distinct brand, trim(regexp_replace(regexp_replace(upper(brand), '[''’]', '', 'g'), '[^A-Z0-9%&]+', ' ', 'g')) as brand_key
                    from dim_products) b using (brand)
                where h.grade is not null and b.brand_key in (select brand_key from mart_brands where graded >= {MIN_GRADED})),
            placed as (
                select brand_key, barcode, row_number() over (partition by brand_key order by score, last_verified desc, barcode) as best,
                    row_number() over (partition by brand_key order by score desc, last_verified desc, barcode) as worst
                from graded where copy = 1)
            select brand_key, 'best', list(barcode order by best) from placed where best <= {SHOWN} and best < worst group by 1
            union all
            select brand_key, 'worst', list(barcode order by worst) from placed where worst <= {SHOWN} and worst < best group by 1""").fetchall():
        ends[key][side] = [number[b] for b in barcodes]

    index, parts = [], defaultdict(dict)
    brands = db.sql("select brand_key, brand_name, products, graded, grade_a + grade_b, recent_labels from mart_brands order by products desc, brand_key").fetchall()
    for i, (key, name, products, graded, good, recent) in enumerate(brands):
        index.append([key, tidy(name), int(products), categories[key][0][0], round(100 * good / graded) if graded >= MIN_GRADED else None, round(100 * recent / products)])
        parts[i // PER_FILE][key] = {"categories": categories[key], **ends[key]}
    folder = out / "brands"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):
        old.unlink()
    for part, data in parts.items():
        (folder / f"{part}.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    (out / "brands.json").write_text(json.dumps({"perFile": PER_FILE, "minGraded": MIN_GRADED, "counts": COUNTS, "brands": index}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(index)
