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

## dbt models

`make dbt` reads the Parquet tables and builds the tables the site will use, in a local DuckDB file
(`data/warehouse.duckdb`). It takes a few seconds and also runs the data tests.

| Table | One row per |
|---|---|
| `dim_products` | product, with its current ingredients and number of real changes |
| `fct_ingredient_changes` | real ingredient change |
| `fct_change_items` | ingredient added, removed or no longer organic |
| `mart_dye_removals` | product that named a numbered dye before and names none now |
| `mart_changes_by_year` | year a change was first seen |

`mart_dye_removals` leaves a product out if its label might still name a dye. Labels that only say
"artificial color" stay in, marked `unnamed_color_remains`.

`make smoke` runs every step on a tiny made-up USDA file and checks the answers. GitHub Actions runs
it and the unit tests on every push (`.github/workflows/ci.yml`).

## Run it on a schedule with Airflow

```bash
make airflow
```

Then open http://localhost:8081. There is no login, because the page is only reachable from this
computer. Stop it with `make airflow-stop`.

Every Monday the pipeline checks USDA's download page. USDA publishes about twice a year, so most
weeks the first step finds nothing and the rest are skipped. When a new release appears, it runs:

`check → download → bronze → history → changes → dbt_build → report → finish`

- A release only counts as done after `finish`, so a run that fails is tried again the next week.
- To rebuild with nothing new, for example after changing the parser, trigger it with `force` on.
- It only runs while Docker and this computer are on.
- Each new release takes about 2 GB of disk space.

## Website

```bash
make site        # write the site's data files from the dbt tables
make site-open   # http://localhost:8770, on this computer only
```

`site/` is plain HTML, CSS and JavaScript with no server or build step. `make site` writes about 70 MB
to `site/data/`, split into small files that the browser loads only when needed. That folder is not in
git, because it can always be rebuilt. Run `make site` again after new data is loaded.

## Snowflake (optional)

The same dbt models run on Snowflake. Nothing else in the project depends on it.

1. Make a key pair in `~/.snowflake/ingredient_tracker/` (`rsa_key.p8` and `rsa_key.pub`).
2. Put the public key in `snowflake/setup.sql` and run that file once in Snowflake. It creates a
   login that can use only this database and one small warehouse with a spending cap.
3. Put your account name in `.env`: `SNOWFLAKE_ACCOUNT=ORG-ACCOUNT`.
4. Run `make dbt`, then `make snowflake`.

`make snowflake` loads the Parquet tables, runs dbt with all its tests, then compares every value in
the five tables with the local copy. The few places where the two databases need different SQL are in
`dbt/macros/databases.sql`.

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
