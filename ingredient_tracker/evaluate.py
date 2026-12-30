"""Score the parser against the hand labels: python -m ingredient_tracker.evaluate [tune|test|final]"""
import csv
import math
import sys
from pathlib import Path

from .parser import compare

SAMPLE = Path("labels/sample.csv")
HUMAN_LABELS, AI_LABELS = Path("labels/labels.csv"), Path("labels/ai_labels.csv")
LABELS = Path("labels/final_labels.csv")           # written by settle.py


def read_labels(path: Path = LABELS) -> dict[str, str]:
    """Labels are appended as they are made, so the last one for an id wins."""
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as f:
        return {r["id"]: r["label"] for r in csv.DictReader(f)}


def interval(hits: int, n: int) -> tuple[float, float]:
    """95% Wilson interval: how far off a score from this few examples could be."""
    if n == 0:
        return 0.0, 1.0
    z, p = 1.96, hits / n
    mid, spread = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid - spread) / (1 + z * z / n), (mid + spread) / (1 + z * z / n)


def score(sample: list[dict], labels: dict[str, str]) -> dict:
    out = {"right": 0, "false_alarm": [], "missed": [], "correctly_ignored": 0, "unsure": 0, "unlabeled": 0}
    for r in sample:
        label = labels.get(r["id"])
        if label not in ("real", "not_real"):
            out["unsure" if label == "unsure" else "unlabeled"] += 1
            continue
        flagged = compare(r["old_ingredients"], r["new_ingredients"]).is_real
        if flagged and label == "real":
            out["right"] += 1
        elif flagged:
            out["false_alarm"].append(r["id"])
        elif label == "real":
            out["missed"].append(r["id"])
        else:
            out["correctly_ignored"] += 1
    return out


def main(split: str) -> None:
    # The final sample was labeled by AI only; no person checked it.
    folder = Path("labels/final") if split == "final" else SAMPLE.parent
    with (folder / "sample.csv").open(newline="", encoding="utf-8") as f:
        sample = [r for r in csv.DictReader(f) if r["split"] == split]
    s = score(sample, read_labels(folder / "ai_labels.csv" if split == "final" else LABELS))
    print(f"{split}: {len(sample)} changes, {s['unlabeled']} not labeled yet, {s['unsure']} unsure (left out)")
    for name, wrong, meaning in [("Precision", s["false_alarm"], "flagged changes that are real"),
                                 ("Recall", s["missed"], "real changes that were flagged")]:
        n = s["right"] + len(wrong)
        lo, hi = interval(s["right"], n)
        shown = f"{s['right'] / n:.1%}" if n else "n/a"
        print(f"{name}: {shown} ({s['right']}/{n} {meaning}; 95% range {lo:.0%} to {hi:.0%})")
    if split in ("tune", "final"):
        print("False alarms:", *s["false_alarm"] or ["none"])
        print("Missed:", *s["missed"] or ["none"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tune")
