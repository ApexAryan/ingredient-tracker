# Ingredient Tracker

Tracks how the ingredients of US packaged foods change over time.

**Status:** it loads USDA data, builds one history per barcode, and sorts text differences into
real ingredient changes and formatting. About 8 in 10 changes it flags are real (see Measuring accuracy).

## Run it

You need Docker. Java and Spark run inside the container.

```bash
make build
make test
make all      # download, bronze, history, changes, report
```

The first run downloads about 900 MB. The `data/` folder grows to about 4 GB and is not in git.

## How it works

| Step | Output | What it does |
|---|---|---|
| `download` | `data/raw/` | Fetches each USDA release and checks the zip |
| `bronze` | `data/bronze/` | Converts to Parquet; fails if the row count differs from the CSV |
| `history` | `data/silver/` | Builds the tables below, then checks them |
| `changes` | `data/silver/ingredient_changes` | Parses each list and compares it with the one before |

- **`products`**: one row per barcode, with its latest details and `last_verified` date
- **`ingredient_versions`**: one row per period an ingredient list was in effect
- **`records`**: the cleaned USDA records behind both

To add a release, add its date to `RELEASES` in `ingredient_tracker/config.py`.

An ingredient that stays but is no longer called organic is listed in `lost_organic`. It is kept
separate from real changes. Labels that use footnotes ("HONEY*") are skipped, because the
footnote may be what says organic.

## Measuring accuracy

`labels/sample.csv` holds 300 text changes drawn at random from all of them, without looking at
the parser's answer.

| File | What it is |
|---|---|
| `labels/labels.csv` | A person's labels for the first 53 |
| `labels/ai_labels.csv` | An AI's labels for all 300, saved before it saw the person's |
| `labels/final_labels.csv` | Both combined; the person settled the disagreements |

The person and the AI agreed on 40 of the 45 changes where both gave a definite answer (89%).

```bash
make label    # opens the labeling page
make score    # scores the 150 "tune" changes and lists the mistakes
```

Both halves of that sample were used to improve the parser, so neither gives a fair score. The
final score comes from `labels/final/`: 200 changes on products never used for fixes, scored once
with the parser locked beforehand (`parser.sha256`).

| Final score | Result | 95% range |
|---|---|---|
| Precision: flagged changes that are real | **81.5%** (75 of 92) | 72% to 88% |
| Recall: real changes that were flagged | **97.4%** (75 of 77) | 91% to 99% |

**Limits:** the final 200 were labeled only by the AI that wrote the parser. No person checked
them, and 2 unclear ones were left out. If the parser changes, this score no longer applies and a
new sample is needed.

```bash
python3 -m ingredient_tracker.evaluate final
```

## Things to know about the data

- Each USDA release is cumulative. The October 2026 file contains every April 2026 record,
  unchanged, so history comes from inside the file, not from comparing files.
- Most records are old. Only about 4% of products have a record from 2024 or later, so
  always show `last_verified`.
- `record_date` is when USDA made a record available, not when the recipe changed.
- A text change can be only formatting, such as capital letters.
- Blank ingredient lists are skipped, because missing data is not a change.

This is not allergy advice. Always check the package.

Source: [USDA FoodData Central](https://fdc.nal.usda.gov/download-datasets/)
