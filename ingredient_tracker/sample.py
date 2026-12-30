"""Draw the changes a person will label.

The draw is a simple random sample of every text change and never looks at the parser's
answer. That way the labels stay valid when the parser is improved, and they reveal real
changes it missed as well as false alarms.
"""
import csv
import hashlib
from pathlib import Path

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

SAMPLE = Path("labels/sample.csv")
SIZE, SEED = 300, "2026-12-30"
FINAL, FINAL_SIZE, FINAL_SEED = Path("labels/final/sample.csv"), 200, "final-2026-12-30"
FIELDS = ["id", "split", "product_name", "brand", "old_ingredients", "new_ingredients"]


def draw(changes: DataFrame, products: DataFrame, size: int = SIZE, seed: str = SEED,
         exclude: set[str] = frozenset(), split: str | None = None) -> list[dict]:
    """Pick changes at random. Products in exclude (barcodes) are left out completely."""
    if exclude:
        changes = changes.where(~F.col("barcode").isin(sorted(exclude)))
    # Ordering by a hash of the key is random but repeatable on any machine.
    picked = changes.orderBy(F.sha2(F.concat_ws("|", F.lit(seed), "barcode", "version"), 256)).limit(size)
    rows = picked.join(products.select("barcode", "product_name", F.coalesce("brand_name", "brand_owner").alias("brand")),
                       "barcode", "left").collect()
    rows.sort(key=lambda r: hash_key(seed, r.barcode, r.version))
    # Alternate halves: tune the parser on one, measure it once on the other.
    return [{"id": f"{r.barcode}-{r.version}", "split": split or ("tune" if i % 2 == 0 else "test"),
             "product_name": r.product_name, "brand": r.brand,
             "old_ingredients": r.old_ingredients, "new_ingredients": r.new_ingredients}
            for i, r in enumerate(rows)]


def hash_key(seed, barcode, version) -> str:
    return hashlib.sha256(f"{seed}|{barcode}|{version}".encode()).hexdigest()


def seen_barcodes(path: Path = SAMPLE) -> set[str]:
    with path.open(newline="", encoding="utf-8") as f:
        return {r["id"].rsplit("-", 1)[0] for r in csv.DictReader(f)}


def write(rows: list[dict], path: Path = SAMPLE) -> None:
    if path.exists():
        raise FileExistsError(f"{path} already exists; replacing it would orphan your labels")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
