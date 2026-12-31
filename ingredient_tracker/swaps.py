"""Silver: healthier swaps for each product, with how close each one is: python -m ingredient_tracker swaps

A swap comes from the same category and must grade clearly better. It never adds meat or fish to a food that
has none, keeps claims such as "vegan" or "gluten free", is not the same single ingredient under another brand,
and is not a much drier food, such as soup mix for canned soup, because grades compare equal weights.

Swaps are ordered by the share of name words they have in common, then by the better grade. A more elaborate
order lost to this one in two blind tests (labels/swaps/README.md). The closeness score, 0 to 100, is there to
show how good the match is and to leave out weak ones:

  name         40  share of words in common
  type         25  the word that says what it is: "chips", "bread", "salsa"
  ingredients  20  shared ingredients, where rarer ones and those listed early count more
  balance      15  how alike the calories split between protein, carbs and fat

Plain Python with no Spark. Each category is worked out on its own, so they run side by side.
"""
import heapq
import multiprocessing as mp
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log, sqrt
from pathlib import Path

import duckdb

from .parser import parse

WEIGHTS = {"name": 40, "ingredients": 20, "type": 25, "balance": 15}
KEEP = 8                # per product, so some are left after a dietary filter
SHORTLIST = 200         # best names looked at for each product
CLOSE_ENOUGH = 25       # below this there is no swap
DRIER = 3               # a swap with more than this many times the calories per 100 g is a dry form of the food
BETTER_BY = 3           # points of health score, on top of a better letter
RECENT = 2024           # between equal swaps a newer label wins, because an older product may be gone from shops
RARE = 8                # an ingredient on fewer products than this counts as if it were on this many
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
    kcal: float             # per 100 g


def food(row: tuple) -> Food:
    barcode, name, brand, grade, score, kind, year, ingredients, protein, carbs, fat, kcal = row
    calories = (4 * (protein or 0), 4 * (carbs or 0), 9 * (fat or 0))
    total = sum(calories) or 1
    label = f"{name} {ingredients or ''}".upper()
    return Food(barcode, name or "", brand or "", grade, score, kind, year or 0, name_words(name, brand), type_words(name, brand),
                parse(ingredients)[:25], tuple(c / total for c in calories),
                bool(ANIMAL.search(label)), frozenset(i for i, c in enumerate(CLAIMS) if c.search((name or "").upper())), kcal or 0)


class Shelf:
    """The products of one category, ready to be compared with each other."""

    def __init__(self, foods: list[Food]):
        self.foods = sorted(foods, key=lambda f: (f.grade, f.year < RECENT, f.barcode))
        n = len(foods)
        rarity = lambda counts: {w: log(1 + n / max(c, RARE)) for w, c in counts.items()}
        self.part_weight = rarity(Counter(p for f in foods for p in f.parts))
        self.part_maps = [{p: self.part_weight[p] / sqrt(i + 1) for i, p in enumerate(f.parts)} for f in self.foods]
        self.sets = [set(f.words) for f in self.foods]
        self.having = defaultdict(list)  # word -> positions, healthiest grade first
        for i, f in enumerate(self.foods):
            for w in f.words:
                self.having[w].append(i)
        self.starts = {g: next((i for i, f in enumerate(self.foods) if f.grade >= g), n) for g in "ABCDE"}
        self.known = {}

    def by_name(self, f: Food) -> list[tuple[float, int]]:
        """Better-graded products as (share of words in common, position): most alike first, then best grade."""
        end = self.starts[f.grade]
        key = (frozenset(f.words), end, f.kind)
        if key not in self.known:
            words, common = set(f.words), Counter()
            for w in f.words:
                common.update(self.having[w][:bisect_left(self.having[w], end)])
            alike = ((n / len(words | self.sets[i]), -i) for i, n in common.items() if self.foods[i].kind == f.kind)
            self.known[key] = [(share, -i) for share, i in heapq.nlargest(SHORTLIST, alike)]
        return [(share, i) for share, i in self.known[key] if self.foods[i].score <= f.score - BETTER_BY
                and (f.animal or not self.foods[i].animal) and f.claims <= self.foods[i].claims
                and self.foods[i].kcal <= DRIER * max(f.kcal, 20)]

    def closeness(self, f: Food, parts: dict, name: float, i: int) -> dict[str, float]:
        g, other = self.foods[i], self.part_maps[i]
        shared = sum(min(v, other[p]) for p, v in parts.items() if p in other)
        either = sum(parts.values()) + sum(other.values()) - shared
        return {"name": name, "ingredients": shared / either if either else 0.0,
                "type": 1.0 if f.types & g.types else 0.5 if f.types & set(g.words) else 0.0,
                "balance": 1 - sum(abs(a - b) for a, b in zip(f.balance, g.balance)) / 2}

    def swaps(self, f: Food, position: int) -> list[tuple]:
        """Up to KEEP swaps as (barcode, closeness, name, ingredients, type, balance), best first."""
        out, seen = [], {(f.brand, frozenset(f.words))}
        for name, i in self.by_name(f):
            g = self.foods[i]
            if (key := (g.brand, frozenset(g.words))) in seen:
                continue
            if len(f.parts) == 1 and f.parts == g.parts and not f.animal:
                continue  # the same single ingredient is the same food, so a better grade comes from a label mistake
            parts = self.closeness(f, self.part_maps[position], name, i)
            total = sum(WEIGHTS[k] * v for k, v in parts.items())
            if total >= CLOSE_ENOUGH:
                seen.add(key)
                out.append((g.barcode, round(total), *(round(100 * parts[k]) for k in WEIGHTS)))
            if len(out) == KEEP:
                break
        return out


