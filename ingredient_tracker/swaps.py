"""Silver: healthier swaps for each product, with how close each one is: python -m ingredient_tracker swaps

A swap comes from the same category and must grade clearly better. It never adds meat or fish to a food that
has none, and keeps claims such as "vegan" or "gluten free". Closeness runs from 0 to 100:

  name         40  shared words, where a rarer word such as "teriyaki" counts more than a common one
  ingredients  20  shared ingredients, weighted the same way and by how early they are listed
  type         25  the word that says what it is: "chips", "bread", "salsa"
  balance      15  how alike the calories split between protein, carbs and fat

Plain Python with no Spark. Each category is worked out on its own, so they run side by side.
"""
import heapq
import multiprocessing as mp
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log, sqrt
from pathlib import Path

import duckdb

from .parser import parse

WEIGHTS = {"name": 40, "ingredients": 20, "type": 25, "balance": 15}
KEEP = 8                # per product, so some are left after a dietary filter
SHORTLIST = 60          # best names that go on to the full comparison
CLOSE_ENOUGH = 41       # below this there is no swap
BETTER_BY = 3           # points of health score, on top of a better letter
# Used only to choose between swaps that are about as close.
RECENT, RECENT_BONUS = 2024, 3  # an older product may be gone from shops
GAIN_BONUS = 10                 # for a swap that is much healthier, not just a little
RARE = 8                        # a word on fewer products than this counts as if it were on this many
SAME_WORD = {"DOUGHNUT": "DONUT", "GUMMI": "GUMMY", "BARBECUE": "BBQ", "BARBEQUE": "BBQ", "YOGHURT": "YOGURT", "CATSUP": "KETCHUP",
             "CHILE": "CHILI", "CHILLI": "CHILI", "FLAKED": "FLAKE", "UNSWEET": "UNSWEETENED", "VEGGY": "VEGETABLE"}

# Words that say little about which food it is.
FILLER = set("""A AN AND OF WITH IN THE FOR BY FROM MADE OR TO ON STYLE FLAVORED FLAVOR FLAVOUR NATURAL ALL PREMIUM ORIGINAL CLASSIC REAL
    ORGANIC GOURMET QUALITY BRAND PACK COUNT CT OZ LB LBS G KG ML FL VALUE SIZE FAMILY NEW FREE NON GMO GLUTEN NATURALLY ARTIFICIALLY
    ARTIFICIAL OTHER DELICIOUS AUTHENTIC TRADITIONAL OLD FASHIONED PERFECT PURE FRESH SELECT INC FOODS FOOD COMPANY CO""".split())

# Words for how a food is cut or packed. "Feta chunk" is not close to "Muenster chunk".
CUT = set("CHUNK SLICE SLICED SHRED SHREDDED BLOCK PIECE CENTER FILLING ICING TOPPING POUCH CUP BAG BOX TRAY".split())
ANIMAL = re.compile(r"\b(?:BEEF|PORK|HAM|BACON|VEAL|LAMB|BISON|VENISON|CHICKEN|TURKEY|DUCK|SAUSAGE|SALAMI|PEPPERONI|FISH|SALMON|TUNA|SHRIMP|CRAB"
                    r"|LOBSTER|CLAM|ANCHOV\w+|SARDINE|COD|TILAPIA|POLLOCK|MEAT)S?\b")
CLAIMS = [re.compile(c) for c in (r"\bVEGAN\b|PLANT[- ]BASED|MEATLESS|\bVEGETARIAN\b", r"GLUTEN[- ]FREE", r"(?:DAIRY|LACTOSE)[- ]FREE|NON[- ]?DAIRY",
                                  r"\bKOSHER\b", r"\bHALAL\b")]


def stem(word: str) -> str:
    if len(word) > 3 and word.endswith("S") and not word.endswith(("SS", "US")):
        word = word[:-1]
    if len(word) > 4 and word.endswith("IE"):  # cookie, cookies and cooky are one word here
        word = word[:-2] + "Y"
    return SAME_WORD.get(word, word)


