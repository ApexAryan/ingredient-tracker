# Ingredient Tracker

Tracks how the ingredients of US packaged foods change over time.

**Status:** step one. It loads USDA data and builds one history per barcode. It does not yet
decide which text differences are real ingredient changes.

## Run it

You need Docker. Java and Spark run inside the container.

```bash
make build
make test
make all      # download, bronze, history, report
```

The first run downloads about 900 MB. The `data/` folder grows to about 4 GB and is not in git.

## How it works

| Step | Output | What it does |
|---|---|---|
| `download` | `data/raw/` | Fetches each USDA release and checks the zip |
| `bronze` | `data/bronze/` | Converts to Parquet; fails if the row count differs from the CSV |
| `history` | `data/silver/` | Builds the tables below, then checks them |

- **`products`**: one row per barcode, with its latest details and `last_verified` date
- **`ingredient_versions`**: one row per period an ingredient list was in effect
- **`records`**: the cleaned USDA records behind both

To add a release, add its date to `RELEASES` in `ingredient_tracker/config.py`.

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