FOODS = """create view foods as
    select p.barcode, p.product_name, coalesce(p.brand_name, p.brand_owner) as brand, h.grade, h.score, h.kind, year(p.last_verified) as year,
        v.ingredients, n.protein, n.carbs, n.fat, n.kcal, p.branded_food_category as category
    from '{0}/products/*.parquet' p join '{0}/health/*.parquet' h using (barcode) join '{0}/nutrition/*.parquet' n using (barcode)
        left join (select barcode, ingredients from '{0}/ingredient_versions/*.parquet' where is_current) v using (barcode)
    where h.grade is not null and n.kcal is not null and p.branded_food_category is not null"""


def connect(silver: Path, threads: int = 1) -> duckdb.DuckDBPyConnection:
    db = duckdb.connect(config={"threads": threads})
    db.execute(FOODS.format(silver))
    return db


def shelf(db: duckdb.DuckDBPyConnection, category: str) -> Shelf:
    return Shelf([food(r) for r in db.execute("select * exclude (category) from foods where category = ?", [category]).fetchall()])


def work(job: tuple[str, str]) -> list[tuple]:
    silver, category = job
    with connect(silver) as db:
        s = shelf(db, category)
    return [(f.barcode, place, *swap) for i, f in enumerate(s.foods) if f.grade > "A"
            for place, swap in enumerate(s.swaps(f, i), 1)]


def build(silver: Path) -> dict[str, int]:
    """Write every swap to silver/swaps and count the products that have one."""
    with connect(silver, 4) as db:
        categories = [c for c, _ in db.sql("select category, count(*) from foods group by 1 order by 2 desc").fetchall()]
        need = db.sql("select count(*) from foods where grade > 'A'").fetchall()[0][0]
    out = silver / "swaps"
    out.mkdir(parents=True, exist_ok=True)
    text, done = out / "swaps.csv", out / "swaps.parquet"
    with mp.Pool(4) as pool, text.open("w") as f:
        f.write("barcode,place,swap_barcode,closeness,name_match,ingredient_match,type_match,balance_match\n")
        for rows in pool.imap_unordered(work, [(silver, c) for c in categories]):
            f.writelines(",".join(map(str, r)) + "\n" for r in rows)
    whole = "place closeness name_match ingredient_match type_match balance_match".split()
    types = {"barcode": "varchar", "swap_barcode": "varchar"} | {c: "integer" for c in whole}
    duckdb.sql(f"copy (select * from read_csv('{text}', types = {types}) order by barcode, place) to '{done}' (format parquet)")
    text.unlink()
    have, rows = duckdb.sql(f"select count(distinct barcode), count(*) from '{done}'").fetchall()[0]
    return {"graded B to E": need, "with a swap": have, "swaps": rows}