def name_words(name: str | None, brand: str | None) -> list[str]:
    """'LAY'S CLASSIC POTATO CHIPS, CLASSIC' by Lay's -> ['POTATO', 'CHIP']"""
    split = lambda t: re.findall(r"[A-Z0-9%]+", (t or "").upper().replace("'", "").replace("’", ""))
    skip = FILLER | set(split(brand))
    words = [stem(w) for w in split(name) if w not in skip and not w.isdigit()]
    return list(dict.fromkeys(words or [stem(w) for w in split(name)]))


def type_words(name: str | None, brand: str | None) -> set[str]:
    """Words that say what the food is: the last one of its first part, and the last one before "with"."""
    skip = set(re.findall(r"[A-Z0-9]+", (brand or "").upper()))
    for part in (name or "").upper().split(","):
        if set(re.findall(r"[A-Z0-9]+", part)) - skip:  # skip a part that only repeats the brand
            ends = (name_words(p, brand) for p in (part, re.split(r"\b(?:WITH|MADE|IN|FOR|DRIZZLED|FILLED)\b", part)[0]))
            return {next((w for w in reversed(words) if w not in CUT), words[-1]) for words in ends if words}
    return set()


@dataclass
class Food:
    barcode: str
    name: str
    brand: str
    grade: str
    score: float
    kind: str
    year: int
    words: list[str]
    types: set[str]
    parts: list[str]
    balance: tuple[float, float, float]
    animal: bool            # names meat or fish, in its name or its ingredients
    claims: frozenset[int]


def food(row: tuple) -> Food:
    barcode, name, brand, grade, score, kind, year, ingredients, protein, carbs, fat = row
    calories = (4 * (protein or 0), 4 * (carbs or 0), 9 * (fat or 0))
    total = sum(calories) or 1
    label = f"{name} {ingredients or ''}".upper()
    return Food(barcode, name or "", brand or "", grade, score, kind, year or 0, name_words(name, brand), type_words(name, brand),
                parse(ingredients)[:25], tuple(c / total for c in calories),
                bool(ANIMAL.search(label)), frozenset(i for i, c in enumerate(CLAIMS) if c.search((name or "").upper())))


