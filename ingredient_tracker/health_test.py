"""Score a health grade against the judged pairs: python -m ingredient_tracker.health_test {tune,test}

A pair counts as right when the healthier product, as judged beforehand, gets the better score. Pairs
judged "=" are left out. Equal scores earn half a point, the same as guessing.
"""
import csv
import sys
from math import comb
from pathlib import Path

import duckdb

from .config import DATA, SILVER
from .health import FACTS, VERSIONS

FOLDER = Path("labels/health")


def load(which: str) -> list[tuple]:
    """(pair, answer, product A, product B) for one set, each product as (facts, name, category, ingredients)."""
    answers = {r["pair"]: r["answer"] for r in csv.DictReader((FOLDER / "answers.csv").open())}
    pairs = [r for r in csv.DictReader((FOLDER / "pairs.csv").open(encoding="utf-8")) if r["set"] == which]
    db = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    codes = [r[s] for r in pairs for s in ("a_barcode", "b_barcode")]
    rows = db.execute(f"""select barcode, product_name, category, current_ingredients, {', '.join('n.' + f for f in FACTS)}
        from dim_products join read_parquet('{SILVER}/nutrition/*.parquet') n using (barcode)
        where barcode in (select unnest(?))""", [codes]).fetchall()
    found = {r[0]: (dict(zip(FACTS, r[4:])), *r[1:4]) for r in rows}
    return [(int(r["pair"]), answers[r["pair"]], found[r["a_barcode"]], found[r["b_barcode"]]) for r in pairs]


def points(grade, pairs: list[tuple]) -> dict[int, float]:
    """1 when the judged winner scores better, 0.5 for a tie, 0 when it scores worse."""
    out = {}
    for number, answer, a, b in pairs:
        x, y = grade(*a).score, grade(*b).score
        if answer != "=" and x is not None and y is not None:
            won = (x < y) if answer == "A" else (y < x)
            out[number] = 0.5 if x == y else float(won)
    return out


def chance(better: int, worse: int) -> float:
    """Two-sided sign test: how often a split at least this uneven happens when neither version is better."""
    n = better + worse
    return min(1.0, 2 * sum(comb(n, k) for k in range(max(better, worse), n + 1)) / 2**n) if n else 1.0


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "tune"
    pairs = load(which)
    base = points(VERSIONS["baseline"], pairs)
    print(f"{which}: {len(pairs)} pairs, {len(base)} with a clear answer and a score")
    for name, grade in VERSIONS.items():
        got = points(grade, pairs)
        better, worse = sum(got[k] > base[k] for k in base), sum(got[k] < base[k] for k in base)
        print(f"  {name:<22} {100 * sum(got.values()) / len(got):5.1f}%  better on {better}, worse on {worse}, p = {chance(better, worse):.3f}")
    if "--wrong" in sys.argv:
        for number, answer, a, b in pairs:
            if base.get(number, 1) < 1:
                x, y = (VERSIONS["baseline"](*p) for p in (a, b))
                print(f"#{number} judged {answer}: A {x.score} {x.points} | B {y.score} {y.points} | {a[1][:40]} / {b[1][:40]}")


if __name__ == "__main__":
    main()
