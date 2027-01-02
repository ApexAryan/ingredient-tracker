# Ingredient Tracker

Grades how healthy US packaged foods are, finds a similar product that grades better, and shows what changed
in their ingredients. It loads new USDA records every month by itself, checks FDA recall reports every day, warns when a newer label lists an allergen, and has a barcode
scanner. A grocery cart adds up the nutrition for a day, week or month and says what is missing.

**[See the live site](https://aryanchaubey.com/ingredient-tracker/)**

![The home page, showing a snack that replaced Red 40 and Blue 1 with fruit and vegetable colors](docs/home.jpg)

- **442,254** US products compared, with **54,662** ingredient changes found on 39,913 of them
- **6,414** newer labels added from brands' SmartLabel pages, **3,009** of them with a change
- **1,043** products that listed a numbered dye such as Red 40 before and don't now (891 from USDA data alone)
- **81.5%** precision and **97.4%** recall on 200 held-out USDA changes, labeled by AI
  ([how it was measured](#measuring-accuracy))
- **410,095** products with a health grade. It picked the healthier of two foods **92.0%** of the time, against
  87.3% for the Nutri-Score formula it is based on, judged by AI ([how it was tested](#health-grade))
- **327,232** products with a healthier swap
- **4,525** FDA recalls since 2024, with the reports checked daily. They name **617** of these products by barcode, 104 in a recall still open
  (January 1, 2027)
- **129,207** products with a photo

Counted on January 1, 2027, with USDA records up to December 17, 2026. The site shows the current numbers.

```mermaid
flowchart LR
  USDA[USDA releases<br>twice a year] -->|full load| Delta[(Delta Lake<br>records and facts)]
  API[USDA API<br>monthly records] -->|merge| Delta
  Delta --> Spark[PySpark<br>build history, compare labels]
  Spark --> Parquet[(Parquet)]
  Parquet --> Grades[Python<br>health grades and swaps]
  Grades --> Parquet
  Parquet --> DuckDB[dbt on DuckDB]
  Parquet --> Snowflake[dbt on Snowflake<br>optional copy]
  DuckDB --> Site[Static website]
  SmartLabel[Brands' SmartLabel pages] --> Site
  Photos[Open Food Facts photo links] --> Site
  FDA[FDA recall reports] --> Daily[GitHub Actions<br>daily check] --> Site
  Weekly[GitHub Actions or Airflow<br>weekly check] -.-> Delta
```

## Run it

You need Docker with about 8 GB of memory. Java, Spark, dbt and Airflow all run inside containers.

```bash
make build
make smoke    # the whole pipeline on a tiny made-up file, about 30 seconds
make all      # the real data: downloads about 900 MB, then takes a few minutes
make site
make site-open
```

`data/` grows to about 4.5 GB and is not in git. `make test` runs the unit tests.

## How it works

| Step | Output | What it does |
|---|---|---|
| `download` | `data/raw/` | Fetches each USDA release and checks the zip |
| `bronze` | `data/bronze/` | Converts to Parquet; fails if the row count differs from the CSV |
| `records` | `data/silver/records`, `facts` | Full load: cleans every release into two Delta Lake tables |
| `merge` | the same two tables | Between releases: merges only the new records from USDA's API |
| `history` | `data/silver/` | Builds the tables below, then checks them |
| `changes` | `data/silver/ingredient_changes` | Parses each list and compares it with the one before. Pairs compared in an earlier run are reused |
| `nutrition` | `data/silver/nutrition` | Reads the nutrition facts and marks ones that are missing or can't be right |
| `health` | `data/silver/health` | Grades each product from A to E, with the points behind it |
| `swaps` | `data/silver/swaps` | Finds up to 8 healthier products close to each one |

- **`products`**: one row per barcode, with its latest details and `last_verified` date
- **`ingredient_versions`**: one row per period an ingredient list was in effect
- **`records`**: the cleaned USDA records behind both

## Monthly updates

USDA publishes its full files about twice a year, but adds records every month. `make update` asks USDA's API for everything
published since shortly before the newest record here, saves the answer, and merges it into the Delta tables by USDA's record
number. Running it twice changes nothing. When there is a new full release, it loads that from scratch instead.

It needs a free [API key](https://fdc.nal.usda.gov/api-key-signup) in `.env`: `FDC_API_KEY=...`

**Every Monday on GitHub** (`.github/workflows/updates.yml`): most weeks there is nothing new and it stops after a minute.
Otherwise it runs every test, updates the tables, rebuilds the site and publishes it. It publishes nothing if a test fails, the
number of products drops, a batch is far larger than in any month so far, or an unusual share of labels count as changed
(`ingredient_tracker/guard.py`). Its tables are kept on this repo's `state` release. `make state` copies them to a computer.

| Check (`tests/backtest.py`) | Result |
|---|---|
| Start from August 2026, merge the 3,571 records of September and October in three mixed batches, and compare with a full load | All six tables equal, row for row |
| Start from August 2026, add September and October from USDA's API, and compare with the October download | No wrong current label. 672 products were missing, all because USDA had published an even newer record for them by the day of the test, which the next update loads |
| The same pairs of labels are not compared twice | 8 seconds instead of 53 |

**Limits:** the API only returns each product's newest record, so a label that is replaced between two checks is missed until
the next full release. Updates add about 2,000 records a month. They don't make old labels current, because many brands no
longer send theirs to USDA.

## What counts as a change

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
| `labels/final_labels.csv` | Both combined. The person reviewed the 5 disagreements, decided one and accepted the AI's answer on the rest |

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

## Health grade

The grade starts from the published 2023 Nutri-Score formula: calories, sugar, saturated fat and salt count
against a food, and fiber, protein, and fruit, vegetables or beans count for it. It is this project's own
calculation, not an official Nutri-Score. Four things were changed:

- Points rise gradually instead of in jumps
- Sugar from plain fruit and milk counts half
- Whole grains count for a food
- A few additives, such as artificial dyes, count a little against it

The changes were only kept if they did better on 200 held-out pairs of similar foods. An AI decided which food in
each pair was healthier, from rules based on US guidelines, before any grade was compared.

| Test | Nutri-Score formula | This grade |
|---|---|---|
| Picked the healthier food (138 pairs with a clear answer) | 87.3% | **92.0%** |
| Agreement with FDA's rule for "healthy", out of 100 (28,877 products) | 90.4 | **92.0** |

This grade was right on 11 pairs the formula got wrong, and wrong on 1 it got right (p = 0.006).

**Limits:** no person checked the pairs, and the AI had read them before it designed the changes. The share of fruit,
vegetables and whole grains is estimated from the order of the ingredients. Details are in `labels/health/`.

## Healthier swaps

A swap comes from the same category, has a clearly better grade, and shares the most words in its name. It never adds
meat or fish to a food that has none, and keeps claims such as "vegan" or "gluten free".

A more complex method that weighed names, ingredients and nutrition was built first. It lost two blind tests of 150
products each (22 to 40, then 21 to 43), so the simple one is used. An AI judged both tests. The rules above were added
later and were not tested that way. Details are in `labels/swaps/`.

## Dietary needs and the grocery cart

These run in the browser, and the answers never leave it.

- **Dietary check:** looks for words in the ingredient list, for diets such as vegan or halal and the nine major US
  allergens. It says "Conflicts", "Unclear" or "Nothing found", never "safe".
- **Cart:** estimates needs from age, size and activity (Mifflin-St Jeor formula and US guidelines), then multiplies by
  people and days. It names the biggest gaps and suggests foods that fill them without breaking a diet or pushing
  something else too high.

This is general guidance, not medical advice.

## Food recalls

FDA publishes recalls twice: an alert within days, and a weekly report that often comes a month or more later but has more
barcodes. Both are compared with every product.

- **Every day, on GitHub:** `.github/workflows/recalls.yml` reads the weekly reports from openFDA, which is meant for programs.
- **On your computer:** `make recalls recalls-publish` also reads the early alerts. They are on FDA's website, which turns
  GitHub's servers away, and that is respected. `./daily_recalls.sh install` does this every day on a Mac
  while it is awake, and `./daily_recalls.sh remove` stops it.

The result is saved on the `recalls` branch, where the site reads it. Warnings show on the product, in search, in the cart and on saved products, and a recalled product
is never offered as a swap.

- **By barcode only.** Many notices give none, so for those the site shows the brand's open recalls and asks the reader to
  compare. Matching by name was tried, but only 82 of 100 matches were right when an AI judged them, below the bar of 90 set
  beforehand. Details are in `labels/recalls/`.
- **Most meat, poultry and egg recalls are missing.** USDA handles those and refuses programs. The site says so and links to
  USDA's list.
- **Never "safe".** The site only says that no recall was found, and when each source was last read. It warns when either is more than 3 days
  old.
- **Polite:** FDA asks for 30 seconds between pages, so each alert is read once, at that pace.

## New allergens

A label that newly lists one of the nine major US allergens is marked "Now lists milk", because the older label may have been
incomplete. The words are in `site/allergens.js`, which Python and the site's dietary check both use.

An AI judged 100 alerts it had not seen: **93 were right**. That was the fourth round, after the rules had been corrected three
times, so it may be a little optimistic. No person checked them. Details are in `labels/allergens/`.

## Photos

```bash
make photos   # reads the lists of photo links, about 2 hours
make site
```

Photos are linked, not copied. Most come from [Open Food Facts](https://world.openfoodfacts.org/), taken by volunteers and shared
under [CC BY-SA](https://creativecommons.org/licenses/by-sa/3.0/). Products without one use the brand's SmartLabel page, which
this project's permission covers. Each product page names the source of its photo.

When an AI looked at 50 random photos, 49 showed the right product. The wrong one had a 7-digit barcode. Stores reuse numbers
that short, so those products now also need a matching name. SmartLabel's photos can be several MB each, so they show on product
pages but not in lists.

Setting `PHOTOS` to `false` in `site/photos.js` turns them all off.

## Search, sharing, scanner and brands

- **Scanner:** reads barcodes on the device with the browser's own reader, or with
  [zxing-wasm](https://github.com/Sec-ant/zxing-wasm) (MIT, in `site/vendor/`) where there is none. The picture never leaves it.
- **Search:** products for schools and restaurants come last, names with the whole phrase come first, and a word nobody uses is
  swapped for the closest common one ("cherios"). 60 searches were written down with the right kind of first result before
  anything was changed. The first result was right in **35** of them, and now in **55**. On the 20 that were not looked at while
  tuning, it went from 9 to 17. An AI wrote the searches. Run them with `make search-test`.
- **Pages to share:** About 8,000 products with a recent label, a grade and a photo, and every brand, also have a small page that works
  without JavaScript, so links show a proper title and search engines can read them (`ingredient_tracker/pages.mjs`).
- **What's new:** one page per month with its label changes, dropped dyes, new allergens and recalls.
- **My products:** saved in the browser, with new recalls and label changes marked since the last visit.
- **Brands:** 20 or more products gets a brand a page. Two brands are only compared within one category, because a candy brand
  would always lose to a vegetable brand.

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
| `mart_health` | product, with its grade, the points behind it and its nutrition facts |
| `mart_swaps` | healthier swap, up to 8 for each product |
| `mart_brand_categories` | brand and category, with grades, changes and dyes, for brands with 20 or more products |
| `mart_brands` | brand, added up from its categories |

`mart_dye_removals` leaves a product out if its label might still name a dye. Labels that only say
"artificial color" stay in, marked `unnamed_color_remains`.

`make smoke` runs every step on a tiny made-up USDA file and checks the answers. GitHub Actions runs
it, the unit tests, the Airflow test and the site test on every push (`.github/workflows/ci.yml`).

## Run it on a schedule with Airflow

```bash
make airflow
```

Then open http://localhost:8081. There is no login, because the page is only reachable from this
computer. Stop it with `make airflow-stop`.

This is the same weekly check as on GitHub, for running it on your own computer. Most weeks the first step finds nothing and the
rest are skipped. Otherwise one of two branches runs:

- **New full release:** `check → download → bronze → records → history → …`
- **New records from the API:** `check → merge → history → …`

Both go on with `history → changes → nutrition → health → swaps → dbt_build → report → finish`

- A release or batch only counts as done after `finish`, so a run that fails is tried again the next week.
- To rebuild with nothing new, for example after changing the parser, trigger it with `force` on.
- It only runs while Docker and this computer are on.
- Each new release takes about 2 GB of disk space.

## Website

```bash
make site        # write the site's data files from the dbt tables
make site-open   # http://localhost:8770, on this computer only
```

`site/` is plain HTML, CSS and JavaScript with no server or build step. `make site` writes about 500 MB
to `site/data/`, split into about 25,000 small files, and about 11,000 shareable pages, so the browser loads only what a page needs. That folder is not in
git, because it can always be rebuilt. Run `make site` again after new data is loaded, then
`make site-publish` to update the live site on GitHub Pages. It refuses if the weekly job has already published newer data.

## Newer labels from SmartLabel

USDA has a 2024 or later record for only about 4% of these products. Many brands also publish their
current labels on [SmartLabel](https://smartlabel.org/) pages, so those are used where USDA's record
is older than 2024. That raises the share to about 5.5%.

```bash
make smartlabel   # reads the pages, then compares each with USDA's newest label
make site
```

After USDA's records change, `make update` compares the saved labels again and drops those USDA has caught up with.

- **Permission:** SmartLabel's terms only allow this with written permission, which this project has.
  Get your own before running it.
- **Polite:** it obeys `robots.txt`, waits a second between requests to a site, and leaves a site alone if it
  refuses. A full run reads about 13,000 pages. It can be stopped and started again.
- **Nine sites** are read, including PepsiCo, Hershey, Mondelez and several store brands. Others block
  automated visits or need a browser. Hormel is left out because some of its pages show today's date
  instead of the label's.
- **Kept apart:** these labels are marked on the site and link to the brand's page. They are not in the
  dbt tables, Snowflake or Airflow, and every USDA number above leaves them out.
- **Accuracy:** the scores above don't cover them. When an AI read 50 random flagged changes, 46 looked
  real. That is a quick check, not a measured score.

## Snowflake (optional)

The same dbt models run on Snowflake. Nothing else in the project depends on it.

![The first five tables and three views dbt built, listed in Snowflake](docs/snowflake-tables.png)

<details>
<summary>dbt output from Snowflake before grades and swaps were added: all 37 steps passed (January 1, 2027)</summary>

With grades, swaps and brands there are 68 steps, and all pass. Lines that only say a step started are left out.

![dbt build on Snowflake, ending with PASS=37 WARN=0 ERROR=0](docs/snowflake-dbt.jpg)

</details>

To set it up yourself:

1. Make a key pair in `~/.snowflake/ingredient_tracker/` (`rsa_key.p8` and `rsa_key.pub`).
2. Put the public key in `snowflake/setup.sql` and run that file once in Snowflake. It creates a
   login that can use only this database and one small warehouse with a spending cap.
3. Put your account name in `.env`: `SNOWFLAKE_ACCOUNT=ORG-ACCOUNT`.
4. Run `make dbt`, then `make snowflake`.

`make snowflake` loads the Parquet tables, runs dbt with all its tests, then compares every value in
the nine tables with the local copy. The few places where the two databases need different SQL are in
`dbt/macros/databases.sql`.

## Things to know about the data

- USDA adds records once a month, usually on a Thursday.
- Each USDA release is cumulative. The October 2026 file contains every April 2026 record,
  unchanged, so history comes from inside the file, not from comparing files.
- Most USDA records are old. Only about 4% of products have one from 2024 or later, so
  always show `last_verified`.
- `record_date` is when USDA published a record, not when the recipe changed. Companies supply the
  labels, so `last_verified` means "newest record", not that USDA inspected the product.
- A text change can be only formatting, such as capital letters.
- Blank ingredient lists are skipped, because missing data is not a change.

This is not allergy or medical advice. Always check the package.

## How it was built

Built with help from Claude Code, an AI coding assistant.

Sources: [USDA FoodData Central](https://fdc.nal.usda.gov/download-datasets/) and brands'
[SmartLabel](https://smartlabel.org/) pages, used with permission. Recalls from FDA and [openFDA](https://open.fda.gov/), which
have not checked or approved this project. Photos from [Open Food Facts](https://world.openfoodfacts.org/) volunteers.
