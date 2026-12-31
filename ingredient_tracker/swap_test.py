"""Test the swap finder in swaps.py against a simple method: python -m ingredient_tracker.swap_test {draw,show,score} {tune,test,test2}

The simple method takes the better-graded product in the same category whose name shares the most words.
"draw" writes both picks side by side in random order. "score" says how often each was judged the better swap.
The simple method won, so swaps.py now works the same way. See labels/swaps/README.md.
"""
import csv
import multiprocessing as mp
import random
import sys
from collections import defaultdict
from pathlib import Path

import duckdb

from .config import DATA, SILVER
from .health_test import chance
from .swaps import Shelf, connect, shelf

FOLDER = Path("labels/swaps")
SEEDS = {"tune": (20261231, 60), "test": (20270101, 150), "test2": (20270102, 150)}


def simple(s: Shelf, position: int) -> str | None:
    """The better-graded product with the largest share of words in common."""
    f, words = s.foods[position], set(s.foods[position].words)
    better = [g for g in s.foods[:s.starts[f.grade]] if g.kind == f.kind and g.score <= f.score - 3 and words & set(g.words)]
    best = max(better, key=lambda g: len(words & set(g.words)) / len(words | set(g.words)), default=None)
    return best and best.barcode


def both(job: tuple[str, list[str]]) -> list[tuple[str, str, str]]:
    """(product, our pick, the simple pick) for some products of one category."""
    category, barcodes = job
    with connect(SILVER) as db:
        s = shelf(db, category)
    place = {f.barcode: i for i, f in enumerate(s.foods)}
    return [(b, next((x[0] for x in s.swaps(s.foods[place[b]], place[b])), ""), simple(s, place[b]) or "") for b in barcodes]


def draw(which: str) -> None:
    seed, count = SEEDS[which]
    rng = random.Random(seed)
    with duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True) as db:
        pool = db.sql("select barcode, category from mart_health where grade in ('C', 'D', 'E') and category is not null order by barcode").fetchall()
    jobs = defaultdict(list)
    for barcode, category in rng.sample(pool, count):
        jobs[category].append(barcode)
    with mp.Pool(4) as workers:
        found = [r for rows in workers.imap(both, sorted(jobs.items())) for r in rows]
    used = {r["barcode"] for f in FOLDER.glob("*.csv") if "answers" not in f.name and f.stem != which for r in csv.DictReader(f.open())}
    if used & {b for b, *_ in found}:
        raise ValueError("a product was drawn before, so change the seed")
    rows = []
    for barcode, ours, theirs in found:
        pair = [("ours", ours), ("simple", theirs)]
        rng.shuffle(pair)
        rows.append([barcode, pair[0][1], pair[1][1], pair[0][0]])
    rng.shuffle(rows)
    FOLDER.mkdir(parents=True, exist_ok=True)
    with (FOLDER / f"{which}.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["number", "barcode", "x", "y", "x_is"])
        w.writerows([i, *r] for i, r in enumerate(rows, 1))


def show(which: str) -> None:
    """Print the picks for judging, without saying which method made which."""
    db = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    for r in csv.DictReader((FOLDER / f"{which}.csv").open()):
        if r["x"] == r["y"]:
            continue
        category = db.execute("select category from dim_products where barcode = ?", [r["barcode"]]).fetchone()[0]
        print(f"#{r['number']} {category}")
        for label, barcode in (("-", r["barcode"]), ("X", r["x"]), ("Y", r["y"])):
            found = db.execute("""select product_name, brand, grade, left(current_ingredients, 110) from mart_health
                join dim_products d using (barcode, product_name, brand) where barcode = ?""", [barcode]).fetchone()
            print(f" {label} {' | '.join(map(str, found)) if found else 'no swap'}")


def score(which: str) -> None:
    answers = {r["number"]: r["answer"] for r in csv.DictReader((FOLDER / f"{which}_answers.csv").open())}
    ours = theirs = same = equal = 0
    for r in csv.DictReader((FOLDER / f"{which}.csv").open()):
        answer = answers.get(r["number"])
        if r["x"] == r["y"]:
            same += 1
        elif answer == "=":
            equal += 1
        elif (answer == "X") == (r["x_is"] == "ours"):
            ours += 1
        else:
            theirs += 1
    print(f"{which}: same pick {same}, judged equal {equal}, ours better {ours}, simple better {theirs}, p = {chance(ours, theirs):.4f}")


if __name__ == "__main__":
    {"draw": draw, "show": show, "score": score}[sys.argv[1]](sys.argv[2])
