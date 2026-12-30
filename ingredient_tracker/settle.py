"""Combine the human and AI labels into labels/final_labels.csv.

The two original files are never edited, so the agreement between them stays checkable.
Order of authority: a disagreement the person settled, then the person's own answer,
then the AI's. A person's "unsure" falls through to the AI.
"""
import csv
from pathlib import Path

from .evaluate import AI_LABELS, HUMAN_LABELS, LABELS, SAMPLE, read_labels

# Position in the sample -> (answer, reason). Settled by the person on 2026-12-30.
SETTLED = {
    3: ("not_real", "label still says vitamins and minerals"),
    12: ("real", "cane sugar removed"),
    29: ("real", "kosher gelatin and gelatin come from different sources"),
    47: ("real", "lactic acid added"),
    51: ("real", "two soybean oils and DATEM removed"),
}


def combine(ids: list[str], human: dict, ai: dict, settled: dict) -> list[dict]:
    rows = []
    for i, item in enumerate(ids, 1):
        if i in settled:
            label, source = settled[i][0], "settled"
        elif human.get(item) in ("real", "not_real"):
            label, source = human[item], "human"
        else:
            label, source = ai[item], "ai"
        rows.append({"id": item, "label": label, "source": source})
    return rows


if __name__ == "__main__":
    with SAMPLE.open(newline="", encoding="utf-8") as f:
        ids = [r["id"] for r in csv.DictReader(f)]
    rows = combine(ids, read_labels(HUMAN_LABELS), read_labels(AI_LABELS), SETTLED)
    with Path(LABELS).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["id", "label", "source"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} final labels")