class Shelf:
    """The products of one category, ready to be compared with each other."""

    def __init__(self, foods: list[Food]):
        self.foods = sorted(foods, key=lambda f: (f.grade, f.barcode))
        n = len(foods)
        rarity = lambda counts: {w: log(1 + n / max(c, RARE)) for w, c in counts.items()}
        self.word_weight = rarity(Counter(w for f in foods for w in f.words))
        self.part_weight = rarity(Counter(p for f in foods for p in f.parts))
        self.length = [sqrt(sum(self.word_weight[w] ** 2 for w in f.words)) or 1 for f in self.foods]
        self.part_maps = [{p: self.part_weight[p] / sqrt(i + 1) for i, p in enumerate(f.parts)} for f in self.foods]
        self.sets = [set(f.words) for f in self.foods]
        self.having = defaultdict(list)  # word -> positions, healthiest grade first
        for i, f in enumerate(self.foods):
            for w in f.words:
                self.having[w].append(i)
        self.starts = {g: next((i for i, f in enumerate(self.foods) if f.grade >= g), n) for g in "ABCDE"}
        self.known = {}

    def by_name(self, f: Food) -> list[tuple[float, int]]:
        """Better-graded products with the most similar names, as (similarity 0 to 1, position)."""
        end = self.starts[f.grade]
        key = (tuple(sorted(f.words)), end, f.kind)
        if key not in self.known:
            total = defaultdict(float)
            for w in f.words:
                gain = self.word_weight[w] ** 2
                for i in self.having[w]:
                    if i >= end:
                        break
                    total[i] += gain
            length, words = sqrt(sum(self.word_weight[w] ** 2 for w in f.words)) or 1, set(f.words)
            # The average of two measures: one that favors rare words, and the plain share of words in common.
            alike = lambda i, t: (t / length / self.length[i] + len(words & self.sets[i]) / len(words | self.sets[i])) / 2
            self.known[key] = heapq.nlargest(3 * SHORTLIST, ((alike(i, t), i) for i, t in total.items() if self.foods[i].kind == f.kind))
        return [(s, i) for s, i in self.known[key] if self.foods[i].score <= f.score - BETTER_BY
                and (f.animal or not self.foods[i].animal) and f.claims <= self.foods[i].claims]

    def closeness(self, f: Food, parts: dict, name: float, i: int) -> dict[str, float]:
        g, other = self.foods[i], self.part_maps[i]
        shared = sum(min(v, other[p]) for p, v in parts.items() if p in other)
        either = sum(parts.values()) + sum(other.values()) - shared
        return {"name": name, "ingredients": shared / either if either else 0.0,
                "type": 1.0 if f.types & g.types else 0.5 if f.types & set(g.words) else 0.0,
                "balance": 1 - sum(abs(a - b) for a, b in zip(f.balance, g.balance)) / 2}

    def swaps(self, f: Food, position: int) -> list[tuple]:
        """Up to KEEP swaps as (barcode, closeness, name, ingredients, type, balance), closest first."""
        ranked = []
        for name, i in self.by_name(f)[:SHORTLIST]:
            parts = self.closeness(f, self.part_maps[position], name, i)
            total = sum(WEIGHTS[k] * v for k, v in parts.items())
            bonus = RECENT_BONUS * (self.foods[i].year >= RECENT) + GAIN_BONUS * min(1, (f.score - self.foods[i].score) / 15)
            if total >= CLOSE_ENOUGH:
                ranked.append((total + bonus, -i, total, parts))
        out, seen = [], {(f.brand, tuple(sorted(f.words)))}
        for _, i, total, parts in sorted(ranked, key=lambda r: r[:2], reverse=True):
            g = self.foods[-i]
            if (key := (g.brand, tuple(sorted(g.words)))) not in seen:
                seen.add(key)
                out.append((g.barcode, round(total), *(round(100 * parts[k]) for k in WEIGHTS)))
        return out[:KEEP]


QUERY = """select h.barcode, h.product_name, h.brand, h.grade, h.score, h.kind, year(h.last_verified), p.current_ingredients,
        h.protein, h.carbs, h.fat
    from mart_health h join dim_products p using (barcode)
    where h.grade is not null and h.kcal is not null and h.category = ?"""


def shelf(db: duckdb.DuckDBPyConnection, category: str) -> Shelf:
    return Shelf([food(r) for r in db.execute(QUERY, [category]).fetchall()])


def work(job: tuple[str, str]) -> list[tuple]:
    path, category = job
    with duckdb.connect(path, read_only=True, config={"threads": 1}) as db:
        s = shelf(db, category)
    return [(f.barcode, rank, *swap) for i, f in enumerate(s.foods) if f.grade > "A"
            for rank, swap in enumerate(s.swaps(f, i), 1)]


def build(warehouse: Path, out: Path) -> tuple[int, int]:
    """Write every swap. Returns how many products have one and how many could use one."""
    with duckdb.connect(str(warehouse), read_only=True) as db:
        sizes = db.sql("select category, count(*) from mart_health where grade is not null and category is not null group by 1 order by 2 desc").fetchall()
        need = db.sql("select count(*) from mart_health where grade > 'A'").fetchone()[0]
    out.mkdir(parents=True, exist_ok=True)
    text = out / "swaps.csv"
    with mp.Pool(4) as pool, text.open("w") as f:
        f.write("barcode,place,swap_barcode,closeness,name_match,ingredient_match,type_match,balance_match\n")
        for rows in pool.imap_unordered(work, [(str(warehouse), c) for c, _ in sizes]):
            f.writelines(",".join(map(str, r)) + "\n" for r in rows)
    duckdb.sql(f"""copy (select * from read_csv('{text}', types = {{'barcode': 'varchar', 'swap_barcode': 'varchar'}}) order by barcode, place)
        to '{out}/swaps.parquet' (format parquet)""")
    text.unlink()
    return duckdb.sql(f"select count(distinct barcode) from '{out}/swaps.parquet'").fetchone()[0], need
